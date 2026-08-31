"""Validation and normalisation.

Two registries, both extension points:

* :data:`NORMALISERS` clean a raw value before it is checked or written -
  trimming, case folding, date and number parsing.
* :data:`VALIDATORS` check values and raise :class:`ValidationIssue` objects.

Each validator declares the scope it operates on, so one registry serves field,
record and whole-document rules without ambiguity:

``FIELD``
    One value. ``required``, ``numeric_range``, ``date``.
``RECORD``
    One row, cross-field. ``required_together``.
``DOCUMENT``
    Everything extracted from one file. ``min_records``, ``no_duplicate_records``.

:class:`ValidationEngine` walks a schema against an extraction result and
returns every issue found. It never raises on a rule failure - it reports - so
one bad rule cannot abort a run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any, Callable, Mapping, Sequence

from core.models import (
    ExtractedRecord,
    ExtractionResult,
    FieldValue,
    Severity,
    ValidationIssue,
)
from core.registry import Registry
from extractors.schema import DocumentSchema, FieldSpec, RecordSpec, ValidatorSpec
from utils.helpers import normalise_whitespace
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "ValidationScope",
    "ValidationContext",
    "Validator",
    "VALIDATORS",
    "NORMALISERS",
    "ValidationEngine",
    "validator",
    "normaliser",
]


class ValidationScope(str, Enum):
    """What a validator inspects."""

    FIELD = "field"
    RECORD = "record"
    DOCUMENT = "document"


@dataclass(slots=True)
class ValidationContext:
    """Everything a validator may inspect.

    Only the attributes relevant to the validator's scope are populated; the
    rest are ``None``. Keeping one context type (rather than three) means a rule
    that needs to see its surroundings - a field checking a sibling field - can,
    without a second registry.
    """

    scope: ValidationScope
    options: Mapping[str, Any] = field(default_factory=dict)
    severity: Severity = Severity.ERROR
    message_override: str = ""

    # FIELD scope
    field_name: str | None = None
    value: FieldValue | None = None
    spec: FieldSpec | None = None

    # RECORD scope
    record: ExtractedRecord | None = None
    record_spec: RecordSpec | None = None

    # DOCUMENT scope
    result: ExtractionResult | None = None

    #: Content hashes of previously processed documents, supplied by the ledger.
    #: This is how cross-file duplicate detection reaches a validator.
    known_document_hashes: frozenset[str] = frozenset()

    def issue(
        self,
        code: str,
        message: str,
        *,
        severity: Severity | None = None,
    ) -> ValidationIssue:
        """Build an issue pre-filled with this context's location."""
        return ValidationIssue(
            code=code,
            message=self.message_override or message,
            severity=severity or self.severity,
            field_name=self.field_name,
            record_index=self.record.index if self.record is not None else None,
            record_type=(
                self.record.record_type
                if self.record is not None
                else (self.record_spec.name if self.record_spec else None)
            ),
        )


ValidatorFn = Callable[[ValidationContext], Sequence[ValidationIssue]]
NormaliserFn = Callable[[Any, Mapping[str, Any]], Any]


@dataclass(frozen=True, slots=True)
class Validator:
    """A registered rule."""

    name: str
    scope: ValidationScope
    fn: ValidatorFn
    description: str = ""


#: Extension point: validation rules.
VALIDATORS: Registry[Validator] = Registry("validator")

#: Extension point: value normalisers.
NORMALISERS: Registry[NormaliserFn] = Registry("normaliser")


def validator(
    name: str, scope: ValidationScope, description: str = ""
) -> Callable[[ValidatorFn], ValidatorFn]:
    """Decorator registering a validation rule."""

    def decorate(fn: ValidatorFn) -> ValidatorFn:
        VALIDATORS.register(name, Validator(name, scope, fn, description or fn.__doc__ or ""))
        return fn

    return decorate


