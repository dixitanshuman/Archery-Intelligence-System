"""Pick up national result PDFs from Google Drive, extract them, and file them.

    python sync_drive.py --status     what is waiting in Drive; changes nothing
    python sync_drive.py              fetch, extract, then promote in Drive
    python sync_drive.py --fetch-only download only; run the pipeline yourself
    python sync_drive.py --dry-run    report every step, write and move nothing

The workflow, in the order it happens:

1. **List** the incoming Drive folder (``Archery National Results``).
2. **Download** each PDF that is not already held locally, into
   ``Results/Incomplete`` - which is exactly where ``main.py`` looks for work.
3. **Extract** it with the ordinary pipeline, so a Drive-sourced document goes
   through the same clarifications, validation and ledger as one dropped on the
   disk by hand. There is no second extraction path to keep in step.
4. **Promote** the Drive file into the ``Complete`` subfolder, but only for
   documents that actually succeeded. Anything that failed or asked a question
   stays in the incoming folder, where it is visible and will be retried.

**The Drive file is moved, never deleted.** The source document is the only
primary record of a competition; everything else in this project is derived from
it.

**Re-running is safe.** A document already in the ledger is recognised by content
hash and skipped rather than extracted twice - and it is still promoted, so a
file that was processed locally before this workflow existed gets tidied up on
the first run.

What is extracted today: qualification tables and elimination brackets. Round
robin is not yet read by the extractor; when it is, this workflow needs no
change, because it runs the pipeline rather than reimplementing it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from config import Settings
from core.models import ProcessingOutcome
from integrations.google_drive import Drive, DriveAuthError, DriveFile
from processors.pipeline import Pipeline
from utils.env import ConfigError, optional
from utils.logger import get_logger, setup_logging

logger = get_logger("sync_drive")

_RULE = "=" * 74

#: The folder results are dropped into, and the subfolder they are filed away
#: to. "Complete" matches both the folder already in Drive and the local
#: Results/Complete directory it mirrors.
_INCOMING_NAME = "Archery National Results"
_COMPLETE_NAME = "Complete"

#: Outcomes that mean the document is dealt with and its Drive file can move on.
#: DUPLICATE counts: the content is already in the master, which is the whole
#: point of promoting it out of the incoming folder.
_DONE = {ProcessingOutcome.SUCCESS, ProcessingOutcome.DUPLICATE}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sync_drive.py",
        description=__doc__.split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Set DRIVE_NATIONAL_FOLDER_ID in .env to pin the folder by id.\n"
            "Without it the folder is found by name, which is fine until two\n"
            "folders share one."
        ),
    )
    parser.add_argument(
        "--status", action="store_true", help="list what is waiting, then exit"
    )
    parser.add_argument(
        "--fetch-only",
        action="store_true",
        help="download new PDFs but do not extract or promote",
    )
    parser.add_argument(
        "--no-promote",
        action="store_true",
        help="extract, but leave every Drive file in the incoming folder",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would happen; download nothing, write nothing, move nothing",
    )
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="record clarification questions instead of asking now",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def resolve_folder(drive: Drive) -> str:
    """The incoming folder's id, from .env if pinned, else found by name."""
    pinned = optional("DRIVE_NATIONAL_FOLDER_ID")
    if pinned:
        return pinned
    matches = [
        f
        for f in drive.list_folder("root")
        if f.is_folder and f.name.casefold() == _INCOMING_NAME.casefold()
    ]
    if not matches:
        raise ConfigError(
            f"No folder named {_INCOMING_NAME!r} was found at the top of this "
            "Drive.\n"
            "  Either create it, or set DRIVE_NATIONAL_FOLDER_ID in .env to the "
            "id from the folder's URL."
        )
    if len(matches) > 1:
        raise ConfigError(
            f"{len(matches)} folders are named {_INCOMING_NAME!r}. Set "
            "DRIVE_NATIONAL_FOLDER_ID in .env to say which one."
        )
    return matches[0].id


def waiting(drive: Drive, folder_id: str) -> list[DriveFile]:
    """The PDFs sitting in the incoming folder, in a stable order."""
    return sorted(
        (
            item
            for item in drive.list_folder(folder_id)
            if not item.is_folder
            and item.name.lower().endswith(".pdf")
            and not item.name.startswith("~$")
        ),
        key=lambda f: f.name.casefold(),
    )


def local_copy(settings: Settings, name: str) -> Path | None:
    """Where this document already sits locally, if it does.

    Checked in both directions: ``Complete`` because it has been processed, and
    ``Incomplete`` because it is waiting or was left there by a failed run.
    """
    for directory in (
        settings.paths.complete_dir,
        settings.paths.incomplete_dir,
    ):
        candidate = directory / name
        if candidate.exists():
            return candidate
    return None


