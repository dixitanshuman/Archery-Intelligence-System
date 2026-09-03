"""Command-line entry point.

    python main.py                    process everything in Results/Incomplete
    python main.py --dry-run          report what would happen, write nothing
    python main.py --interactive      answer clarification questions as they arise
    python main.py --file "part of a name"   process matching documents only
    python main.py --status           show what is waiting, with no processing

Kept deliberately thin: parse arguments, build settings, run the pipeline, print
a summary. All orchestration lives in :class:`processors.pipeline.Pipeline`.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace

from config import Settings
from core.models import ProcessingOutcome, RunSummary
from processors.pipeline import Pipeline
from utils.logger import get_logger, setup_logging

logger = get_logger("main")

_RULE = "=" * 72


def build_parser() -> argparse.ArgumentParser:
    """Define the command-line interface."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Extract structured data from documents in Results/Incomplete.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Files are moved to Results/Complete only on unambiguous success.\n"
            "Anything needing a decision stays put and is listed at the end."
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would happen without writing workbooks or moving files",
    )
    parser.add_argument(
        "--no-interactive",
        dest="no_interactive",
        action="store_true",
        help="record clarification questions to the answers file instead of asking",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="process every waiting file without prompting for a count",
    )
    parser.add_argument(
        "--file",
        dest="files",
        action="append",
        default=[],
        metavar="NAME",
        help="process only documents matching NAME (repeatable, substring match)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        metavar="N",
        help="process N documents, drawn at random from those waiting",
    )
    parser.add_argument(
        "--in-order",
        dest="in_order",
        action="store_true",
        help="take the first N in name order instead of sampling at random",
    )
    parser.add_argument(
        "--reprocess",
        action="store_true",
        help="process documents even if the ledger says they are already done",
    )
    parser.add_argument(
        "--no-move",
        action="store_true",
        help="leave successful documents in Incomplete (useful while iterating)",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="show pending work and outstanding questions, then exit",
    )
    parser.add_argument(
        "--confidence",
        type=float,
        metavar="X",
        help="override the confidence threshold for this run (0.0-1.0)",
    )
    parser.add_argument(
        "--no-eliminations",
        action="store_true",
        help=(
            "read only the qualification tables, skipping the elimination "
            "brackets (a diagnostic; documents skipped this way are picked up "
            "again by a later run)"
        ),
    )
    parser.add_argument(
        "--no-top-up",
        action="store_true",
        help=(
            "skip documents already processed instead of re-opening them for "
            "their elimination brackets"
        ),
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="debug-level console output"
    )
    return parser


def apply_arguments(settings: Settings, args: argparse.Namespace) -> Settings:
    """Fold command-line overrides into *settings*."""
    extraction = replace(
        settings.extraction,
        # Questions are asked in the terminal by default; --no-interactive
        # falls back to recording them in the answers file for a later pass.
        interactive=not args.no_interactive,
        confidence_threshold=(
            args.confidence
            if args.confidence is not None
            else settings.extraction.confidence_threshold
        ),
    )
    behaviour = replace(
        settings.behaviour,
        dry_run=args.dry_run or settings.behaviour.dry_run,
        skip_duplicates=not args.reprocess and settings.behaviour.skip_duplicates,
        move_on_success=not args.no_move and settings.behaviour.move_on_success,
        extract_eliminations=not args.no_eliminations
        and settings.behaviour.extract_eliminations,
        top_up_eliminations=not args.no_top_up
        and settings.behaviour.top_up_eliminations,
    )
    return replace(settings, extraction=extraction, behaviour=behaviour)


