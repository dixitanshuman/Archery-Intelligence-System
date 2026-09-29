"""Generate VBF squad performance reports from competition PDFs.

    python build_competition_report.py              process everything waiting
    python build_competition_report.py --watch      keep watching the folder
    python build_competition_report.py --dry-run    report, write nothing, move nothing
    python build_competition_report.py --status     show what is waiting, then exit

Drop a competition result PDF into ``Results/Generate Report`` and this produces
a presentation-quality PDF in ``Results/Reports``, then archives the source into
``Results/Completed Reports``. Missing folders are created on the first run.

The source PDF is never deleted, and is moved only after its report has been
written. A run that fails leaves the PDF exactly where it was, with a message
saying what to fix.

Ambiguous athlete identities stop only that athlete, not the run: the question is
asked in the terminal, and the answer is stored so the same question is never
asked twice. With ``--no-interactive`` the questions are recorded for a later
pass instead, which is the right choice for a scheduled run.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path

from analysis.scoring import TAIL_MODELS, load_benchmark_rows
from analysis.sources import (
    CONFIRMED_ALIASES_FILE,
    EXCLUDED_NAMES_FILE,
    SOURCE_SPECS,
    VBF_PROFILE_SPEC,
    load_confirmed_aliases,
    load_excluded_names,
    read_sheet,
    resolve_sources,
)
from config import Settings
from core.errors import DocumentExtractionError
from processors.clarification import (
    ClarificationService,
    ClarificationStore,
    DeferredProvider,
    InteractiveConsoleProvider,
)
from reporting.document import find_browser
from reporting.pipeline import ReportPipeline, ReportResult
from reporting.squad import load_squad
from utils.logger import get_logger, setup_logging

logger = get_logger("build_competition_report")

_RULE = "=" * 78

#: Report clarifications are kept apart from the extraction pipeline's answers.
#: They are a different kind of question about a different kind of object, and
#: mixing them would make either file harder to read by hand.
_ANSWERS_FILENAME = "report_clarifications.json"

#: How often --watch looks for new files.
_POLL_SECONDS = 5.0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build_competition_report.py",
        description=__doc__.split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Reports are written to Results/Reports and the source PDF is moved to\n"
            "Results/Completed Reports. Originals are never deleted."
        ),
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="keep running, generating a report whenever a PDF appears",
    )
    parser.add_argument(
        "--status", action="store_true", help="list what is waiting, then exit"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="analyse and report, but write no PDF and move nothing",
    )
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="record ambiguous athlete questions for later instead of asking now",
    )
    parser.add_argument(
        "--detailed",
        action="store_true",
        help=(
            "give every entry its own pages of charts and its full evidence chain "
            "instead of a compact card. Runs to ~100 pages on a full squad, so it is "
            "for analysis rather than for circulation"
        ),
    )
    parser.add_argument(
        "--keep-html",
        action="store_true",
        help="keep the intermediate HTML beside the PDF, for inspection",
    )
    parser.add_argument(
        "--file",
        dest="files",
        action="append",
        default=[],
        metavar="NAME",
        help="process only waiting documents matching NAME (substring, repeatable)",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        help="exclude qualification scores below this (default 400; 0 keeps all)",
    )
    parser.add_argument(
        "--tail-model",
        choices=TAIL_MODELS,
        default=None,
        help=(
            "how benchmark points behave below the 50 anchor (default: the selected "
            "rating model's own tail)"
        ),
    )
    parser.add_argument(
        "--as-of", help="compute ages as at this ISO date instead of today"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def _print_status(pipeline: ReportPipeline, settings: Settings, squad: int) -> None:
    waiting = pipeline.waiting()
    print(f"\n{_RULE}")
    print("COMPETITION REPORT GENERATOR - STATUS")
    print(_RULE)
    print(f"  watching            : {settings.paths.generate_report_dir}")
    print(f"  reports written to  : {settings.paths.reports_dir}")
    print(f"  sources archived to : {settings.paths.completed_reports_dir}")
    print(f"  VBF squad size      : {squad}")
    print(f"  waiting for a report: {len(waiting)}")
    for path in waiting:
        size = path.stat().st_size
        print(f"      {path.name[:88]}  ({size:,} bytes)")
    if not waiting:
        print("      (nothing - drop a competition PDF in to generate a report)")
    print(_RULE + "\n")


def _print_result(result: ReportResult) -> None:
    if not result.succeeded:
        print(f"\n  FAILED  {result.source.name}")
        print(f"          {result.message}\n")
        return

    summary = result.summary
    print(f"\n  {result.source.name}")
    if summary:
        print(
            f"      VBF athletes {summary.athletes:3}   entries {summary.entries:3}   "
            f"highest {summary.highest:.0f}   average {summary.mean:.1f}   "
            f"personal bests {summary.personal_bests}"
        )
        print(
            f"      improved {summary.improved:3}   declined {summary.declined:3}   "
            f"no baseline {summary.no_baseline:3}"
        )
        if summary.absent:
            print(f"      squad members not in this competition: {summary.absent}")
        if summary.ambiguous:
            print(f"      UNRESOLVED identities (excluded): {summary.ambiguous}")
            for name, detail in summary.unresolved:
                print(f"          {name}: {detail}")
    if result.report_dir:
        print(f"      folder   -> {result.report_dir}")
    if result.report_path:
        print(f"      report   -> {result.report_path.name}")
    if result.athlete_reports:
        print(f"      archers  -> {len(result.athlete_reports)} report(s) in Athlete Reports/")
    if result.archived_to:
        print(f"      archived -> {result.archived_to.name}")
    print()


def _run_once(pipeline: ReportPipeline, only: list[str]) -> tuple[int, int]:
    """Process everything waiting. Returns (succeeded, failed)."""
    waiting = pipeline.waiting()
    if only:
        wanted = [term.casefold() for term in only]
        waiting = [
            p for p in waiting if any(term in p.name.casefold() for term in wanted)
        ]

    if not waiting:
        return 0, 0

    succeeded = failed = 0
    for position, path in enumerate(waiting, start=1):
        print(f"\n[{position}/{len(waiting)}] {path.name[:80]}")
        result = pipeline.process(path)
        _print_result(result)
        if result.succeeded:
            succeeded += 1
        else:
            failed += 1
    return succeeded, failed


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    settings = Settings.from_env()
    settings.paths.ensure_directories()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    results_dir: Path = settings.paths.master_excel_path.parent
    search = (results_dir, settings.paths.project_root)

    # Fail on a missing browser before spending a minute reading workbooks.
    if not args.dry_run:
        try:
            find_browser()
        except DocumentExtractionError as exc:
            print(f"\n{exc}\n")
            return 2

    try:
        sources = resolve_sources(search, SOURCE_SPECS)
        vbf = resolve_sources(search, (VBF_PROFILE_SPEC,))["vbf_profiles"]
    except DocumentExtractionError as exc:
        print(f"\n{exc}\n")
        return 2

    print("\nInputs:")
    for key in ("national", "international", "benchmarks"):
        print(f"  {key:14} {sources[key].path.name}  [{sources[key].sheet}]")
    print(f"  {'vbf squad':14} {vbf.path.name}  [{vbf.sheet}]")

    roster = load_squad(read_sheet(vbf))
    if not len(roster):
        print(
            f"\n{vbf.path.name} lists no athletes with an AAI id, so there is no "
            "squad to report on. Regenerate it with build_vbf_profile.py.\n"
        )
        return 2

    store = ClarificationStore(settings.paths.state_dir / _ANSWERS_FILENAME)
    provider = DeferredProvider() if args.no_interactive else InteractiveConsoleProvider()

    pipeline = ReportPipeline(
        settings,
        roster=roster,
        benchmarks=load_benchmark_rows(
            read_sheet(sources["benchmarks"]), tail=args.tail_model
        ),
        national=read_sheet(sources["national"]),
        international=read_sheet(sources["international"]),
        clarifications=ClarificationService(store, provider),
        today=date.fromisoformat(args.as_of) if args.as_of else date.today(),
        min_score=args.min_score,
        excluded_names=load_excluded_names(
            settings.paths.project_root / EXCLUDED_NAMES_FILE
        ),
        confirmed_aliases=load_confirmed_aliases(
            settings.paths.project_root / CONFIRMED_ALIASES_FILE
        ),
        dry_run=args.dry_run,
        keep_html=args.keep_html,
        detailed=args.detailed,
    )

    if args.status:
        _print_status(pipeline, settings, len(roster))
        return 0

    if not args.watch:
        succeeded, failed = _run_once(pipeline, args.files)
        if not succeeded and not failed:
            print(
                f"\nNothing waiting in {settings.paths.generate_report_dir}.\n"
                "Drop a competition result PDF in there and run again.\n"
            )
            return 0
        print(f"{_RULE}\n  {succeeded} report(s) written, {failed} failed\n{_RULE}\n")
        return 1 if failed else 0

    print(
        f"\nWatching {settings.paths.generate_report_dir}\n"
        f"  polling every {_POLL_SECONDS:.0f}s - press Ctrl+C to stop.\n"
    )
    total_ok = total_failed = 0
    try:
        while True:
            succeeded, failed = _run_once(pipeline, args.files)
            total_ok += succeeded
            total_failed += failed
            time.sleep(_POLL_SECONDS)
    except KeyboardInterrupt:
        print(
            f"\n\nStopped watching. {total_ok} report(s) written, "
            f"{total_failed} failed this session.\n"
        )
        return 1 if total_failed else 0


if __name__ == "__main__":
    sys.exit(main())