def fetch(
    drive: Drive, settings: Settings, files: list[DriveFile], *, dry_run: bool
) -> list[str]:
    """Download anything not already held locally. Returns the names taken."""
    taken: list[str] = []
    for item in files:
        existing = local_copy(settings, item.name)
        if existing and (item.size is None or existing.stat().st_size == item.size):
            print(f"    = {item.name[:66]}  (already local)")
            continue
        if dry_run:
            print(f"    + {item.name[:66]}  (would download)")
            taken.append(item.name)
            continue
        target = settings.paths.incomplete_dir / item.name
        drive.download(item.id, target)
        print(f"    + {item.name[:66]}  ({target.stat().st_size:,} bytes)")
        taken.append(item.name)
    return taken


def promote(
    drive: Drive,
    folder_id: str,
    files: list[DriveFile],
    finished: set[str],
    *,
    dry_run: bool,
) -> int:
    """Move every finished document into the Complete subfolder.

    The name matches the folder the operator already created in Drive, and
    the local ``Results/Complete`` directory it mirrors. ``ensure_folder``
    finds that folder rather than making a second one beside it.
    """
    movable = [f for f in files if f.name in finished]
    if not movable:
        return 0
    if dry_run:
        for item in movable:
            print(f"    -> {item.name[:64]}  (would move to {_COMPLETE_NAME}/)")
        return len(movable)

    complete_id = drive.ensure_folder(_COMPLETE_NAME, folder_id)
    moved = 0
    for item in movable:
        try:
            drive.move(item.id, complete_id)
            print(f"    -> {item.name[:64]}")
            moved += 1
        except Exception as exc:  # noqa: BLE001 - one failure must not stop the rest
            logger.warning("Could not move %s in Drive: %s", item.name, exc)
            print(f"    !! {item.name[:60]} could not be moved: {exc}")
    return moved


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    run_id = setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    try:
        drive = Drive(interactive=not args.no_interactive)
        folder_id = resolve_folder(drive)
    except (DriveAuthError, ConfigError) as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return 2

    account = drive.about().get("user", {}).get("emailAddress", "unknown")
    files = waiting(drive, folder_id)

    print(_RULE)
    print("  DRIVE SYNC")
    print(_RULE)
    print(f"  account   : {account}")
    print(f"  folder    : {_INCOMING_NAME} ({folder_id})")
    print(f"  waiting   : {len(files)} PDF(s)")

    if not files:
        print(f"\n  Nothing to do. Drop result PDFs into {_INCOMING_NAME!r}.")
        print(_RULE)
        return 0

    new = [f for f in files if local_copy(settings, f.name) is None]
    print(f"  not yet local: {len(new)}")

    if args.status:
        print("\n  waiting in Drive:")
        for item in files:
            mark = "new" if local_copy(settings, item.name) is None else "held"
            size = f"{item.size:,}" if item.size else "?"
            print(f"    [{mark:>4}] {item.name[:58]:<58} {size:>12} bytes")
        print("\n" + _RULE)
        return 0

    print("\n  fetching:")
    fetch(drive, settings, files, dry_run=args.dry_run)

    if args.fetch_only:
        print("\n  --fetch-only: stopping before extraction.")
        print(_RULE)
        return 0

    # The ordinary pipeline, so a Drive document is treated exactly like one
    # placed in Results/Incomplete by hand.
    print("\n  extracting:")
    if args.dry_run:
        print("    (dry run: the pipeline was not run)")
        finished: set[str] = set()
    else:
        pipeline = Pipeline(settings, run_id=run_id)
        summary = pipeline.run(only=[], limit=None, random_sample=False)
        finished = {
            report.source_name
            for report in summary.reports
            if report.outcome in _DONE
        }
        for report in summary.reports:
            print(f"    [{report.outcome.value:<20}] {report.source_name[:48]}")
        print(
            f"\n  {summary.succeeded}/{summary.total} succeeded"
            f" in {summary.duration_seconds:.1f}s"
        )

    if args.no_promote:
        print("\n  --no-promote: Drive files left where they are.")
        print(_RULE)
        return 0

    print(f"\n  promoting to {_COMPLETE_NAME}/:")
    moved = promote(drive, folder_id, files, finished, dry_run=args.dry_run)
    if not moved:
        print("    (nothing finished cleanly; every file stays in the folder)")

    stuck = [f.name for f in files if f.name not in finished]
    if stuck:
        print(f"\n  left in {_INCOMING_NAME!r} ({len(stuck)}):")
        for name in stuck[:10]:
            print(f"    {name[:66]}")
        print("    These need an answer or a fix; run main.py --status to see why.")

    print("\n" + _RULE)
    print("  DRIVE SYNC COMPLETE")
    print(_RULE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
