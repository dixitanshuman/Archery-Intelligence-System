"""Reading the competition PDF, without disturbing anything else.

The extraction engine is reused whole - the same loaders, the same OCR fallback,
the same ``ArcheryResultsExtractor``. What is deliberately *not* reused is the
rest of ``processors``: no ledger entry, no individual workbook, and above all no
append to the master.

That last point is the important one. ``main.py`` owns ``Master_Results.xlsx``,
and the report generator is a reader of it. Appending here would give the master
two writers with different duplicate rules, and on the current data it would
immediately go wrong: the competition sitting in ``Generate Report`` has already
been extracted by ``main.py``, so appending would add 836 rows that are already
there and corrupt every average computed from them afterwards.

The extracted records are converted into the **same row shape the master uses**,
which is what lets ``analysis.merge.merge_qualifications`` process them. Doing it
that way rather than reading the records directly means the current score is
computed by exactly the same code as every historical score: rounds averaged the
same way, duplicate rows collapsed the same way, implausible scores dropped the
same way. A separate code path here would eventually disagree with the history it
is being compared against, and the disagreement would look like a performance
change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from config import ExtractionConfig
from core.errors import ExtractionError
from core.models import ExtractionResult, ExtractionStatus
from extractors.archery.extractor import COLUMNS, DOCUMENT_COLUMNS, RECORD_TYPE
from extractors.extractor import SchemaDrivenExtractor, select_extractor
from extractors.loaders.reader import read_document
from extractors.schema import SCHEMA
from utils.helpers import sha256_file
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["CompetitionDocument", "read_competition"]


@dataclass(slots=True)
class CompetitionDocument:
    """One competition PDF, read into master-shaped rows."""

    path: Path
    display_name: str
    sha256: str
    page_count: int
    #: Rows keyed exactly like ``Master_Results.xlsx``, ready for the merge.
    rows: list[dict[str, Any]] = field(default_factory=list)
    #: Competition metadata as the document header reported it.
    competition_name: str = ""
    competition_date: str = ""
    venue: str = ""
    #: Non-blocking problems worth printing in the report's appendix.
    warnings: list[str] = field(default_factory=list)

    @property
    def row_count(self) -> int:
        return len(self.rows)


def read_competition(
    path: Path,
    config: ExtractionConfig,
    *,
    answers: Mapping[str, str] | None = None,
) -> CompetitionDocument:
    """Extract *path* into master-shaped rows.

    *answers* are the operator's stored clarification answers. A document that
    needed one to be ingested needs the same one to be read again here.

    Raises:
        UnreadableDocumentError: The PDF has no usable text and OCR also failed.
        ExtractionError: The document was read but yielded no athlete results, or
            extraction reported an ambiguity that needs an operator decision.
            Both are reported rather than silently producing an empty report.
    """
    document = read_document(path, config)
    try:
        extractor = select_extractor(document, fallback=SchemaDrivenExtractor(SCHEMA))
        result = extractor.extract(document, config=config, answers=dict(answers or {}))
        page_count = document.page_count
    finally:
        # Windows will not move a file that is still open, and the caller
        # archives this PDF immediately afterwards.
        document.close()

    _reject_non_success(path, result)

    competition = CompetitionDocument(
        path=path,
        display_name=path.name,
        sha256=sha256_file(path),
        page_count=page_count,
        competition_name=_document_value(result, "Comp_Name"),
        competition_date=_document_value(result, "Comp_Date"),
        venue=_document_value(result, "Venue"),
    )
    competition.rows = _to_master_rows(result, competition)
    competition.warnings = _collect_warnings(result)

    logger.info(
        "Read %s: %d result row(s) across %d page(s)",
        path.name,
        competition.row_count,
        page_count,
        extra={"event": "report.extracted", "rows": competition.row_count},
    )
    return competition


def _reject_non_success(path: Path, result: ExtractionResult) -> None:
    """Turn a non-success extraction into a message a human can act on."""
    if result.status is ExtractionStatus.SUCCESS:
        return

    if result.status is ExtractionStatus.NEEDS_CLARIFICATION:
        questions = "; ".join(c.question for c in result.clarifications[:3])
        raise ExtractionError(
            f"{path.name} could not be read without an operator decision. The "
            f"extraction engine asked: {questions}. Run "
            f'`python main.py --interactive --file "{path.stem[:40]}"` to answer '
            "these once - the answers are stored and this report will then "
            "generate unattended."
        )

    if result.status is ExtractionStatus.EMPTY:
        raise ExtractionError(
            f"{path.name} was read successfully ({result.page_count} pages) but "
            "holds no athlete result rows. Documents containing only entry lists, "
            "elimination brackets or podium tables produce no qualification "
            "scores, and there is nothing to report on. Check that this is the "
            "qualification results document."
        )

    raise ExtractionError(
        f"{path.name} could not be extracted ({result.status.value}): "
        f"{result.message or 'no further detail'}"
    )


def _document_value(result: ExtractionResult, name: str) -> str:
    field_value = result.document_fields.get(name)
    if field_value is None or field_value.is_missing:
        return ""
    return str(field_value.value).strip()


def _to_master_rows(
    result: ExtractionResult, competition: CompetitionDocument
) -> list[dict[str, Any]]:
    """Flatten records into rows shaped like ``Master_Results.xlsx``.

    Document-level fields are merged onto every record, which is exactly what
    ``processors.excel_writer.build_master_rows`` does when writing the master -
    so a row produced here is indistinguishable from one read back out of it.
    """
    rows: list[dict[str, Any]] = []
    for record in result.records_of_type(RECORD_TYPE):
        row: dict[str, Any] = {
            # The merge filters marker rows on this column, so it has to be
            # present and has to name a real result.
            "record_type": RECORD_TYPE,
            "record_index": record.index,
            "source_file": competition.display_name,
            "source_sha256": competition.sha256,
            "min_confidence": record.min_confidence,
        }
        for column in COLUMNS:
            if column in DOCUMENT_COLUMNS:
                row[column] = getattr(
                    competition,
                    {
                        "Comp_Name": "competition_name",
                        "Comp_Date": "competition_date",
                        "Venue": "venue",
                    }[column],
                )
            else:
                row[column] = record.value(column)
        rows.append(row)
    return rows


def _collect_warnings(result: ExtractionResult) -> list[str]:
    """Extraction issues worth showing, most serious first, deduplicated."""
    seen: dict[str, None] = {}
    for issue in sorted(result.issues, key=lambda i: not i.is_blocking):
        seen.setdefault(issue.describe(), None)
    for record in result.records:
        for warning in record.warnings:
            seen.setdefault(warning, None)
    return list(seen)
