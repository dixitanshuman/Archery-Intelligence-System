"""The per-document pipeline.

One method, :meth:`FileProcessor.process`, takes a path and returns a
:class:`ProcessingReport`. It never raises: every outcome, including an
unexpected crash, comes back as a report. That is what guarantees one bad
document cannot end a run.

The stage order matters and is deliberate::

    hash -> duplicate check -> load -> extract qualification -> clarify
         -> validate -> extract eliminations -> clarify
         -> write individual -> append masters -> move -> record in ledger

The document is moved **last**, and only after every workbook is safely
written. The reverse order risks a moved file with no data. This order risks
the opposite - data written but the file left in ``Incomplete`` - which the
ledger's content hash makes harmless, because the next run recognises the
document and skips it rather than duplicating its rows.

**Both phases must succeed before the file moves.** A document whose brackets
cannot be read stays in ``Incomplete`` with a message naming the page, exactly
as one whose qualification tables cannot be read does. Half a document is not a
processed document.

**A document already processed for qualification is topped up, not redone.**
The corpus was extracted before this phase existed and its master workbook has
had manual identity corrections applied since. Re-extracting would duplicate
every qualification row and bury that work, so such a document is re-opened for
its brackets alone and only the elimination master is written.
"""

from __future__ import annotations

import traceback
from pathlib import Path
from typing import Sequence

from config import Settings
from core.errors import (
    DocumentExtractionError,
    DocumentLoadError,
    FileMoveError,
    OutputWriteError,
    SchemaNotConfiguredError,
    UnreadableDocumentError,
    UnsupportedDocumentError,
)
from core.models import (
    ClarificationRequest,
    ExtractionResult,
    ExtractionStatus,
    ProcessingOutcome,
    ProcessingReport,
)
from extractors.archery.competition import (
    COMPETITION_RECORD_TYPE,
    build_competition_record,
)
from extractors.archery.document_header import parse_document_header
from extractors.archery.elimination.extractor import (
    EliminationExtractor,
    EliminationOutcome,
)
from extractors.archery.elimination.records import (
    MATCH_RECORD_TYPE,
    PLACING_RECORD_TYPE,
)
from extractors.archery.extractor import RECORD_TYPE as QUALIFICATION_RECORD_TYPE
from extractors.extractor import BaseExtractor, select_extractor
from extractors.loaders.base import LoadedDocument
from extractors.loaders.reader import read_document
from extractors.schema import DocumentSchema
from extractors.validators import ValidationEngine
from processors.clarification import ClarificationService
from processors.excel_writer import (
    IndividualExcelWriter,
    MasterExcelWriter,
    build_master_rows,
)
from processors.ledger import LedgerEntry, ProcessingLedger
from processors.mover import FileMover
from utils.helpers import Timer, sha256_file
from utils.logger import get_logger, log_event, processing_file

logger = get_logger(__name__)

__all__ = ["FileProcessor"]

#: Record types that belong to the elimination phase rather than to the
#: qualification tables, and so are counted and written separately.
_ELIMINATION_TYPES = frozenset(
    {MATCH_RECORD_TYPE, PLACING_RECORD_TYPE, COMPETITION_RECORD_TYPE}
)

#: Extraction statuses that map onto a processing outcome without further work.
_STATUS_OUTCOMES = {
    ExtractionStatus.NEEDS_CLARIFICATION: ProcessingOutcome.NEEDS_CLARIFICATION,
    ExtractionStatus.NEEDS_CONFIGURATION: ProcessingOutcome.NEEDS_CONFIGURATION,
    ExtractionStatus.UNREADABLE: ProcessingOutcome.UNREADABLE,
    ExtractionStatus.FAILED: ProcessingOutcome.EXTRACTION_FAILED,
    ExtractionStatus.EMPTY: ProcessingOutcome.EXTRACTION_FAILED,
}


