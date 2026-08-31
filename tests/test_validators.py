"""Tests for normalisers, validators and the validation engine."""

from __future__ import annotations

from datetime import date

import pytest

from core.models import (
    ExtractedRecord,
    ExtractionResult,
    ExtractionStatus,
    FieldValue,
    Severity,
)
from extractors.schema import DocumentSchema, FieldSpec, RecordSpec, ValidatorSpec
from extractors.validators import (
    NORMALISERS,
    VALIDATORS,
    ValidationEngine,
    ValidationScope,
    apply_normaliser,
)


class TestNormalisers:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("17-08-1996", date(1996, 8, 17)),
            ("26.02.1992", date(1992, 2, 26)),  # both separators occur in this corpus
            ("2005-08-26", date(2005, 8, 26)),
        ],
    )
    def test_parses_mixed_date_formats(self, raw: str, expected: date) -> None:
        assert apply_normaliser("parse_date", raw, {}) == expected

    def test_leaves_unparseable_dates_alone(self) -> None:
        assert apply_normaliser("parse_date", "not a date", {}) == "not a date"

    def test_parse_number_handles_ints_floats_and_junk(self) -> None:
        assert apply_normaliser("parse_number", "1,234", {}) == 1234
        assert apply_normaliser("parse_number", "12.5", {}) == 12.5
        assert apply_normaliser("parse_number", "abc", {}) == "abc"

    def test_unknown_normaliser_passes_value_through(self) -> None:
        assert apply_normaliser("no_such_normaliser", "x", {}) == "x"

    def test_registry_exposes_expected_names(self) -> None:
        assert {"trim", "upper", "parse_date", "parse_number"} <= set(NORMALISERS.names())


def field_result(name: str, value: object, confidence: float = 1.0) -> ExtractionResult:
    return ExtractionResult(
        status=ExtractionStatus.SUCCESS,
        document_fields={name: FieldValue(value=value, confidence=confidence)},
    )


class TestFieldValidators:
    def test_required_flags_missing_value(self) -> None:
        schema = DocumentSchema(
            version="t",
            document_fields=(FieldSpec(name="rank", strategy="constant", required=True),),
        )
        issues = ValidationEngine(schema).validate(field_result("rank", None))
        assert [i.code for i in issues] == ["missing_required"]

    def test_numeric_range_bounds(self) -> None:
        schema = DocumentSchema(
            version="t",
            document_fields=(
                FieldSpec(
                    name="score",
                    strategy="constant",
                    validators=(ValidatorSpec("numeric_range", {"min": 0, "max": 100}),),
                ),
            ),
        )
        engine = ValidationEngine(schema)
        assert not engine.validate(field_result("score", 50))
        assert engine.validate(field_result("score", 150))[0].code == "above_maximum"
        assert engine.validate(field_result("score", -1))[0].code == "below_minimum"
        assert engine.validate(field_result("score", "abc"))[0].code == "not_numeric"

    def test_severity_controls_whether_an_issue_blocks(self) -> None:
        schema = DocumentSchema(
            version="t",
            document_fields=(
                FieldSpec(
                    name="note",
                    strategy="constant",
                    validators=(
                        ValidatorSpec("max_length", {"length": 2}, severity=Severity.WARNING),
                    ),
                ),
            ),
        )
        result = field_result("note", "far too long")
        issues = ValidationEngine(schema).validate(result)

        assert issues[0].severity is Severity.WARNING
        assert not issues[0].is_blocking

    def test_one_of_is_case_insensitive_by_default(self) -> None:
        schema = DocumentSchema(
            version="t",
            document_fields=(
                FieldSpec(
                    name="bow",
                    strategy="constant",
                    validators=(ValidatorSpec("one_of", {"choices": ["Recurve", "Compound"]}),),
                ),
            ),
        )
        engine = ValidationEngine(schema)
        assert not engine.validate(field_result("bow", "RECURVE"))
        assert engine.validate(field_result("bow", "Longbow"))[0].code == "not_in_choices"


class TestDocumentValidators:
    def test_detects_duplicate_records(self) -> None:
        schema = DocumentSchema(
            version="t",
            records=(RecordSpec(name="Result", fields=()),),
            validators=(
                ValidatorSpec("no_duplicate_records", {"key_fields": ["name"]}),
            ),
        )
        result = ExtractionResult(status=ExtractionStatus.SUCCESS)
        for index, name in enumerate(["A", "B", "A"]):
            record = ExtractedRecord(record_type="Result", index=index)
            record.set("name", FieldValue(value=name))
            result.records.append(record)

        issues = ValidationEngine(schema).validate(result)

        assert [i.code for i in issues] == ["duplicate_record"]
        assert issues[0].record_index == 2

    def test_min_records_catches_silent_empty_extraction(self) -> None:
        schema = DocumentSchema(
            version="t",
            records=(RecordSpec(name="Result"),),
            validators=(ValidatorSpec("min_records", {"count": 1}),),
        )
        issues = ValidationEngine(schema).validate(
            ExtractionResult(status=ExtractionStatus.SUCCESS)
        )
        assert issues[0].code == "too_few_records"


class TestEngineRobustness:
    def test_unknown_validator_is_reported_not_raised(self) -> None:
        schema = DocumentSchema(
            version="t",
            document_fields=(
                FieldSpec(
                    name="x", strategy="constant", validators=(ValidatorSpec("nope"),)
                ),
            ),
        )
        issues = ValidationEngine(schema).validate(field_result("x", 1))
        assert issues[0].code == "unknown_validator"

    def test_crashing_validator_is_contained(self) -> None:
        """A broken rule must cost one issue, not the whole run."""

        def explode(ctx):
            raise RuntimeError("boom")

        from extractors.validators import Validator

        VALIDATORS.replace(
            "_exploding", Validator("_exploding", ValidationScope.FIELD, explode)
        )
        schema = DocumentSchema(
            version="t",
            document_fields=(
                FieldSpec(
                    name="x",
                    strategy="constant",
                    validators=(ValidatorSpec("_exploding"),),
                ),
            ),
        )

        issues = ValidationEngine(schema).validate(field_result("x", 1))

        assert issues[0].code == "validator_crashed"
        assert "boom" in issues[0].message

    def test_wrong_scope_is_reported(self) -> None:
        schema = DocumentSchema(
            version="t",
            document_fields=(
                FieldSpec(
                    name="x",
                    strategy="constant",
                    validators=(ValidatorSpec("min_records", {"count": 1}),),
                ),
            ),
        )
        issues = ValidationEngine(schema).validate(field_result("x", 1))
        assert issues[0].code == "validator_wrong_scope"
