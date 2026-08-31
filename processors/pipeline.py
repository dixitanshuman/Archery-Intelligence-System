"""Batch orchestration and the composition root.

:class:`Pipeline` owns the run: it discovers work, builds the collaborators once,
processes each document, and produces a :class:`RunSummary`.

This is the only module that knows how the pieces fit together. Every component
it builds receives its dependencies through its constructor, so each can be
tested in isolation with fakes, and swapping the master writer for a database
writer means changing one line here.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Sequence

from config import Settings
from core.models import ProcessingOutcome, ProcessingReport, RunSummary
from extractors.extractor import SchemaDrivenExtractor
from extractors.schema import SCHEMA, DocumentSchema
from processors.clarification import (
    ClarificationService,
    ClarificationStore,
    DeferredProvider,
    InteractiveConsoleProvider,
)
from extractors.archery.elimination.extractor import EliminationExtractor
from extractors.archery.competition import (
    COMPETITION_COLUMNS,
    COMPETITION_RECORD_TYPE,
)
from extractors.archery.elimination.records import (
    MATCH_RECORD_TYPE,
    PLACING_COLUMNS,
    PLACING_RECORD_TYPE,
    SPECIFIED_COLUMNS,
)
from processors.excel_writer import IndividualExcelWriter, MasterExcelWriter
from processors.file_processor import FileProcessor
from processors.ledger import ProcessingLedger
from processors.mover import FileMover
from processors.scanner import scan_directory
from utils.helpers import Timer
from utils.logger import get_logger, log_event
from utils.paths import strip_long_path

logger = get_logger(__name__)

__all__ = ["Pipeline"]

_LEDGER_FILENAME = "processing_ledger.jsonl"
_ANSWERS_FILENAME = "clarification_answers.json"


class Pipeline:
    """Processes every waiting document and summarises the run."""

    def __init__(
        self,
        settings: Settings,
        *,
        run_id: str,
        schema: DocumentSchema | None = None,
    ) -> None:
        settings.validate()
        self._settings = settings
        self._run_id = run_id
        self._schema = schema if schema is not None else SCHEMA
        self._schema.validate()

        settings.paths.ensure_directories()

        self._ledger = ProcessingLedger(settings.paths.state_dir / _LEDGER_FILENAME)
        self._store = ClarificationStore(settings.paths.state_dir / _ANSWERS_FILENAME)
        provider = (
            InteractiveConsoleProvider()
            if settings.extraction.interactive
            else DeferredProvider()
        )
        self._clarifications = ClarificationService(self._store, provider)

        self._processor = FileProcessor(
            settings,
            schema=self._schema,
            # Built here, not looked up: the schema-driven extractor is
            # parameterised by the schema this run was given.
            extractor=SchemaDrivenExtractor(self._schema),
            ledger=self._ledger,
            clarifications=self._clarifications,
            individual_writer=IndividualExcelWriter(settings.excel),
            master_writer=MasterExcelWriter(settings.excel, settings.paths.master_excel_path),
            # Match-play data goes to its own workbook, one sheet per shape:
            # the matches, and the final placings the brackets print beside
            # them. Both writers share a file and take its lock in turn.
            elimination_writers=(
                (
                    MATCH_RECORD_TYPE,
                    SPECIFIED_COLUMNS,
                    MasterExcelWriter(
                        settings.excel,
                        settings.paths.elimination_master_excel_path,
                        settings.excel.elimination_sheet_name,
                    ),
                ),
                (
                    PLACING_RECORD_TYPE,
                    PLACING_COLUMNS,
                    MasterExcelWriter(
                        settings.excel,
                        settings.paths.elimination_master_excel_path,
                        settings.excel.elimination_ranks_sheet_name,
                    ),
                ),
                # One row per competition, in its own workbook: what it was
                # called, when, where, and what kind of event it was.
                (
                    COMPETITION_RECORD_TYPE,
                    COMPETITION_COLUMNS,
                    MasterExcelWriter(
                        settings.excel,
                        settings.paths.competition_master_excel_path,
                        settings.excel.competition_sheet_name,
                    ),
                ),
            ),
            elimination_extractor=EliminationExtractor(
                snapshot_dir=settings.paths.state_dir,
                # A bracket name the document itself cannot identify is
                # looked up here. Read on first use, so a run of documents
                # without brackets never opens it.
                roster_path=settings.paths.player_profile_path,
                # And a name no rule can settle - two archers called Khushi
                # Kumari in one event - takes the identification an operator
                # recorded here.
                decisions_path=settings.paths.elimination_id_decisions_path,
            ),
            mover=FileMover(
                settings.paths.complete_dir, dry_run=settings.behaviour.dry_run
            ),
            run_id=run_id,
        )

    # -- run ---------------------------------------------------------------

    def discover(
        self,
        *,
        only: Sequence[str] = (),
        limit: int | None = None,
        random_sample: bool = False,
    ) -> list[Path]:
        """Return the documents this run will process.

        Args:
            only: Process just these filenames (exact or case-insensitive
                substring match). Invaluable when iterating on a schema against
                one awkward document.
            limit: Cap the number of documents.
            random_sample: Draw the capped selection at random rather than
                taking the first *limit* in name order. Sampling gives a run of
                three files a fair chance of covering different layouts, where
                taking the first three repeatedly exercises the same ones.
        """
        files = scan_directory(
            self._settings.paths.incomplete_dir,
            self._settings.extraction,
            sort=self._settings.behaviour.sort_files,
        )

        if only:
            wanted = [term.casefold() for term in only]
            files = [
                path
                for path in files
                if any(term == path.name.casefold() or term in path.name.casefold()
                       for term in wanted)
            ]

        if limit is None or limit >= len(files):
            return files

        if random_sample:
            # Sorted afterwards so the log reads in a predictable order even
            # though the selection itself was random.
            return sorted(random.sample(files, limit), key=lambda p: p.name.casefold())
        return files[:limit]

    def run(
        self,
        *,
        only: Sequence[str] = (),
        limit: int | None = None,
        random_sample: bool = False,
    ) -> RunSummary:
        """Process every discovered document and return the run summary."""
        summary = RunSummary(run_id=self._run_id)
        files = self.discover(only=only, limit=limit, random_sample=random_sample)

        self._log_start(files)
        if not files:
            return summary

        consecutive_errors = 0
        with Timer() as timer:
            for position, path in enumerate(files, start=1):
                logger.info(
                    "[%d/%d] %s", position, len(files), path.name,
                    extra={"event": "document.start", "position": position},
                )

                report = self._processor.process(path)
                summary.add(report)
                self._log_report(report)

                consecutive_errors = (
                    consecutive_errors + 1
                    if report.outcome is ProcessingOutcome.ERROR
                    else 0
                )

                if not self._settings.behaviour.continue_on_error and not report.succeeded:
                    summary.aborted = True
                    summary.abort_reason = f"stopped at {path.name} (continue_on_error is off)"
                    break

                if consecutive_errors >= self._settings.behaviour.consecutive_error_limit:
                    summary.aborted = True
                    summary.abort_reason = (
                        f"{consecutive_errors} consecutive unexpected errors - this "
                        "looks systemic rather than document-specific"
                    )
                    logger.error(summary.abort_reason)
                    break

        summary.duration_seconds = timer.seconds
        self._store.save()
        self._log_finish(summary)
        return summary

    # -- logging -----------------------------------------------------------

    def _log_start(self, files: Sequence[Path]) -> None:
        mode = []
        if self._settings.behaviour.dry_run:
            mode.append("DRY RUN")
        if self._settings.extraction.interactive:
            mode.append("interactive")
        if not self._schema.is_configured():
            mode.append("no schema configured")

        for path in files:
            logger.debug("selected: %s", path.name)

        logger.info(
            "Run %s starting: %d file(s) in %s%s",
            self._run_id,
            len(files),
            strip_long_path(self._settings.paths.incomplete_dir).name,
            f" [{', '.join(mode)}]" if mode else "",
            extra={
                "event": "run.start",
                "file_count": len(files),
                "schema_version": self._schema.version,
                "dry_run": self._settings.behaviour.dry_run,
            },
        )

        if not files:
            logger.info("Nothing to do - no supported files found.")

    @staticmethod
    def _log_report(report: ProcessingReport) -> None:
        level = "info" if report.succeeded else "warning"
        getattr(logger, level)("  -> %s", report.summary_line())

    def _log_finish(self, summary: RunSummary) -> None:
        log_event(
            logger,
            "run.finish",
            message=(
                f"Run {self._run_id} finished: {summary.succeeded}/{summary.total} "
                f"succeeded in {summary.duration_seconds:.1f}s"
            ),
            **summary.counts_by_outcome(),
            total=summary.total,
            duration_seconds=round(summary.duration_seconds, 2),
            pending_clarifications=self._store.pending_count(),
        )

    # -- accessors for the CLI --------------------------------------------

    @property
    def clarification_store(self) -> ClarificationStore:
        return self._store

    @property
    def ledger(self) -> ProcessingLedger:
        return self._ledger

    @property
    def schema(self) -> DocumentSchema:
        return self._schema
