"""End-to-end pipeline tests.

These exercise the behaviours the framework promises: files move only on
success, one bad document cannot end a run, duplicate content is not
double-counted, and an ambiguous field produces a question rather than a guess.

The schema used here is defined in the test, which is itself the point: the
pipeline gets its field definitions injected and contains no knowledge of them.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from openpyxl import load_workbook

from config import Settings
from core.models import ProcessingOutcome
from extractors.schema import DocumentSchema, FieldSpec, RecordSpec, ValidatorSpec
from processors.pipeline import Pipeline

# --- schemas used by these tests -------------------------------------------

RESULT_SCHEMA = DocumentSchema(
    version="1.0.0-test",
    name="test-results",
    document_fields=(
        FieldSpec(
            name="tournament",
            strategy="text_regex",
            options={"pattern": r"TOURNAMENT:\s*(?P<value>.+)"},
            required=True,
        ),
    ),
    records=(
        RecordSpec(
            name="Result",
            locator="pages",
            fields=(
                FieldSpec(
                    name="rank",
                    strategy="text_regex",
                    options={"pattern": r"RANK:\s*(?P<value>\d+)"},
                    normaliser="parse_number",
                    required=True,
                ),
                FieldSpec(
                    name="archer",
                    strategy="text_regex",
                    options={"pattern": r"NAME:\s*(?P<value>\w+)"},
                    required=True,
                ),
            ),
            validators=(ValidatorSpec("non_empty_record"),),
        ),
    ),
)

CONSISTENT = "TOURNAMENT: Nationals\nRANK: 1 NAME: Alice\n\nTOURNAMENT: Nationals\nRANK: 2 NAME: Bob"
AMBIGUOUS = "TOURNAMENT: Alpha\nRANK: 1 NAME: Alice\n\nTOURNAMENT: Beta\nRANK: 2 NAME: Bob"


def run(settings: Settings, schema: DocumentSchema | None = None, **kwargs):
    """Build and run a pipeline, returning ``(summary, pipeline)``."""
    pipeline = Pipeline(settings, run_id="test-run", schema=schema)
    return pipeline.run(**kwargs), pipeline


class TestUnconfiguredSchema:
    def test_reports_needs_configuration_and_moves_nothing(
        self, settings: Settings, make_document
    ) -> None:
        """An empty schema must be safe, loud and non-destructive.

        The shipped schema is populated, so this passes one explicitly.
        """
        source = make_document("doc.txt", CONSISTENT)

        summary, _ = run(settings, DocumentSchema())

        assert summary.total == 1
        assert summary.reports[0].outcome is ProcessingOutcome.NEEDS_CONFIGURATION
        assert source.exists(), "an unprocessed file must stay in Incomplete"
        assert not settings.paths.master_excel_path.exists()
        assert not list(settings.paths.complete_dir.iterdir())


class TestSuccessfulRun:
    def test_writes_both_workbooks_and_moves_the_file(
        self, settings: Settings, make_document
    ) -> None:
        source = make_document("doc.txt", CONSISTENT)

        summary, _ = run(settings, RESULT_SCHEMA)
        report = summary.reports[0]

        assert report.outcome is ProcessingOutcome.SUCCESS
        assert report.record_count == 2

        # Individual workbook, named after the source.
        individual = list(settings.paths.individual_excel_dir.glob("*.xlsx"))
        assert len(individual) == 1
        assert individual[0].stem.startswith("doc")

        # Master workbook: one row per record.
        rows = list(
            load_workbook(settings.paths.master_excel_path)["Master"].iter_rows(
                values_only=True
            )
        )
        assert len(rows) == 3  # header + two records
        assert "tournament" in rows[0]

        # Source moved, not copied.
        assert not source.exists()
        assert (settings.paths.complete_dir / "doc.txt").exists()

    def test_master_accumulates_across_runs(
        self, settings: Settings, make_document
    ) -> None:
        make_document("first.txt", CONSISTENT)
        run(settings, RESULT_SCHEMA)

        make_document("second.txt", CONSISTENT.replace("Alice", "Carol"))
        run(settings, RESULT_SCHEMA)

        rows = list(
            load_workbook(settings.paths.master_excel_path)["Master"].iter_rows(
                values_only=True
            )
        )
        assert len(rows) == 5  # header + 2 + 2
        assert len({r[0] for r in rows[1:]}) == 2  # two distinct source files


class TestErrorContainment:
    def test_one_bad_document_does_not_stop_the_others(
        self, settings: Settings, make_document
    ) -> None:
        # Distinct content, or duplicate detection would skip the later two.
        make_document("a_good.txt", CONSISTENT.replace("Alice", "Ann"))
        make_document("b_explode.txt", CONSISTENT.replace("Alice", "Ben"))
        make_document("c_good.txt", CONSISTENT.replace("Alice", "Cara"))

        summary, _ = run(settings, RESULT_SCHEMA)

        assert summary.total == 3
        assert summary.succeeded == 2

        failed = next(r for r in summary.reports if not r.succeeded)
        assert failed.outcome is ProcessingOutcome.ERROR
        assert failed.error_type == "RuntimeError"
        assert failed.traceback, "a crash must still be diagnosable"
        assert (settings.paths.incomplete_dir / "b_explode.txt").exists()

    def test_unreadable_document_is_not_reported_as_success(
        self, settings: Settings, make_document
    ) -> None:
        """Empty output must never be mistaken for a clean extraction."""
        settings = replace(
            settings, extraction=replace(settings.extraction, min_text_chars=500)
        )
        make_document("thin.txt", "tiny")

        summary, _ = run(settings, RESULT_SCHEMA)

        assert summary.reports[0].outcome is ProcessingOutcome.UNREADABLE
        assert (settings.paths.incomplete_dir / "thin.txt").exists()

    def test_mostly_image_document_is_rejected_despite_enough_characters(
        self, settings: Settings, make_document
    ) -> None:
        """The regression a real scanned PDF in this corpus exposed.

        56 pages, 3,040 characters - comfortably past any absolute character
        threshold - but only 2 pages carried text. Character count alone lets a
        96%-unreadable document through.
        """
        one_readable_page = "TOURNAMENT: Nationals\nRANK: 1 NAME: Alice" + "x" * 500
        blank_pages = "\n\n".join(" " for _ in range(20))
        make_document("mostly_scanned.txt", one_readable_page + "\n\n" + blank_pages)

        summary, _ = run(settings, RESULT_SCHEMA)
        report = summary.reports[0]

        assert report.outcome is ProcessingOutcome.UNREADABLE
        # No OCR loader claims .txt, so the unreadable verdict stands.
        assert "no usable text" in report.message
        assert (settings.paths.incomplete_dir / "mostly_scanned.txt").exists()


class TestDuplicateDetection:
    def test_identical_content_is_processed_once(
        self, settings: Settings, make_document
    ) -> None:
        """Two filenames, one document - the master must not double-count."""
        make_document("event.txt", CONSISTENT)
        make_document("event copy.txt", CONSISTENT)

        summary, _ = run(settings, RESULT_SCHEMA)

        outcomes = sorted(r.outcome.value for r in summary.reports)
        assert outcomes == ["duplicate", "success"]

        rows = list(
            load_workbook(settings.paths.master_excel_path)["Master"].iter_rows(
                values_only=True
            )
        )
        assert len(rows) == 3  # header + the two records of one document

    def test_reprocess_flag_overrides_the_ledger(
        self, settings: Settings, make_document
    ) -> None:
        make_document("event.txt", CONSISTENT)
        run(settings, RESULT_SCHEMA)

        # Same content returns; with skip_duplicates off it is processed again.
        make_document("event.txt", CONSISTENT)
        settings = replace(
            settings, behaviour=replace(settings.behaviour, skip_duplicates=False)
        )
        summary, _ = run(settings, RESULT_SCHEMA)

        assert summary.reports[0].outcome is ProcessingOutcome.SUCCESS


class TestClarification:
    def test_ambiguous_field_asks_instead_of_guessing(
        self, settings: Settings, make_document
    ) -> None:
        source = make_document("ambiguous.txt", AMBIGUOUS)

        summary, pipeline = run(settings, RESULT_SCHEMA)
        report = summary.reports[0]

        assert report.outcome is ProcessingOutcome.NEEDS_CLARIFICATION
        assert report.clarifications
        assert "tournament" in report.clarifications[0].field_name

        # Nothing written, nothing moved, question persisted for the operator.
        assert source.exists()
        assert not settings.paths.master_excel_path.exists()
        assert pipeline.clarification_store.pending_count() == 1

        stored = json.loads(pipeline.clarification_store.path.read_text(encoding="utf-8"))
        entry = next(iter(stored.values()))
        assert entry["answer"] is None
        assert entry["field"] == "tournament"
        assert entry["source_file"] == "ambiguous.txt"

    def test_answering_lets_the_document_complete(
        self, settings: Settings, make_document
    ) -> None:
        """The documented workflow: answer the JSON, re-run, done."""
        make_document("ambiguous.txt", AMBIGUOUS)
        _, pipeline = run(settings, RESULT_SCHEMA)

        answers_path = pipeline.clarification_store.path
        stored = json.loads(answers_path.read_text(encoding="utf-8"))
        for entry in stored.values():
            entry["answer"] = "Alpha Open"
        answers_path.write_text(json.dumps(stored), encoding="utf-8")

        summary, _ = run(settings, RESULT_SCHEMA)
        report = summary.reports[0]

        assert report.outcome is ProcessingOutcome.SUCCESS
        assert (settings.paths.complete_dir / "ambiguous.txt").exists()

        rows = list(
            load_workbook(settings.paths.master_excel_path)["Master"].iter_rows(
                values_only=True
            )
        )
        tournament_column = rows[0].index("tournament")
        assert all(row[tournament_column] == "Alpha Open" for row in rows[1:])


class TestValidationBlocking:
    def test_blocking_issue_prevents_the_move(
        self, settings: Settings, make_document
    ) -> None:
        schema = replace(
            RESULT_SCHEMA,
            validators=(ValidatorSpec("min_records", {"count": 99}),),
        )
        source = make_document("doc.txt", CONSISTENT)

        summary, _ = run(settings, schema)
        report = summary.reports[0]

        assert report.outcome is ProcessingOutcome.VALIDATION_FAILED
        assert source.exists()
        assert not settings.paths.master_excel_path.exists()


class TestDryRun:
    def test_writes_nothing_and_moves_nothing(
        self, settings: Settings, make_document
    ) -> None:
        settings = replace(
            settings, behaviour=replace(settings.behaviour, dry_run=True)
        )
        source = make_document("doc.txt", CONSISTENT)

        summary, pipeline = run(settings, RESULT_SCHEMA)

        assert summary.reports[0].outcome is ProcessingOutcome.SUCCESS
        assert source.exists()
        assert not settings.paths.master_excel_path.exists()
        assert not list(settings.paths.individual_excel_dir.glob("*.xlsx"))
        assert len(pipeline.ledger) == 0, "a dry run must not write to the ledger"


class TestSelection:
    def test_file_filter_limits_the_run(
        self, settings: Settings, make_document
    ) -> None:
        make_document("alpha.txt", CONSISTENT)
        make_document("beta.txt", CONSISTENT.replace("Alice", "Dana"))

        summary, _ = run(settings, RESULT_SCHEMA, only=["alpha"])

        assert summary.total == 1
        assert summary.reports[0].source_name == "alpha.txt"

    def test_limit_caps_the_run(self, settings: Settings, make_document) -> None:
        for index in range(4):
            make_document(f"doc{index}.txt", CONSISTENT.replace("Alice", f"P{index}"))

        summary, _ = run(settings, RESULT_SCHEMA, limit=2)

        assert summary.total == 2

    def test_limit_samples_at_random(self, settings: Settings, make_document) -> None:
        """A capped run should not keep exercising the same few documents."""
        for index in range(6):
            make_document(f"doc{index}.txt", CONSISTENT.replace("Alice", f"P{index}"))
        pipeline = Pipeline(settings, run_id="t", schema=RESULT_SCHEMA)

        selections = {
            tuple(p.name for p in pipeline.discover(limit=3, random_sample=True))
            for _ in range(30)
        }

        assert all(len(s) == 3 for s in selections)
        # 6-choose-3 is 20 combinations; 30 identical draws is effectively
        # impossible unless the selection is not random at all.
        assert len(selections) > 1

    def test_in_order_selection_is_deterministic(
        self, settings: Settings, make_document
    ) -> None:
        for index in range(6):
            make_document(f"doc{index}.txt", CONSISTENT.replace("Alice", f"P{index}"))
        pipeline = Pipeline(settings, run_id="t", schema=RESULT_SCHEMA)

        first = pipeline.discover(limit=3, random_sample=False)
        again = pipeline.discover(limit=3, random_sample=False)

        assert [p.name for p in first] == ["doc0.txt", "doc1.txt", "doc2.txt"]
        assert first == again

    def test_limit_above_available_returns_everything(
        self, settings: Settings, make_document
    ) -> None:
        make_document("only.txt", CONSISTENT)
        pipeline = Pipeline(settings, run_id="t", schema=RESULT_SCHEMA)

        assert len(pipeline.discover(limit=99, random_sample=True)) == 1


class TestSchemaValidation:
    def test_unknown_strategy_fails_fast(self, settings: Settings) -> None:
        """A typo in the schema must fail at startup, not mid-batch."""
        from core.errors import ConfigurationError

        broken = DocumentSchema(
            version="broken",
            document_fields=(FieldSpec(name="x", strategy="does_not_exist"),),
        )

        with pytest.raises(ConfigurationError, match="unknown strategy"):
            Pipeline(settings, run_id="t", schema=broken)
