"""Fetch dates of birth for international archers, on demand.

    .venv/Scripts/python.exe fetch_athlete_birthdays.py --olympians
    .venv/Scripts/python.exe fetch_athlete_birthdays.py --linked
    .venv/Scripts/python.exe fetch_athlete_birthdays.py --all --limit 500

World Archery publishes a date of birth on `ATHLETEBIOGRAPHY`, one athlete per
request, and nowhere else. Without it an international score has an archer and a
number but no age, so the whole international field can say what a score is
worth and not what it is worth *for someone that age* - which is the question
talent identification actually asks.

**One request per athlete, so the cohort is chosen.** There are 8,375 archers in
the archive; `--olympians` asks for the 297 who shot at Rio, Tokyo or Paris, and
`--linked` for the archers tied to the Indian roster. Both together are about
five hundred requests and a few minutes. `--all` exists but is an hour of
requests for data most of those archers will never be compared on.

Responses are cached, so re-running costs nothing and an interrupted sweep
resumes where it stopped. Nothing else in the archive is touched: this writes
one column.
"""

from __future__ import annotations

import argparse
import sys

from database.connection import connect, fetch_all
from scrapers.worldarchery.api import WorldArcheryApi
from scrapers.worldarchery.biographies import harvest_biographies
from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.harvest import DEFAULT_CACHE

_RULE = "=" * 66

#: The three Games themselves, anchored at the start of the name - a dozen
#: qualification tournaments carry "Olympic Games" further along in theirs.
OLYMPIC_GAMES = r"^(Rio 2016|Tokyo 2020|Paris 2024) Olympic Games"


def olympians() -> list[str]:
    return [str(r["wa_athlete_id"]) for r in fetch_all("""
        select distinct f.wa_athlete_id
        from wa_final_ranks f
        join wa_events e on e.wa_event_id = f.wa_event_id
        join wa_competitions c on c.wa_competition_id = e.wa_competition_id
        where c.name ~ %s
        order by 1
    """, (OLYMPIC_GAMES,))]


def linked() -> list[str]:
    return [str(r["wa_athlete_id"]) for r in fetch_all("""
        select wa_athlete_id from wa_athletes
        where aai_id is not null order by 1
    """)]


def everyone(limit: int | None) -> list[str]:
    rows = fetch_all("""
        select wa_athlete_id from wa_athletes
        where birthday_checked_at is null
        order by wa_athlete_id
    """)
    ids = [str(r["wa_athlete_id"]) for r in rows]
    return ids[:limit] if limit else ids


def store(biographies) -> tuple[int, int]:
    """Write what came back. Returns (rows touched, dates found).

    **The date is cast explicitly, and it has to be.** ``%(dob)s`` appears once
    inside `coalesce`, where the server can infer its type from the column
    beside it, and once inside ``is not null``, where it cannot infer anything
    at all. An archer whose biography carries no date sends that second one as an
    untyped NULL and PostgreSQL refuses the whole statement with
    ``IndeterminateDatatype``. Every one of the first 502 archers asked had a
    date, so the fault stayed hidden until a sweep of the whole archive reached
    the first archer who did not - and took 7,833 replies down with it, because
    this writes in one transaction.
    """
    touched = found = 0
    with connect() as conn, conn.cursor() as cur:
        for bio in biographies:
            cur.execute("""
                update wa_athletes
                   set date_of_birth = coalesce(%(dob)s::date, date_of_birth),
                       birthday_source = case when %(dob)s::date is not null
                                              then 'ATHLETEBIOGRAPHY'
                                              else birthday_source end,
                       birthday_checked_at = now()
                 where wa_athlete_id = %(id)s
            """, {"dob": bio.date_of_birth, "id": bio.wa_athlete_id})
            touched += cur.rowcount
            if bio.has_birthday:
                found += 1
        conn.commit()
    return touched, found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fetch_athlete_birthdays",
        description=__doc__.split("\n")[0])
    parser.add_argument("--olympians", action="store_true",
                        help="everyone who shot at Rio, Tokyo or Paris")
    parser.add_argument("--linked", action="store_true",
                        help="archers linked to the Indian roster")
    parser.add_argument("--all", action="store_true",
                        help="every archer not yet asked about")
    parser.add_argument("--limit", type=int,
                        help="stop after this many archers")
    parser.add_argument("--refetch", action="store_true",
                        help="ask again even where a reply is cached")
    parser.add_argument("--dry-run", action="store_true",
                        help="say who would be asked; make no request")
    args = parser.parse_args(argv)

    wanted: list[str] = []
    if args.olympians:
        wanted += olympians()
    if args.linked:
        wanted += linked()
    if args.all:
        wanted += everyone(args.limit)
    if not wanted:
        parser.error("choose --olympians, --linked or --all")

    wanted = list(dict.fromkeys(wanted))
    if args.limit:
        wanted = wanted[:args.limit]

    print(f"\n{_RULE}\nATHLETE BIRTHDAYS"
          + ("  ·  DRY RUN" if args.dry_run else ""))
    print(_RULE)
    print(f"\nArchers to ask about : {len(wanted)}")

    known = fetch_all("""
        select count(*) filter (where date_of_birth is not null) as have,
               count(*) filter (where birthday_checked_at is not null) as asked,
               count(*) as total
        from wa_athletes
    """)[0]
    print(f"Already known        : {known['have']:,} of {known['total']:,} "
          f"({known['asked']:,} asked before)")

    if args.dry_run:
        print(f"\nDry run: no request made, nothing written.\n{_RULE}\n")
        return 0

    print()
    with ResponseCache(DEFAULT_CACHE) as cache:
        api = WorldArcheryApi()
        biographies = harvest_biographies(api, cache, wanted,
                                          refetch=args.refetch,
                                          stream=sys.stdout)

    touched, found = store(biographies)
    print(f"\n  Replies         : {len(biographies)}")
    print(f"  With a birthday : {found}")
    print(f"  Rows updated    : {touched}")

    after = fetch_all("""
        select count(*) filter (where date_of_birth is not null) as have
        from wa_athletes
    """)[0]["have"]
    print(f"  Archive now holds a date of birth for {after:,} archer(s)")
    print(f"\nSTATUS: SUCCESS\n{_RULE}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
