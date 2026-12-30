"""Audit of final ranks: does every national event carry the finishing places it should?

Read-only. Run on the machine that holds the results database:

    python -m scripts.audit_final_ranks            # every national event
    python -m scripts.audit_final_ranks --since 2026-04-01

Writes ``reports/final_rank_audit_<date>.md`` (the summary a coach can read) and
``reports/final_rank_audit_<date>.csv`` (one row per event), and prints the
summary. It changes nothing in the database.

For each event it compares four things the database already holds:

* the qualification field (who shot the ranking round),
* the elimination bracket (who shot a match),
* the final ranks loaded (``final_ranks``), and
* what the bracket itself says about the podium.

and reports, worst first:

``no_final_ranks``      the event had a bracket but no final rank was loaded at all
``bracket_unranked``    archers who shot a match but have no final rank
``position_gaps``       positions missing from 1..the highest loaded (e.g. 1,2,3,5)
``duplicate_positions`` two archers on one place (a source defect)
``unlinked``            final-rank rows not linked to an athlete, so no page shows them
``podium_mismatch``     the gold-medal match winner is not the archer ranked 1st, or
                        the loser not 2nd
``medal_mismatch``      a medal on a row whose place cannot carry it (gold not 1st...)
``no_bracket``          ranks loaded but no matches: nothing to check them against
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

EVENTS_SQL = """
    select e.event_id, c.competition_id, c.name as competition, c.comp_date as day,
           c.competition_type as ctype, e.bow_style::text as bow, e.gender::text as gender,
           e.age_level, e.distance_m
    from events e join competitions c using (competition_id)
    where c.scope = 'national' and (%(since)s::date is null or c.comp_date >= %(since)s::date)
"""
QUAL_SQL = """
    select q.event_id, count(distinct q.athlete_id) as n
    from qualification_results q join events e using (event_id) join competitions c using (competition_id)
    where c.scope = 'national' group by q.event_id
"""
MATCHES_SQL = """
    select m.event_id, m.round, m.athlete1_id, m.athlete1_name, m.athlete2_id, m.athlete2_name,
           m.winner_athlete_id, m.winner_name
    from elimination_matches m join events e using (event_id) join competitions c using (competition_id)
    where c.scope = 'national'
"""
FINALS_SQL = """
    select f.event_id, f.athlete_id, f.athlete_name, f.position, f.medal::text as medal
    from final_ranks f join events e using (event_id) join competitions c using (competition_id)
    where c.scope = 'national'
"""
ISSUES_SQL = """
    select code, count(*) as n from data_quality_issues
    where resolved_at is null and (code ilike '%%final%%' or code ilike '%%rank%%')
    group by code order by n desc
"""

#: The rounds that decide gold. Spelled as the elimination_rounds table spells them.
GOLD_ROUNDS = {"final"}
BRONZE_ROUNDS = {"3rd-4th"}
MEDAL_PLACE = {"gold": 1, "silver": 2, "bronze": 3}
SEVERITY = ("no_final_ranks", "bracket_unranked", "podium_mismatch", "position_gaps",
            "duplicate_positions", "medal_mismatch", "unlinked", "no_bracket")


def _key(athlete_id, name) -> str:
    """An archer in a bracket: by id where the page resolved one, otherwise by the printed name."""
    return f"id:{athlete_id}" if athlete_id is not None else f"name:{(name or '').strip().casefold()}"


@dataclass
class EventAudit:
    event_id: int
    label: str
    day: date | None
    entrants: int = 0
    bracket: int = 0
    ranked: int = 0
    problems: dict[str, str] = field(default_factory=dict)

    @property
    def worst(self) -> int:
        return min((SEVERITY.index(p) for p in self.problems), default=len(SEVERITY))


def audit_event(event: dict, entrants: int, matches: list[dict], finals: list[dict]) -> EventAudit:
    """Everything wrong with one event's final ranks, judged only against what the database holds."""
    label = (f"{event['competition']} · {event['bow']} {event['gender']} {event['age_level']} "
             f"{event['distance_m']}m")
    out = EventAudit(event["event_id"], label, event.get("day"), entrants=entrants)
    shooters = {_key(mt[f"athlete{side}_id"], mt[f"athlete{side}_name"]) for mt in matches for side in (1, 2)}
    out.bracket = len(shooters)
    out.ranked = len(finals)

    if matches and not finals:
        out.problems["no_final_ranks"] = f"{len(shooters)} archers shot matches; no final rank loaded"
        return out
    if finals and not matches:
        out.problems["no_bracket"] = f"{len(finals)} ranks loaded, no matches to check them against"

    # An archer counts as ranked if either their id or their printed name is on a final-rank row:
    # brackets and rank tables are read separately and do not always resolve the same names.
    ranked_ids = {f["athlete_id"] for f in finals if f["athlete_id"] is not None}
    ranked_names = {(f["athlete_name"] or "").strip().casefold() for f in finals}
    people = {}
    for mt in matches:
        for side in (1, 2):
            aid, name = mt[f"athlete{side}_id"], (mt[f"athlete{side}_name"] or "").strip().casefold()
            people.setdefault(_key(aid, name), (aid, name))
    missing = sorted(name for aid, name in people.values()
                     if not ((aid is not None and aid in ranked_ids) or name in ranked_names))
    if missing:
        out.problems["bracket_unranked"] = f"{len(missing)}: " + ", ".join(missing[:8]) + ("…" if len(missing) > 8 else "")

    positions = Counter(f["position"] for f in finals)
    if positions:
        gaps = [p for p in range(1, max(positions) + 1) if p not in positions]
        # Shared places are legal in archery below the podium (5th, 9th, 17th...), so a gap
        # only counts where the place before it is held by one archer alone.
        real = [p for p in gaps if positions.get(_held_before(p, positions), 0) <= 1]
        if real:
            out.problems["position_gaps"] = ", ".join(map(str, real[:12])) + ("…" if len(real) > 12 else "")
        podium_dupes = [p for p, n in positions.items() if n > 1 and p <= 2]
        if podium_dupes:
            out.problems["duplicate_positions"] = ", ".join(f"{p} ×{positions[p]}" for p in sorted(podium_dupes))

    # The medal enum is spelled "Gold"/"Silver"/"Bronze" in the database; compare case-blind.
    wrong_medals = [f for f in finals if f["medal"] and MEDAL_PLACE.get(f["medal"].strip().casefold()) != f["position"]]
    if wrong_medals:
        out.problems["medal_mismatch"] = ", ".join(f"{f['athlete_name']} {f['medal']} at {f['position']}"
                                                    for f in wrong_medals[:5])

    unlinked = [f for f in finals if f["athlete_id"] is None]
    if unlinked:
        out.problems["unlinked"] = f"{len(unlinked)}: " + ", ".join(f["athlete_name"] for f in unlinked[:6])

    if finals:
        by_pos = defaultdict(set)
        for f in finals:
            by_pos[f["position"]].add((f["athlete_name"] or "").strip().casefold())
        bad = []
        for rounds, first, label in ((GOLD_ROUNDS, 1, "gold"), (BRONZE_ROUNDS, 3, "bronze")):
            decided = [m for m in matches if (m["round"] or "").strip().casefold() in rounds and m["winner_name"]]
            if not decided:
                continue
            m = decided[0]
            winner = (m["winner_name"] or "").strip().casefold()
            a1, a2 = (m["athlete1_name"] or "").strip().casefold(), (m["athlete2_name"] or "").strip().casefold()
            loser = a2 if winner == a1 else a1
            if winner not in by_pos.get(first, set()):
                bad.append(f"{m['winner_name']} won the {label} match but is not ranked {_ord(first)}")
            if loser and loser not in by_pos.get(first + 1, set()):
                bad.append(f"{loser.title()} lost the {label} match but is not ranked {_ord(first + 1)}")
        if bad:
            out.problems["podium_mismatch"] = "; ".join(bad)
    return out


