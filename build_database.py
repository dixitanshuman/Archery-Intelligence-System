"""Build and load the PostgreSQL database.

    python build_database.py --all        create, migrate and load, in one go
    python build_database.py --migrate    apply outstanding migrations only
    python build_database.py --load       load the workbooks into an existing schema
    python build_database.py --status     show what is in the database, then exit
    python build_database.py --refresh    empty and reload after a workbook change

The database is a projection of the master workbooks, not a replacement for
them: extraction still writes Excel, and this loads Excel into Postgres. That
keeps the pipeline unchanged and makes the load repeatable - running it twice
produces the same database rather than doubling every row.

Set ``DATABASE_URL`` in ``.env`` first. Copy ``.env.example`` if you have not.
"""

from __future__ import annotations

import argparse
import sys

from config import Settings
from database.connection import connect
from database.loader import DatabaseLoader
from database.migrate import ensure_database, main as migrate_main
from database.settings import ConfigError, DatabaseSettings, redact
from database.wa_links import carry_wa_links
from reset_database import main as reset_main
from utils.logger import get_logger, setup_logging

logger = get_logger("build_database")

_RULE = "=" * 70

#: Table -> the question it answers, for --status.
_COUNTS = (
    ("athletes", "archers"),
    ("competitions", "competitions"),
    ("events", "events (category at a competition)"),
    ("qualification_results", "qualification scores"),
    ("elimination_matches", "matches"),
    ("final_ranks", "final placings"),
    ("benchmark_anchors", "benchmark anchors"),
    ("data_quality_issues", "open data-quality issues"),
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build_database.py",
        description=__doc__.split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "The load is idempotent. Re-running it after a new competition has "
            "been extracted adds only the new rows."
        ),
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="create the database if missing, migrate it, then load the workbooks",
    )
    parser.add_argument(
        "--create", action="store_true", help="create the database if it does not exist"
    )
    parser.add_argument(
        "--migrate", action="store_true", help="apply any outstanding migrations"
    )
    parser.add_argument(
        "--load", action="store_true", help="load the master workbooks"
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="empty the derived tables, then load - use after any workbook "
             "change, because --load alone can never delete a row",
    )
    parser.add_argument(
        "--status", action="store_true", help="report row counts, then exit"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def print_status(settings: DatabaseSettings) -> int:
    print(_RULE)
    print("  DATABASE STATUS")
    print(_RULE)
    print(f"  target : {redact(settings.database_url)}\n")
    try:
        with connect(readonly=True) as conn:
            with conn.cursor() as cur:
                for table, label in _COUNTS:
                    where = (
                        " where resolved_at is null"
                        if table == "data_quality_issues"
                        else ""
                    )
                    cur.execute(f"select count(*) as n from {table}{where}")
                    print(f"    {cur.fetchone()['n']:>8,}  {label}")
                cur.execute(
                    "select version, filename, applied_at from schema_migrations "
                    "order by version"
                )
                rows = cur.fetchall()
            print(f"\n  {len(rows)} migration(s) applied")
            for row in rows:
                print(f"    {row['filename']}")
    except Exception as exc:  # noqa: BLE001
        detail = str(exc).strip().splitlines()[0]
        print(f"  could not read the database: {detail}")
        print("\n  Run with --all if it has not been built yet.\n")
        return 1
    print("\n" + _RULE)
    return 0



def fill_computed_ranks(conn) -> int:
    """Derive the finishing order, and say how many rows got one.

    Total first, then the shoot-off arrow, then the X and 10 counts. Ties that
    survive all of them are genuinely tied and share a position, which is why
    this is `rank()` and not `row_number()` - the operator's rule is that
    archers level on total and undecided share a place.

    **A shoot-off puts its loser one place below its winner.** The page marks
    both - 674 with a 9 ranks above 674 with an 8 - so the arrow orders them
    where it is known for the whole tie. Where only one archer in a tie has an
    arrow the partner was not read, and one arrow alone cannot say whether it
    won or lost, so that tie stands.

    **Two archers on the same arrow are not tied either, and this cannot tell
    them apart.** A shoot-off level on score is decided by which arrow sits
    closer to the centre, which the judges measure and the document does not
    print: two 8s come back as 31st and 32nd with nothing in the data to say
    why. So they share a computed place - and `final_rank` takes the printed
    one, which knows. That is the ordinary case for this column rather than an
    exception: the computed rank is for the archers the page left unranked.

    The X and 10 counts are not currently read at all, so they contribute
    nothing today; they stay in the ordering so the tie-break resumes on its
    own if they come back.

    Ranked within (event, round). A selection trial publishes two or three
    rounds per archer and each is its own standing; ranking across the event
    would put one archer's rounds in competition with each other.

    A round with no total is a single distance, and `coalesce` ranks it on the
    distance instead. That is consistent because the format is a property of
    the event: every archer in it shot the same thing, so the scale is the
    same for all of them even though it is not a 720.
    """
    with conn.cursor() as cur:
        cur.execute("""
            with marked as (
                select result_id, event_id, round_no, total, score_1,
                       x_count, ten_count,
                       -- A shoot-off only decides the tie when every archer in
                       -- it carries an arrow. Both do where the page was read
                       -- properly - 674 with a 9 ranks above 674 with an 8 -
                       -- but 95 markers sit alone in their tie, their partner
                       -- unread, and a lone arrow cannot say whether it won or
                       -- lost. Those stay tied rather than guess.
                       case when count(shoot_off_arrow) over w
                                 = count(*) over w
                            then shoot_off_arrow end as decisive
                  from qualification_results
                window w as (partition by event_id, round_no,
                                          coalesce(total, score_1))
            ),
            ordered as (
                select result_id,
                       rank() over (
                           partition by event_id, round_no
                           order by coalesce(total, score_1) desc,
                                    decisive desc nulls last,
                                    x_count desc nulls last,
                                    ten_count desc nulls last
                       ) as position
                  from marked
                 where coalesce(total, score_1) is not null
            )
            update qualification_results q
               set computed_rank = ordered.position
              from ordered
             where ordered.result_id = q.result_id
               and q.computed_rank is distinct from ordered.position
        """)
        return cur.rowcount


def analyze(conn) -> None:
    """Bring the planner's statistics up to the rows just loaded.

    A refresh truncates and reloads, and until autoanalyze catches up the
    planner still believes the tables are empty. On 2026-09-23 the dossier
    stage, run seconds after a refresh, planned ``v_archer_matches`` for empty
    tables and ran for eleven minutes; with fresh statistics it takes 0.07s.

    The whole database, because it costs under two seconds and a table added
    later is covered without anyone remembering to list it. Run inside the
    load's transaction, so the statistics commit with the rows they describe.
    """
    with conn.cursor() as cur:
        cur.execute("analyze")


def run_load() -> int:
    settings = Settings.from_env()
    print(_RULE)
    print("  LOADING WORKBOOKS")
    print(_RULE)
    with connect() as conn:
        loader = DatabaseLoader(conn, settings)
        report = loader.run()
        ranked = fill_computed_ranks(conn)
        # The reload emptied the roster's World Archery numbers and reissued the
        # serial the international side points at. Both are carried back from
        # aai_id, the link itself, before the statistics are taken.
        repaired, carried = carry_wa_links(conn)
        analyze(conn)
    for line in report.lines():
        print(line)
    print(f"   {'computed ranks':<38}{ranked:>10,} row(s)")
    print(f"   {'world archery numbers':<38}{carried:>10,} row(s)")
    if repaired:
        print(f"   {'world archery links re-pointed':<38}{repaired:>10,} row(s)")
    if report.issues:
        print(f"\n  {len(report.issues)} issue(s) recorded in data_quality_issues:")
        seen: dict[str, int] = {}
        for _severity, code, _message in report.issues:
            seen[code] = seen.get(code, 0) + 1
        for code, count in sorted(seen.items(), key=lambda kv: -kv[1]):
            print(f"    {count:>5}  {code}")
        print("\n  Query them with:")
        print("    select code, count(*) from data_quality_issues")
        print("     where resolved_at is null group by code;")
    print("\n" + _RULE)
    print("  LOAD COMPLETE")
    print(_RULE)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    try:
        db_settings = DatabaseSettings.load()
    except ConfigError as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return 2

    if args.status:
        return print_status(db_settings)

    if args.refresh:
        # A plain --load merges: every write is an upsert or an "on conflict do
        # nothing", so it corrects and adds but never removes. After a deletion
        # in a workbook that leaves the deleted rows in the database forever,
        # which is why refreshing empties first rather than loading twice.
        code = reset_main([])
        if code != 0:
            return code

    if not any([args.all, args.create, args.migrate, args.load, args.refresh]):
        build_parser().print_help()
        return 0

    if args.all or args.create:
        try:
            created = ensure_database(db_settings)
            print(
                f"  {'created' if created else 'already exists'}: "
                f"{db_settings.database_name}"
            )
        except Exception as exc:  # noqa: BLE001
            print(f"\n  could not create the database: {exc}\n", file=sys.stderr)
            return 1

    if args.all or args.migrate:
        code = migrate_main([])
        if code != 0:
            return code

    if args.all or args.load or args.refresh:
        try:
            return run_load()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Load failed")
            print(f"\n  LOAD FAILED: {type(exc).__name__}: {exc}\n", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
