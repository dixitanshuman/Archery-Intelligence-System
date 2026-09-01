"""The extraction schema: **this is the file you edit to define extraction.**

Everything the framework knows about *what* to extract lives in the
:data:`SCHEMA` object at the bottom of this module. Fields, their sources,
validation rules, ambiguity policy and confidence overrides are all declared as
data, never as code embedded in the pipeline.

The schema is currently empty, which is the intended state until field
definitions are supplied. The pipeline runs end to end against an empty schema
and reports every document as ``NEEDS_CONFIGURATION`` - nothing is moved,
nothing is written, nothing crashes.

Defining a field looks like this::

    FieldSpec(
        name="tournament_name",
        description="Official tournament title from the page header",
        strategy="text_regex",
        options={"pattern": r"^(?P<value>.+? Tournament)\\s*$", "pages": [1]},
        required=True,
        validators=(ValidatorSpec("not_empty"),),
        question="Which line is the tournament name?",
    )

Names in ``strategy`` and ``validators`` are resolved against the strategy and
validator registries, so adding a new extraction technique or rule never
requires touching this file's structure - only its contents.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from core.errors import ConfigurationError
from core.models import Severity

__all__ = [
    "ValidatorSpec",
    "FieldSpec",
    "RecordSpec",
    "DocumentSchema",
    "SCHEMA",
]


# ---------------------------------------------------------------------------
# Rule declarations
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ValidatorSpec:
    """A validation rule applied to a field, a record or the whole document.

    Attributes:
        name: Key into the validator registry (see ``extractors/validators.py``).
        options: Keyword arguments passed to the validator.
        severity: ``ERROR`` blocks the document from succeeding; ``WARNING`` is
            recorded on the issues sheet but lets processing continue.
        message: Overrides the validator's default message.
    """

    name: str
    options: Mapping[str, Any] = field(default_factory=dict)
    severity: Severity = Severity.ERROR
    message: str = ""


@dataclass(frozen=True, slots=True)
class FieldSpec:
    """Declares one extractable field.

    Attributes:
        name: Column name in the output workbooks. Must be unique per record.
        description: Human explanation; surfaced in clarification prompts.
        strategy: Key into the strategy registry - *where the value comes from*.
        options: Parameters for that strategy.
        required: When True, a missing value is a blocking validation error.
        validators: Rules applied to the extracted value.
        normaliser: Optional key into the normaliser registry, applied to the
            raw value before validation (trimming, date parsing, case folding).
        default: Value substituted when extraction finds nothing and the field
            is not required.
        min_confidence: Per-field override of the global threshold. Use it to
            hold one critical field to a higher bar than the rest.
        clarify_when_uncertain: When True, a low-confidence or missing value
            raises a question instead of silently accepting a guess. Required
            fields default to this behaviour.
        question: The question shown to the operator. Be specific - a good
            question can be answered without opening the source document.
    """

    name: str
    description: str = ""
    strategy: str = "unset"
    options: Mapping[str, Any] = field(default_factory=dict)
    required: bool = False
    validators: tuple[ValidatorSpec, ...] = ()
    normaliser: str | None = None
    default: Any = None
    min_confidence: float | None = None
    clarify_when_uncertain: bool | None = None
    question: str = ""

    def should_clarify(self) -> bool:
        """Whether uncertainty in this field warrants asking the operator."""
        if self.clarify_when_uncertain is not None:
            return self.clarify_when_uncertain
        return self.required

    def threshold(self, global_threshold: float) -> float:
        """Effective confidence threshold for this field."""
        return self.min_confidence if self.min_confidence is not None else global_threshold

    def build_question(self) -> str:
        """The clarification question, falling back to a generated one."""
        if self.question:
            return self.question
        detail = f" ({self.description})" if self.description else ""
        return f"What is the correct value for {self.name!r}{detail}?"


@dataclass(frozen=True, slots=True)
class RecordSpec:
    """Declares one repeating row shape within a document.

    A document may declare several record types - for example podium results and
    entry-list rows - each written to its own sheet. The ``locator`` finds the
    instances; the ``fields`` describe the columns of each instance.

    Attributes:
        name: Record type identifier, used as the sheet name and in the
            ``record_type`` column of the master workbook.
        description: Human explanation of what one record represents.
        locator: Key into the record-locator registry - *how instances are
            found*. The default yields exactly one record per document.
        locator_options: Parameters for the locator.
        fields: Column definitions.
        validators: Rules applied across a whole record (cross-field checks).
        sheet_name: Sheet name override; defaults to ``name``.
    """

    name: str
    description: str = ""
    locator: str = "whole_document"
    locator_options: Mapping[str, Any] = field(default_factory=dict)
    fields: tuple[FieldSpec, ...] = ()
    validators: tuple[ValidatorSpec, ...] = ()
    sheet_name: str | None = None

    def column_names(self) -> tuple[str, ...]:
        """Field names in declaration order - the output column order."""
        return tuple(spec.name for spec in self.fields)

    def field_map(self) -> dict[str, FieldSpec]:
        return {spec.name: spec for spec in self.fields}

    def target_sheet(self) -> str:
        return self.sheet_name or self.name


@dataclass(frozen=True, slots=True)
class DocumentSchema:
    """The complete extraction definition for a document family.

    Attributes:
        version: Bump when field definitions change. Recorded in every output
            workbook so a row can always be traced to the rules that made it.
        name: Human label for this schema.
        document_fields: Values shared by every record (headers, event metadata).
            Merged onto each row at write time.
        records: Repeating row shapes.
        validators: Rules spanning the whole document - duplicate detection,
            record-count expectations, cross-record consistency.
    """

    version: str = "0.0.0-unconfigured"
    name: str = "unconfigured"
    document_fields: tuple[FieldSpec, ...] = ()
    records: tuple[RecordSpec, ...] = ()
    validators: tuple[ValidatorSpec, ...] = ()

    def is_configured(self) -> bool:
        """False while no fields have been declared."""
        return bool(self.document_fields or self.records)

    def document_field_map(self) -> dict[str, FieldSpec]:
        return {spec.name: spec for spec in self.document_fields}

    def record_spec(self, name: str) -> RecordSpec:
        for spec in self.records:
            if spec.name == name:
                return spec
        raise ConfigurationError(f"No record type {name!r} in schema {self.name!r}")

    def document_column_names(self) -> tuple[str, ...]:
        return tuple(spec.name for spec in self.document_fields)

    def master_columns(self) -> tuple[str, ...]:
        """Union of every column across every record type, order preserved.

        The master workbook is a single flat sheet, so it needs the superset of
        columns: document fields first, then each record type's fields in
        declaration order, de-duplicated.
        """
        columns: dict[str, None] = {}
        for spec in self.document_fields:
            columns.setdefault(spec.name, None)
        for record in self.records:
            for name in record.column_names():
                columns.setdefault(name, None)
        return tuple(columns)

    def validate(self) -> None:
        """Check the schema is internally consistent and fully resolvable.

        Called once at startup so a typo in a strategy or validator name fails
        immediately with a helpful message, rather than midway through a batch.

        Raises:
            ConfigurationError: On duplicate names or unresolvable registry keys.
        """
        # Imported here to avoid a cycle: strategies import the schema types.
        from extractors.strategies import RECORD_LOCATORS, STRATEGIES
        from extractors.validators import NORMALISERS, VALIDATORS

        if not self.is_configured():
            return  # An empty schema is a valid, expected state.

        seen_records: set[str] = set()
        for record in self.records:
            if record.name in seen_records:
                raise ConfigurationError(f"Duplicate record type {record.name!r}")
            seen_records.add(record.name)

            if record.locator not in RECORD_LOCATORS:
                raise ConfigurationError(
                    f"Record {record.name!r} uses unknown locator "
                    f"{record.locator!r}. Registered: {RECORD_LOCATORS.names()}"
                )

            seen_fields: set[str] = set()
            for spec in record.fields:
                if spec.name in seen_fields:
                    raise ConfigurationError(
                        f"Duplicate field {spec.name!r} in record {record.name!r}"
                    )
                seen_fields.add(spec.name)
                self._check_field(spec, STRATEGIES, VALIDATORS, NORMALISERS)

            for rule in record.validators:
                if rule.name not in VALIDATORS:
                    raise ConfigurationError(
                        f"Record {record.name!r} uses unknown validator {rule.name!r}"
                    )

        seen_doc_fields: set[str] = set()
        for spec in self.document_fields:
            if spec.name in seen_doc_fields:
                raise ConfigurationError(f"Duplicate document field {spec.name!r}")
            seen_doc_fields.add(spec.name)
            self._check_field(spec, STRATEGIES, VALIDATORS, NORMALISERS)

        for rule in self.validators:
            if rule.name not in VALIDATORS:
                raise ConfigurationError(f"Unknown document validator {rule.name!r}")

    @staticmethod
    def _check_field(
        spec: FieldSpec,
        strategies: Any,
        validators: Any,
        normalisers: Any,
    ) -> None:
        """Verify one field's registry references all resolve."""
        if spec.strategy not in strategies:
            raise ConfigurationError(
                f"Field {spec.name!r} uses unknown strategy {spec.strategy!r}. "
                f"Registered: {strategies.names()}"
            )
        if spec.normaliser is not None and spec.normaliser not in normalisers:
            raise ConfigurationError(
                f"Field {spec.name!r} uses unknown normaliser {spec.normaliser!r}. "
                f"Registered: {normalisers.names()}"
            )
        for rule in spec.validators:
            if rule.name not in validators:
                raise ConfigurationError(
                    f"Field {spec.name!r} uses unknown validator {rule.name!r}. "
                    f"Registered: {validators.names()}"
                )
        if spec.min_confidence is not None and not 0.0 <= spec.min_confidence <= 1.0:
            raise ConfigurationError(
                f"Field {spec.name!r} min_confidence must be in [0, 1]"
            )


