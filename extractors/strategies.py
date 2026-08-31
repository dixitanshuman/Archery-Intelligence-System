"""Extraction strategies: the pluggable answer to *where does a value come from?*

A strategy is a function ``(ExtractionContext, FieldSpec) -> FieldValue``. The
schema names one per field; the registry resolves the name. Adding regex, table,
OCR or LLM extraction therefore means adding a function here (or in your own
module) and registering it - the schema, the extractor and the pipeline are all
untouched.

Record locators answer the companion question, *how many rows does this document
produce?* A locator turns a loaded document into a sequence of :class:`Scope`
objects, one per output row. Strategies then read fields from a scope.

The built-ins here are deliberately generic mechanisms rather than knowledge
about any particular document. Document-specific rules belong in
``extractors/schema.py``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from config import ExtractionConfig
from core.errors import ExtractionError, SchemaNotConfiguredError
from core.models import FieldSource, FieldValue
from core.registry import Registry
from extractors.loaders.base import LoadedDocument
from extractors.schema import FieldSpec
from utils.helpers import normalise_whitespace

__all__ = [
    "Scope",
    "ExtractionContext",
    "StrategyFn",
    "RecordLocatorFn",
    "STRATEGIES",
    "RECORD_LOCATORS",
]


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Scope:
    """The slice of a document that one output record is read from.

    Attributes:
        index: 0-based position of this record within its type.
        text: Text belonging to this record.
        page: Source page number, when the record sits on one page.
        cells: Named cell values, populated by table-oriented locators. This is
            what lets a field say "read column ``NAME``" without knowing how the
            table was found.
        extra: Locator-specific payload for bespoke strategies.
    """

    index: int = 0
    text: str = ""
    page: int | None = None
    cells: Mapping[str, str] = field(default_factory=dict)
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ExtractionContext:
    """Everything a strategy is allowed to see.

    Attributes:
        document: The loaded source document.
        config: Extraction settings, including the confidence threshold.
        answers: Operator answers to earlier clarification questions, keyed by
            :attr:`ClarificationRequest.key`. A strategy that raised a question
            on a previous run finds the answer here on the next one - this is
            how "answer once, then processing continues" works across runs.
        scope: The record currently being built. ``None`` for document fields.
    """

    document: LoadedDocument
    config: ExtractionConfig
    answers: Mapping[str, str] = field(default_factory=dict)
    scope: Scope | None = None

    def with_scope(self, scope: Scope) -> "ExtractionContext":
        """Return a copy of this context bound to *scope*."""
        return ExtractionContext(
            document=self.document,
            config=self.config,
            answers=self.answers,
            scope=scope,
        )

    def scope_text(self) -> str:
        """Text of the current scope, falling back to the whole document."""
        return self.scope.text if self.scope is not None else self.document.text


StrategyFn = Callable[[ExtractionContext, FieldSpec], FieldValue]
RecordLocatorFn = Callable[[ExtractionContext, Mapping[str, Any]], Sequence[Scope]]

#: Extension point: field-level extraction techniques.
STRATEGIES: Registry[StrategyFn] = Registry("strategy")

#: Extension point: how a document is split into records.
RECORD_LOCATORS: Registry[RecordLocatorFn] = Registry("record locator")


# ---------------------------------------------------------------------------
# Built-in strategies
# ---------------------------------------------------------------------------


@STRATEGIES.register("unset")
def _unset(context: ExtractionContext, spec: FieldSpec) -> FieldValue:
    """Placeholder for a declared but not-yet-defined field.

    Raises immediately with a pointed message, so a half-finished schema fails
    loudly at startup instead of quietly producing empty columns.
    """
    raise SchemaNotConfiguredError(
        f"Field {spec.name!r} has no extraction strategy yet. Set "
        f"FieldSpec.strategy to one of: {STRATEGIES.names()}"
    )


@STRATEGIES.register("provided")
def _provided(context: ExtractionContext, spec: FieldSpec) -> FieldValue:
    """Declares a field that a specialised extractor produces.

    The schema still describes the column and its validation rules - so the
    validation engine checks it exactly as it would any other field - but the
    value itself comes from a registered :class:`BaseExtractor` rather than from
    a strategy. Reaching this function means no such extractor claimed the
    document.
    """
    return FieldValue.missing(
        f"{spec.name!r} is produced by a specialised extractor, but none handled "
        "this document",
        strategy="provided",
    )


@STRATEGIES.register("constant")
def _constant(context: ExtractionContext, spec: FieldSpec) -> FieldValue:
    """Return a fixed value from ``options['value']``.

    Useful for tagging every row of a document family with a source or category.
    """
    if "value" not in spec.options:
        raise ExtractionError(f"Field {spec.name!r}: 'constant' needs options['value']")
    return FieldValue(
        value=spec.options["value"],
        confidence=1.0,
        reasoning="constant declared in schema",
        source=FieldSource(strategy="constant", locator=spec.name),
    )


@STRATEGIES.register("filename_regex")
def _filename_regex(context: ExtractionContext, spec: FieldSpec) -> FieldValue:
    """Read a value out of the source filename.

    Filenames in this corpus carry real metadata (event, venue, dates), which
    makes them a useful independent source - and a useful cross-check against
    what the document body says.

    Options:
        pattern: Regex with either a ``value`` named group or one capture group.
        confidence: Confidence to report on a match. Defaults to 0.7, because a
            filename is evidence about a document, not a statement from it.
    """
    pattern = _require_pattern(spec)
    name = context.document.display_name
    match = pattern.search(name)

    if match is None:
        return FieldValue.missing(
            f"pattern {pattern.pattern!r} did not match filename", strategy="filename_regex"
        )

    return FieldValue(
        value=_matched_value(match),
        confidence=float(spec.options.get("confidence", 0.7)),
        reasoning=f"matched {pattern.pattern!r} against the filename",
        source=FieldSource(
            strategy="filename_regex", locator=spec.name, raw_text=match.group(0)
        ),
    )


@STRATEGIES.register("text_regex")
def _text_regex(context: ExtractionContext, spec: FieldSpec) -> FieldValue:
    """Read a value out of document or scope text.

    Options:
        pattern: Regex with a ``value`` named group or one capture group.
        pages: Optional 1-based page numbers to restrict the search to. Ignored
            when a record scope is active.
        all_matches: When True, return every match as a list.
        confidence: Confidence on a unique match (default 0.95). A match that is
            not unique is reported at 0.6 with a warning, because "several
            candidates" is exactly the ambiguity the clarification flow exists
            to resolve.
    """
    pattern = _require_pattern(spec)
    haystack = _haystack(context, spec)
    matches = list(pattern.finditer(haystack))

    if not matches:
        return FieldValue.missing(
            f"pattern {pattern.pattern!r} not found in text", strategy="text_regex"
        )

    if spec.options.get("all_matches"):
        return FieldValue(
            value=[_matched_value(m) for m in matches],
            confidence=float(spec.options.get("confidence", 0.95)),
            reasoning=f"{len(matches)} matches for {pattern.pattern!r}",
            source=FieldSource(
                strategy="text_regex", page=_scope_page(context), locator=spec.name
            ),
        )

    unique = {_matched_value(m) for m in matches}
    ambiguous = len(unique) > 1

    return FieldValue(
        value=_matched_value(matches[0]),
        confidence=float(spec.options.get("confidence", 0.95)) if not ambiguous else 0.6,
        reasoning=(
            f"matched {pattern.pattern!r}"
            if not ambiguous
            else f"{len(unique)} different values matched {pattern.pattern!r}; used the first"
        ),
        warnings=() if not ambiguous else (f"ambiguous: candidates {sorted(unique)[:5]}",),
        source=FieldSource(
            strategy="text_regex",
            page=_scope_page(context),
            locator=spec.name,
            raw_text=matches[0].group(0),
        ),
    )


@STRATEGIES.register("column")
def _column(context: ExtractionContext, spec: FieldSpec) -> FieldValue:
    """Read a named cell from the current record scope.

    Pairs with any locator that populates :attr:`Scope.cells` - a table-row
    locator, a fixed-width parser, a CSV reader.

    Options:
        column: Cell name. Defaults to the field name.
        confidence: Confidence to report (default 0.95).
    """
    if context.scope is None:
        raise ExtractionError(
            f"Field {spec.name!r}: 'column' is only valid inside a record scope"
        )

    key = str(spec.options.get("column", spec.name))
    if key not in context.scope.cells:
        available = ", ".join(sorted(context.scope.cells)) or "<none>"
        return FieldValue.missing(
            f"column {key!r} not present in record (available: {available})",
            strategy="column",
        )

    raw = context.scope.cells[key]
    return FieldValue(
        value=normalise_whitespace(raw) if isinstance(raw, str) else raw,
        confidence=float(spec.options.get("confidence", 0.95)),
        reasoning=f"read from column {key!r}",
        source=FieldSource(
            strategy="column",
            page=context.scope.page,
            locator=f"row {context.scope.index}, column {key}",
            raw_text=raw if isinstance(raw, str) else None,
        ),
    )


@STRATEGIES.register("answer")
def _answer(context: ExtractionContext, spec: FieldSpec) -> FieldValue:
    """Take the value from a stored operator answer, if one exists.

    Lets a field be defined as "always ask" - the first run raises the question,
    the answer is stored, and subsequent runs read it from here.
    """
    for key, value in context.answers.items():
        if key.endswith(spec.name) or spec.name in key:
            return FieldValue(
                value=value,
                confidence=1.0,
                reasoning="supplied by the operator",
                source=FieldSource(strategy="answer", locator=key),
            )
    return FieldValue.missing("awaiting an operator answer", strategy="answer")


# ---------------------------------------------------------------------------
# Built-in record locators
# ---------------------------------------------------------------------------


@RECORD_LOCATORS.register("whole_document")
def _whole_document(
    context: ExtractionContext, options: Mapping[str, Any]
) -> Sequence[Scope]:
    """Yield exactly one record covering the entire document."""
    return (Scope(index=0, text=context.document.text),)


@RECORD_LOCATORS.register("pages")
def _pages(context: ExtractionContext, options: Mapping[str, Any]) -> Sequence[Scope]:
    """Yield one record per page.

    Options:
        skip_empty: Omit pages with no text (default True).
    """
    skip_empty = bool(options.get("skip_empty", True))
    scopes: list[Scope] = []
    for page in context.document.iter_pages():
        if skip_empty and not page.text.strip():
            continue
        scopes.append(Scope(index=len(scopes), text=page.text, page=page.number))
    return tuple(scopes)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _require_pattern(spec: FieldSpec) -> re.Pattern[str]:
    """Compile and cache the field's regex, with clear errors on misuse."""
    raw = spec.options.get("pattern")
    if not raw:
        raise ExtractionError(f"Field {spec.name!r}: strategy needs options['pattern']")

    flags = 0
    if spec.options.get("ignore_case", True):
        flags |= re.IGNORECASE
    if spec.options.get("multiline", True):
        flags |= re.MULTILINE
    if spec.options.get("dotall", False):
        flags |= re.DOTALL

    try:
        return re.compile(raw, flags)
    except re.error as exc:
        raise ExtractionError(f"Field {spec.name!r}: invalid pattern {raw!r}: {exc}") from exc


def _matched_value(match: re.Match[str]) -> str:
    """Extract the intended value from a match.

    Prefers a ``value`` named group, then the single capture group, then the
    whole match - so simple patterns stay simple.
    """
    if "value" in (match.re.groupindex or {}):
        return normalise_whitespace(match.group("value") or "")
    if match.re.groups == 1:
        return normalise_whitespace(match.group(1) or "")
    return normalise_whitespace(match.group(0))


def _haystack(context: ExtractionContext, spec: FieldSpec) -> str:
    """Text a text strategy should search, honouring the ``pages`` option."""
    if context.scope is not None:
        return context.scope.text

    pages = spec.options.get("pages")
    if not pages:
        return context.document.text

    document = context.document
    wanted = [n for n in pages if 1 <= n <= document.page_count]
    return "\n".join(document.page(n).text for n in wanted)


def _scope_page(context: ExtractionContext) -> int | None:
    return context.scope.page if context.scope is not None else None
