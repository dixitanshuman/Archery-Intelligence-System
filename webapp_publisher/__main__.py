"""python -m webapp_publisher [publish|migrate|push|devenv]

    python -m webapp_publisher                 build and write every document (local)
    python -m webapp_publisher --dry-run       build and check, write nothing
    python -m webapp_publisher --since "4th NTPC"   +/-/= measured across that competition (default: the latest)
    python -m webapp_publisher --no-history    skip the quarterly rating history (faster; the chart is left empty)
    python -m webapp_publisher --status        the last publish
    python -m webapp_publisher migrate         apply db/webapp/ locally
    python -m webapp_publisher migrate --site  ... to the site project (Plan 2)
    python -m webapp_publisher push            copy the latest publish to the live site (--dry-run: say what would move)
    python -m webapp_publisher push --to staging   ... to the testing site instead
    python -m webapp_publisher migrate --site --to staging   migrate the testing site's database
    python -m webapp_publisher devenv          local webapp_site role + webapp/.env
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from webapp_publisher import migrate, movement, push, runner
from webapp_publisher.devenv import write_devenv


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m webapp_publisher",
                                     description="Publish the staff webapp's documents.")
    parser.add_argument("command", nargs="?", default="publish",
                        choices=("publish", "migrate", "push", "devenv"))
    parser.add_argument("--dry-run", action="store_true", help="build and check, write nothing")
    parser.add_argument("--status", action="store_true", help="show the last publish")
    parser.add_argument("--site", action="store_true", help="migrate: target the site project")
    parser.add_argument("--grants", action="store_true", help="migrate: also apply grants.sql")
    parser.add_argument("--to", choices=tuple(migrate.TARGETS), default="live",
                        help="push / migrate --site: the live site (default) or staging")
    parser.add_argument("--as-of", help="publish as at this ISO date instead of today")
    parser.add_argument("--since", help="measure the +/-/= movement across the national competition "
                        "named like this (default: the latest one)")
    parser.add_argument("--no-history", action="store_true",
                        help="skip the quarterly Peak/Consistency/Form history (one pipeline run per quarter)")
    args = parser.parse_args(argv)

    if args.command == "push":
        try:
            return push.push(dry_run=args.dry_run, target=args.to)
        except (push.PushError, migrate.MigrationError) as exc:
            print(f"\n  {exc}\n")
            return 2
    if args.command == "migrate":
        try:
            url = migrate.site_url(args.to) if args.site else migrate.local_url()
            done = migrate.apply(url, additive_only=args.site)
            print(f"  applied: {', '.join(done) or 'nothing (up to date)'}")
            if args.grants:
                migrate.grant(url)
                print(f"  granted: {migrate.SITE_ROLE}")
        except migrate.MigrationError as exc:
            print(f"\n  {exc}\n")
            return 2
        return 0
    if args.command == "devenv":
        print(f"  wrote {write_devenv()}")
        return 0
    if args.status:
        return runner.status()
    today = date.fromisoformat(args.as_of) if args.as_of else date.today()
    try:
        return runner.publish(today=today, dry_run=args.dry_run, since=args.since,
                              with_history=not args.no_history)
    except movement.ReferenceNotFound as exc:
        print(f"\n  {exc}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