# ---------------------------------------------------------------------------
# THE SCHEMA
# ---------------------------------------------------------------------------
#
# Populate `document_fields` and `records` to switch extraction on. Until then
# every document is reported as NEEDS_CONFIGURATION and left in place.
#
# Worked example, for when the field definitions arrive:
#
#     SCHEMA = DocumentSchema(
#         version="1.0.0",
#         name="tournament-results",
#         document_fields=(
#             FieldSpec(
#                 name="tournament_name",
#                 strategy="text_regex",
#                 options={"pattern": r"(?P<value>^.+Tournament)", "pages": [1]},
#                 required=True,
#             ),
#         ),
#         records=(
#             RecordSpec(
#                 name="Result",
#                 locator="whole_document",
#                 fields=(
#                     FieldSpec(name="rank", strategy="unset", required=True),
#                 ),
#                 validators=(ValidatorSpec("required_together",
#                                           {"fields": ["rank", "name"]}),),
#             ),
#         ),
#         validators=(ValidatorSpec("no_duplicate_records",
#                                   {"key_fields": ["rank", "name"]}),),
#     )
#
# ---------------------------------------------------------------------------

def _required(name: str, description: str, *rules: ValidatorSpec) -> FieldSpec:
    """A mandatory column produced by the archery extractor."""
    return FieldSpec(
        name=name,
        description=description,
        strategy="provided",
        required=True,
        validators=(ValidatorSpec("not_empty"), *rules),
    )