def _ord(n: int) -> str:
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")


def _held_before(p: int, positions: Counter) -> int:
    q = p - 1
    while q > 0 and q not in positions:
        q -= 1
    return q


def audit(events: list[dict], qual: dict[int, int], matches: list[dict], finals: list[dict]) -> list[EventAudit]:
    by_event_m, by_event_f = defaultdict(list), defaultdict(list)
    for m in matches:
        by_event_m[m["event_id"]].append(m)
    for f in finals:
        by_event_f[f["event_id"]].append(f)
    out = [audit_event(e, qual.get(e["event_id"], 0), by_event_m[e["event_id"]], by_event_f[e["event_id"]])
           for e in events]
    return sorted(out, key=lambda a: (a.worst, -(a.day.toordinal() if a.day else 0), a.label))


def summary(results: list[EventAudit], issues: list[dict]) -> str:
    with_problems = [a for a in results if a.problems]
    counts = Counter(p for a in results for p in a.problems)
    lines = [f"# Final rank audit, {date.today():%d %B %Y}", "",
             f"{len(results)} national events checked; {len(with_problems)} have at least one problem.", ""]
    lines += ["| Problem | Events |", "| --- | --- |"]
    lines += [f"| {p} | {counts[p]} |" for p in SEVERITY if counts[p]]
    if issues:
        lines += ["", "Open data-quality issues about ranks:", ""]
        lines += [f"- {i['code']}: {i['n']}" for i in issues]
    lines += ["", "## Events with problems, worst first", ""]
    for a in with_problems:
        when = f"{a.day:%d %b %Y}" if a.day else "no date"
        lines.append(f"### {a.label} ({when})")
        lines.append(f"Field {a.entrants} · bracket {a.bracket} · final ranks {a.ranked}")
        lines += [f"- **{p}**: {msg}" for p, msg in sorted(a.problems.items(), key=lambda x: SEVERITY.index(x[0]))]
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    from database.connection import fetch_all

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", type=date.fromisoformat, default=None)
    parser.add_argument("--out", type=Path, default=Path("reports"))
    args = parser.parse_args(argv)

    events = fetch_all(EVENTS_SQL, {"since": args.since})
    qual = {r["event_id"]: r["n"] for r in fetch_all(QUAL_SQL)}
    wanted = {e["event_id"] for e in events}
    matches = [m for m in fetch_all(MATCHES_SQL) if m["event_id"] in wanted]
    finals = [f for f in fetch_all(FINALS_SQL) if f["event_id"] in wanted]
    issues = fetch_all(ISSUES_SQL)
    results = audit(events, qual, matches, finals)

    args.out.mkdir(parents=True, exist_ok=True)
    stem = args.out / f"final_rank_audit_{date.today():%Y%m%d}"
    text = summary(results, issues)
    stem.with_suffix(".md").write_text(text, encoding="utf-8")
    with stem.with_suffix(".csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["event_id", "event", "day", "field", "bracket", "final_ranks", *SEVERITY])
        for a in results:
            w.writerow([a.event_id, a.label, a.day, a.entrants, a.bracket, a.ranked,
                        *[a.problems.get(p, "") for p in SEVERITY]])
    print(text)
    print(f"\nWritten: {stem.with_suffix('.md')} and {stem.with_suffix('.csv')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
