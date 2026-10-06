"""Generate the 70m, 60m and 50m athlete performance analysis workbooks.

    python build_performance_analysis.py
    python build_performance_analysis.py --min-score 0     # keep every score
    python build_performance_analysis.py --dry-run         # report, write nothing

Reads the national qualification dataset, the player profile file and the Phase
1 benchmark table. All three are discovered by content rather than by exact
filename, so a slightly renamed input still works and a backup or an open-file
lock never gets picked up by mistake.

**International history comes from Postgres, not a workbook.**
``Master_Results_International.xlsx`` was retired with the legacy archive, so
``resolve_sources`` is asked only for the three files that still exist and
`rita_reporter.history.international_rows` rebuilds the international results in
the national master's exact column shape - the same route the squad reports
take, so the two cannot describe an athlete's international record differently.

Re-running after any input changes regenerates all three workbooks. No value in
them is hard-coded.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from analysis.categories import DISTANCE_GROUPS
from analysis.pipeline import PerformancePipeline, PipelineOutput
from analysis.profiles import ProfileIndex
from analysis.scoring import TAIL_MODELS, load_benchmark_rows
from analysis.sources import (
    SOURCE_SPECS,
    CONFIRMED_ALIASES_FILE,
    EXCLUDED_NAMES_FILE,
    load_confirmed_aliases,
    load_excluded_names,
    read_sheet,
    resolve_sources,
)
from analysis.workbook import write_workbook
from rita_reporter.history import international_rows
from config import Settings
from core.errors import DocumentExtractionError
from utils.logger import get_logger, setup_logging

logger = get_logger("build_performance_analysis")
_RULE = "=" * 78


def _report(output: PipelineOutput) -> None:
    merge = output.merge
    print(f"\n{_RULE}")
    print("MERGE")
    print(_RULE)
    if merge:
        print(f"  athlete-competition scores : {len(merge.scores)}")
        print(f"  competitions               : {len(merge.competitions)}")
        print(f"  rows excluded              : {len(merge.dropped)}")
        print(f"  repeated rows removed      : {merge.duplicate_rows_removed}")
        if merge.shared_competitions:
            print(f"  in both datasets, kept once: {len(merge.shared_competitions)}")
        if merge.id_conflicts:
            ids = len({c.aai_id for c in merge.id_conflicts})
            handling = "split" if merge.id_conflicts[0].resolved else "KEPT - see ID Conflicts sheet"
            print(f"  AAI ids naming 2 athletes  : {ids} ({handling})")

    print(f"\n  profile matches by name    : {output.name_matched}")
    print(f"  athletes with no profile   : {len(output.unmatched_profiles)}")
    if output.missing_benchmarks:
        unique = sorted(set(output.missing_benchmarks))
        print(f"  MISSING benchmark rows     : {', '.join(unique)}")

    print(f"\n{_RULE}")
    print("WORKBOOKS")
    print(_RULE)
    for book in output.workbooks:
        rated = [a for a in book.athletes if a.metrics.final_points is not None]
        best = max((a.metrics.final_points or 0) for a in rated) if rated else 0
        print(
            f"  {book.group.distance:4} {book.group.event:9} "
            f"athletes {book.athlete_count:5}   competitions {len(book.competitions):3}   "
            f"rated {len(rated):5}   best final points {best:6.2f}"
        )
    print(_RULE + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--min-score",
        type=float,
        help="exclude qualification scores below this (default 400; use 0 to keep all)",
    )
    parser.add_argument(
        "--tail-model",
        choices=TAIL_MODELS,
        default=None,
        help=(
            "how points behave below the 50 benchmark; by default the selected rating "
            "model's own ('floor-below' for v2, 'to-zero' for v1). 'floor-below' reaches "
            "zero 50 points of score under the 50 anchor; 'to-zero' runs a straight line "
            "from the 50 anchor to the origin, keeping the sub-benchmark field ranked; "
            "'extend' continues the 50-to-90 gradient and floors at zero"
        ),
    )
    parser.add_argument(
        "--split-conflicting-ids",
        action="store_true",
        help=(
            "where one AAI id carries results for two athletes, keep only the athlete on "
            "the most rows. Off by default: the conflicts are reported instead, because "
            "most differing spellings under one id are the same person"
        ),
    )
    parser.add_argument("--as-of", help="compute ages as at this ISO date instead of today")
    parser.add_argument("--dry-run", action="store_true", help="write no workbooks")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    settings.paths.ensure_directories()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    results_dir: Path = settings.paths.master_excel_path.parent
    search = (results_dir, settings.paths.project_root)

    # Only the three inputs that still exist as files. Asking for the retired
    # international workbook would fail the whole run on a file the pipeline
    # deliberately no longer produces.
    wanted = tuple(s for s in SOURCE_SPECS
                   if s.key in ("national", "profiles", "benchmarks"))
    try:
        sources = resolve_sources(search, wanted)
    except DocumentExtractionError as exc:
        print(f"\n{exc}\n")
        return 2

    print("Inputs:")
    for key in ("national", "profiles", "benchmarks"):
        source = sources[key]
        print(f"  {key:14} {source.path.name}  [{source.sheet}]")
    international = international_rows()
    print(f"  {'international':14} Postgres  [{len(international)} rows]")

    today = date.fromisoformat(args.as_of) if args.as_of else date.today()
    pipeline = PerformancePipeline(
        profiles=ProfileIndex(read_sheet(sources["profiles"])),
        benchmarks=load_benchmark_rows(read_sheet(sources["benchmarks"]), tail=args.tail_model),
        today=today,
        min_score=args.min_score,
        split_conflicts=args.split_conflicting_ids,
        excluded_names=load_excluded_names(settings.paths.project_root / EXCLUDED_NAMES_FILE),
        confirmed_aliases=load_confirmed_aliases(
            settings.paths.project_root / CONFIRMED_ALIASES_FILE
        ),
    )
    output = pipeline.run(read_sheet(sources["national"]), international)
    _report(output)

    if args.dry_run:
        print("Dry run: no workbooks written.\n")
        return 0

    dropped = output.merge.dropped if output.merge else []
    conflicts = output.merge.id_conflicts if output.merge else []
    locked: list[str] = []
    for book in output.workbooks:
        target = results_dir / book.group.filename
        try:
            path = write_workbook(book, target, dropped, conflicts,
                                  run_notes=output.notes)
        except PermissionError:
            # Almost always the file open in Excel. Say so plainly and keep
            # going, so one locked workbook does not cost the other two.
            locked.append(book.group.filename)
            print(f"  LOCKED  {target.name} - close it in Excel and re-run")
            continue
        print(f"  {path}")
    print()

    if locked:
        print(f"{len(locked)} workbook(s) could not be written: {', '.join(locked)}\n")
        return 2
    return 1 if output.missing_benchmarks else 0


if __name__ == "__main__":
    sys.exit(main())
