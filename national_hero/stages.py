"""The work that has to happen after a national PDF is extracted.

`sync_drive.py` already takes a document from Drive to the qualification and
elimination masters. It stops there, and everything after it has been run by
hand: the round robin and trial-standing sweeps, the correction scripts in
order, the database refresh, and checking that any of it worked.

That gap is what this module closes. Each stage is the command an operator
already types, run as a subprocess for two reasons: most of these scripts read
``sys.argv`` directly, so calling their ``main()`` in-process means patching
global state; and a stage that dies should die on its own without taking the
run's interpreter with it.

**The order is not arbitrary and must not be rearranged.**

Extraction first, because the round robin and trial-standing sweeps read
``Results/Complete/*.pdf`` - a document only reaches them once the ordinary
pipeline has filed it there.

Then the corrections, in the order the project established the hard way. Each
one depends on the last: identifiers are normalised before they are matched,
matched before the gaps are filled, and the misprints corrected last, once
everything else agrees on who exists. Running them out of order does not error -
it quietly leaves work undone.

**Re-extracting a master discards the correction scripts' work**, which is why
the corrections follow the sweeps rather than being skipped when nothing new
arrived. `extract_round_robin.py` rewrites the whole round-robin workbook every
time it runs, and the four lost-decimal arrow averages come back with it.

`derive_medals.py` is in that chain for the same reason and was added to it
late. It was run by hand for a long time, and the one rebuild that forgot it
finished with 259 golds, 261 silvers and 258 bronzes where there should have
been 269 of each - a quiet loss, because every other check passed and the
medals were simply absent. It writes to the master, so it comes before the
refresh, and it matches archers by identifier, so it comes after the
identifiers are settled.
"""

from __future__ import annotations

import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Stage", "StageResult", "EXTRACTION", "CORRECTIONS", "REFRESH", "run_stage"]

#: The interpreter this project is run with. Subprocesses use the same one, or
#: a stage would resolve its imports against a different environment.
PYTHON = sys.executable


@dataclass(frozen=True, slots=True)
class Stage:
    """One command in the chain, and why it is here."""

    name: str
    command: list[str]
    why: str
    #: A stage whose failure should not stop the run. Nothing in the correction
    #: chain qualifies: a half-corrected master is worse than an uncorrected one.
    optional: bool = False


@dataclass(slots=True)
class StageResult:
    name: str
    ok: bool
    returncode: int = 0
    output: str = ""
    seconds: float = 0.0
    skipped: bool = False


#: The two sweeps the ordinary pipeline does not run. Both read
#: `Results/Complete/*.pdf`, so they come after the pipeline has filed the new
#: document there, and both rewrite their whole workbook rather than appending.
EXTRACTION: tuple[Stage, ...] = (
    Stage("round robin", [PYTHON, "extract_round_robin.py"],
          "the Event-2 pools; a separate sweep from the main pipeline"),
    Stage("trial standings", [PYTHON, "extract_trial_standings.py"],
          "the combined E1+E2+E3 standing a selection trial is decided on"),
)

#: The correction chain, in the one order that works. Documented in HANDOFF.md
#: as the sequence to re-run after any master is re-extracted.
CORRECTIONS: tuple[Stage, ...] = (
    # First, and before normalisation: one document prints its ids a digit
    # short, and normalisation resolves a short id by its digits. Left to run
    # second it turns Rekha Mahato's truncated AAI-01470 into AAI-1470, which
    # is Yash Vardhan Mehta's real number - a wrong archer rather than an
    # unknown one, and nothing downstream can see it.
    #
    # It was missing from this chain entirely until 2026-09-02, so the
    # re-extract brought all thirty truncated cells back and no stage repaired
    # them. Madhvi Chauhan was two archers again, AAI-011271 and AAI-01127,
    # and eleven of the thirteen shared_aai_id reports were that defect rather
    # than any real sharing.
    Stage("fix truncated ids", [PYTHON, "fix_truncated_ids.py"],
          "the one document that prints its AAI numbers a digit short; "
          "re-extraction brings them straight back"),
    Stage("normalise ids", [PYTHON, "normalise_aai_ids.py"],
          "leading-zero and spacing variants collapsed before anything matches"),
    Stage("fill round robin ids", [PYTHON, "fill_round_robin_ids.py"],
          "pool sheets print no AAI numbers of their own"),
    Stage("fix arrow averages", [PYTHON, "fix_arrow_averages.py"],
          "restores the lost decimal points a re-extraction brings back"),
    Stage("fill missing athlete ids", [PYTHON, "fill_missing_athlete_ids.py"],
          "identifiers read off the page for the rows the roster cannot settle"),
    Stage("fix misprinted ids", [PYTHON, "fix_misprinted_ids.py"],
          "one document printing another archer's number, corrected last"),
    # After the ids, because its rules name archers by AAI number; before both
    # derivations, because they never overwrite a recorded place. Run after
    # them, a bracket whose placement rounds are mislabelled - an absent archer
    # shifts every place below by one - could take the slot first, and the
    # place the page actually prints would then be refused.
    Stage("printed placings", [PYTHON, "apply_printed_placings.py"],
          "finishing places the page prints and extraction missed, kept with "
          "their evidence; re-extraction regenerates Final Ranks without them"),
    # Last, and after every identifier is settled: the medals are derived by
    # matching the archers in each bracket's final, so it has to run once
    # nobody's number is going to change under it.
    Stage("derive medals", [PYTHON, "derive_medals.py"],
          "gold, silver and bronze read from each bracket's final; "
          "re-extraction resets them and they do not come back on their own"),
    # After the medals, because it fills the places below them and leaves any
    # position already recorded alone - including the three the medals stage
    # has just derived.
    Stage("derive placings", [PYTHON, "derive_placings.py"],
          "the finishing order below the podium, read from the placement "
          "matches: sixteen deep at a ranking tournament, eight at a "
          "selection trial; reset by re-extraction as the medals are"),
    # Last of all, and only for selection trials: a trial is decided on the sum
    # of its three events, and the table that adds them up is a different
    # ordering from the bracket the two stages above read. It has to run after
    # them, because it replaces what they wrote for those competitions.
    Stage("trial final ranks", [PYTHON, "apply_trial_final_ranks.py"],
          "a selection trial's final rank is its combined standing, the last "
          "table of eight, not its elimination podium"),
)

#: The refresh. `--refresh`, never `--load`: a plain load can add and correct
#: but never delete, so a row removed from a workbook would survive in Postgres.
REFRESH = Stage("database refresh", [PYTHON, "build_database.py", "--refresh"],
                "Postgres is a projection of the masters and must be rebuilt "
                "from them after any workbook change")


def run_stage(stage: Stage, *, cwd: Path | None = None,
              timeout: int = 3600) -> StageResult:
    """Run one stage, capturing everything it said.

    Output is captured rather than streamed so a failure can be reported with
    its own last words, and decoded with ``errors="replace"`` - a competition
    name the console cannot encode has killed a run in this project before.
    """
    started = time.monotonic()
    try:
        finished = subprocess.run(
            stage.command,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return StageResult(stage.name, ok=False, returncode=-1,
                           output=f"timed out after {timeout}s",
                           seconds=time.monotonic() - started)
    except Exception as exc:                            # noqa: BLE001
        return StageResult(stage.name, ok=False, returncode=-1,
                           output=str(exc)[:400],
                           seconds=time.monotonic() - started)

    combined = (finished.stdout or "") + (finished.stderr or "")
    return StageResult(
        name=stage.name,
        ok=finished.returncode == 0,
        returncode=finished.returncode,
        output=combined.strip(),
        seconds=time.monotonic() - started,
    )
