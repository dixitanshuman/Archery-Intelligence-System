"""Scrape World Archery: qualification, eliminations, arrows and final placings.

Covers every outdoor target competition from the 2016 Rio Olympics onward, for
every athlete of every nation, and is built to be run again rather than run
once - each pass adds whatever is new and re-fetches nothing.

    python scrape_world_archery.py --status        # what is already held
    python scrape_world_archery.py --results       # the structural harvest
    python scrape_world_archery.py --scorecards    # qualification cards; long
    python scrape_world_archery.py --update        # new competitions, then load

**Why two phases.** Fetching is slow and interruptible; loading is fast and
local. Every response is cached as it arrives, so a run that stops halfway
loses nothing, and the database can be rebuilt from the cache in a different
shape without touching the network. See :mod:`scrapers.worldarchery.cache`.

**Results go to Postgres, not to files.** :mod:`database.international` reads
the cache into the ``wa_*`` tables; ``export_international.py`` produces a
spreadsheet from those tables when somebody wants one. There is no intermediate
workbook to regenerate and no second copy to fall out of step.

**The order matters.** ``--scorecards`` reads its athlete list out of the cached
qualification standings, so ``--results`` has to have run first. ``--update``
does the whole sequence in the right order and is the one to put on a schedule.

**Cost.** The structural harvest is roughly 3,500 requests - well under an hour.
Scorecards are one request per athlete per competition, around 40,000 of them,
and take most of a day; that is why they are a separate flag.

**Elimination arrows are not part of that.** Every arrow of every set of every
match arrives inside the match payload, so the entire bracket - over a million
arrows - is already complete once ``--results`` has run. ``--scorecards``
fetches only the qualification round.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.harvest import (
    DEFAULT_CACHE, RIO_2016, STAGE_SCORECARDS, STAGE_RESULTS, Harvester,
)

_RULE = "=" * 72


def _report(summary, stage: str, cache: ResponseCache) -> None:
    print(f"\n{_RULE}")
    print(f"HARVEST - stage {stage}")
    print(_RULE)
    print(f"  competitions seen  : {summary.competitions_seen}")
    print(f"  completed this run : {summary.competitions_done}")
    print(f"  already complete   : {summary.competitions_skipped}")
    print(f"  network calls      : {summary.calls}")
    print(f"  served from cache  : {summary.cached}")
    if summary.athletes:
        print(f"  athlete scorecards : {summary.athletes}")
    print(f"  elapsed            : {summary.duration_seconds:.1f}s")
    if summary.failures:
        print(f"\n  {len(summary.failures)} failure(s):")
        for where, why in summary.failures[:10]:
            print(f"    {where[:50]}: {why[:80]}")
    print(_RULE)


def _status(cache: ResponseCache, since: date) -> None:
    print(f"\n{_RULE}\nWORLD ARCHERY CACHE\n{_RULE}")
    print(f"  file        : {cache.path}")
    size = cache.path.stat().st_size / 1_048_576 if cache.path.exists() else 0
    print(f"  size        : {size:,.1f} MB")
    print(f"  competitions: {cache.competition_count()}")
    print(f"  results done: {len(cache.done_competitions(STAGE_RESULTS))}")
    print(f"  scorecards  : {len(cache.done_competitions(STAGE_SCORECARDS))}")
    print("\n  stored responses by type:")
    for content, count in cache.summary().items():
        print(f"      {content:16} {count:>9,}")
    print(_RULE + "\n")



def _make_console_printable() -> None:
    """Stop a competition's name from being able to kill a long run.

    The console on Windows defaults to cp1252, and the archive is full of names
    it cannot encode - Turkish dotless i, Spanish and Vietnamese accents, the
    en dash the feed uses in "Stage 1 - 2". Printing one raised
    ``UnicodeEncodeError`` from inside the progress line and took down a harvest
    that had already fetched 136 competitions successfully.

    Nothing about the *data* was ever at risk - it is stored as JSON and was
    intact - but an hour of fetching was, so output is made lossy rather than
    fatal: an unencodable character prints as a replacement and the run
    continues.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):  # not a reconfigurable stream
            pass


def main(argv: list[str] | None = None) -> int:
    _make_console_printable()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--results", action="store_true",
                        help="harvest qualification, matches and final placings")
    parser.add_argument("--scorecards", "--arrows", action="store_true",
                        dest="scorecards",
                        help="harvest every athlete's qualification scorecard "
                             "(elimination arrows already arrive with --results)")
    parser.add_argument("--load", action="store_true",
                        help="load the cache into Postgres")
    parser.add_argument("--update", action="store_true",
                        help="fetch competitions added since the last run, then load")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--since", default=RIO_2016.isoformat())
    parser.add_argument("--limit", type=int, help="stop after N competitions")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--no-arrows", action="store_true",
                        help="load without the two arrow tables, much the largest")
    args = parser.parse_args(argv)

    if not any((args.results, args.scorecards, args.load, args.update,
                args.status)):
        parser.print_help()
        return 2

    since = date.fromisoformat(args.since)
    with ResponseCache(args.cache) as cache:
        harvester = Harvester(cache)

        if args.status:
            _status(cache, since)

        try:
            if args.update:
                fresh = harvester.new_competitions(since=since)
                print(f"\n{len(fresh)} competition(s) not yet harvested.")
                for competition in fresh[:20]:
                    print(f"   {competition.start}  {competition.name[:58]}")
                if fresh:
                    _report(harvester.run(stage=STAGE_RESULTS, since=since,
                                          limit=args.limit), STAGE_RESULTS, cache)

            if args.results:
                _report(harvester.run(stage=STAGE_RESULTS, since=since,
                                      limit=args.limit), STAGE_RESULTS, cache)

            if args.scorecards:
                _report(harvester.run(stage=STAGE_SCORECARDS, since=since,
                                      limit=args.limit), STAGE_SCORECARDS, cache)
        except KeyboardInterrupt:
            print("\nInterrupted. Everything fetched so far is cached and will be "
                  "skipped next run.\n")
            return 130

    if args.load or args.update:
        # Imported here rather than at module scope: harvesting must not need a
        # database to be reachable, and this is the only path that does.
        from database.connection import connect
        from database.international import InternationalLoader

        with ResponseCache(args.cache) as cache, connect() as conn:
            counts = InternationalLoader(conn, cache).load(
                arrows=not args.no_arrows)
        print(f"\n{_RULE}\nLOADED INTO POSTGRES\n{_RULE}")
        for table, count in counts.items():
            print(f"  {count:>12,}  {table}")
        print(_RULE + "\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
