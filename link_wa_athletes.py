"""Link World Archery athletes to the national roster. Indians only.

`wa_athletes.athlete_id` is the single join between the international archive
and the national roster, and until now it has been empty on every row. This
fills it - for the 255 archers World Archery lists under ``IND``, and for nobody
else. A Korean recurve archer has no AAI number and is not missing one.

**Evidence, in order, and it stops at the first tier that answers.**

``player-id``
    The roster's own ``wa_player_id``. Somebody sat down with
    ``map_player_ids.py`` and confirmed these one at a time; they are the answer,
    not a guess, and they cost nothing to use.
``name+gender``
    A single roster archer whose name agrees and whose gender matches the
    categories the athlete actually shot. Gender is not decoration here - it is
    what stops a men's recurve archer being matched to a woman of the same name,
    and this corpus has several such pairs.
``reported``
    Everything else. No match, or more than one, or a gender disagreement - all
    of it printed for a person to settle, none of it guessed.

The rule this follows is the one the project has already learned twice: a
wrongly merged archer is recoverable and a silently wrong identity is not. So
the tier that would be loosest is simply absent - whole-string similarity pairs
"Ishan Khatri" with "Vihaan Khatri", a different archer ten years younger.

    python link_wa_athletes.py --dry-run
    python link_wa_athletes.py
    python link_wa_athletes.py --report      # just the ones needing a person
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict

import csv
from dataclasses import dataclass
from pathlib import Path

from database.connection import connect
from utils.names import search_roster

TARGET_NOC = "IND"

#: Answers a person has already given, so the same question is not asked twice.
#: An ``aai_id`` of ``none`` is as much a decision as a number - most of these
#: archers appeared once, years ago, and are not expected to compete
#: internationally again, so matching them to a roster entry of the same common
#: name would be a guess made for no benefit.
DECISIONS_FILE = Path("wa_athlete_decisions.csv")


def load_decisions() -> dict[str, str | None]:
    """``wa_athlete_id`` -> the AAI number chosen, or ``None`` for declined."""
    if not DECISIONS_FILE.exists():
        return {}
    out: dict[str, str | None] = {}
    with DECISIONS_FILE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for row in reader:
            if len(row) >= 3 and row[0].strip() and not row[0].startswith("#"):
                chosen = row[2].strip()
                out[row[0].strip()] = None if chosen.lower() in ("", "none") else chosen
    return out

#: Tiers that may be written without asking, named exactly as
#: :func:`utils.names.search_roster` returns them - a name that is not one of
#: its tiers matches nothing and silently rejects sound answers, which is how
#: fourteen of these were lost on the first run.
#:
#: ``contains-all-parts`` is in: it is what finds "Mahek Pathan" in "PATHAN
#: MAHEK JAKIRKHAN" and "Mihir Apar" in "Mihir Nitin Apar", both of which are
#: reordering and dropped middle names rather than a different person.
#:
#: ``contains-all-parts-fuzzy`` is deliberately out. It accepts inserted and
#: dropped letters, and at any threshold loose enough to be useful it also pairs
#: archers who merely have similar names. Those go to a person.
TRUSTED = ("player-id", "exact", "exact-ignoring-spaces", "contains-all-parts")


def _fetch(conn, sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchall()


def _genders(conn) -> dict[str, set[str]]:
    """Which genders' categories each international athlete actually shot.

    Read from the events they appear in rather than from any field: the feed
    carries no gender on an athlete, only on the category, and the category is
    the harder evidence anyway - it is what they competed in.
    """
    out: dict[str, set[str]] = defaultdict(set)
    for row in _fetch(conn, """
        select w.wa_athlete_id, e.gender
        from wa_athletes w
        join wa_qualification q on q.wa_athlete_id = w.wa_athlete_id
        join wa_events e on e.wa_event_id = q.wa_event_id
        where w.noc = %s
        union
        select w.wa_athlete_id, e.gender
        from wa_athletes w
        join wa_elimination_matches m
          on m.athlete_1 = w.wa_athlete_id or m.athlete_2 = w.wa_athlete_id
        join wa_events e on e.wa_event_id = m.wa_event_id
        where w.noc = %s
    """, (TARGET_NOC, TARGET_NOC)):
        out[str(row["wa_athlete_id"])].add(str(row["gender"]))
    return out


@dataclass(slots=True)
class Match:
    """A World Archery athlete resolved to a roster archer."""

    wa_athlete_id: str
    wa_name: str
    athlete_id: int
    aai_id: str
    display_name: str
    tier: str


@dataclass(slots=True)
class Unsettled:
    """One a person has to decide, with the evidence for deciding it."""

    wa_athlete_id: str
    wa_name: str
    why: str
    candidates: list[dict]

    def candidate_line(self) -> str:
        return ", ".join(f"{c['aai_id']} {c['display_name']}"
                         for c in self.candidates[:4]) or "no roster match"


@dataclass(slots=True)
class Resolution:
    """What the evidence says about every Indian athlete in the archive."""

    matched: list[Match]
    unsettled: list[Unsettled]
    declined: int
    total: int


def resolve(conn) -> Resolution:
    """Work out who each Indian athlete is, without writing anything.

    Extracted from ``main`` so the same evidence and the same tiers answer the
    question wherever it is asked - here, and from International Superstar when
    a new athlete arrives mid-update. Two implementations of "who is this
    archer" would eventually disagree, and the one that disagreed quietly would
    be the one writing the wrong identity.
    """
    indians = _fetch(conn, """
        select wa_athlete_id, name, athlete_id
        from wa_athletes where noc = %s order by name
    """, (TARGET_NOC,))
    by_player_id = {
        str(row["wa_player_id"]): row
        for row in _fetch(conn, """
            select athlete_id, aai_id, display_name, gender, wa_player_id
            from athletes where wa_player_id is not null
        """)
    }
    roster_rows = _fetch(conn, """
        select athlete_id, aai_id, display_name, gender, state_association,
               birth_year
        from athletes where aai_id is not null
    """)
    roster = {str(r["athlete_id"]): str(r["display_name"]) for r in roster_rows}
    detail = {str(r["athlete_id"]): r for r in roster_rows}
    genders = _genders(conn)
    decisions = load_decisions()
    by_aai = {str(r["aai_id"]): r for r in roster_rows}

    matched: list[Match] = []
    unsettled: list[Unsettled] = []
    declined = 0

    for row in indians:
        wa_id = str(row["wa_athlete_id"])
        name = str(row["name"] or "").strip()

        if wa_id in decisions:
            chosen = decisions[wa_id]
            if chosen is None:
                declined += 1
                continue
            target = by_aai.get(chosen)
            if target is not None:
                matched.append(Match(wa_id, name, target["athlete_id"], chosen,
                                     str(target["display_name"]), "decided"))
                continue
            unsettled.append(Unsettled(
                wa_id, name,
                f"decision names {chosen}, which is not on the roster", []))
            continue

        confirmed = by_player_id.get(wa_id)
        if confirmed:
            matched.append(Match(wa_id, name, confirmed["athlete_id"],
                                 str(confirmed["aai_id"]),
                                 str(confirmed["display_name"]), "player-id"))
            continue

        if not name:
            unsettled.append(Unsettled(wa_id, name, "no name published", []))
            continue

        tier, found = search_roster(name, roster)
        shot = genders.get(wa_id, set())
        if shot:
            found = [f for f in found
                     if str(detail[f]["gender"] or "") in shot
                     or not detail[f]["gender"]]

        if tier in TRUSTED and len(found) == 1:
            target = detail[found[0]]
            matched.append(Match(wa_id, name, target["athlete_id"],
                                 str(target["aai_id"]),
                                 str(target["display_name"]), tier))
        else:
            why = (f"{len(found)} candidate(s) via {tier}"
                   if found else f"no match ({tier})")
            unsettled.append(Unsettled(
                wa_id, name, why, [dict(detail[f]) for f in found]))

    return Resolution(matched=matched, unsettled=unsettled,
                      declined=declined, total=len(indians))


def write_links(conn, matched: list[Match]) -> tuple[int, int]:
    """Write the links, and keep the roster's own note of them in step."""
    with conn.cursor() as cur:
        for entry in matched:
            cur.execute(
                "update wa_athletes set athlete_id = %s, aai_id = %s "
                "where wa_athlete_id = %s",
                (entry.athlete_id, entry.aai_id, entry.wa_athlete_id))
        cur.execute("""
            update wa_athletes w set athlete_id = a.athlete_id
            from athletes a
            where w.aai_id = a.aai_id
              and w.athlete_id is distinct from a.athlete_id
        """)
        repaired = cur.rowcount
        cur.execute("""
            update athletes a set wa_player_id = w.wa_athlete_id
            from wa_athletes w
            where w.aai_id = a.aai_id
              and a.wa_player_id is distinct from w.wa_athlete_id
        """)
        carried = cur.rowcount
    conn.commit()
    return repaired, carried


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", action="store_true",
                        help="only list the athletes a person has to settle")
    args = parser.parse_args(argv)

    rule = "=" * 74
    with connect() as conn:
        outcome = resolve(conn)
        indians = [None] * outcome.total
        matched = [(m.wa_athlete_id, m.wa_name, m.athlete_id, m.aai_id,
                    m.display_name, m.tier) for m in outcome.matched]
        unsettled = [(u.wa_athlete_id, u.wa_name, u.why, u.candidate_line())
                     for u in outcome.unsettled]
        declined = outcome.declined

        if not args.report:
            print(f"\n{rule}\nLINKING WORLD ARCHERY ATHLETES TO THE ROSTER\n{rule}")
            print(f"  {len(indians)} archer(s) listed under {TARGET_NOC}")
            tiers: dict[str, int] = defaultdict(int)
            for entry in matched:
                tiers[entry[5]] += 1
            for tier, count in sorted(tiers.items(), key=lambda kv: -kv[1]):
                print(f"     {count:>4}  matched by {tier}")
            if declined:
                print(f"     {declined:>4}  deliberately left unmapped")
            print(f"     {len(unsettled):>4}  left for a person to settle")

            print(f"\n  first 12 matches:")
            for wa_id, name, _, aai, display, tier in matched[:12]:
                print(f"     {wa_id:>7}  {name[:26]:28} -> {aai:12} "
                      f"{display[:24]:26} [{tier}]")

        if unsettled:
            print(f"\n{rule}\nNEEDS A PERSON ({len(unsettled)})\n{rule}")
            for wa_id, name, why, names in unsettled:
                print(f"  {wa_id:>7}  {name[:28]:30} {why}")
                if names:
                    print(f"           candidates: {names[:96]}")

        if args.report:
            return 0

        if args.dry_run:
            print("\n--dry-run: nothing written\n")
            return 0

        # `aai_id` is the link; `athlete_id` is a convenience beside it. The
        # roster's athlete_id is a serial that ``truncate ... restart identity``
        # reissues on every national reload, so a link stored only on it points
        # at the wrong archer as soon as one is added or removed upstream - and
        # nothing would report that, because the join still returns somebody.
        with conn.cursor() as cur:
            for wa_id, _, athlete_id, aai_id, _, _ in matched:
                cur.execute(
                    "update wa_athletes set athlete_id = %s, aai_id = %s "
                    "where wa_athlete_id = %s",
                    (athlete_id, aai_id, wa_id))
            # Links made on an earlier run keep their aai_id but may hold a
            # stale athlete_id after a reload. Refresh those from the durable
            # identifier rather than leaving them pointing anywhere.
            cur.execute("""
                update wa_athletes w set athlete_id = a.athlete_id
                from athletes a
                where w.aai_id = a.aai_id
                  and w.athlete_id is distinct from a.athlete_id
            """)
            repaired = cur.rowcount
            # The roster's own note of an archer's World Archery number. It used
            # to be filled by the legacy international load; that workbook is
            # retired, and this is the same information from the side that now
            # owns it. Written here rather than in the national loader so the
            # national side keeps no dependency on the international one.
            cur.execute("""
                update athletes a set wa_player_id = w.wa_athlete_id
                from wa_athletes w
                where w.aai_id = a.aai_id
                  and a.wa_player_id is distinct from w.wa_athlete_id
            """)
            carried = cur.rowcount
        conn.commit()
        print(f"\n  {len(matched)} link(s) written to wa_athletes")
        if repaired:
            print(f"  {repaired} stale athlete_id(s) refreshed from aai_id")
        if carried:
            print(f"  {carried} roster row(s) given their World Archery number")
        print(f"{rule}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
