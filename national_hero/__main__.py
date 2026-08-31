"""National Hero - national results from Drive to a verified database, on demand.

    .venv/Scripts/python.exe -m national_hero --dry-run
    .venv/Scripts/python.exe -m national_hero

Checks the Drive folder `Archery National Results`, and for every PDF waiting
there runs the whole chain: extract, sweep the round robin and trial standings,
re-run the corrections in order, refresh Postgres from the masters, verify, and
only then move the file into `Complete`.

It runs when you run it. No schedule, no watcher, no background process.

**It is not a second extraction pipeline.** Drive access, downloading and
promoting are `sync_drive.py`'s; extraction is `processors.pipeline`; the
sweeps, corrections and refresh are the scripts already in the project root.
What is new is running them in the right order and refusing to call a file done
until the database says so.

**The masters stay the system of record.** Nothing here writes to Postgres
directly. The workbooks are updated by the existing extractors and the database
is rebuilt from them by `build_database.py --refresh`.
"""

from __future__ import annotations

import argparse
import sys

from config import Settings
from national_hero.runner import HeroReport, NationalHero
from national_hero.stages import CORRECTIONS, EXTRACTION, REFRESH
from utils.env import ConfigError
from utils.logger import setup_logging

_RULE = "=" * 66
_THIN = "-" * 66


