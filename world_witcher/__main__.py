"""World Witcher - World Archery's world rankings, fetched when called.

    .venv/Scripts/python.exe -m world_witcher --status
    .venv/Scripts/python.exe -m world_witcher --dry-run
    .venv/Scripts/python.exe -m world_witcher
    .venv/Scripts/python.exe -m world_witcher --local-only

Stores the four senior individual lists - recurve and compound, men and
women - in ``wa_world_ranking_history``, every issue kept, and mirrors to the
cloud when anything changed. ``wa_world_rankings`` is the view of each list's
newest issue.

It runs when you run it. No schedule, no watcher, no background process.
"""

from __future__ import annotations

import argparse
import sys

from world_witcher.runner import RunReport, StatusLine, WorldWitcher

_RULE = "=" * 66

_NAMES = {
    "RM": "Recurve Men",
    "RW": "Recurve Women",
    "CM": "Compound Men",
    "CW": "Compound Women",
}


def _make_console_printable() -> None:
    """An archer's name must not be able to kill a run.

    The console is cp1252 on Windows and ranking lists carry names it cannot
    encode, so output is made lossy rather than fatal.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def show_report(report: RunReport) -> None:
    print(f"\n{_RULE}\nWORLD WITCHER" + ("  ·  DRY RUN" if report.dry_run else ""))
    print(_RULE)
    for item in report.lists:
        issue = item.issued_on.isoformat() if item.issued_on else "-"
        line = (f"  {_NAMES.get(item.category, item.category):<16} "
                f"{issue:<11} {item.count:>6,}  {item.outcome}")
        if item.reason:
            line += f" ({item.reason})"
        print(line)
    for warning in report.warnings:
        print(f"\n  WARNING: {warning}")
    if report.dry_run:
        print("\n  Dry run: nothing stored, nothing mirrored.")
    elif report.mirror_error:
        print(f"\n  Mirror FAILED: {report.mirror_error}")
    elif report.mirrored:
        print("\n  Mirrored to the cloud.")
    elif report.changed:
        print("\n  Stored locally; not mirrored (--local-only).")
    else:
        print("\n  Nothing changed; nothing to mirror.")
    print(f"\nSTATUS: {'SUCCESS' if report.ok else 'ATTENTION NEEDED'}\n{_RULE}\n")


def show_status(lines: list[StatusLine]) -> None:
    print(f"\n{_RULE}\nWORLD WITCHER  ·  STATUS\n{_RULE}")
    print(f"  {'list':<16} {'stored':<11} {'entries':>7}  published")
    for line in lines:
        stored = line.stored_issue.isoformat() if line.stored_issue else "-"
        if line.error:
            published = f"error: {line.error}"
        else:
            published = line.published_issue.isoformat() if line.published_issue else "-"
        newer = bool(line.published_issue) and (
            line.stored_issue is None or line.published_issue > line.stored_issue)
        print(f"  {_NAMES.get(line.category, line.category):<16} {stored:<11} "
              f"{line.stored_count:>7,}  {published}"
              + ("  <- newer issue available" if newer else ""))
    print(_RULE + "\n")


def _run(witcher, args: argparse.Namespace) -> int:
    if args.status:
        show_status(witcher.status())
        return 0
    report = witcher.run(dry_run=args.dry_run, local_only=args.local_only)
    show_report(report)
    return 0 if report.ok else 1


def main(argv: list[str] | None = None, *, witcher=None) -> int:
    parser = argparse.ArgumentParser(prog="world_witcher",
                                     description=__doc__.split("\n")[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true",
                      help="what is stored, and what World Archery publishes now")
    mode.add_argument("--dry-run", action="store_true",
                      help="fetch and compare; write nothing")
    parser.add_argument("--local-only", action="store_true",
                        help="store, but do not mirror to the cloud")
    args = parser.parse_args(argv)
    _make_console_printable()

    if witcher is not None:
        return _run(witcher, args)

    from database.world_rankings import open_store
    from scrapers.worldarchery.api import WorldArcheryApi

    with open_store() as store:
        return _run(WorldWitcher(WorldArcheryApi(), store), args)


if __name__ == "__main__":
    sys.exit(main())
