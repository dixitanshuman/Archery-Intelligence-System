"""International Superstar - incremental World Archery updates, on demand.

Answers one question: **what has changed on World Archery, and what does this
archive need doing about it?** Then does only that.

    .venv/Scripts/python.exe -m international_superstar --dry-run
    .venv/Scripts/python.exe -m international_superstar

It runs when you run it. There is no schedule, no daemon and no loop; that is
deliberate, and adding one would be a change of design rather than a feature.

**It does not build a second scraper.** Discovery, harvesting, caching, parsing
and loading are all the existing modules under `scrapers/worldarchery/` and
`database/international.py`. What is new is the layer that decides *which*
competitions need which of those stages, so a routine update costs a handful of
requests instead of the 42,000 the first full harvest took.

**It touches the international archive only.** No national table is read for
anything but the athlete link, none is written, and `build_database.py
--refresh` is never called - that path truncates with cascade and has destroyed
this archive once already.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from international_superstar.runner import TRACKED, RunReport, Superstar
from international_superstar.state import (
    CURRENT, EXCLUDED, INCOMPLETE, NEW, RECHECK_DAYS, UNLOADED,
)
from scrapers.worldarchery.cache import ResponseCache
from scrapers.worldarchery.harvest import DEFAULT_CACHE, RIO_2016

_RULE = "=" * 66
_THIN = "-" * 66


def _make_console_printable() -> None:
    """A competition's name must not be able to kill a run.

    The console is cp1252 on Windows and the archive is full of names it cannot
    encode - a Turkish dotless i once took down a harvest 136 competitions in.
    Output is made lossy rather than fatal, exactly as the harvester does it.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _report(report: RunReport) -> None:
    print(f"\n{_RULE}")
    print("INTERNATIONAL SUPERSTAR" + ("  ·  DRY RUN" if report.dry_run else ""))
    print(_RULE)
    print(f"\nCompetitions discovered: {report.discovered}")
    print()
    for label, state in (("New", NEW), ("Incomplete", INCOMPLETE),
                         ("Unloaded", UNLOADED), ("Already current", CURRENT),
                         ("Excluded", EXCLUDED)):
        rows = report.by_state(state)
        if rows or state in (NEW, INCOMPLETE, CURRENT):
            print(f"  {label:18}{len(rows):>5}")

    outstanding = report.outstanding
    if outstanding:
        print(f"\n{_THIN}\nWHAT NEEDS WORK\n{_THIN}")
        for plan in outstanding[:25]:
            need = []
            if plan.needs_results:
                need.append("results")
            if plan.needs_scorecards:
                need.append(f"{plan.scorecards_pending} scorecards")
            if plan.needs_load and not plan.needs_results:
                need.append("load")
            print(f"  [{plan.state:10}] {plan.competition.start[:10]}  "
                  f"{plan.name[:40]:42}{', '.join(need)}")
            print(f"               {plan.why()[:92]}")
        if len(outstanding) > 25:
            print(f"  ... and {len(outstanding) - 25} more")
    else:
        print("\n  Nothing outstanding - the archive is up to date.")

    if report.dry_run:
        print(f"\n{_THIN}")
        print("Dry run: no requests made beyond the competition list, and "
              "nothing written.")
        print(f"{_RULE}\n")
        return

    print(f"\n{_THIN}\nRUN\n{_THIN}")
    print(f"  Processed successfully : {len(report.processed)}")
    print(f"  Failed                 : {len(report.failed)}")
    print(f"  Results requests       : {report.results_calls}")
    print(f"  Scorecard requests     : {report.scorecard_calls}")
    print(f"  Served from cache      : {report.cached_hits}")

    if report.before and report.after:
        print(f"\n{_THIN}\nDATABASE\n{_THIN}")
        moved = False
        for table in TRACKED:
            was, now = report.before.get(table, 0), report.after.get(table, 0)
            if was != now:
                moved = True
                print(f"  {table:26}{was:>10,} -> {now:>10,}  "
                      f"({now - was:+,})")
        if not moved:
            print("  no row counts changed")

    identity = report.identity
    if identity is not None and (identity.outstanding or identity.recorded):
        print(f"\n{_THIN}\nATHLETE IDENTITY\n{_THIN}")
        print(f"  Linked to the roster    : {identity.linked}")
        print(f"  Deliberately unlinked   : {identity.declined}")
        if identity.recorded:
            print(f"  Answered this run       : {len(identity.recorded)}")
            for wa_id, name, aai in identity.recorded[:10]:
                print(f"     WA {wa_id:<8}{str(name)[:26]:28}-> {aai}")
        if identity.outstanding:
            print(f"  Still unidentified      : {len(identity.outstanding)}")
            for item in identity.outstanding[:10]:
                print(f"     WA {item.wa_athlete_id:<8}"
                      f"{str(item.wa_name)[:26]:28}{item.why[:34]}")
            if not identity.prompted:
                print("     Run again in a terminal to be asked about these, "
                      "or use link_wa_athletes.py --report")

    if report.warnings:
        print(f"\n  Warnings ({len(report.warnings)}):")
        for line in report.warnings[:10]:
            print(f"    {line[:88]}")
    if report.failed:
        print(f"\n  Errors ({len(report.failed)}):")
        for identifier, name, why in report.failed[:10]:
            print(f"    [{identifier}] {name[:34]}: {why[:60]}")
        print("    These stay outstanding and are retried on the next run.")

    print(f"\n  Elapsed: {report.duration_seconds:.1f}s")
    print(f"\nSTATUS: {'SUCCESS' if report.succeeded else 'COMPLETED WITH FAILURES'}")
    print(f"{_RULE}\n")