class FileProcessor:
    """Runs one document through the full pipeline."""

    def __init__(
        self,
        settings: Settings,
        *,
        schema: DocumentSchema,
        extractor: BaseExtractor,
        ledger: ProcessingLedger,
        clarifications: ClarificationService,
        individual_writer: IndividualExcelWriter,
        master_writer: MasterExcelWriter,
        mover: FileMover,
        run_id: str,
        elimination_writers: Sequence[tuple[str, Sequence[str], MasterExcelWriter]] = (),
        elimination_extractor: EliminationExtractor | None = None,
    ) -> None:
        self._settings = settings
        self._schema = schema
        self._extractor = extractor
        self._ledger = ledger
        self._clarifications = clarifications
        self._individual_writer = individual_writer
        self._master_writer = master_writer
        self._mover = mover
        self._run_id = run_id
        self._validator = ValidationEngine(schema)
        self._elimination_writers = tuple(elimination_writers)
        self._eliminations = elimination_extractor or EliminationExtractor(
            snapshot_dir=settings.paths.state_dir
        )

    def process(self, path: Path) -> ProcessingReport:
        """Process one document and report what happened.

        Never raises. Unexpected exceptions become an ``ERROR`` report carrying
        the traceback, so the batch continues and the failure is still fully
        diagnosable from the log.
        """
        with processing_file(path.name), Timer() as timer:
            try:
                report = self._process(path)
            except DocumentExtractionError as exc:
                report = self._expected_failure(path, exc)
            except Exception as exc:  # noqa: BLE001 - the containment boundary
                logger.exception("Unexpected error processing %s", path.name)
                report = ProcessingReport(
                    source_path=path,
                    source_name=path.name,
                    outcome=ProcessingOutcome.ERROR,
                    message=f"{type(exc).__name__}: {exc}",
                    error_type=type(exc).__name__,
                    traceback=traceback.format_exc(),
                )

        report.duration_seconds = timer.seconds
        self._record(report)
        return report

    # -- stages ------------------------------------------------------------

    def _process(self, path: Path) -> ProcessingReport:
        """The happy path, with each stage able to return early."""
        sha256 = sha256_file(path)
        report = ProcessingReport(
            source_path=path,
            source_name=path.name,
            outcome=ProcessingOutcome.ERROR,
            source_sha256=sha256,
        )

        if duplicate := self._check_duplicate(report):
            return duplicate

        with self._load(path) as document:
            report.page_count = document.page_count
            result = self._extract(document)

            # A top-up ran the questions below in the pass that wrote the
            # qualification rows, and none of them is in question now: the
            # document is being re-opened for its brackets, and it is here
            # because those exist.
            approved_empty = report.eliminations_only
            done: EliminationOutcome | None = None

            if result.status is ExtractionStatus.EMPTY and not approved_empty:
                # A document with no result tables is not necessarily empty:
                # several in this corpus are brackets from cover to cover. Read
                # those before asking whether it holds anything, or the
                # operator is asked to approve discarding a hundred matches.
                done = self._extract_eliminations(document, result, report)
                if done is None:
                    return report
                if done.match_count:
                    approved_empty = True  # not empty at all
                elif not self._approve_empty(document, result, report):
                    return report
                else:
                    approved_empty = True

            elif result.status is not ExtractionStatus.SUCCESS and not (
                report.eliminations_only
            ):
                return self._non_success(report, result)

            # Counted over the records that go to the qualification master, so
            # a document read for its brackets alone does not appear to have
            # produced hundreds of qualification rows.
            report.record_count = sum(
                1
                for record in result.records
                if record.record_type not in _ELIMINATION_TYPES
            )
            report.min_confidence = result.min_confidence

            # An approved empty document has nothing to validate. Running the
            # rules anyway would fail it on "expected at least 1 record" - the
            # very condition the operator has just accepted.
            if not approved_empty:
                result.issues.extend(
                    self._validator.validate(
                        result, known_document_hashes=self._ledger.successful_hashes()
                    )
                )
                report.issues = list(result.issues)

                if blocking := result.blocking_issues:
                    report.outcome = ProcessingOutcome.VALIDATION_FAILED
                    report.message = (
                        f"{len(blocking)} blocking validation issue(s): "
                        f"{blocking[0].describe()}"
                    )
                    return report

            # Brackets are read after the qualification rules have run, so the
            # rules see exactly the records they were written for and the two
            # phases cannot fail each other's validation. A document whose
            # brackets were already read above is not read twice.
            if done is None and self._extract_eliminations(document, result, report) is None:
                return report

            self._write_outputs(report, result)

        # The document handle is closed before the file is moved: Windows will
        # not rename a file that is still open.
        self._move(report)
        report.outcome = ProcessingOutcome.SUCCESS
        report.message = self._success_message(report)
        return report

    # -- the elimination phase ---------------------------------------------

    def _extract_eliminations(
        self,
        document: LoadedDocument,
        result: ExtractionResult,
        report: ProcessingReport,
    ) -> EliminationOutcome | None:
        """Read the brackets and fold them into *result*.

        Returns ``None`` when the document cannot be completed - which fills in
        *report* and leaves the source where it is, because a document is only
        finished when both of its halves have been read.
        """
        if not self._settings.behaviour.extract_eliminations:
            return EliminationOutcome()

        header, _ = parse_document_header(document)
        outcome = self._eliminations.extract(
            document,
            config=self._settings.extraction,
            header=header,
            qualification_records=list(result.records_of_type(QUALIFICATION_RECORD_TYPE)),
            answers=self._clarifications.known_answers(),
        )

        # Questions are offered to the service exactly as extraction's are, so
        # an interactive run can answer them now and a batch run records them.
        if outcome.clarifications:
            answers = self._clarifications.resolve(outcome.clarifications)
            if answers:
                merged = {**self._clarifications.known_answers(), **answers}
                outcome = self._eliminations.extract(
                    document,
                    config=self._settings.extraction,
                    header=header,
                    qualification_records=list(
                        result.records_of_type(QUALIFICATION_RECORD_TYPE)
                    ),
                    answers=merged,
                )

        result.issues.extend(outcome.issues)
        report.issues = list(result.issues)

        if outcome.clarifications:
            report.outcome = ProcessingOutcome.NEEDS_CLARIFICATION
            report.clarifications = list(outcome.clarifications)
            first = outcome.clarifications[0]
            extra = (
                f" (+{len(outcome.clarifications) - 1} more page(s))"
                if len(outcome.clarifications) > 1
                else ""
            )
            report.message = f"{first.question}{extra}"
            log_event(
                logger,
                "elimination.needs_clarification",
                message=report.message,
                pages=len(outcome.clarifications),
            )
            return None

        blocking = [issue for issue in outcome.issues if issue.is_blocking]
        if blocking:
            report.outcome = ProcessingOutcome.VALIDATION_FAILED
            report.message = f"elimination brackets: {blocking[0].message}"
            return None

        result.records.extend(outcome.records)
        self._summarise_competition(document, result, header, outcome)
        result.metadata["elimination_matches"] = outcome.match_count
        result.metadata["elimination_pages"] = (
            list(outcome.data.pages_read) if outcome.data else []
        )
        report.elimination_count = outcome.match_count
        logger.info(
            "%s: %s", document.display_name, outcome.summary(),
            extra={"event": "elimination.extracted"},
        )
        return outcome

    def _summarise_competition(
        self,
        document: LoadedDocument,
        result: ExtractionResult,
        header,
        outcome: EliminationOutcome,
    ) -> None:
        """Add the one-row summary of what this document was.

        Written after both phases, because the row counts what each of them
        found - which makes it a receipt as well as a description.
        """
        if header is None:
            return
        result.records.append(
            build_competition_record(
                header,
                qualification=list(
                    result.records_of_type(QUALIFICATION_RECORD_TYPE)
                ),
                eliminations=[
                    record
                    for record in outcome.records
                    if record.record_type == MATCH_RECORD_TYPE
                ],
                draw_sizes=outcome.draw_sizes,
                bracket_pages=len(outcome.data.pages_read) if outcome.data else 0,
                page_count=document.page_count,
                index=len(result.records),
            )
        )

    def _success_message(self, report: ProcessingReport) -> str:
        if report.eliminations_only:
            return (
                f"{report.elimination_count} elimination match(es) added; the "
                "qualification rows were already extracted by an earlier run"
            )
        message = f"{report.record_count} qualification record(s)"
        if report.elimination_count:
            message += f", {report.elimination_count} elimination match(es)"
        return message + " extracted"

    def _check_duplicate(self, report: ProcessingReport) -> ProcessingReport | None:
        """Short-circuit content already processed successfully."""
        if not self._settings.behaviour.skip_duplicates:
            return None
        if not self._ledger.has_succeeded(report.source_sha256):
            # A previous run wrote this document's workbooks but could not move
            # the source - typically because the PDF was open elsewhere. Its
            # rows are already in the master, so re-extracting would duplicate
            # them. Finish the job instead: just move the file.
            if self._ledger.outputs_written(report.source_sha256):
                return self._finish_interrupted(report)
            return None

        # Processed before, but before the elimination phase existed. Re-open it
        # for its brackets alone rather than skipping it: the match-play data is
        # missing and the qualification rows must not be written twice.
        if self._wants_top_up(report.source_sha256):
            report.eliminations_only = True
            return None

        previous = self._ledger.entries_for(report.source_sha256)
        original = next((e.source_name for e in previous if e.succeeded), "a previous run")
        report.outcome = ProcessingOutcome.DUPLICATE
        report.message = (
            f"identical content was already processed as {original!r}; skipped to "
            "avoid duplicate rows in the master workbook"
        )
        log_event(
            logger,
            "document.duplicate",
            message=report.message,
            sha256=report.source_sha256,
        )
        return report

    def _wants_top_up(self, sha256: str) -> bool:
        """Whether an already-processed document should be re-read for brackets."""
        behaviour = self._settings.behaviour
        if not behaviour.top_up_eliminations or not behaviour.extract_eliminations:
            return False
        return not self._ledger.eliminations_read(sha256)

    def _finish_interrupted(self, report: ProcessingReport) -> ProcessingReport:
        """Complete a document whose data was written but never moved."""
        previous = next(
            (e for e in self._ledger.entries_for(report.source_sha256) if e.individual_excel),
            None,
        )
        if previous is not None:
            report.record_count = previous.record_count
            report.individual_excel_path = Path(previous.individual_excel)  # type: ignore[arg-type]

        try:
            self._move(report)
        except FileMoveError as exc:
            report.outcome = ProcessingOutcome.ERROR
            report.message = str(exc)
            report.error_type = "FileMoveError"
            return report

        report.outcome = ProcessingOutcome.SUCCESS
        report.message = (
            "data was already extracted by an earlier run; the source file has now "
            "been moved to Complete"
        )
        log_event(logger, "document.move_completed", message=report.message)
        return report

    def _load(self, path: Path) -> LoadedDocument:
        """Open the document and confirm it actually yielded usable content.

        The readability guard and the OCR fallback live in
        :mod:`extractors.loaders.reader` rather than here, because the report
        generator needs exactly the same policy and a second copy of it would
        drift. See that module for why each half of the rule exists.
        """
        return read_document(path, self._settings.extraction)

    def _extract(self, document: LoadedDocument) -> ExtractionResult:
        """Run extraction, giving clarification answers a chance to resolve it.

        When extraction reports ambiguity, the service is consulted. If it
        produces answers - from the store, or interactively - extraction is run
        once more with them. A second round of questions is not re-asked in the
        same pass; it is recorded for the next run, so a pathological document
        cannot trap the operator in a question loop.
        """
        extractor = select_extractor(document, fallback=self._extractor)
        result = extractor.extract(
            document,
            config=self._settings.extraction,
            answers=self._clarifications.known_answers(),
        )

        if result.status is not ExtractionStatus.NEEDS_CLARIFICATION:
            return result

        answers = self._clarifications.resolve(result.clarifications)
        if not answers:
            return result

        logger.info(
            "Re-running extraction for %s with %d answer(s)",
            document.display_name,
            len(answers),
            extra={"event": "extraction.retry_with_answers"},
        )
        merged = {**self._clarifications.known_answers(), **answers}
        return extractor.extract(
            document, config=self._settings.extraction, answers=merged
        )

    def _approve_empty(
        self,
        document: LoadedDocument,
        result: ExtractionResult,
        report: ProcessingReport,
    ) -> bool:
        """Ask whether a document with no results should still be completed.

        Returns True when the operator approves, in which case the document is
        written (its competition metadata still reaches the master workbook) and
        moved. Otherwise *report* is filled in and the file stays put.

        The answer is keyed to the document's content, so a decision is made
        once rather than on every run.
        """
        request = ClarificationRequest(
            question=(
                f"No athlete results were found in {document.display_name!r} "
                f"({document.page_count} pages) - {result.message} "
                "Move it to Complete anyway?"
            ),
            field_name="move_without_results",
            context=result.message,
            options=("yes", "no"),
            source_file=document.display_name,
            source_sha256=document.sha256,
        )

        answer = self._clarifications.resolve([request]).get(request.key)
        if answer is not None and answer.strip().lower() in {"yes", "y", "true", "1"}:
            logger.info(
                "Operator approved completing %s with no results",
                document.display_name,
                extra={"event": "empty.approved"},
            )
            report.message = "no results found; completed with operator approval"
            return True

        report.outcome = ProcessingOutcome.NEEDS_CLARIFICATION
        report.clarifications = [request]
        report.message = (
            "no athlete results found; awaiting approval before moving to Complete"
            if answer is None
            else "no athlete results found; operator declined to move it"
        )
        log_event(
            logger,
            "empty.not_approved",
            message=report.message,
            answer=answer,
        )
        return False

    def _non_success(
        self, report: ProcessingReport, result: ExtractionResult
    ) -> ProcessingReport:
        """Translate a non-success extraction status into a report."""
        report.outcome = _STATUS_OUTCOMES.get(result.status, ProcessingOutcome.EXTRACTION_FAILED)
        report.record_count = result.record_count
        report.clarifications = list(result.clarifications)
        report.issues = list(result.issues)

        if result.clarifications:
            first = result.clarifications[0]
            extra = (
                f" (+{len(result.clarifications) - 1} more)"
                if len(result.clarifications) > 1
                else ""
            )
            report.message = f"{first.question}{extra}"
        else:
            report.message = result.message or result.status.value

        log_event(
            logger,
            f"extraction.{result.status.value}",
            message=report.message,
            outcome=report.outcome.value,
        )
        return report

    def _write_outputs(self, report: ProcessingReport, result: ExtractionResult) -> None:
        """Write the individual workbook, then append to each master.

        The qualification master and the elimination master are fed from the
        same result, filtered by record type. A document topped up for its
        brackets alone writes only the elimination master - its qualification
        rows are already there from the run that first processed it.
        """
        if self._settings.behaviour.dry_run:
            report.message = "dry run: no files written"
            logger.info(
                "[dry-run] would write %d record(s) and %d match(es)",
                result.record_count,
                report.elimination_count,
            )
            return

        # The per-document workbook is derived data and is rewritten whole, so
        # a top-up refreshes it too - it is the one place a reader can check a
        # document's qualification rows and its matches side by side. It is
        # only rewritten when this pass read the qualification tables cleanly,
        # so a run that could not cannot replace a good workbook with a thin
        # one.
        if not report.eliminations_only or result.status is ExtractionStatus.SUCCESS:
            output_path = self._individual_writer.output_path(
                self._settings.paths.individual_excel_dir,
                report.source_name,
                report.source_sha256,
            )
            report.individual_excel_path = self._individual_writer.write(
                result,
                output_path=output_path,
                source_name=report.source_name,
                source_sha256=report.source_sha256,
                run_id=self._run_id,
            )

        if not report.eliminations_only:
            # Re-extracting content the master already holds replaces those rows
            # rather than adding a second copy. Without this, --reprocess (which
            # switches the ledger's duplicate check off entirely) appends the
            # document's qualification rows again on every run.
            already_written = self._ledger.outputs_written(report.source_sha256)
            report.appended_rows = self._master_writer.append(
                build_master_rows(
                    result,
                    source_name=report.source_name,
                    source_sha256=report.source_sha256,
                    run_id=self._run_id,
                    config=self._settings.excel,
                    exclude_record_types=tuple(_ELIMINATION_TYPES),
                ),
                replace_source_sha256=(
                    report.source_sha256 if already_written else None
                ),
            )

        self._write_elimination_workbook(report, result)

        # Same rule as the qualification master: re-reading a document replaces
        # its rows rather than adding a second copy of them. Without this a
        # re-extraction would double every match, and the elimination master has
        # no natural key that would catch it.
        elimination_replace = (
            report.source_sha256
            if self._ledger.outputs_written(report.source_sha256)
            else None
        )
        for record_type, columns, writer in self._elimination_writers:
            report.appended_rows += writer.append(
                build_master_rows(
                    result,
                    source_name=report.source_name,
                    source_sha256=report.source_sha256,
                    run_id=self._run_id,
                    config=self._settings.excel,
                    record_types=(record_type,),
                    columns=columns,
                    # A document with no brackets should leave no trace in the
                    # elimination master; most documents in a mixed folder have
                    # none, and a placeholder row each would swamp it.
                    include_empty=False,
                ),
                replace_source_sha256=elimination_replace,
            )

    def _write_elimination_workbook(
        self, report: ProcessingReport, result: ExtractionResult
    ) -> None:
        """Write this competition's match play to a workbook of its own.

        The same rows are already in the per-document workbook beside the
        qualification ones, and in the elimination master beside every other
        competition's. This third copy exists because the question "how did
        this competition's brackets go" is asked on its own often enough to
        deserve a file that answers only that - one competition, its matches,
        its final placings, and the notes raised while reading them.

        Written only when there is match play to write, so the folder holds one
        file per competition that actually ran brackets rather than one per
        document processed.
        """
        elimination = [
            record for record in result.records if record.record_type in _ELIMINATION_TYPES
        ]
        if not elimination or not any(
            record.record_type == MATCH_RECORD_TYPE for record in elimination
        ):
            return

        only = ExtractionResult(
            status=result.status,
            document_fields=dict(result.document_fields),
            records=elimination,
            issues=[
                issue
                for issue in result.issues
                if issue.record_type in _ELIMINATION_TYPES or issue.record_type is None
            ],
            extractor_name="archery-eliminations",
            page_count=result.page_count,
            metadata=dict(result.metadata),
        )
        report.elimination_excel_path = self._individual_writer.write(
            only,
            output_path=self._individual_writer.output_path(
                self._settings.paths.individual_elimination_dir,
                report.source_name,
                report.source_sha256,
            ),
            source_name=report.source_name,
            source_sha256=report.source_sha256,
            run_id=self._run_id,
        )

    def _move(self, report: ProcessingReport) -> None:
        """Move the source into ``Complete``, if policy allows."""
        if not self._settings.behaviour.move_on_success:
            logger.debug("move_on_success is off; leaving %s in place", report.source_name)
            return
        report.moved_to = self._mover.move(report.source_path)

    # -- reporting ---------------------------------------------------------

    @staticmethod
    def _expected_failure(path: Path, exc: DocumentExtractionError) -> ProcessingReport:
        """Map a deliberate framework error onto its outcome."""
        outcome = {
            UnsupportedDocumentError: ProcessingOutcome.UNSUPPORTED,
            UnreadableDocumentError: ProcessingOutcome.UNREADABLE,
            DocumentLoadError: ProcessingOutcome.EXTRACTION_FAILED,
            SchemaNotConfiguredError: ProcessingOutcome.NEEDS_CONFIGURATION,
            OutputWriteError: ProcessingOutcome.ERROR,
            FileMoveError: ProcessingOutcome.ERROR,
        }.get(type(exc), ProcessingOutcome.EXTRACTION_FAILED)

        logger.warning(
            "%s: %s", type(exc).__name__, exc,
            extra={"event": "document.failed", "outcome": outcome.value},
        )
        return ProcessingReport(
            source_path=path,
            source_name=path.name,
            outcome=outcome,
            message=str(exc),
            error_type=type(exc).__name__,
        )

    def _record(self, report: ProcessingReport) -> None:
        """Log the outcome and append it to the ledger."""
        payload = report.to_dict()
        payload.pop("message", None)  # carried explicitly in the summary line
        log_event(logger, "document.processed", message=report.summary_line(), **payload)

        if self._settings.behaviour.dry_run:
            return

        self._ledger.record(
            LedgerEntry(
                sha256=report.source_sha256,
                source_name=report.source_name,
                outcome=report.outcome.value,
                run_id=self._run_id,
                record_count=report.record_count,
                individual_excel=str(report.individual_excel_path)
                if report.individual_excel_path
                else None,
                moved_to=str(report.moved_to) if report.moved_to else None,
                message=report.message,
                # Recorded only on success, so a document whose brackets raised
                # a question is offered again next run rather than being taken
                # as done.
                eliminations_read=report.succeeded
                and self._settings.behaviour.extract_eliminations,
                elimination_count=report.elimination_count,
            )
        )
