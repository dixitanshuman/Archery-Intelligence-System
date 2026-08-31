"""Rita Reporter - the squad report for the competition just ingested.

    .venv/Scripts/python.exe -m rita_reporter --status
    .venv/Scripts/python.exe -m rita_reporter
    .venv/Scripts/python.exe -m rita_reporter --competition "1ST NTPC" --folder "Rita - 1st NRT Report"

Produces the project's usual squad briefing - cover, ratings, charts, level-wise
table, per-athlete cards, recommendations - plus three sections it never had:
the elimination brackets match by match, the final placings, and the conditions
the competition was shot in. English and Korean, with one report per athlete.

It runs when you run it. No schedule, no watcher, no background process.

**"Latest" is the document read most recently, not the competition shot most
recently.** A PDF added today may cover a competition from February, and that
is the one to report on.

**It reads; it does not ingest.** Extraction, correction and loading belong to
National Hero, and the source PDF is located rather than moved.
"""

from __future__ import annotations

import argparse
import sys

from rita_reporter.runner import RitaReport, RitaReporter

_RULE = "=" * 66
_THIN = "-" * 66


def _make_console_printable() -> None:
    """A venue or an athlete's name must not be able to kill a run.

    The console is cp1252 on Windows and these documents carry names it cannot
    encode. Output is made lossy rather than fatal, as the rest of the project
    does it.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _show(report: RitaReport) -> None:
    print(f"\n{_RULE}")
    print("RITA REPORTER" + ("  ·  DRY RUN" if report.dry_run else ""))
    print(_RULE)

    if report.competition is None:
        print(f"\n  {report.error}\n{_RULE}\n")
        return

    competition = report.competition
    print(f"\nCompetition : {competition.name[:52]}")
    print(f"Date        : {competition.comp_date}")
    print(f"Venue       : {competition.venue[:52]}")
    print(f"Ingested    : {str(competition.extracted_at)[:19]}")
    print(f"Squad file  : {report.roster_file} ({report.roster_size} members)")
    print(f"Source PDF  : "
          f"{report.source_pdf.name[:52] if report.source_pdf else 'NOT FOUND'}")

    print(f"\n{_THIN}\nSQUAD\n{_THIN}")
    print(f"  Athletes : {report.athletes}")
    print(f"  Entries  : {report.entrants}")
    if report.absent:
        print(f"  Did not enter: {', '.join(report.absent)[:58]}")

    if report.error:
        print(f"\n  {report.error}\n")
        print(f"STATUS: FAILED\n{_RULE}\n")
        return

    if report.dry_run:
        print(f"\n{_THIN}\nWOULD WRITE INTO\n{_THIN}")
        print(f"  {report.folder}")
        print("    1 Qualification Report.pdf  (+ Korean edition)")
        print(f"    Athlete Reports/  ({report.athletes} athletes)")
        print("\n  ...with the elimination, final placings and conditions")
        print("  sections added to the usual squad briefing.")
        print(f"\n{_THIN}")
        print("Dry run: nothing written, no file moved, no database touched.")
        print(f"{_RULE}\n")
        return

    print(f"\n{_THIN}\nADDED SECTIONS\n{_THIN}")
    print(f"  {report.extras_summary}")

    print(f"\n{_THIN}\nWRITTEN\n{_THIN}")
    print(f"  Folder : {report.folder}")
    print(f"  Files  : {len(report.written)}")
    if report.message:
        print(f"  {report.message[:70]}")
    print(f"\n  Elapsed: {report.duration_seconds:.1f}s")
    print(f"\nSTATUS: {'SUCCESS' if report.ok else 'FAILED'}")
    print(f"{_RULE}\n")


def main(argv: list[str] | None = None) -> int:
    _make_console_printable()
    parser = argparse.ArgumentParser(
        prog="rita_reporter", description=__doc__.split("\n")[0])
    parser.add_argument("--competition", default="",
                        help="report on a named competition instead of the "
                             "most recently ingested one")
    parser.add_argument("--folder", default="",
                        help="name the output folder yourself instead of "
                             "deriving it from the competition")
    parser.add_argument("--dry-run", action="store_true",
                        help="show what would be reported; write nothing")
    parser.add_argument("--status", action="store_true",
                        help="show which competition would be reported on")
    parser.add_argument("--no-weather", action="store_true",
                        help="do not look up conditions")
    parser.add_argument("--no-interactive", action="store_true",
                        help="record identity questions instead of asking them")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    from config import Settings
    from utils.logger import setup_logging

    settings = Settings.from_env()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    reporter = RitaReporter(settings, use_weather=not args.no_weather,
                            folder_name=args.folder,
                            interactive=not args.no_interactive)

    if args.status:
        report = reporter.gather(args.competition)
        report.dry_run = True
        _show(report)
        return 0 if not report.error else 1

    report = reporter.run(args.competition, dry_run=args.dry_run)
    _show(report)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