def normaliser(name: str) -> Callable[[NormaliserFn], NormaliserFn]:
    """Decorator registering a value normaliser."""

    def decorate(fn: NormaliserFn) -> NormaliserFn:
        NORMALISERS.register(name, fn)
        return fn

    return decorate


# ---------------------------------------------------------------------------
# Normalisers
# ---------------------------------------------------------------------------


@normaliser("trim")
def _trim(value: Any, options: Mapping[str, Any]) -> Any:
    return value.strip() if isinstance(value, str) else value


@normaliser("collapse_whitespace")
def _collapse(value: Any, options: Mapping[str, Any]) -> Any:
    return normalise_whitespace(value) if isinstance(value, str) else value


@normaliser("upper")
def _upper(value: Any, options: Mapping[str, Any]) -> Any:
    return value.upper() if isinstance(value, str) else value


@normaliser("lower")
def _lower(value: Any, options: Mapping[str, Any]) -> Any:
    return value.lower() if isinstance(value, str) else value


@normaliser("title")
def _title(value: Any, options: Mapping[str, Any]) -> Any:
    """Title-case, useful where source data mixes ALL CAPS and Mixed Case."""
    return value.title() if isinstance(value, str) else value


@normaliser("digits_only")
def _digits_only(value: Any, options: Mapping[str, Any]) -> Any:
    return re.sub(r"\D", "", value) if isinstance(value, str) else value


@normaliser("parse_number")
def _parse_number(value: Any, options: Mapping[str, Any]) -> Any:
    """Convert to int or float, leaving unparseable values untouched."""
    if isinstance(value, (int, float)) or not isinstance(value, str):
        return value
    cleaned = value.replace(",", "").strip()
    try:
        return int(cleaned)
    except ValueError:
        pass
    try:
        return float(cleaned)
    except ValueError:
        return value


@normaliser("parse_date")
def _parse_date(value: Any, options: Mapping[str, Any]) -> Any:
    """Parse a date string into a ``date``, leaving failures untouched.

    Source dates in this corpus appear as both ``17-08-1996`` and
    ``26.02.1992``, so parsing is deliberately tolerant of separators.

    Options:
        dayfirst: Interpret ambiguous dates as day-first (default True).
        formats: Explicit ``strptime`` formats to try before falling back to
            :mod:`dateutil`.
    """
    if isinstance(value, (date, datetime)) or not isinstance(value, str):
        return value

    text = value.strip()
    if not text:
        return value

    for fmt in options.get("formats", ()):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    normalised = re.sub(r"[.\s/]", "-", text)
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d-%m-%y"):
        try:
            return datetime.strptime(normalised, fmt).date()
        except ValueError:
            continue

    try:
        from dateutil import parser as dateutil_parser

        return dateutil_parser.parse(
            text, dayfirst=bool(options.get("dayfirst", True))
        ).date()
    except Exception:
        return value


# ---------------------------------------------------------------------------
# Field validators
# ---------------------------------------------------------------------------


