"""The two workbooks Phase 1 produces.

``Benchmarks_Generated.xlsx``
    The deliverable. Sheet1 matches the supplied ``Benchmarks.xlsx`` exactly -
    same twelve category rows in the same order, same thirteen columns, same
    header styling - so Phase 2 can read either file with the same code.
    Supporting sheets carry the sample sizes and the raw scores behind each
    number, because a benchmark nobody can check is a benchmark nobody should
    trust.

``Benchmark_Raw_Data.xlsx``
    Every collected qualification score, plus the selection audit trail showing
    which competitions were taken, which were skipped and why.

Not one value in either file is hard-coded. Both are written from the collected
records on every run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from benchmarks.rules import (CATEGORY_LABELS, CATEGORY_ROW_ORDER,
                             RANK_ANCHORS, RANKS)
from scrapers.worldarchery.categories import ELIGIBLE_CODES
from benchmarks.statistics import MEASURES, CategoryBenchmarks
from utils.logger import get_logger
from utils.paths import ensure_dir, long_path

logger = get_logger(__name__)

__all__ = ["write_benchmark_workbook", "write_raw_workbook", "benchmark_columns"]

# Styling lifted from the supplied template so the generated file looks like it.
_HEADER_FILL = PatternFill("solid", fgColor="FF990000")
_HEADER_FONT = Font(bold=True, color="FFFFFFFF")
_BODY_FILL = PatternFill("solid", fgColor="FFFFFFFF")
_CENTRE = Alignment(horizontal="center", vertical="center")
_LEFT = Alignment(horizontal="left", vertical="center")
_THIN = Side(style="thin")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

#: Column A in the template is wide enough for the longest category label.
_LABEL_WIDTH = 30.5
_VALUE_WIDTH = 12.0


def benchmark_columns() -> tuple[str, ...]:
    """The template's column headers: ``Benchmark``, then measure by anchor.

    Derived from the rules rather than typed out, so adding a rank or a measure
    widens the sheet automatically.
    """
    anchors = [RANK_ANCHORS[rank] for rank in RANKS]
    return ("Benchmark",) + tuple(
        f"{code}({anchor})" for code, _ in MEASURES for anchor in anchors
    )


def _style_header(sheet: Worksheet, columns: Sequence[str]) -> None:
    for index, name in enumerate(columns, start=1):
        cell = sheet.cell(row=1, column=index, value=name)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = _CENTRE
        cell.border = _BORDER
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}1"
    sheet.freeze_panes = "A2"


def _write_table(
    sheet: Worksheet,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    label_column: bool = True,
) -> None:
    """Header plus body, styled like the template."""
    _style_header(sheet, columns)
    for row_index, values in enumerate(rows, start=2):
        for column_index, value in enumerate(values, start=1):
            cell = sheet.cell(row=row_index, column=column_index, value=value)
            cell.fill = _BODY_FILL
            cell.border = _BORDER
            cell.alignment = (
                _LEFT if (label_column and column_index == 1) else _CENTRE
            )
            if isinstance(value, float):
                cell.number_format = "0.00"

    sheet.column_dimensions["A"].width = _LABEL_WIDTH if label_column else _VALUE_WIDTH
    for index in range(2 if label_column else 1, len(columns) + 1):
        sheet.column_dimensions[get_column_letter(index)].width = _VALUE_WIDTH


# ---------------------------------------------------------------------------
# The benchmark workbook
# ---------------------------------------------------------------------------


def _benchmark_rows(benchmarks: dict[str, CategoryBenchmarks],
                    order: Sequence[str] | None = None) -> list[list[Any]]:
    """One row per category, in the template's row order.

    A category with no collected scores still gets its row, with blanks. A
    silently missing row would be far harder to notice than an empty one.

    *order* narrows which categories appear. The full workbook keeps all
    twelve; a per-distance workbook passes only its own, because a 50 m sheet
    listing six dashed-out recurve rows is worse than no split at all - it
    reads as six categories with no data rather than six that belong on a
    different sheet.
    """
    rows: list[list[Any]] = []
    for code in (order or CATEGORY_ROW_ORDER):
        category = benchmarks.get(code)
        row: list[Any] = [CATEGORY_LABELS[code]]
        for measure, _ in MEASURES:
            for rank in RANKS:
                row.append(category.value(measure, rank) if category else None)
        rows.append(row)
    return rows


def _sample_rows(benchmarks: dict[str, CategoryBenchmarks]) -> list[list[Any]]:
    """How many scores stand behind each benchmark, and over what span."""
    rows: list[list[Any]] = []
    for code in CATEGORY_ROW_ORDER:
        category = benchmarks.get(code)
        for rank in RANKS:
            benchmark = category.by_rank.get(rank) if category else None
            if benchmark is None:
                rows.append([CATEGORY_LABELS[code], code, rank, RANK_ANCHORS[rank], 0, "", "no"])
                continue
            rows.append(
                [
                    CATEGORY_LABELS[code],
                    code,
                    rank,
                    benchmark.anchor,
                    benchmark.sample_size,
                    ", ".join(str(s) for s in benchmark.scores),
                    "yes" if benchmark.short_sample else "no",
                ]
            )
    return rows


def write_benchmark_workbook(
    benchmarks: dict[str, CategoryBenchmarks], path: Path,
    order: Sequence[str] | None = None,
) -> Path:
    """Write the benchmark deliverable to *path*, replacing any existing file."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sheet1"
    _write_table(sheet, benchmark_columns(), _benchmark_rows(benchmarks, order))

    samples = workbook.create_sheet("Sample Detail")
    _write_table(
        samples,
        (
            "Benchmark",
            "Category Code",
            "Rank",
            "Rating Anchor",
            "Scores Used",
            "Scores (newest first)",
            "Short Sample",
        ),
        _sample_rows(benchmarks),
    )

    ensure_dir(path.parent)
    workbook.save(long_path(path))
    logger.info("Wrote benchmark workbook %s", path.name)
    return path


