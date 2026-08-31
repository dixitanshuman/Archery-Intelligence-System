"""The extraction engine.

:class:`BaseExtractor` is the seam between the pipeline and everything that
knows how to read meaning out of a document. The pipeline calls
:meth:`BaseExtractor.extract` and receives an :class:`ExtractionResult`; it never
learns what a field is.

:class:`SchemaDrivenExtractor` is the default implementation. It contains no
knowledge of any document - it walks whatever :data:`extractors.schema.SCHEMA`
declares, resolving strategies and locators through their registries. Supplying
field definitions therefore requires editing only ``schema.py``.

A bespoke extractor (an LLM-backed one, say) is added by subclassing
:class:`BaseExtractor`, registering it with a higher priority, and changing
nothing else.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Mapping

from config import ExtractionConfig
from core.errors import ExtractionError, SchemaNotConfiguredError
from core.models import (
    ClarificationRequest,
    ExtractedRecord,
    ExtractionResult,
    ExtractionStatus,
    FieldSource,
    FieldValue,
)
from core.registry import Registry
from extractors.loaders.base import LoadedDocument
from extractors.schema import SCHEMA, DocumentSchema, FieldSpec, RecordSpec
from extractors.strategies import (
    RECORD_LOCATORS,
    STRATEGIES,
    ExtractionContext,
    Scope,
)
from extractors.validators import apply_normaliser
from utils.helpers import Timer, truncate
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["BaseExtractor", "SchemaDrivenExtractor", "EXTRACTORS", "select_extractor"]


class BaseExtractor(ABC):
    """Turns a loaded document into an :class:`ExtractionResult`."""

    #: Identifier recorded in results and logs.
    name: str = "extractor"

    #: Higher wins when several extractors accept the same document.
    priority: int = 0

    @abstractmethod
    def can_handle(self, document: LoadedDocument) -> bool:
        """Whether this extractor claims *document*."""

    @abstractmethod
    def extract(
        self,
        document: LoadedDocument,
        *,
        config: ExtractionConfig,
        answers: Mapping[str, str] | None = None,
    ) -> ExtractionResult:
        """Extract from *document*.

        Args:
            document: The loaded source.
            config: Extraction settings, including confidence thresholds.
            answers: Operator answers to previously raised clarifications, keyed
                by :attr:`ClarificationRequest.key`.

        Returns:
            A result whose ``status`` reports what happened. Implementations
            should return a failure status rather than raising for expected
            problems; raising is reserved for genuine faults.
        """

    def __repr__(self) -> str:
        return f"{type(self).__name__}(name={self.name!r}, priority={self.priority})"


#: Extension point: *specialised* extraction engines.
#:
#: The schema-driven extractor is deliberately **not** registered here. It is
#: parameterised by a schema, so a single shared instance would be bound to
#: whichever schema happened to be imported first - and would silently ignore a
#: schema injected by a caller or a test. It is instead constructed by the
#: composition root and passed to :func:`select_extractor` as the fallback.
EXTRACTORS: Registry[BaseExtractor] = Registry("extractor")


def select_extractor(
    document: LoadedDocument, *, fallback: BaseExtractor | None = None
) -> BaseExtractor:
    """Return the extractor that should handle *document*.

    A registered specialised extractor wins; ties are broken by priority. When
    none claims the document, *fallback* is used.

    Args:
        document: The document to extract from.
        fallback: Extractor to use when no registered one applies - normally
            the schema-bound :class:`SchemaDrivenExtractor`.

    Raises:
        ExtractionError: When nothing claims the document and no fallback was
            supplied.
    """
    candidates = [ex for _, ex in EXTRACTORS if ex.can_handle(document)]
    if candidates:
        return max(candidates, key=lambda ex: ex.priority)

    if fallback is not None:
        return fallback

    raise ExtractionError(
        f"No extractor accepts {document.display_name!r}. "
        f"Registered: {EXTRACTORS.names()}"
    )


class SchemaDrivenExtractor(BaseExtractor):
    """Extracts whatever the active schema declares.

    Confidence and ambiguity policy live here, in one place:

    * A value at or above the field's threshold is accepted.
    * A value below it, or missing, on a field marked for clarification becomes
      a :class:`ClarificationRequest` - never a guess.
    * If the operator has already answered that exact question (same document
      content, same field, same question), the stored answer is used and
      processing continues without asking again.
    * A value below the threshold on a field *not* marked for clarification is
      accepted but carries its low confidence into the audit sheet.
    """

    name = "schema"
    priority = 0

    def __init__(self, schema: DocumentSchema | None = None) -> None:
        self._schema = schema if schema is not None else SCHEMA

    @property
    def schema(self) -> DocumentSchema:
        return self._schema

    def can_handle(self, document: LoadedDocument) -> bool:
        """Accept anything - this is the fallback engine."""
        return True

    def extract(
        self,
        document: LoadedDocument,
        *,
        config: ExtractionConfig,
        answers: Mapping[str, str] | None = None,
    ) -> ExtractionResult:
        """Walk the schema over *document*."""
        if not self._schema.is_configured():
            return ExtractionResult.failure(
                ExtractionStatus.NEEDS_CONFIGURATION,
                "No extraction schema defined yet. Add field definitions to "
                "extractors/schema.py to switch extraction on.",
                extractor_name=self.name,
            )

        context = ExtractionContext(
            document=document, config=config, answers=dict(answers or {})
        )
        result = ExtractionResult(
            status=ExtractionStatus.SUCCESS,
            extractor_name=self.name,
            page_count=document.page_count,
            metadata={"schema_version": self._schema.version, "schema": self._schema.name},
        )

        with Timer() as timer:
            try:
                self._extract_document_fields(context, result)
                self._extract_records(context, result)
            except SchemaNotConfiguredError as exc:
                return ExtractionResult.failure(
                    ExtractionStatus.NEEDS_CONFIGURATION, str(exc), extractor_name=self.name
                )
            except ExtractionError as exc:
                return ExtractionResult.failure(
                    ExtractionStatus.FAILED, str(exc), extractor_name=self.name
                )

        result.duration_seconds = timer.seconds
        result.status = self._final_status(result)
        return result

    # -- extraction phases -------------------------------------------------

    def _extract_document_fields(
        self, context: ExtractionContext, result: ExtractionResult
    ) -> None:
        """Populate the document-level fields shared by every record."""
        for spec in self._schema.document_fields:
            value = self._resolve_field(spec, context, result, record_index=None)
            result.document_fields[spec.name] = value

    def _extract_records(
        self, context: ExtractionContext, result: ExtractionResult
    ) -> None:
        """Locate and populate every record declared by the schema."""
        for record_spec in self._schema.records:
            for scope in self._locate(record_spec, context):
                record = ExtractedRecord(
                    record_type=record_spec.name, index=len(result.records)
                )
                scoped = context.with_scope(scope)

                for spec in record_spec.fields:
                    value = self._resolve_field(
                        spec, scoped, result, record_index=record.index,
                        record_type=record_spec.name,
                    )
                    record.set(spec.name, value)
                    record.warnings.extend(value.warnings)

                result.records.append(record)

    def _locate(
        self, record_spec: RecordSpec, context: ExtractionContext
    ) -> tuple[Scope, ...]:
        """Run a record locator, converting failures into a clear error."""
        locator = RECORD_LOCATORS.get(record_spec.locator)
        try:
            return tuple(locator(context, record_spec.locator_options))
        except Exception as exc:
            raise ExtractionError(
                f"Locator {record_spec.locator!r} failed for record "
                f"{record_spec.name!r}: {exc}"
            ) from exc

    # -- per-field resolution ----------------------------------------------

    def _resolve_field(
        self,
        spec: FieldSpec,
        context: ExtractionContext,
        result: ExtractionResult,
        *,
        record_index: int | None,
        record_type: str | None = None,
    ) -> FieldValue:
        """Extract, normalise and confidence-check one field."""
        value = self._run_strategy(spec, context)
        value = self._normalise(spec, value)

        threshold = spec.threshold(context.config.confidence_threshold)
        if value.is_confident(threshold):
            return value

        # Uncertain. Prefer a stored answer, then a question, then a default.
        request = self._build_request(
            spec, value, context, record_index=record_index, record_type=record_type
        )

        if (answer := context.answers.get(request.key)) is not None:
            logger.debug("Using stored answer for %s: %r", spec.name, answer)
            return FieldValue(
                value=self._normalise(spec, FieldValue(value=answer)).value,
                confidence=1.0,
                reasoning="supplied by the operator in answer to a clarification",
                source=FieldSource(strategy="answer", locator=request.key),
            )

        if spec.should_clarify():
            result.clarifications.append(request)
            return value

        if value.is_missing and spec.default is not None:
            return FieldValue(
                value=spec.default,
                confidence=0.5,
                reasoning="schema default applied because nothing was extracted",
                warnings=("value is a schema default, not from the document",),
                source=FieldSource(strategy="default", locator=spec.name),
            )

        return value

    def _run_strategy(self, spec: FieldSpec, context: ExtractionContext) -> FieldValue:
        """Invoke the field's strategy, converting crashes into missing values.

        A strategy that raises on one field should cost that field, not the
        document - except for a missing schema, which is a configuration fault
        and must surface.
        """
        strategy = STRATEGIES.get(spec.strategy)
        try:
            return strategy(context, spec)
        except (SchemaNotConfiguredError, ExtractionError):
            raise
        except Exception as exc:
            logger.warning(
                "Strategy %r crashed on field %r: %s", spec.strategy, spec.name, exc,
                extra={"event": "strategy.crashed", "field": spec.name},
            )
            return FieldValue.missing(
                f"strategy {spec.strategy!r} raised {type(exc).__name__}: {exc}",
                strategy=spec.strategy,
            )

    @staticmethod
    def _normalise(spec: FieldSpec, value: FieldValue) -> FieldValue:
        """Apply the field's normaliser, preserving all other provenance."""
        if spec.normaliser is None or value.is_missing:
            return value

        cleaned = apply_normaliser(spec.normaliser, value.value, spec.options)
        if cleaned == value.value:
            return value

        return FieldValue(
            value=cleaned,
            confidence=value.confidence,
            reasoning=value.reasoning,
            warnings=value.warnings,
            source=FieldSource(
                strategy=value.source.strategy,
                page=value.source.page,
                locator=value.source.locator,
                raw_text=value.source.raw_text
                if value.source.raw_text is not None
                else str(value.value),
                bbox=value.source.bbox,
            ),
        )

    @staticmethod
    def _build_request(
        spec: FieldSpec,
        value: FieldValue,
        context: ExtractionContext,
        *,
        record_index: int | None,
        record_type: str | None,
    ) -> ClarificationRequest:
        """Compose a specific, answerable question about one field."""
        options: tuple[str, ...] = ()
        if not value.is_missing:
            options = (str(value.value),)

        context_text = ""
        if value.source.raw_text:
            context_text = truncate(value.source.raw_text, 200)
        elif context.scope is not None:
            context_text = truncate(context.scope.text.strip(), 200)

        detail = (
            f"extractor found {value.value!r} with confidence {value.confidence:.2f}"
            if not value.is_missing
            else f"nothing was found ({value.reasoning})"
        )

        return ClarificationRequest(
            question=f"{spec.build_question()} - {detail}.",
            field_name=spec.name,
            context=context_text,
            options=options,
            record_index=record_index,
            record_type=record_type,
            source_file=context.document.display_name,
            source_sha256=context.document.sha256,
        )

    def _final_status(self, result: ExtractionResult) -> ExtractionStatus:
        """Decide the overall status once every field has been resolved."""
        if result.clarifications:
            return ExtractionStatus.NEEDS_CLARIFICATION

        # A schema that declares records but produced none means the document
        # did not match expectations. Never report that as success.
        if self._schema.records and not result.records:
            result.message = (
                "schema declares record types but no records were located in "
                "this document"
            )
            return ExtractionStatus.EMPTY

        return ExtractionStatus.SUCCESS
