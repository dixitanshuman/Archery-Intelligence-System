"""Command line for Analyzer."""

from __future__ import annotations

import argparse
import sys

from analyzer.runner import STAGES, run, status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m analyzer",
        description="Rebuild what new competition data made stale.")
    parser.add_argument("--status", action="store_true",
                        help="report what changed and stop")
    parser.add_argument("--dry-run", action="store_true",
                        help="name the stages that would run, run none")
    parser.add_argument("--force", action="store_true",
                        help="rebuild every stage whether or not it is stale")
    parser.add_argument("--only", default="",
                        help="comma-separated stage keys: "
                             + ", ".join(s.key for s in STAGES))
    args = parser.parse_args(argv)

    try:
        if args.status:
            return status()
        return run(dry_run=args.dry_run, force=args.force, only=args.only)
    except Exception as exc:            # noqa: BLE001 - reported, not swallowed
        print(f"\nFAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