# ---------------------------------------------------------------------------
# The raw dataset workbook
# ---------------------------------------------------------------------------


def write_raw_workbook(
    score_rows: Sequence[dict[str, Any]],
    decision_rows: Sequence[dict[str, Any]],
    path: Path,
) -> Path:
    """Write the collected scores and the selection audit trail to *path*."""
    workbook = Workbook()

    scores_sheet = workbook.active
    scores_sheet.title = "Qualification Scores"
    if score_rows:
        columns = list(score_rows[0])
        _write_table(
            scores_sheet,
            columns,
            [[row.get(name) for name in columns] for row in score_rows],
            label_column=False,
        )
    else:
        _style_header(scores_sheet, ["Qualification Scores"])

    audit_sheet = workbook.create_sheet("Competition Selection")
    if decision_rows:
        columns = list(decision_rows[0])
        _write_table(
            audit_sheet,
            columns,
            [[row.get(name) for name in columns] for row in decision_rows],
            label_column=False,
        )
    else:
        _style_header(audit_sheet, ["Competition Selection"])

    ensure_dir(path.parent)
    workbook.save(long_path(path))
    logger.info("Wrote raw benchmark dataset %s (%d scores)", path.name, len(score_rows))
    return path


# ---------------------------------------------------------------------------
# One workbook a distance
# ---------------------------------------------------------------------------
#
# The twelve categories are shot at three distances, and a coach working with
# sub junior recurve has no use for the compound 50 m rows sitting above them.
# The distance is not a property of the benchmark - it follows from the bow and
# the age section, exactly as it does domestically - so it is derived here
# rather than stored, and cannot drift out of step with the categories.

def categories_by_distance() -> dict[str, tuple[str, ...]]:
    """``"50m"`` -> the category codes shot at it, in the sheet's row order."""
    grouped: dict[str, list[str]] = {}
    for code in CATEGORY_ROW_ORDER:
        grouped.setdefault(ELIGIBLE_CODES[code].event_distance, []).append(code)
    return {distance: tuple(codes) for distance, codes in grouped.items()}


class WorkbookLocked(RuntimeError):
    """The target file is open in Excel and cannot be replaced."""


def write_if_free(benchmarks: dict[str, "CategoryBenchmarks"],
                  path: Path,
                  order: "Sequence[str] | None" = None) -> Path | None:
    """Write, or return None when the file is held open by Excel.

    A locked workbook must not take the whole run down: the other outputs are
    independent of it, and losing five valid files because one is open on
    someone's screen is the wrong trade. The caller reports what was skipped.
    """
    try:
        return write_benchmark_workbook(benchmarks, path, order)
    except PermissionError:
        logger.warning("%s is open elsewhere; left unchanged", path.name)
        return None


def write_distance_workbooks(benchmarks: dict[str, "CategoryBenchmarks"],
                             directory: Path,
                             stem: str = "Benchmarks") -> dict[str, Path]:
    """One workbook per distance, each holding only its own categories.

    Returns ``{"50m": path, ...}``. A distance whose categories produced no
    benchmark at all is skipped rather than written empty - an empty sheet
    invites the reader to conclude the scores are zero.
    """
    written: dict[str, Path] = {}
    for distance, codes in sorted(categories_by_distance().items()):
        subset = {code: benchmarks[code] for code in codes if code in benchmarks}
        if not subset:
            continue
        path = directory / f"{stem}_{distance}.xlsx"
        if write_if_free(subset, path, codes) is not None:
            written[distance] = path
    return written