def _optional(name: str, description: str, *rules: ValidatorSpec) -> FieldSpec:
    """A column that is legitimately absent on some documents.

    Used for the second half of a round. Every competition in this archive
    shot two distances until Bokaro 2026, whose senior men lost the second to
    weather; requiring it there rejected all 84 rows of a real event with
    "'Score 2' is required but was not extracted". The range rules still apply
    to whatever value is present, so an absent column is permitted and a
    wrong one is not.
    """
    return FieldSpec(
        name=name,
        description=description,
        strategy="provided",
        required=False,
        validators=rules,
    )


SCHEMA = DocumentSchema(
    version="1.0.0",
    name="aai-results",
    # Read once from the header block on page 1 and stamped onto every row.
    document_fields=(
        _required("Comp_Name", "Competition title from the top of page 1"),
        _required(
            "Comp_Date",
            "First date of the competition, as DD-MM-YYYY",
            ValidatorSpec("regex", {"pattern": r"^\d{2}-\d{2}-\d{4}$"}),
        ),
        _required("Venue", "Venue named after 'Venue :' on page 1"),
    ),
    records=(
        RecordSpec(
            name="Results",
            description="One athlete's scores for one round of one event",
            locator="whole_document",
            fields=(
                # Neither identifier is mandatory, and a row carries at most one.
                # Khelo India documents number their archers with a KID code and
                # print no AAI number anywhere; every other document does the
                # reverse.
                FieldSpec(
                    name="AAI_ID",
                    description="Athlete AAI registration number, blank where absent",
                    strategy="provided",
                    required=False,
                    validators=(
                        ValidatorSpec("regex", {"pattern": r"^(AAI-\d+)?$"}),
                    ),
                ),
                # Kept rather than discarded because it identifies the archer
                # where nothing else does, and checks itself while doing it: the
                # letter is their gender and the last two digits their birth
                # year. ``map_kid_ids.py`` turns these into AAI numbers.
                FieldSpec(
                    name="KID",
                    description="Khelo India athlete code, blank where absent",
                    strategy="provided",
                    required=False,
                    validators=(
                        ValidatorSpec(
                            "regex", {"pattern": r"^([A-Z]{3,5}\d{2,4}[MF]\d{2})?$"}
                        ),
                    ),
                ),
                _required("Name", "Athlete name"),
                _required(
                    "Gender",
                    "Male or Female, from the event heading",
                    ValidatorSpec("one_of", {"choices": ["Male", "Female"]}),
                ),
                _required(
                    "Event Distance",
                    "Shooting distance implied by bow style and age category",
                    ValidatorSpec("one_of", {"choices": ["70m", "60m", "50m"]}),
                ),
                _required(
                    "Event Level",
                    "Age category from the event heading",
                    ValidatorSpec(
                        "one_of", {"choices": ["Senior", "Junior", "Sub Junior"]}
                    ),
                ),
                _required(
                    "Event Name",
                    "Bow style from the event heading",
                    ValidatorSpec("one_of", {"choices": ["Recurve", "Compound"]}),
                ),
                # A fourth score group would fail here rather than silently
                # becoming a "Round 4" the rules never defined.
                _required(
                    "Round",
                    "1, 2 or 3 - the position of the score group in the row",
                    ValidatorSpec("numeric_range", {"min": 1, "max": 3}),
                ),
                _required(
                    "Score 1",
                    "First score column of the group",
                    # Zero is legitimate: an archer who withdraws after the
                    # first distance is recorded with a zero second score.
                    ValidatorSpec("numeric_range", {"min": 0, "max": 720}),
                ),
                _optional(
                    "Score 2",
                    "Second score column, absent when only one distance was "
                    "shot",
                    # Zero is legitimate: an archer who withdraws after the
                    # first distance is recorded with a zero second score.
                    # Empty is legitimate too, and means something different -
                    # the distance was never shot by anyone in the event.
                    ValidatorSpec("numeric_range", {"min": 0, "max": 720}),
                ),
                _optional(
                    "Total",
                    "Score 1 + Score 2, always computed rather than read; "
                    "absent when there is no second distance to add",
                    ValidatorSpec("numeric_range", {"min": 0, "max": 1440}),
                ),
                # Printed by the document, not derived. Optional because a
                # multi-round table carries three score groups and no per-round
                # rank; requiring one there would reject every selection trial.
                _optional(
                    "Rank",
                    "Finishing position as the document printed it",
                    ValidatorSpec("numeric_range", {"min": 1, "max": 500}),
                ),
                _optional(
                    "X",
                    "X count - the first tie-break the document applies",
                    ValidatorSpec("numeric_range", {"min": 0, "max": 144}),
                ),
                _optional(
                    "Tens",
                    "10 count - the second tie-break",
                    ValidatorSpec("numeric_range", {"min": 0, "max": 144}),
                ),
                _optional(
                    "Shoot Off",
                    "The arrow that settled a tie, from a 'SO - 8' marker",
                    ValidatorSpec("numeric_range", {"min": 0, "max": 10}),
                ),
            ),
            validators=(ValidatorSpec("non_empty_record"),),
        ),
    ),
    validators=(
        ValidatorSpec("min_records", {"count": 1}),
        # An athlete cannot have two different results for the same round of the
        # same event. Catches a misread that duplicates a row.
        #
        # Name is part of the key, not just the id, for two reasons: some
        # documents identify athletes by KID code and leave AAI_ID blank for
        # every row, and at least one gives two different archers the same AAI
        # number. Keying on the id alone would call either case a duplicate.
        ValidatorSpec(
            "no_duplicate_records",
            {
                "key_fields": [
                    "AAI_ID",
                    "Name",
                    "Event Name",
                    "Event Level",
                    "Gender",
                    "Round",
                    # Scores included so only a genuinely identical row counts
                    # as a duplicate. An archer can appear in two separate
                    # tables of the same event with different results, and both
                    # are real.
                    "Score 1",
                    "Score 2",
                ]
            },
        ),
    ),
)