def _status(report: RunReport, counts: dict[str, int], cache: Path) -> None:
    """Where the archive stands, without asking the feed anything.

    Distinct from `--dry-run`, which re-reads the competition list and takes
    minutes over it. This answers "is there anything to do, and how big is the
    archive" from the cache and the database alone, so it is instant and safe
    to run at any time. National Hero has had the same flag from the start.
    """
    print(f"\n{_RULE}")
    print("INTERNATIONAL SUPERSTAR  ·  STATUS")
    print(_RULE)
    print(f"\nCache        : {cache}")
    print(f"Competitions : {report.discovered} in the cached list")
    print()
    for label, state in (("New", NEW), ("Incomplete", INCOMPLETE),
                         ("Unloaded", UNLOADED), ("Already current", CURRENT),
                         ("Excluded", EXCLUDED)):
        rows = report.by_state(state)
        if rows or state in (NEW, INCOMPLETE, CURRENT):
            print(f"  {label:18}{len(rows):>5}")

    outstanding = report.outstanding
    if outstanding:
        print(f"\n{_THIN}\nWAITING\n{_THIN}")
        for plan in outstanding[:20]:
            need = []
            if plan.needs_results:
                need.append("results")
            if plan.needs_scorecards:
                need.append(f"{plan.scorecards_pending} scorecards")
            if plan.needs_load and not plan.needs_results:
                need.append("load")
            print(f"  [{plan.state:10}] {plan.competition.start[:10]}  "
                  f"{plan.name[:40]:42}{', '.join(need)}")
        if len(outstanding) > 20:
            print(f"  ... and {len(outstanding) - 20} more")
    else:
        print("\n  Nothing waiting.")

    if counts:
        print(f"\n{_THIN}\nARCHIVE\n{_THIN}")
        for table in TRACKED:
            if table in counts:
                print(f"  {table:26}{counts[table]:>12,}")

    print(f"\n{_THIN}")
    print("Status only: the cached competition list was used, no request was")
    print("made and nothing was written. Use --dry-run to re-read the list.")
    print(f"{_RULE}\n")


def main(argv: list[str] | None = None) -> int:
    _make_console_printable()
    parser = argparse.ArgumentParser(
        prog="international_superstar",
        description=__doc__.split("\n")[0])
    parser.add_argument("--status", action="store_true",
                        help="show where the archive stands and what is "
                             "waiting, from the cached list; makes no request "
                             "and writes nothing")
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would happen; write nothing")
    parser.add_argument("--limit", type=int,
                        help="work on at most N competitions this run")
    parser.add_argument("--no-refresh", action="store_true",
                        help="use the cached competition list instead of "
                             "re-reading it (fast, but finds nothing new)")
    parser.add_argument("--force-recheck", action="store_true",
                        help="re-ask about empty blocks however old the "
                             "competition is")
    parser.add_argument("--no-ask", action="store_true",
                        help="do not prompt about unidentified Indian archers; "
                             "list them instead")
    parser.add_argument("--skip-scorecards", action="store_true",
                        help="harvest results only; scorecards are one request "
                             "per athlete and can run later")
    parser.add_argument("--recheck-days", type=int, default=RECHECK_DAYS,
                        help=f"how long a competition may still be publishing "
                             f"(default {RECHECK_DAYS})")
    parser.add_argument("--since", default=RIO_2016.isoformat())
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args(argv)

    if not args.cache.exists():
        print(f"No harvest cache at {args.cache}.")
        print("International Superstar updates an existing archive; build one "
              "first with:")
        print("   python scrape_world_archery.py --results")
        return 1

    with ResponseCache(args.cache) as cache:
        superstar = Superstar(cache, since=date.fromisoformat(args.since),
                              recheck_days=args.recheck_days)
        try:
            report = superstar.run(
                dry_run=args.dry_run or args.status,
                # Status reads the cached list rather than the feed. That is
                # the whole difference between it and --dry-run, which spends
                # minutes re-reading a list to answer the same question.
                refresh=not (args.no_refresh or args.status),
                force_recheck=args.force_recheck,
                limit=args.limit,
                skip_scorecards=args.skip_scorecards,
                ask=not args.no_ask,
            )
        except KeyboardInterrupt:
            print("\nInterrupted. Everything harvested so far is cached; "
                  "nothing is half-written.\n")
            return 130

    if args.status:
        # Counted from Postgres, which opens its own connection, so this sits
        # outside the cache's context rather than inside it.
        _status(report, superstar.table_counts(), args.cache)
        return 0

    _report(report)
    return 0 if report.succeeded else 1


if __name__ == "__main__":
    sys.exit(main())
