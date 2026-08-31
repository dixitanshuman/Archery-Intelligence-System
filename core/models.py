"""Core data model.

These types are the contract between the extraction engine and the processing
pipeline. The pipeline knows *only* these types - never a PDF, never a schema,
never a field name. That is what lets extraction evolve without the pipeline
changing.

Three design decisions are worth stating explicitly:

**A document yields many records, not one row.** An extraction produces
document-level fields (shared context) plus a list of records, each tagged with
a record type. A document that legitimately yields a single row is just the case
where ``len(records) == 1``. Flattening happens at the Excel boundary, where
document fields are merged onto every record row.

**Every value carries its provenance.** A bare value cannot support confidence
thresholds, ambiguity handling or auditing, so extractors return
:class:`FieldValue` - value plus confidence, reasoning, warnings and source
location. Cheap to construct, and it is what makes the ambiguity rules possible.

**Empty output is not success.** :class:`ExtractionStatus` distinguishes
"extracted nothing because the document was blank" from "extracted successfully".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from utils.helpers import sha256_text, utc_now

__all__ = [
    "Severity",
    "ExtractionStatus",
    "ProcessingOutcome",
    "FieldSource",
    "FieldValue",
    "ExtractedRecord",
    "ValidationIssue",
    "ClarificationRequest",
    "ExtractionResult",
    "ProcessingReport",
    "RunSummary",
]


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class Severity(str, Enum):
    """Severity of a validation issue.

    ``ERROR`` blocks a document from succeeding; ``WARNING`` is recorded and
    surfaced but does not block; ``INFO`` is purely informational.
    """

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ExtractionStatus(str, Enum):
    """Outcome reported by an extractor."""

    SUCCESS = "success"
    #: Extraction ran but one or more fields need an operator decision.
    NEEDS_CLARIFICATION = "needs_clarification"
    #: The document is readable but no schema has been configured yet.
    NEEDS_CONFIGURATION = "needs_configuration"
    #: Document could not be read at all (no text layer, encrypted, corrupt).
    UNREADABLE = "unreadable"
    #: Extraction raised.
    FAILED = "failed"
    #: Document read fine but produced no records - never treated as success.
    EMPTY = "empty"


class ProcessingOutcome(str, Enum):
    """Final disposition of one document after the full pipeline."""

    SUCCESS = "success"
    NEEDS_CLARIFICATION = "needs_clarification"
    NEEDS_CONFIGURATION = "needs_configuration"
    VALIDATION_FAILED = "validation_failed"
    EXTRACTION_FAILED = "extraction_failed"
    UNREADABLE = "unreadable"
    UNSUPPORTED = "unsupported"
    DUPLICATE = "duplicate"
    ERROR = "error"

    @property
    def is_success(self) -> bool:
        """True only for outcomes that permit moving the source file."""
        return self is ProcessingOutcome.SUCCESS

    @property
    def needs_operator(self) -> bool:
        """True when a human must act before this file can progress."""
        return self in {
            ProcessingOutcome.NEEDS_CLARIFICATION,
            ProcessingOutcome.NEEDS_CONFIGURATION,
        }


# ---------------------------------------------------------------------------
# Field-level values
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FieldSource:
    """Where a value came from. Populated as precisely as the extractor allows.

    Attributes:
        strategy: Name of the extraction strategy that produced the value.
        page: 1-based page number, when applicable.
        locator: Free-form pointer - table/row/column, regex name, XPath.
        raw_text: The exact source text before any normalisation, which is what
            you actually want when debugging a wrong value.
        bbox: ``(x0, top, x1, bottom)`` in PDF points, when known.
    """

    strategy: str = "unknown"
    page: int | None = None
    locator: str = ""
    raw_text: str | None = None
    bbox: tuple[float, float, float, float] | None = None

    def describe(self) -> str:
        """Compact human-readable description for logs and the audit sheet."""
        parts = [self.strategy]
        if self.page is not None:
            parts.append(f"p{self.page}")
        if self.locator:
            parts.append(self.locator)
        return " / ".join(parts)


@dataclass(frozen=True, slots=True)
class FieldValue:
    """A single extracted value together with everything known about it.

    Args:
        value: The normalised value. ``None`` means "not found".
        confidence: 0.0-1.0. Use 1.0 only for values read unambiguously from an
            explicit location; lower it for inferred or reconstructed values.
        reasoning: Why the extractor believes this is the value. Shown to the
            operator when a clarification is raised, so make it specific.
        warnings: Non-blocking concerns about this value.
        source: Provenance.
    """

    value: Any = None
    confidence: float = 1.0
    reasoning: str = ""
    warnings: tuple[str, ...] = ()
    source: FieldSource = field(default_factory=FieldSource)

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"confidence must be in [0, 1], got {self.confidence}")

    @property
    def is_missing(self) -> bool:
        """True when no value was found, or only whitespace was found."""
        return self.value is None or (
            isinstance(self.value, str) and not self.value.strip()
        )

    def is_confident(self, threshold: float) -> bool:
        """True when present and at or above *threshold*."""
        return not self.is_missing and self.confidence >= threshold

    @classmethod
    def missing(cls, reason: str = "not found", *, strategy: str = "none") -> "FieldValue":
        """Construct an explicit 'not found' value with zero confidence."""
        return cls(
            value=None,
            confidence=0.0,
            reasoning=reason,
            source=FieldSource(strategy=strategy),
        )


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class ExtractedRecord:
    """One output row: a set of named :class:`FieldValue` objects.

    ``record_type`` names the kind of row (for example a podium result versus an
    entry-list row). Records of different types are written to separate sheets,
    which is what lets one document produce several differently-shaped tables
    without the pipeline knowing anything about them.
    """

    record_type: str
    fields: dict[str, FieldValue] = field(default_factory=dict)
    index: int = 0
    warnings: list[str] = field(default_factory=list)

    def get(self, name: str) -> FieldValue:
        """Return the named field, or an explicit missing value."""
        return self.fields.get(name, FieldValue.missing(f"field {name!r} not extracted"))

    def value(self, name: str, default: Any = None) -> Any:
        """Return the raw value of a field, or *default*."""
        found = self.fields.get(name)
        return default if found is None or found.is_missing else found.value

    def set(self, name: str, value: FieldValue) -> None:
        """Attach or replace a field value."""
        self.fields[name] = value

    @property
    def min_confidence(self) -> float:
        """Lowest confidence across all fields. 1.0 for an empty record."""
        return min((f.confidence for f in self.fields.values()), default=1.0)

    def low_confidence_fields(self, threshold: float) -> tuple[str, ...]:
        """Names of fields below *threshold*, in declaration order."""
        return tuple(n for n, f in self.fields.items() if f.confidence < threshold)

    def to_row(self, columns: Sequence[str]) -> dict[str, Any]:
        """Flatten to a ``column -> value`` mapping for the given columns."""
        return {name: self.get(name).value for name in columns}

    def column_names(self) -> tuple[str, ...]:
        """Field names in insertion order."""
        return tuple(self.fields)


# ---------------------------------------------------------------------------
# Validation and clarification
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single problem found by a validator.

    Attributes:
        code: Stable machine-readable identifier, e.g. ``"missing_required"``.
            Stable codes let you filter the JSONL log by failure mode.
        message: Human-readable explanation.
        severity: ``ERROR`` blocks success; ``WARNING`` does not.
        field_name: Field concerned, if any.
        record_index: Index of the offending record, if any.
        record_type: Record type concerned, if any.
    """

    code: str
    message: str
    severity: Severity = Severity.ERROR
    field_name: str | None = None
    record_index: int | None = None
    record_type: str | None = None

    @property
    def is_blocking(self) -> bool:
        return self.severity is Severity.ERROR

    def describe(self) -> str:
        location = ""
        if self.record_type is not None or self.record_index is not None:
            location = f"[{self.record_type or 'record'}#{self.record_index}]"
        target = f" {self.field_name}:" if self.field_name else ""
        return f"{self.severity.value.upper()} {self.code}{location}{target} {self.message}"


