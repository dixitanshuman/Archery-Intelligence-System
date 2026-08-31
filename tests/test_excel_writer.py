"""Tests for the Excel writers.

The master workbook's append semantics are the highest-risk part of the output
layer: getting them wrong loses data that has already been extracted.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook

from config import ExcelConfig
from core.models import (
    ExtractedRecord,
    ExtractionResult,
    ExtractionStatus,
    FieldValue,
    Severity,
    ValidationIssue,
)
from processors.excel_writer import (
    IndividualExcelWriter,
    MasterExcelWriter,
    build_master_rows,
)


@pytest.fixture
def config() -> ExcelConfig:
    return ExcelConfig()


def make_result(record_count: int = 2) -> ExtractionResult:
    """A result with document fields and a couple of records."""
    result = ExtractionResult(
        status=ExtractionStatus.SUCCESS,
        document_fields={"tournament": FieldValue(value="Nationals", confidence=1.0)},
        extractor_name="test",
        page_count=3,
    )
    for index in range(record_count):
        record = ExtractedRecord(record_type="Result", index=index)
        record.set("rank", FieldValue(value=index + 1, confidence=1.0))
        record.set("name", FieldValue(value=f"Archer {index}", confidence=0.9))
        result.records.append(record)
    return result


def read_sheet(path: Path, sheet: str) -> list[list]:
    workbook = load_workbook(path)
    return [list(row) for row in workbook[sheet].iter_rows(values_only=True)]


class TestIndividualExcelWriter:
    def test_writes_expected_sheets(self, config: ExcelConfig, tmp_path: Path) -> None:
        writer = IndividualExcelWriter(config)
        target = tmp_path / "out.xlsx"

        writer.write(
            make_result(),
            output_path=target,
            source_name="doc.pdf",
            source_sha256="abc123",
            run_id="run-1",
        )

        names = load_workbook(target).sheetnames
        assert "Result" in names
        assert config.document_sheet_name in names
        assert config.provenance_sheet_name in names

    def test_record_sheet_merges_document_fields(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        writer = IndividualExcelWriter(config)
        target = tmp_path / "out.xlsx"
        writer.write(
            make_result(),
            output_path=target,
            source_name="doc.pdf",
            source_sha256="abc",
            run_id="r",
        )

        rows = read_sheet(target, "Result")
        assert rows[0] == ["tournament", "rank", "name"]
        assert rows[1] == ["Nationals", 1, "Archer 0"]
        assert len(rows) == 3  # header + two records

    def test_provenance_records_confidence(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        writer = IndividualExcelWriter(config)
        target = tmp_path / "out.xlsx"
        writer.write(
            make_result(1),
            output_path=target,
            source_name="doc.pdf",
            source_sha256="abc",
            run_id="r",
        )

        rows = read_sheet(target, config.provenance_sheet_name)
        confidences = [row[4] for row in rows[1:]]
        assert 0.9 in confidences

    def test_issues_sheet_only_when_issues_exist(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        result = make_result(1)
        clean = tmp_path / "clean.xlsx"
        IndividualExcelWriter(config).write(
            result, output_path=clean, source_name="d.pdf", source_sha256="a", run_id="r"
        )
        assert config.issues_sheet_name not in load_workbook(clean).sheetnames

        result.add_issue(
            ValidationIssue(code="bad", message="nope", severity=Severity.WARNING)
        )
        dirty = tmp_path / "dirty.xlsx"
        IndividualExcelWriter(config).write(
            result, output_path=dirty, source_name="d.pdf", source_sha256="a", run_id="r"
        )
        assert config.issues_sheet_name in load_workbook(dirty).sheetnames

    def test_output_name_is_bounded_and_distinct(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        """Long source names must not produce unopenable output paths."""
        writer = IndividualExcelWriter(config)
        long_name = "A very long tournament name " * 10 + ".pdf"

        first = writer.output_path(tmp_path, long_name, "hash-one")
        second = writer.output_path(tmp_path, long_name, "hash-two")

        assert len(first.stem) <= config.max_output_stem_length
        assert first != second  # same name, different content -> different files


class TestMasterExcelWriter:
    def test_creates_workbook_on_first_append(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        master = tmp_path / "Master_Results.xlsx"
        writer = MasterExcelWriter(config, master)

        added = writer.append([{"source_file": "a.pdf", "rank": 1}])

        assert added == 1
        assert master.exists()
        assert read_sheet(master, config.master_sheet_name)[0][0] == "source_file"

    def test_appends_without_overwriting(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        master = tmp_path / "Master_Results.xlsx"
        writer = MasterExcelWriter(config, master)

        writer.append([{"source_file": "a.pdf", "rank": 1}])
        writer.append([{"source_file": "b.pdf", "rank": 2}])
        writer.append([{"source_file": "c.pdf", "rank": 3}])

        rows = read_sheet(master, config.master_sheet_name)
        assert len(rows) == 4  # header + three rows
        sources = [row[0] for row in rows[1:]]
        assert sources == ["a.pdf", "b.pdf", "c.pdf"]

    def test_new_columns_are_added_without_breaking_old_rows(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        """A schema gaining a field must not corrupt existing history."""
        master = tmp_path / "Master_Results.xlsx"
        writer = MasterExcelWriter(config, master)

        writer.append([{"source_file": "a.pdf", "rank": 1}])
        writer.append([{"source_file": "b.pdf", "rank": 2, "brand new": "value"}])

        rows = read_sheet(master, config.master_sheet_name)
        header = rows[0]
        assert "brand new" in header

        new_column = header.index("brand new")
        assert rows[1][new_column] is None  # old row left blank, not shifted
        assert rows[2][new_column] == "value"
        assert rows[1][header.index("source_file")] == "a.pdf"

    def test_replace_swaps_a_documents_rows_instead_of_adding_a_copy(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        """Re-extracting a document must not leave two copies of it behind.

        This is the defect that put 6,126 duplicate rows in the real master:
        --reprocess switches the ledger's duplicate check off, and the append
        was unconditional.
        """
        master = tmp_path / "Master_Results.xlsx"
        writer = MasterExcelWriter(config, master)

        writer.append([{"source_file": "a.pdf", "source_sha256": "aaa", "total": 600}])
        writer.append([{"source_file": "b.pdf", "source_sha256": "bbb", "total": 610}])

        # a.pdf re-extracted, this time reading 620.
        writer.append(
            [{"source_file": "a.pdf", "source_sha256": "aaa", "total": 620}],
            replace_source_sha256="aaa",
        )

        rows = read_sheet(master, config.master_sheet_name)
        header = rows[0]
        sha = header.index("source_sha256")
        total = header.index("total")
        body = rows[1:]

        assert len(body) == 2, "the re-extracted document should not be duplicated"
        assert [r[sha] for r in body].count("aaa") == 1
        assert [r[total] for r in body if r[sha] == "aaa"] == [620]
        # The untouched document keeps its row, and its value.
        assert [r[total] for r in body if r[sha] == "bbb"] == [610]

    def test_replace_of_unseen_document_is_a_plain_append(
        self, config: ExcelConfig, tmp_path: Path
    ) -> None:
        master = tmp_path / "Master_Results.xlsx"
        writer = MasterExcelWriter(config, master)

        writer.append([{"source_file": "a.pdf", "source_sha256": "aaa", "total": 600}])
        writer.append(
            [{"source_file": "c.pdf", "source_sha256": "ccc", "total": 640}],
            replace_source_sha256="ccc",
        )

        rows = read_sheet(master, config.master_sheet_name)
        assert len(rows[1:]) == 2

    def test_empty_append_is_a_no_op(self, config: ExcelConfig, tmp_path: Path) -> None:
        master = tmp_path / "Master_Results.xlsx"
        assert MasterExcelWriter(config, master).append([]) == 0
        assert not master.exists()

    def test_rejects_append_past_row_limit(self, tmp_path: Path) -> None:
        config = ExcelConfig(max_master_rows=2)
        writer = MasterExcelWriter(config, tmp_path / "Master_Results.xlsx")
        writer.append([{"source_file": "a.pdf"}, {"source_file": "b.pdf"}])

        from core.errors import MasterWorkbookError

        with pytest.raises(MasterWorkbookError, match="limit"):
            writer.append([{"source_file": "c.pdf"}])


class TestBuildMasterRows:
    def test_one_row_per_record(self, config: ExcelConfig) -> None:
        rows = build_master_rows(
            make_result(3),
            source_name="doc.pdf",
            source_sha256="abc",
            run_id="r1",
            config=config,
        )

        assert len(rows) == 3
        assert all(row["source_file"] == "doc.pdf" for row in rows)
        assert all(row["tournament"] == "Nationals" for row in rows)
        assert [row["record_index"] for row in rows] == [0, 1, 2]

    def test_recordless_document_still_contributes_a_row(
        self, config: ExcelConfig
    ) -> None:
        """The master stays a complete account of what was processed."""
        rows = build_master_rows(
            make_result(0),
            source_name="doc.pdf",
            source_sha256="abc",
            run_id="r1",
            config=config,
        )

        assert len(rows) == 1
        assert rows[0]["record_type"] == "(document)"
