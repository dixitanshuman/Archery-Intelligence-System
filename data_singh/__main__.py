"""Command line for Data Singh."""

from __future__ import annotations

import argparse
import sys

from data_singh.runner import status, sync


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m data_singh",
        description="Mirror the local archive to the cloud database.")
    parser.add_argument("--status", action="store_true",
                        help="report both databases and stop")
    parser.add_argument("--dry-run", action="store_true",
                        help="name what would be sent, send nothing")
    parser.add_argument("--all", dest="force_all", action="store_true",
                        help="resend every table, whether or not it differs")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.status:
            return status()
        return sync(dry_run=args.dry_run, force_all=args.force_all,
                    verbose=args.verbose)
    except Exception as exc:               # noqa: BLE001 - reported, not swallowed
        print(f"\nFAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
