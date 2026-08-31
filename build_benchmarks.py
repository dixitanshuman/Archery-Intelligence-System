"""Generate international benchmarks from World Archery qualification results.

    python build_benchmarks.py                 # from the local archive (no network)
    python build_benchmarks.py --from-api      # re-collect from World Archery
    python build_benchmarks.py --from-cache    # recompute from the last API collection
    python build_benchmarks.py --categories RM,RW
    python build_benchmarks.py --dry-run       # report, write nothing

Writes ``Results/Benchmark_Raw_Data.xlsx`` (every collected score plus the
selection audit trail), ``Results/Benchmarks_Generated.xlsx`` (all twelve
categories together) and one workbook a distance - ``Benchmarks_50m.xlsx``,
``Benchmarks_60m.xlsx``, ``Benchmarks_70m.xlsx``. Neither the domestic nor the
international results workbook is touched.

**The archive is the default source.** International Superstar has already
harvested every competition these benchmarks draw on, so asking World Archery
again is slower, needs the network, and answers with the same numbers. It is
also the only source that carries the eighth-place anchor: the cached API
collection was filtered to the ranks in force when it was taken.

A full collection makes a few hundred requests at a polite pace and takes a few
minutes. It also caches what it collected to ``Logs/state/benchmark_dataset.json``,
so ``--from-cache`` regenerates both workbooks with no network access at all.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from benchmarks.archive import collect_from_archive
from benchmarks.cache import load_dataset, save_dataset
from benchmarks.pipeline import BenchmarkPipeline, PipelineResult, iter_records
from benchmarks.rules import CATEGORY_ROW_ORDER, RANKS, SOURCES
from benchmarks.statistics import MEASURES, compute_benchmarks
from benchmarks.workbook import (write_if_free,
                                 write_distance_workbooks,
                                 write_raw_workbook)
from config import Settings
from utils.logger import get_logger, setup_logging

logger = get_logger("build_benchmarks")
_RULE = "=" * 78

RAW_WORKBOOK = "Benchmark_Raw_Data.xlsx"
BENCHMARK_WORKBOOK = "Benchmarks_Generated.xlsx"
CACHE_FILE = "benchmark_dataset.json"


def _parse_categories(raw: str | None) -> tuple[str, ...]:
    """Validate a comma-separated category list against the known codes."""
    if not raw:
        return CATEGORY_ROW_ORDER
    wanted = tuple(part.strip().upper() for part in raw.split(",") if part.strip())
    unknown = [code for code in wanted if code not in CATEGORY_ROW_ORDER]
    if unknown:
        raise SystemExit(
            f"Unknown category code(s): {', '.join(unknown)}\n"
            f"Known codes: {', '.join(CATEGORY_ROW_ORDER)}"
        )
    return wanted


def _report(result: PipelineResult, benchmarks: dict) -> None:
    """Print what was collected and what came out of it."""
    print(f"\n{_RULE}")
    print("COLLECTION")
    print(_RULE)
    print(f"  scores collected        : {len(result.records)}")
    print(f"  competitions used       : {result.competitions_used} (category x competition)")
    print(f"  competitions rejected   : {sum(1 for d in result.decisions if not d.accepted)}")
    if result.duration_seconds:
        print(f"  elapsed                 : {result.duration_seconds:.1f}s")

    rejected = [d for d in result.decisions if not d.accepted]
    if rejected:
        print("\n  rejected competitions:")
        seen: set[tuple[int, str]] = set()
        for decision in rejected:
            key = (decision.competition_id, decision.reason)
            if key in seen:
                continue
            seen.add(key)
            print(
                f"    {decision.competition_date}  {decision.competition_name[:44]:44}"
                f"  [{decision.category_code}] {decision.reason}"
            )

    if result.shortfalls:
        print("\n  quota shortfalls (fewer competitions exist than the rules ask for):")
        for message in result.shortfalls:
            print(f"    {message}")

    if result.failures:
        print(f"\n  {len(result.failures)} failure(s):")
        for where, why in result.failures[:10]:
            print(f"    {where[:52]}: {why[:80]}")

    print(f"\n{_RULE}")
    print("BENCHMARKS")
    print(_RULE)
    header = "  " + "category".ljust(8) + "rank".rjust(5)
    header += "".join(f"{name:>12}" for _, name in MEASURES) + "n".rjust(5)
    print(header)
    for code in CATEGORY_ROW_ORDER:
        category = benchmarks.get(code)
        if category is None:
            print(f"  {code:8}{'-':>5}   (no scores collected)")
            continue
        for rank in RANKS:
            benchmark = category.by_rank[rank]
            values = "".join(
                f"{benchmark.value(m):>12.2f}" if benchmark.value(m) is not None else f"{'-':>12}"
                for m, _ in MEASURES
            )
            print(f"  {code:8}{rank:>5}{values}{benchmark.sample_size:>5}")
    print(_RULE + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--from-api",
        action="store_true",
        help="re-collect from World Archery instead of reading the archive",
    )
    parser.add_argument(
        "--from-cache",
        action="store_true",
        help="recompute from the last API collection",
    )
    parser.add_argument("--categories", help="comma-separated codes, e.g. RM,RW")
    parser.add_argument("--dry-run", action="store_true", help="write no files")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    settings.paths.ensure_directories()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    results_dir: Path = settings.paths.master_excel_path.parent
    cache_path = settings.paths.state_dir / CACHE_FILE
    categories = _parse_categories(args.categories)

    if args.from_cache:
        result = load_dataset(cache_path)
        print(f"Loaded {len(result.records)} cached scores from {cache_path.name}")
    elif not args.from_api:
        records, _ = collect_from_archive()
        if categories != CATEGORY_ROW_ORDER:
            wanted = set(categories)
            records = [r for r in records if r.category_code in wanted]
        result = PipelineResult(records=records)
        print("Sources (newest first, from the local archive):")
        for source in SOURCES:
            print(f"  last {source.count:2d}  {source.tag}")
        print()
        print(f"Read {len(records)} scores across "
              f"{len({r.competition_id for r in records})} competitions")
    else:
        print("Sources:")
        for source in SOURCES:
            print(f"  last {source.count:2d}  {source.tag}")
        print(f"\nCategories: {', '.join(categories)}")
        pipeline = BenchmarkPipeline()
        try:
            result = pipeline.run(categories=categories)
        except KeyboardInterrupt:
            print("\nInterrupted; nothing written.\n")
            return 130
        if not args.dry_run:
            save_dataset(result, cache_path)

    benchmarks = compute_benchmarks(result.records)
    _report(result, benchmarks)

    if args.dry_run:
        print("Dry run: no workbooks written.\n")
        return 0

    raw_path = write_raw_workbook(
        list(iter_records(result)),
        [decision.as_row() for decision in result.decisions],
        results_dir / RAW_WORKBOOK,
    )
    benchmark_path = write_if_free(benchmarks, results_dir / BENCHMARK_WORKBOOK)
    per_distance = write_distance_workbooks(benchmarks, results_dir)

    print(f"  raw dataset : {raw_path.name}")
    if benchmark_path is None:
        print(f"  benchmarks  : SKIPPED, {BENCHMARK_WORKBOOK} is open in Excel")
    else:
        print(f"  benchmarks  : {benchmark_path.name}")
    for distance, path in sorted(per_distance.items()):
        print(f"  {distance:<12}: {path.name}")
    missing = sorted({"50m", "60m", "70m"} - set(per_distance))
    if missing:
        print(f"  skipped     : {', '.join(missing)} - open in Excel")
    print()

    return 1 if result.failures else 0


if __name__ == "__main__":
    sys.exit(main())