def ask_how_many(available: int) -> int | None:
    """Ask how many of the waiting files to process.

    Returns the requested count, or ``None`` for all of them.

    Deliberately does *not* gate on ``sys.stdin.isatty()``. PyCharm's run
    console is not a TTY unless "Emulate terminal in output console" is
    enabled, so an isatty check silently skips the question in the very place
    it is most often used. A stdin that genuinely cannot be read raises
    ``EOFError`` on the first attempt, which is handled the same way - process
    everything - keeping the pipeline safe to run unattended.
    """
    if available == 0:
        return None

    print(f"\n{available} file(s) waiting in Results/Incomplete.")
    while True:
        try:
            reply = input(
                "How many files do you want to process? "
                "[number, or Enter for all]: "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print("  (no input available - processing all)")
            return None

        if not reply or reply.lower() == "all":
            return None
        if reply.isdigit() and int(reply) > 0:
            return min(int(reply), available)
        print("  Please enter a positive whole number, or press Enter for all.")


def print_status(pipeline: Pipeline) -> None:
    """Report what is waiting, without processing anything."""
    files = pipeline.discover()
    store = pipeline.clarification_store

    print(f"\n{_RULE}")
    print("STATUS")
    print(_RULE)
    print(f"  schema              : {pipeline.schema.name} v{pipeline.schema.version}")
    if not pipeline.schema.is_configured():
        print("                        (no fields defined yet - nothing will be extracted)")
    print(f"  waiting in Incomplete: {len(files)}")
    print(f"  processed previously : {len(pipeline.ledger)}")
    pending = store.pending_count()
    print(f"  questions unanswered : {pending}")
    if pending:
        # The store keeps a question until answered, whether or not the problem
        # behind it still exists, so this is a running total and not a report
        # on the last run. The date says which.
        last = store.pending_last_asked()
        if last:
            print(f"  newest of them asked : {last}  (older ones may already "
                  f"be fixed)")
        print(f"  answer them in       : {store.path}")
    print(_RULE + "\n")


def print_summary(summary: RunSummary, pipeline: Pipeline) -> None:
    """Print the end-of-run report."""
    print(f"\n{_RULE}")
    print(f"RUN SUMMARY  ({summary.run_id})")
    print(_RULE)
    print(f"  documents processed : {summary.total}")
    print(f"  succeeded           : {summary.succeeded}")
    print(f"  needing attention   : {summary.failed}")
    print(f"  elapsed             : {summary.duration_seconds:.1f}s")

    qualification = sum(r.record_count for r in summary.reports if r.succeeded)
    eliminations = sum(r.elimination_count for r in summary.reports if r.succeeded)
    topped_up = sum(1 for r in summary.reports if r.succeeded and r.eliminations_only)
    print(f"\n  qualification rows  : {qualification}")
    print(f"  elimination matches : {eliminations}")
    if topped_up:
        print(f"  topped up (brackets only): {topped_up} document(s)")
    written = sum(1 for r in summary.reports if r.elimination_excel_path)
    if written:
        print(f"  per-competition elimination workbooks: {written}")

    if counts := summary.counts_by_outcome():
        print("\n  by outcome:")
        for outcome, count in counts.items():
            print(f"    {outcome:<22} {count}")

    attention = [r for r in summary.reports if not r.succeeded]
    if attention:
        print(f"\n  left in Incomplete ({len(attention)}):")
        for report in attention[:20]:
            print(f"    [{report.outcome.value}] {report.source_name}")
            if report.message:
                print(f"        {report.message[:150]}")
        if len(attention) > 20:
            print(f"    ... and {len(attention) - 20} more (see the log)")

    if pending := pipeline.clarification_store.pending_count():
        print(f"\n  {pending} question(s) awaiting an answer.")
        print(f"  Fill in the 'answer' fields in:\n    {pipeline.clarification_store.path}")
        print("  then run again - answered documents will complete automatically.")

    if any(
        r.outcome is ProcessingOutcome.NEEDS_CONFIGURATION for r in summary.reports
    ):
        print("\n  No extraction schema is defined yet.")
        print("  Add field definitions to extractors/schema.py to switch extraction on.")

    if summary.aborted:
        print(f"\n  RUN ABORTED: {summary.abort_reason}")

    print(_RULE + "\n")


def main(argv: list[str] | None = None) -> int:
    """Run the framework. Returns the process exit code."""
    args = build_parser().parse_args(argv)

    settings = apply_arguments(Settings.from_env(), args)
    run_id = setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    try:
        pipeline = Pipeline(settings, run_id=run_id)
    except Exception as exc:
        logger.exception("Could not start")
        print(f"\nStartup failed: {type(exc).__name__}: {exc}\n", file=sys.stderr)
        return 2

    if args.status:
        print_status(pipeline)
        return 0

    limit = args.limit
    if limit is None and not args.all:
        limit = ask_how_many(len(pipeline.discover(only=args.files)))

    try:
        summary = pipeline.run(
            only=args.files, limit=limit, random_sample=not args.in_order
        )
    except KeyboardInterrupt:
        logger.warning("Interrupted by the operator")
        print("\nInterrupted. Completed documents are already recorded.\n")
        return 130

    print_summary(summary, pipeline)
    return summary.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
