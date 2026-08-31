"""Ask about a new Indian athlete whose identity the evidence cannot settle.

An update brings in athletes as well as results, and most of them resolve
themselves: a confirmed World Archery player id, or an exact name whose gender
agrees with the categories the athlete actually shot. Some do not - "Rahul"
matches thirteen roster archers, and nobody should guess between them.

**Those are asked about, here, at the end of a run.** International Superstar is
manual by design, so somebody is at the terminal when it runs; that is exactly
when the question is cheap to answer and the evidence is in front of them.

Three rules keep it safe:

*Never in a dry run.* A dry run writes nothing, and that includes decisions.

*Never without a terminal.* Piped or redirected, the run prints what it would
have asked and moves on. A prompt reading EOF would otherwise loop or hang, and
an update that hangs at the end of a long harvest is worse than one that defers
a question.

*Every answer is recorded.* Decisions go to ``wa_athlete_decisions.csv``, the
file `link_wa_athletes.py` already reads, so the same question is never asked
twice - and "none" is as much an answer as a number. Written after each reply,
so stopping half way keeps what was answered.

The evidence and the tiers come from :func:`link_wa_athletes.resolve`. This
module does not decide who anybody is; it asks, and records.
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from link_wa_athletes import (
    DECISIONS_FILE, Resolution, Unsettled, resolve, write_links,
)

__all__ = ["IdentityOutcome", "settle_identities", "pending_identities"]


@dataclass(slots=True)
class IdentityOutcome:
    """What the identity pass did."""

    linked: int = 0
    declined: int = 0
    asked: int = 0
    answered: int = 0
    recorded: list[tuple[str, str, str]] = field(default_factory=list)
    outstanding: list[Unsettled] = field(default_factory=list)
    prompted: bool = False


def pending_identities(conn) -> Resolution:
    """Who is unresolved right now. Reads only."""
    return resolve(conn)


def _describe(conn, wa_athlete_id: str) -> str:
    """What this athlete actually shot - the evidence for recognising them."""
    with conn.cursor() as cur:
        cur.execute("""
            select e.bow_style, e.gender, e.age_level,
                   count(distinct e.wa_competition_id) as comps,
                   min(q.rank) as best
            from wa_qualification q
            join wa_events e on e.wa_event_id = q.wa_event_id
            where q.wa_athlete_id = %s
            group by 1, 2, 3
            order by comps desc
        """, (wa_athlete_id,))
        rows = cur.fetchall()
    if not rows:
        return "no qualification results recorded"
    parts = [f"{r['bow_style']} {r['gender']} {r['age_level']}" for r in rows[:2]]
    comps = sum(int(r["comps"]) for r in rows)
    best = min(int(r["best"]) for r in rows if r["best"] is not None) \
        if any(r["best"] is not None for r in rows) else None
    tail = f", best qualification rank {best}" if best else ""
    return f"{' / '.join(parts)} · {comps} competition(s){tail}"


def _record(rows: list[tuple[str, str, str, str]]) -> None:
    """Append answers to the decisions file, creating it if needed."""
    exists = DECISIONS_FILE.exists()
    with DECISIONS_FILE.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        if not exists:
            writer.writerow(["wa_athlete_id", "wa_name", "aai_id", "note"])
        writer.writerows(rows)


def _as_aai(reply: str) -> str | None:
    """``5502`` or ``AAI-5502`` or ``aai 5502`` all mean the same archer."""
    text = reply.strip().upper().replace("AAI", "").replace("-", "").strip()
    return f"AAI-{text}" if text.isdigit() else None


def settle_identities(conn, *, ask: bool = True,
                      stream=None) -> IdentityOutcome:
    """Link who can be linked; ask about who cannot.

    Returns without prompting when *ask* is false or there is no terminal, in
    which case the unresolved athletes come back in ``outstanding`` for the
    caller to print.
    """
    stream = stream or sys.stdin
    outcome = IdentityOutcome()

    resolution = resolve(conn)
    if resolution.matched:
        write_links(conn, resolution.matched)
    outcome.linked = len(resolution.matched)
    outcome.declined = resolution.declined
    outcome.outstanding = list(resolution.unsettled)

    if not resolution.unsettled:
        return outcome

    interactive = ask and bool(getattr(stream, "isatty", lambda: False)())
    if not interactive:
        return outcome

    outcome.prompted = True
    outcome.asked = len(resolution.unsettled)
    print(f"\n{len(resolution.unsettled)} new Indian archer(s) could not be "
          "identified from the evidence.")
    print("Type the AAI number only - 'AAI-' is added for you.")
    print("Enter records 'not on the roster'. 'q' stops and leaves the rest "
          "for next time.\n")

    today = date.today().isoformat()
    settled: list[Unsettled] = []
    for position, item in enumerate(resolution.unsettled, start=1):
        print(f"{position}/{len(resolution.unsettled)}  "
              f"WA {item.wa_athlete_id}  {item.wa_name or '(no name published)'}")
        print(f"    shot: {_describe(conn, item.wa_athlete_id)}")
        print(f"    {item.why}")
        for candidate in item.candidates[:6]:
            born = (f"b.{candidate['birth_year']}"
                    if candidate.get("birth_year") else "b.?")
            print(f"      {candidate['aai_id']:<12} "
                  f"{str(candidate['display_name'])[:30]:32}"
                  f"{str(candidate.get('state_association') or '-')[:20]:22}{born}")
        try:
            reply = input("    AAI- ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n    Stopped; the rest stay outstanding.\n")
            break

        if reply.lower() in {"q", "quit", "stop"}:
            print("    Stopped; the rest stay outstanding.\n")
            break

        if not reply:
            _record([(item.wa_athlete_id, item.wa_name, "none",
                      f"confirmed {today}: not on the roster")])
            outcome.recorded.append((item.wa_athlete_id, item.wa_name, "none"))
            settled.append(item)
            print("    recorded: not on the roster\n")
            continue

        aai = _as_aai(reply)
        if aai is None:
            print("    Not a number; left outstanding.\n")
            continue
        with conn.cursor() as cur:
            cur.execute("select display_name from athletes where aai_id = %s",
                        (aai,))
            found = cur.fetchone()
        if found is None:
            print(f"    {aai} is not on the roster; left outstanding.\n")
            continue

        _record([(item.wa_athlete_id, item.wa_name, aai,
                  f"confirmed {today}: answered during an International "
                  f"Superstar run")])
        outcome.recorded.append((item.wa_athlete_id, item.wa_name, aai))
        settled.append(item)
        print(f"    recorded: {aai} {found['display_name']}\n")

    outcome.answered = len(outcome.recorded)

    # Apply what was just decided, so the run ends with them linked rather than
    # leaving the answers to take effect on some later invocation.
    if outcome.recorded:
        again = resolve(conn)
        if again.matched:
            write_links(conn, again.matched)
        outcome.linked = len(again.matched)
        outcome.declined = again.declined
        outcome.outstanding = list(again.unsettled)

    return outcome
