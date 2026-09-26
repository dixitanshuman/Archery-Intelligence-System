"""Analyzer - rebuilds what new results made stale, and nothing else.

National Hero and International Superstar put data in. Everything downstream of
them is derived: the benchmark tables, the three performance analysis
workbooks, the squad dossiers, the squad report, the staff webapp's documents,
and the cloud mirror. Left to
a person, that chain gets run in the wrong order or half run, and a coach ends
up reading a dossier scored against last month's benchmarks.

**It works out what changed rather than rebuilding everything.** A national
ingest and an international harvest make different things stale, and the
difference is worth honouring: the benchmark tables are built from the
international archive alone, so a National Hero run does not touch them, and
rebuilding them anyway would spend two minutes to write identical files.

**Order is the whole point.** The chain is not a list of commands, it is a
dependency graph, and getting it wrong is silent rather than loud:

    international ->  benchmarks  ->  database refresh  ->  dossiers
    national      ->  database refresh                  ->  squad report
                      database refresh                  ->  performance
                      database refresh                  ->  webapp publish
                      any of the above                  ->  cloud mirror

`build_benchmarks.py` reads the international archive from Postgres and writes
a workbook; `build_database.py --refresh` loads that workbook into
`benchmark_anchors`; the dossiers read `benchmark_anchors`. Run the dossiers
before the refresh and they are scored against the previous scale, with nothing
in the output to say so.

**Manual, like everything else here.** No cron, no watcher. It takes
``--status`` and ``--dry-run``, and it is safe to run when nothing has changed:
it says so and stops.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from config import Settings
from database.connection import fetch_all
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["Fingerprint", "Stage", "STAGES", "survey", "run"]

STATE_FILE = "analyzer.json"

#: What the two ingesting agents leave behind, reduced to a comparable value.
#: Counts alone would miss a correction that rewrites a row without adding one,
#: so the latest timestamp rides along with them.
#:
#: **`loaded_at` is deliberately absent.** It records when the loader last ran,
#: not when data arrived, and `build_database.py --refresh` rewrites it for all
#: 41 documents at once - so including it made the database stage change the
#: fingerprint that decides whether the database stage runs. The chain could
#: never report itself current. `extracted_at` is the signal: the extraction
#: pipeline writes it when it reads a document, and a refresh leaves it alone.
#: `rita_reporter/selection.py` says the same thing about the same column.
_PROBES = {
    "national": """
        select (select count(*) from source_documents)      as documents,
               (select max(extracted_at) from source_documents) as latest,
               (select count(*) from qualification_results) as qualification,
               (select count(*) from elimination_matches)   as eliminations
    """,
    "international": """
        select (select count(*) from wa_competitions)  as competitions,
               (select count(*) from wa_events)        as events,
               (select count(*) from wa_qualification) as qualification,
               (select max(created_at) from wa_competitions) as latest
    """,
}


@dataclass(slots=True)
class Fingerprint:
    national: str = ""
    international: str = ""

    @classmethod
    def take(cls) -> "Fingerprint":
        values = {}
        for name, sql in _PROBES.items():
            row = fetch_all(sql)[0]
            values[name] = "|".join(
                "" if v is None else (v.isoformat() if hasattr(v, "isoformat")
                                      else str(v))
                for _, v in sorted(row.items()))
        return cls(**values)

    def changed_from(self, other: "Fingerprint") -> set[str]:
        changed = set()
        if self.national != other.national:
            changed.add("national")
        if self.international != other.international:
            changed.add("international")
        return changed


@dataclass(slots=True)
class Stage:
    """One rebuild, and what makes it stale."""

    key: str
    label: str
    argv: list[str]
    #: Rebuilt when any of these changed. "always" runs whenever anything did.
    triggers: frozenset[str]
    #: Minutes it usually takes, for the plan a person reads before saying yes.
    typical: str = ""


#: In dependency order. Nothing here reorders itself, so the order is the
#: contract - see the module docstring for why each step precedes the next.
STAGES: tuple[Stage, ...] = (
    Stage("benchmarks", "Benchmark tables (world anchors)",
          [sys.executable, "build_benchmarks.py"],
          frozenset({"international"}), "seconds"),
    Stage("database", "Load workbooks and anchors into Postgres",
          [sys.executable, "build_database.py", "--refresh"],
          frozenset({"national", "international"}), "1-2 minutes"),
    Stage("performance", "50m / 60m / 70m performance analysis",
          [sys.executable, "build_performance_analysis.py"],
          frozenset({"national", "international"}), "under a minute"),
    Stage("dossiers", "VBF squad dossiers (PDF)",
          [sys.executable, "-m", "vbf_dossier"],
          frozenset({"national", "international"}), "under a minute"),
    Stage("squad", "VBF performance report (workbook)",
          [sys.executable, "build_vbf_performance.py"],
          frozenset({"national", "international"}), "seconds"),
    # After the database refresh, so the site's ratings, leaderboards, squad and every archer
    # page are built from the new results; before the mirror, so the cloud carries them.
    Stage("webapp", "Publish the staff webapp (BullsAi) documents",
          [sys.executable, "-m", "webapp_publisher"],
          frozenset({"national", "international"}), "under a minute"),
    Stage("cloud", "Mirror to the cloud database",
          [sys.executable, "-m", "data_singh"],
          frozenset({"national", "international"}), "1-2 minutes"),
)


@dataclass(slots=True)
class StageResult:
    stage: Stage
    ran: bool = False
    ok: bool = True
    seconds: float = 0.0
    detail: str = ""


@dataclass(slots=True)
class Plan:
    changed: set[str] = field(default_factory=set)
    stages: list[Stage] = field(default_factory=list)
    previous: Fingerprint = field(default_factory=Fingerprint)
    current: Fingerprint = field(default_factory=Fingerprint)
    first_run: bool = False


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


def _state_path() -> Path:
    return Settings.from_env().paths.state_dir / STATE_FILE


def _load_state() -> tuple[Fingerprint, dict]:
    path = _state_path()
    if not path.exists():
        return Fingerprint(), {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("Unreadable %s; treating as a first run", path.name)
        return Fingerprint(), {}
    saved = raw.get("fingerprint", {})
    return Fingerprint(national=saved.get("national", ""),
                       international=saved.get("international", "")), raw


def _save_state(fingerprint: Fingerprint, results: list[StageResult]) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "ran_at": datetime.now().isoformat(timespec="seconds"),
        "fingerprint": {"national": fingerprint.national,
                        "international": fingerprint.international},
        "stages": {r.stage.key: {"ran": r.ran, "ok": r.ok,
                                 "seconds": round(r.seconds, 1)}
                   for r in results},
    }, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Planning and running
# ---------------------------------------------------------------------------


def survey(*, force: bool = False) -> Plan:
    """What new data has arrived, and what that makes stale."""
    previous, _ = _load_state()
    current = Fingerprint.take()
    plan = Plan(previous=previous, current=current)
    plan.first_run = not (previous.national or previous.international)

    if force:
        plan.changed = {"national", "international"}
    elif plan.first_run:
        # Nothing recorded. Everything is stale by definition - there is no
        # evidence any of it was built from what is in the database now.
        plan.changed = {"national", "international"}
    else:
        plan.changed = current.changed_from(previous)

    if plan.changed:
        plan.stages = [s for s in STAGES if s.triggers & plan.changed]
    return plan


def run(*, dry_run: bool = False, force: bool = False,
        only: str = "") -> int:
    settings = Settings.from_env()
    plan = survey(force=force)

    if plan.first_run and not force:
        print("No previous run recorded, so everything is treated as stale.")
    if force:
        print("Forced: every stage will run whether or not anything changed.")

    if not plan.changed:
        print("\nNothing new since the last run. Nothing to rebuild.")
        print(f"State: {_state_path()}")
        return 0

    print(f"\nNew data: {', '.join(sorted(plan.changed))}")

    stages = plan.stages
    if only:
        wanted = {k.strip() for k in only.split(",") if k.strip()}
        unknown = wanted - {s.key for s in STAGES}
        if unknown:
            print(f"Unknown stage(s): {', '.join(sorted(unknown))}")
            print(f"Known: {', '.join(s.key for s in STAGES)}")
            return 2
        stages = [s for s in STAGES if s.key in wanted]

    print(f"{len(stages)} stage(s), in dependency order:\n")
    for stage in stages:
        print(f"  {stage.key:<12} {stage.label:<44} {stage.typical}")

    if dry_run:
        print("\nDry run. Nothing was rebuilt.")
        return 0

    print()
    results: list[StageResult] = []
    for stage in stages:
        started = time.monotonic()
        print(f"  {stage.key:<12} running ...", flush=True)
        completed = subprocess.run(stage.argv, cwd=settings.paths.project_root,
                                   capture_output=True, text=True)
        result = StageResult(stage=stage, ran=True,
                             ok=completed.returncode == 0,
                             seconds=time.monotonic() - started)
        if not result.ok:
            tail = (completed.stderr or completed.stdout or "").strip()
            result.detail = tail.splitlines()[-1][:160] if tail else "no output"
            print(f"  {stage.key:<12} FAILED after {result.seconds:.0f}s "
                  f"- {result.detail}")
            results.append(result)
            # Stop at the first failure. Every later stage reads what this one
            # was meant to write, so carrying on would produce outputs built
            # from a half-updated archive and give no sign of it.
            print("\n  Stopped. Later stages depend on this one, so running "
                  "them\n  now would build from a half-updated archive.")
            break
        print(f"  {stage.key:<12} done in {result.seconds:.0f}s")
        results.append(result)

    failed = [r for r in results if not r.ok]
    if not failed:
        # Only record the fingerprint on a clean sweep. A partial run must
        # look stale next time, or the stages it never reached are never built.
        _save_state(plan.current, results)
        print(f"\n{len(results)} stage(s) rebuilt, "
              f"{sum(r.seconds for r in results):.0f}s total.")
        return 0

    print(f"\n{len(results) - len(failed)} of {len(stages)} stage(s) done, "
          f"1 failed. State not recorded, so the next run retries from here.")
    return 1


def status() -> int:
    previous, raw = _load_state()
    plan = survey()

    print("Analyzer")
    if raw.get("ran_at"):
        print(f"  last clean run : {raw['ran_at']}")
    else:
        print("  last clean run : never")

    print()
    for name in ("national", "international"):
        mark = "CHANGED" if name in plan.changed else "unchanged"
        print(f"  {name:<14} {mark}")

    counts = fetch_all(_PROBES["national"])[0]
    print(f"\n  national      : {counts['documents']} documents, "
          f"{counts['qualification']:,} qualification rows")
    counts = fetch_all(_PROBES["international"])[0]
    print(f"  international : {counts['competitions']} competitions, "
          f"{counts['qualification']:,} qualification rows")

    if not plan.changed:
        print("\nEverything downstream is current.")
        return 0

    print(f"\n{len(plan.stages)} stage(s) would run:")
    for stage in plan.stages:
        print(f"  {stage.key:<12} {stage.label}")
    return 0