def _make_console_printable() -> None:
    """A competition's name must not be able to kill a run.

    The console is cp1252 on Windows and these documents carry names it cannot
    encode. Output is made lossy rather than fatal, as the harvester does it.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def _report(report: HeroReport) -> None:
    print(f"\n{_RULE}")
    print("NATIONAL HERO" + ("  ·  DRY RUN" if report.dry_run else ""))
    print(_RULE)
    print(f"\nDrive folder : Archery National Results")
    if report.account:
        print(f"Account      : {report.account}")
    print(f"Files found  : {report.found}")

    if not report.found:
        print("\n  Nothing to process. Drop result PDFs into "
              "'Archery National Results'.")
        print(f"{_RULE}\n")
        return

    if report.dry_run:
        print(f"\n{_THIN}\nWOULD PROCESS\n{_THIN}")
        for entry in report.files:
            print(f"  {entry.name[:60]}")
        print(f"\n{_THIN}\nWOULD THEN RUN\n{_THIN}")
        for stage in EXTRACTION + CORRECTIONS + (REFRESH,):
            print(f"  {stage.name:26}{' '.join(stage.command[1:])[:34]}")
            print(f"      {stage.why[:76]}")
        print("\n  ...then verify the national tables grew, the international")
        print("  archive did not change, and only then move each finished file")
        print("  into Complete.")
        print(f"\n{_THIN}")
        print("Dry run: nothing downloaded, no workbook written, no database")
        print("touched, no file moved.")
        print(f"{_RULE}\n")
        return

    for position, entry in enumerate(report.files, start=1):
        print(f"\n{_THIN}\nFILE {position}\n{_THIN}")
        print(f"  Name    : {entry.name[:56]}")
        print(f"  Outcome : {entry.outcome}")
        print(f"  Status  : {'SUCCESS' if entry.extracted else 'FAILED'}")
        print(f"  Moved to Complete: {'YES' if entry.promoted else 'NO'}")
        if entry.reason:
            print(f"  Note    : {entry.reason[:72]}")

    if report.questions_answered or report.questions_pending:
        print(f"\n{_THIN}\nCLARIFICATIONS\n{_THIN}")
        print(f"  Answered during this run : {report.questions_answered}")
        print(f"  Still unanswered         : {report.questions_pending}")
        if report.questions_pending and not report.asked:
            print("  Run again in a terminal to be asked, or fill them in in")
            print("  Logs/state/clarification_answers.json")

    if report.stages:
        print(f"\n{_THIN}\nPIPELINE\n{_THIN}")
        for stage in report.stages:
            mark = "ok  " if stage.ok else "FAIL"
            print(f"  [{mark}] {stage.name:26}{stage.seconds:>6.1f}s")
            if not stage.ok:
                for line in stage.output.strip().splitlines()[-4:]:
                    print(f"           {line[:70]}")

    verdict = report.verdict
    if verdict is not None:
        print(f"\n{_THIN}\nDATABASE\n{_THIN}")
        if verdict.national_delta:
            for table, delta in verdict.national_delta.items():
                print(f"  {table:26}{delta:+,}")
        else:
            print("  no national row counts changed")
        print(f"  {'international archive':26}"
              f"{'unchanged' if not verdict.international_delta else 'CHANGED'}")
        for note in verdict.notes:
            print(f"  note: {note[:74]}")
        for failure in verdict.failures:
            print(f"  FAIL: {failure[:74]}")

    print(f"\n{_THIN}\nSUMMARY\n{_THIN}")
    print(f"  Files found            : {report.found}")
    print(f"  Processed successfully : {len(report.extracted)}")
    print(f"  Failed                 : {report.found - len(report.extracted)}")
    print(f"  Moved to Complete      : {report.promoted}")
    if report.aborted:
        print(f"\n  ABORTED: {report.aborted}")
        print("  Every file stays in the incoming folder and will be retried.")
    print(f"\n  Elapsed: {report.duration_seconds:.1f}s")
    print(f"\nSTATUS: {'SUCCESS' if report.succeeded else 'FAILED'}")
    print(f"{_RULE}\n")


def main(argv: list[str] | None = None) -> int:
    _make_console_printable()
    parser = argparse.ArgumentParser(
        prog="national_hero", description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would happen; change nothing anywhere")
    parser.add_argument("--status", action="store_true",
                        help="list what is waiting in Drive, then stop")
    parser.add_argument("--no-promote", action="store_true",
                        help="process everything but leave the Drive files alone")
    parser.add_argument("--no-interactive", action="store_true",
                        help="record clarification questions instead of asking "
                             "them; the document is deferred and retried later")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    run_id = setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    # Drive access, folder resolution and downloading are sync_drive's. There
    # is one Drive layer in this project and this is it.
    from integrations.google_drive import Drive, DriveAuthError
    from sync_drive import fetch, resolve_folder, waiting

    try:
        drive = Drive(interactive=not args.no_interactive)
        folder_id = resolve_folder(drive)
    except (DriveAuthError, ConfigError) as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return 2

    account = drive.about().get("user", {}).get("emailAddress", "unknown")
    pending = waiting(drive, folder_id)

    if args.status:
        print(f"\n{_RULE}\nNATIONAL HERO  ·  STATUS\n{_RULE}")
        print(f"\nAccount      : {account}")
        print(f"Files waiting: {len(pending)}")
        for item in pending:
            size = f"{item.size:,}" if item.size else "?"
            print(f"  {item.name[:52]:54}{size:>12} bytes")
        if not pending:
            print("  (none)")
        print(f"{_RULE}\n")
        return 0

    # Questions are asked during the run by default, so an uncertain
    # athlete or an unreadable score is settled and the document goes on
    # to completion rather than being deferred.
    hero = NationalHero(settings, run_id=run_id,
                        interactive=not args.no_interactive)

    if not pending:
        report = HeroReport(account=account, folder=folder_id, dry_run=args.dry_run)
        _report(report)
        return 0

    if not args.dry_run:
        print(f"\n  downloading {len(pending)} file(s) into "
              f"{settings.paths.incomplete_dir.name}/:")
        fetch(drive, settings, pending, dry_run=False)

    report = hero.run(pending, drive=drive, folder_id=folder_id,
                      dry_run=args.dry_run, promote=not args.no_promote)
    report.account = account
    _report(report)
    return 0 if report.succeeded else 1


if __name__ == "__main__":
    sys.exit(main())
