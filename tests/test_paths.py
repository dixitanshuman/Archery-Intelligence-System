"""Tests for the path helpers.

These cover the Windows failure modes that actually bite this project: paths
past MAX_PATH, and output names derived from very long source filenames.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from utils.paths import (
    atomic_replace,
    long_path,
    path_exists,
    safe_stem,
    strip_long_path,
    unique_path,
)

IS_WINDOWS = os.name == "nt"


class TestLongPath:
    def test_returns_absolute(self, tmp_path: Path) -> None:
        assert long_path("relative.txt").is_absolute()

    @pytest.mark.skipif(not IS_WINDOWS, reason="extended-length prefix is Windows-only")
    def test_applies_extended_prefix(self, tmp_path: Path) -> None:
        assert str(long_path(tmp_path / "a.txt")).startswith("\\\\?\\")

    @pytest.mark.skipif(not IS_WINDOWS, reason="extended-length prefix is Windows-only")
    def test_is_idempotent(self, tmp_path: Path) -> None:
        once = long_path(tmp_path / "a.txt")
        assert long_path(once) == once

    def test_round_trips_through_strip(self, tmp_path: Path) -> None:
        original = (tmp_path / "a.txt").resolve()
        assert strip_long_path(long_path(original)) == original

    @pytest.mark.skipif(not IS_WINDOWS, reason="MAX_PATH is a Windows limit")
    def test_reads_and_writes_past_max_path(self, tmp_path: Path) -> None:
        """The regression this whole helper exists for.

        A file whose absolute path exceeds 260 characters is invisible to plain
        Python file APIs; several documents in this corpus are in that range.
        """
        deep = tmp_path
        for _ in range(4):
            deep = deep / ("d" * 50)
        os.makedirs(long_path(deep), exist_ok=True)

        target = deep / ("f" * 60 + ".txt")
        assert len(str(target)) > 260, "test needs a path past the limit"

        long_path(target).write_text("payload", encoding="utf-8")

        assert path_exists(target)
        assert long_path(target).read_text(encoding="utf-8") == "payload"
        # The bug being guarded against: the plain API denies the file exists.
        assert not target.exists()


class TestSafeStem:
    def test_keeps_short_names_intact(self) -> None:
        assert safe_stem("Invoice123.pdf") == "Invoice123"

    def test_bounds_length(self) -> None:
        assert len(safe_stem("x" * 400, max_length=90)) <= 90

    def test_strips_illegal_characters(self) -> None:
        assert not set(safe_stem('a:b/c*d?e"f.pdf')) & set(r'<>:"/\|?*')

    def test_normalises_en_dashes(self) -> None:
        """Source names here use en-dashes; output names should be ASCII."""
        assert "–" not in safe_stem("World Games – Chengdu.pdf")

    def test_long_names_stay_distinct(self) -> None:
        """Truncation must not collapse two documents onto one workbook."""
        base = "Selection Trial for the Indian Compound Archery Team " * 4
        assert safe_stem(base + "A.pdf", 90) != safe_stem(base + "B.pdf", 90)

    def test_disambiguator_separates_identical_names(self) -> None:
        a = safe_stem("Results.pdf", disambiguator="hash-a")
        b = safe_stem("Results.pdf", disambiguator="hash-b")
        assert a != b

    def test_never_returns_empty(self) -> None:
        assert safe_stem("...")
        assert safe_stem("")

    def test_rejects_unusable_max_length(self) -> None:
        with pytest.raises(ValueError):
            safe_stem("name", max_length=4)


class TestUniquePath:
    def test_returns_input_when_free(self, tmp_path: Path) -> None:
        target = tmp_path / "free.xlsx"
        assert unique_path(target) == target

    def test_avoids_clobbering(self, tmp_path: Path) -> None:
        target = tmp_path / "taken.xlsx"
        target.write_text("original", encoding="utf-8")

        alternative = unique_path(target)

        assert alternative != target
        assert alternative.name == "taken (1).xlsx"
        assert target.read_text(encoding="utf-8") == "original"


class TestAtomicReplace:
    def test_commits_on_success(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        with atomic_replace(target) as tmp:
            long_path(tmp).write_text("new", encoding="utf-8")
        assert target.read_text(encoding="utf-8") == "new"

    def test_leaves_target_untouched_on_failure(self, tmp_path: Path) -> None:
        target = tmp_path / "out.txt"
        target.write_text("original", encoding="utf-8")

        with pytest.raises(RuntimeError):
            with atomic_replace(target) as tmp:
                long_path(tmp).write_text("partial", encoding="utf-8")
                raise RuntimeError("write failed midway")

        assert target.read_text(encoding="utf-8") == "original"
        assert not list(tmp_path.glob(".*tmp"))