@validator("required", ValidationScope.FIELD)
def _required(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """The field must have a non-empty value."""
    assert ctx.value is not None
    if ctx.value.is_missing:
        return [ctx.issue("missing_required", f"{ctx.field_name!r} is required but missing")]
    return []


@validator("not_empty", ValidationScope.FIELD)
def _not_empty(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """The value must not be blank or whitespace-only."""
    assert ctx.value is not None
    if isinstance(ctx.value.value, str) and not ctx.value.value.strip():
        return [ctx.issue("empty_value", f"{ctx.field_name!r} is blank")]
    return []


@validator("min_confidence", ValidationScope.FIELD)
def _min_confidence(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """Confidence must reach ``options['threshold']``."""
    assert ctx.value is not None
    threshold = float(ctx.options.get("threshold", 0.8))
    if ctx.value.confidence < threshold:
        return [
            ctx.issue(
                "low_confidence",
                f"{ctx.field_name!r} confidence {ctx.value.confidence:.2f} "
                f"is below {threshold:.2f}",
            )
        ]
    return []


@validator("numeric_range", ValidationScope.FIELD)
def _numeric_range(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """Value must be numeric and within ``min``/``max`` (inclusive)."""
    assert ctx.value is not None
    if ctx.value.is_missing:
        return []

    raw = ctx.value.value
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return [ctx.issue("not_numeric", f"{ctx.field_name!r} value {raw!r} is not numeric")]

    low, high = ctx.options.get("min"), ctx.options.get("max")
    if low is not None and number < float(low):
        return [ctx.issue("below_minimum", f"{ctx.field_name!r} {number} is below {low}")]
    if high is not None and number > float(high):
        return [ctx.issue("above_maximum", f"{ctx.field_name!r} {number} is above {high}")]
    return []


@validator("date", ValidationScope.FIELD)
def _date_valid(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """Value must be a real date, optionally within ``earliest``/``latest``."""
    assert ctx.value is not None
    if ctx.value.is_missing:
        return []

    parsed = _parse_date(ctx.value.value, ctx.options)
    if not isinstance(parsed, (date, datetime)):
        return [
            ctx.issue(
                "invalid_date", f"{ctx.field_name!r} value {ctx.value.value!r} is not a date"
            )
        ]

    as_date = parsed.date() if isinstance(parsed, datetime) else parsed
    issues: list[ValidationIssue] = []
    if (earliest := ctx.options.get("earliest")) and as_date < _as_date(earliest):
        issues.append(ctx.issue("date_too_early", f"{as_date} is before {earliest}"))
    if (latest := ctx.options.get("latest")) and as_date > _as_date(latest):
        issues.append(ctx.issue("date_too_late", f"{as_date} is after {latest}"))
    return issues


@validator("regex", ValidationScope.FIELD)
def _regex(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """Value must match ``options['pattern']``."""
    assert ctx.value is not None
    if ctx.value.is_missing:
        return []

    pattern = ctx.options.get("pattern")
    if not pattern:
        return [ctx.issue("validator_misconfigured", "'regex' needs options['pattern']")]

    if not re.search(pattern, str(ctx.value.value)):
        return [
            ctx.issue(
                "pattern_mismatch",
                f"{ctx.field_name!r} value {ctx.value.value!r} does not match {pattern!r}",
            )
        ]
    return []


@validator("one_of", ValidationScope.FIELD)
def _one_of(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """Value must appear in ``options['choices']``."""
    assert ctx.value is not None
    if ctx.value.is_missing:
        return []

    choices = list(ctx.options.get("choices", ()))
    candidate = ctx.value.value
    if ctx.options.get("case_insensitive", True) and isinstance(candidate, str):
        lowered = {str(c).lower() for c in choices}
        if candidate.lower() not in lowered:
            return [ctx.issue("not_in_choices", f"{candidate!r} is not one of {choices}")]
        return []

    if candidate not in choices:
        return [ctx.issue("not_in_choices", f"{candidate!r} is not one of {choices}")]
    return []


@validator("max_length", ValidationScope.FIELD)
def _max_length(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """String length must not exceed ``options['length']``."""
    assert ctx.value is not None
    limit = int(ctx.options.get("length", 255))
    text = ctx.value.value
    if isinstance(text, str) and len(text) > limit:
        return [
            ctx.issue("too_long", f"{ctx.field_name!r} is {len(text)} chars, limit {limit}")
        ]
    return []


# ---------------------------------------------------------------------------
# Record validators
# ---------------------------------------------------------------------------


@validator("required_together", ValidationScope.RECORD)
def _required_together(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """If any of ``options['fields']`` is present, all must be."""
    assert ctx.record is not None
    names = list(ctx.options.get("fields", ()))
    present = [n for n in names if not ctx.record.get(n).is_missing]
    if present and len(present) != len(names):
        missing = sorted(set(names) - set(present))
        return [
            ctx.issue(
                "incomplete_group",
                f"fields {missing} must be present alongside {present}",
            )
        ]
    return []


@validator("non_empty_record", ValidationScope.RECORD)
def _non_empty_record(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """The record must carry at least one non-missing value."""
    assert ctx.record is not None
    if all(v.is_missing for v in ctx.record.fields.values()):
        return [ctx.issue("empty_record", "record has no populated fields")]
    return []


# ---------------------------------------------------------------------------
# Document validators
# ---------------------------------------------------------------------------


@validator("min_records", ValidationScope.DOCUMENT)
def _min_records(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """At least ``options['count']`` records must have been extracted.

    Guards against the quiet failure mode where a layout change makes an
    extractor return nothing and the document looks "successful".
    """
    assert ctx.result is not None
    minimum = int(ctx.options.get("count", 1))
    if ctx.result.record_count < minimum:
        return [
            ctx.issue(
                "too_few_records",
                f"extracted {ctx.result.record_count} records, expected at least {minimum}",
            )
        ]
    return []


@validator("no_duplicate_records", ValidationScope.DOCUMENT)
def _no_duplicate_records(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """No two records may share the same ``options['key_fields']`` values."""
    assert ctx.result is not None
    key_fields = list(ctx.options.get("key_fields", ()))
    if not key_fields:
        return [ctx.issue("validator_misconfigured", "needs options['key_fields']")]

    seen: dict[tuple[Any, ...], int] = {}
    issues: list[ValidationIssue] = []
    for record in ctx.result.records:
        key = tuple(record.value(name) for name in key_fields)
        if all(part is None for part in key):
            continue
        if key in seen:
            issues.append(
                ValidationIssue(
                    code="duplicate_record",
                    message=(
                        f"record duplicates row {seen[key]} on {key_fields}: {list(key)}"
                    ),
                    severity=ctx.severity,
                    record_index=record.index,
                    record_type=record.record_type,
                )
            )
        else:
            seen[key] = record.index
    return issues


@validator("expected_record_types", ValidationScope.DOCUMENT)
def _expected_record_types(ctx: ValidationContext) -> Sequence[ValidationIssue]:
    """Every type in ``options['types']`` must be represented."""
    assert ctx.result is not None
    expected = set(ctx.options.get("types", ()))
    missing = sorted(expected - set(ctx.result.record_types()))
    if missing:
        return [ctx.issue("missing_record_types", f"no records of type(s) {missing}")]
    return []


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class ValidationEngine:
    """Applies a schema's rules to an extraction result.

    The engine is intentionally total: a rule that raises is reported as a
    ``validator_crashed`` issue rather than being allowed to abort the run. A
    broken rule should tell you it is broken, not lose you the batch.
    """

    def __init__(self, schema: DocumentSchema) -> None:
        self._schema = schema

    def validate(
        self,
        result: ExtractionResult,
        *,
        known_document_hashes: frozenset[str] = frozenset(),
    ) -> list[ValidationIssue]:
        """Return every issue found in *result*.

        Args:
            result: The extraction to check.
            known_document_hashes: Hashes of documents already processed, made
                available to document-scope rules for cross-file duplicate
                checks.
        """
        issues: list[ValidationIssue] = []

        for spec in self._schema.document_fields:
            issues.extend(self._validate_field(spec, result.document_fields.get(spec.name)))

        for record in result.records:
            record_spec = self._find_record_spec(record.record_type)
            if record_spec is None:
                continue
            field_specs = record_spec.field_map()
            for name, spec in field_specs.items():
                issues.extend(
                    self._validate_field(spec, record.fields.get(name), record=record)
                )
            for rule in record_spec.validators:
                issues.extend(
                    self._run(
                        rule,
                        ValidationScope.RECORD,
                        ValidationContext(
                            scope=ValidationScope.RECORD,
                            options=rule.options,
                            severity=rule.severity,
                            message_override=rule.message,
                            record=record,
                            record_spec=record_spec,
                        ),
                    )
                )

        for rule in self._schema.validators:
            issues.extend(
                self._run(
                    rule,
                    ValidationScope.DOCUMENT,
                    ValidationContext(
                        scope=ValidationScope.DOCUMENT,
                        options=rule.options,
                        severity=rule.severity,
                        message_override=rule.message,
                        result=result,
                        known_document_hashes=known_document_hashes,
                    ),
                )
            )

        return issues

    # -- internals ---------------------------------------------------------

    def _find_record_spec(self, record_type: str) -> RecordSpec | None:
        for spec in self._schema.records:
            if spec.name == record_type:
                return spec
        return None

    def _validate_field(
        self,
        spec: FieldSpec,
        value: FieldValue | None,
        *,
        record: ExtractedRecord | None = None,
    ) -> list[ValidationIssue]:
        """Run every rule attached to one field, plus its ``required`` flag."""
        effective = value if value is not None else FieldValue.missing("field not extracted")
        issues: list[ValidationIssue] = []

        if spec.required and effective.is_missing:
            issues.append(
                ValidationIssue(
                    code="missing_required",
                    message=f"{spec.name!r} is required but was not extracted",
                    severity=Severity.ERROR,
                    field_name=spec.name,
                    record_index=record.index if record else None,
                    record_type=record.record_type if record else None,
                )
            )

        for rule in spec.validators:
            issues.extend(
                self._run(
                    rule,
                    ValidationScope.FIELD,
                    ValidationContext(
                        scope=ValidationScope.FIELD,
                        options=rule.options,
                        severity=rule.severity,
                        message_override=rule.message,
                        field_name=spec.name,
                        value=effective,
                        spec=spec,
                        record=record,
                    ),
                )
            )
        return issues

    @staticmethod
    def _run(
        rule: ValidatorSpec, expected_scope: ValidationScope, ctx: ValidationContext
    ) -> list[ValidationIssue]:
        """Execute one rule, converting a crash into a reportable issue."""
        registered = VALIDATORS.maybe_get(rule.name)
        if registered is None:
            return [
                ValidationIssue(
                    code="unknown_validator",
                    message=f"validator {rule.name!r} is not registered",
                    severity=Severity.ERROR,
                    field_name=ctx.field_name,
                )
            ]

        if registered.scope is not expected_scope:
            return [
                ValidationIssue(
                    code="validator_wrong_scope",
                    message=(
                        f"validator {rule.name!r} is {registered.scope.value}-scoped "
                        f"but was declared at {expected_scope.value} level"
                    ),
                    severity=Severity.ERROR,
                    field_name=ctx.field_name,
                )
            ]

        try:
            return list(registered.fn(ctx))
        except Exception as exc:
            logger.exception("Validator %s crashed", rule.name)
            return [
                ValidationIssue(
                    code="validator_crashed",
                    message=f"validator {rule.name!r} raised {type(exc).__name__}: {exc}",
                    severity=Severity.ERROR,
                    field_name=ctx.field_name,
                )
            ]


def _as_date(value: Any) -> date:
    """Coerce a bound supplied in schema options into a ``date``."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    parsed = _parse_date(str(value), {})
    if isinstance(parsed, datetime):
        return parsed.date()
    if isinstance(parsed, date):
        return parsed
    raise ValueError(f"Cannot interpret {value!r} as a date")


def apply_normaliser(name: str | None, value: Any, options: Mapping[str, Any]) -> Any:
    """Apply a registered normaliser by name, passing values through unchanged
    when no normaliser is set or when the normaliser raises."""
    if name is None:
        return value
    fn = NORMALISERS.maybe_get(name)
    if fn is None:
        logger.warning("Unknown normaliser %r; leaving value unchanged", name)
        return value
    try:
        return fn(value, options)
    except Exception as exc:
        logger.warning("Normaliser %r failed on %r: %s", name, value, exc)
        return value
