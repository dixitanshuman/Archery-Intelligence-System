"""Scrape Indian qualification results from World Archery.

    python scrape_international.py              # last two years, resumable
    python scrape_international.py --years 1    # shorter window
    python scrape_international.py --limit 5    # stop after five competitions

Writes Results/Master_Results_International.xlsx. The domestic master is never
touched. Re-running skips competitions already in that workbook, so an
interrupted run resumes where it stopped.
"""

from __future__ import annotations

import argparse
import sys

from config import Settings
from scrapers.worldarchery import InternationalScraper
from utils.logger import get_logger, setup_logging

logger = get_logger("scrape_international")
_RULE = "=" * 72


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--years", type=float, default=2.0, help="how far back to go")
    parser.add_argument("--limit", type=int, help="stop after N new competitions")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    settings.paths.ensure_directories()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    scraper = InternationalScraper(settings)
    try:
        summary = scraper.run(years=args.years, limit=args.limit)
    except KeyboardInterrupt:
        print("\nInterrupted. Everything written so far is saved and will be skipped"
              " on the next run.\n")
        return 130

    print(f"\n{_RULE}")
    print("SCRAPE SUMMARY")
    print(_RULE)
    print(f"  competitions in window : {summary.competitions_seen}")
    print(f"  newly scraped          : {summary.competitions_scraped}")
    print(f"  skipped (already done) : {summary.competitions_skipped}")
    print(f"  Indian athlete rows    : {summary.rows}")
    print(f"  rows without split     : {summary.without_halves}")
    print(f"  elapsed                : {summary.duration_seconds:.1f}s")
    print(f"  workbook               : {scraper.master_path}")
    if summary.failures:
        print(f"\n  {len(summary.failures)} failure(s):")
        for where, why in summary.failures[:10]:
            print(f"    {where[:50]}: {why[:80]}")
    print(_RULE + "\n")
    return 1 if summary.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