@dataclass(frozen=True, slots=True)
class ClarificationRequest:
    """A specific question about one document that a human must answer.

    Deliberately narrow: one field, one document, one question, with the
    extractor's candidate answers attached. A question the operator can answer
    in five seconds is worth more than a paragraph of uncertainty.

    Attributes:
        question: The question, phrased so it can be answered directly.
        field_name: Field the answer will populate.
        context: Surrounding source text, so the operator need not open the PDF.
        options: Candidate values, when the ambiguity is a choice between them.
        record_index: Record the question applies to, if record-scoped.
        source_file: Display name of the document.
        source_sha256: Content hash - the stable identity an answer is keyed to.
    """

    question: str
    field_name: str = ""
    context: str = ""
    options: tuple[str, ...] = ()
    record_index: int | None = None
    record_type: str | None = None
    source_file: str = ""
    source_sha256: str = ""

    @property
    def key(self) -> str:
        """Stable identity for this question.

        Keyed on document content plus field plus question text, so a stored
        answer is reused on the next run - and is correctly *not* reused if the
        document changes or the question is reworded.
        """
        return sha256_text(
            self.source_sha256,
            self.record_type or "",
            str(self.record_index if self.record_index is not None else "-"),
            self.field_name,
            self.question,
        )[:16]

    def prompt(self) -> str:
        """Render the question for a console or a questions file."""
        lines = [self.question]
        if self.context:
            lines.append(f"  context: {self.context}")
        if self.options:
            rendered = "".join(
                f"\n    {i}) {opt}" for i, opt in enumerate(self.options, start=1)
            )
            lines.append(f"  options:{rendered}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Extraction result
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class ExtractionResult:
    """Everything an extractor produces for one document.

    ``document_fields`` holds values shared by every record - the tournament
    name, venue and dates in this corpus. They are merged onto each record at
    write time, so they are stored once rather than duplicated per record.
    """

    status: ExtractionStatus
    document_fields: dict[str, FieldValue] = field(default_factory=dict)
    records: list[ExtractedRecord] = field(default_factory=list)
    clarifications: list[ClarificationRequest] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    extractor_name: str = "unknown"
    page_count: int = 0
    duration_seconds: float = 0.0
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def record_count(self) -> int:
        return len(self.records)

    @property
    def is_success(self) -> bool:
        return self.status is ExtractionStatus.SUCCESS

    @property
    def blocking_issues(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.is_blocking)

    @property
    def min_confidence(self) -> float:
        """Lowest confidence across document fields and every record."""
        confidences = [f.confidence for f in self.document_fields.values()]
        confidences.extend(r.min_confidence for r in self.records)
        return min(confidences, default=1.0)

    def record_types(self) -> tuple[str, ...]:
        """Distinct record types present, in first-seen order."""
        seen: dict[str, None] = {}
        for record in self.records:
            seen.setdefault(record.record_type, None)
        return tuple(seen)

    def records_of_type(self, record_type: str) -> Iterator[ExtractedRecord]:
        """Iterate records of a single type."""
        return (r for r in self.records if r.record_type == record_type)

    def add_issue(self, issue: ValidationIssue) -> None:
        self.issues.append(issue)

    @classmethod
    def failure(
        cls,
        status: ExtractionStatus,
        message: str,
        *,
        extractor_name: str = "unknown",
    ) -> "ExtractionResult":
        """Build a result representing a non-success outcome."""
        return cls(status=status, message=message, extractor_name=extractor_name)


# ---------------------------------------------------------------------------
# Pipeline reporting
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class ProcessingReport:
    """The full story of one document's trip through the pipeline."""

    source_path: Path
    source_name: str
    outcome: ProcessingOutcome
    source_sha256: str = ""
    message: str = ""
    record_count: int = 0
    page_count: int = 0
    min_confidence: float = 1.0
    issues: list[ValidationIssue] = field(default_factory=list)
    clarifications: list[ClarificationRequest] = field(default_factory=list)
    individual_excel_path: Path | None = None
    #: This competition's match play on its own, when it ran any.
    elimination_excel_path: Path | None = None
    moved_to: Path | None = None
    appended_rows: int = 0
    #: Match-play rows read from the same document. Counted separately from
    #: ``record_count`` because the two go to different workbooks and a document
    #: can legitimately have plenty of one and none of the other.
    elimination_count: int = 0
    #: True when this document was re-opened only for its brackets, its
    #: qualification rows already being in the master from an earlier run.
    eliminations_only: bool = False
    duration_seconds: float = 0.0
    started_at: datetime = field(default_factory=utc_now)
    error_type: str | None = None
    traceback: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.outcome.is_success

    def summary_line(self) -> str:
        """One-line summary suitable for the console."""
        bits = [f"{self.outcome.value.upper():<20}", self.source_name]
        if self.record_count:
            bits.append(f"({self.record_count} records)")
        if self.elimination_count:
            bits.append(f"({self.elimination_count} matches)")
        if self.message:
            bits.append(f"- {self.message}")
        return " ".join(bits)

    def to_dict(self) -> dict[str, Any]:
        """Flat, JSON-safe representation for the structured log."""
        return {
            "source_name": self.source_name,
            "source_sha256": self.source_sha256,
            "outcome": self.outcome.value,
            "message": self.message,
            "record_count": self.record_count,
            "page_count": self.page_count,
            "min_confidence": round(self.min_confidence, 4),
            "issue_count": len(self.issues),
            "clarification_count": len(self.clarifications),
            "individual_excel": str(self.individual_excel_path)
            if self.individual_excel_path
            else None,
            "elimination_excel": str(self.elimination_excel_path)
            if self.elimination_excel_path
            else None,
            "moved_to": str(self.moved_to) if self.moved_to else None,
            "appended_rows": self.appended_rows,
            "elimination_count": self.elimination_count,
            "eliminations_only": self.eliminations_only,
            "duration_seconds": round(self.duration_seconds, 3),
            "error_type": self.error_type,
        }


@dataclass(slots=True)
class RunSummary:
    """Aggregate result of a whole run."""

    run_id: str
    reports: list[ProcessingReport] = field(default_factory=list)
    duration_seconds: float = 0.0
    started_at: datetime = field(default_factory=utc_now)
    aborted: bool = False
    abort_reason: str = ""

    def add(self, report: ProcessingReport) -> None:
        self.reports.append(report)

    @property
    def total(self) -> int:
        return len(self.reports)

    @property
    def succeeded(self) -> int:
        return sum(1 for r in self.reports if r.succeeded)

    @property
    def failed(self) -> int:
        return self.total - self.succeeded

    def counts_by_outcome(self) -> dict[str, int]:
        """Number of documents per outcome, highest count first."""
        counts: dict[str, int] = {}
        for report in self.reports:
            counts[report.outcome.value] = counts.get(report.outcome.value, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

    def pending_clarifications(self) -> list[ClarificationRequest]:
        """Every outstanding question raised across the run."""
        return [c for report in self.reports for c in report.clarifications]

    def reports_needing_operator(self) -> list[ProcessingReport]:
        return [r for r in self.reports if r.outcome.needs_operator]

    @property
    def exit_code(self) -> int:
        """Process exit code: 0 clean, 1 work outstanding, 2 aborted."""
        if self.aborted:
            return 2
        return 1 if self.failed else 0
