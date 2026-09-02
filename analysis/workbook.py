"""Writing the performance analysis workbooks.

Sheet1 follows the supplied sample: a player block, then the metrics block, then
one column per competition ordered newest to oldest, with the competition's name,
age level and date in the header. A competition the athlete did not enter is
written as ``0``, as the sample does.

Two differences from the sample, both requested: an ``AAI ID`` column is
included, and a second sheet records how each athlete was matched and
benchmarked so any number in Sheet1 can be traced without re-running anything.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from analysis.merge import DroppedScore
from analysis.pipeline import AthleteRow, WorkbookData
from utils.logger import get_logger
from utils.paths import ensure_dir, long_path

logger = get_logger(__name__)

__all__ = ["write_workbook", "PLAYER_COLUMNS"]

# Styling taken from the sample: bold white on a dark orange header band.
_HEADER_FILL = PatternFill("solid", fgColor="FFB45F06")
_HEADER_FONT = Font(bold=True, color="FFFFFFFF")
_HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=False)

#: The fixed columns, in the sample's order. ``AAI ID`` is the one addition.
PLAYER_COLUMNS: tuple[str, ...] = (
    "PlayerName",
    "AAI ID",
    "DOB",
    "Age",
    "Category",
    "Gender",
    "State/Unit",
    "Event",
    "Compcount",
    "Final Points",
    "Potential Points",
    "Form Points",
    "Average Points",
    "Average Score",
    "Potential Score",
    "Form Score",
)

#: Scores are whole numbers in the sample; points carry two decimals.
_SCORE_DP = 0
_POINT_DP = 2

_WIDE = {"PlayerName": 24.0, "State/Unit": 26.0, "AAI ID": 13.0, "DOB": 11.0}
_DEFAULT_WIDTH = 11.0
_COMPETITION_WIDTH = 16.0


def _round(value: float | None, places: int) -> float | int | None:
    if value is None:
        return None
    rounded = round(float(value), places)
    return int(rounded) if places == 0 else rounded


def _player_values(row: AthleteRow) -> list[Any]:
    metrics = row.metrics
    return [
        row.name,
        row.aai_id,
        row.dob,
        row.age,
        row.category,
        _gender(row.gender),
        row.state,
        row.event,
        metrics.competition_count,
        _round(metrics.final_points, _POINT_DP),
        _round(metrics.potential_points, _POINT_DP),
        _round(metrics.form_points, _POINT_DP),
        _round(metrics.average_points, _POINT_DP),
        _round(metrics.average, _SCORE_DP),
        _round(metrics.potential, _SCORE_DP),
        _round(metrics.form, _SCORE_DP),
    ]


def _gender(value: str) -> str:
    text = (value or "").strip().casefold()
    if text.startswith("m"):
        return "Men"
    if text.startswith("f") or text.startswith("w"):
        return "Women"
    return ""


def _write_header(sheet: Worksheet, columns: Sequence[str], row: int = 1) -> None:
    for index, name in enumerate(columns, start=1):
        cell = sheet.cell(row=row, column=index, value=name)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = _HEADER_ALIGN
    # Freeze below the header wherever it ended up, so run notes above it stay
    # on screen with the table.
    sheet.freeze_panes = f"B{row + 1}"


def _write_main_sheet(sheet: Worksheet, data: WorkbookData) -> None:
    headers = list(PLAYER_COLUMNS) + [c.header for c in data.competitions]
    _write_header(sheet, headers)

    for row_index, athlete in enumerate(data.athletes, start=2):
        values = _player_values(athlete)
        for column_index, value in enumerate(values, start=1):
            cell = sheet.cell(row=row_index, column=column_index, value=value)
            if PLAYER_COLUMNS[column_index - 1] == "DOB" and value is not None:
                cell.number_format = "d-mmm-yy"

        for offset, competition in enumerate(data.competitions):
            score = athlete.scores_by_competition.get(competition.key)
            # 0 marks "did not enter", matching the sample.
            sheet.cell(
                row=row_index,
                column=len(PLAYER_COLUMNS) + 1 + offset,
                value=_round(score, _SCORE_DP) if score is not None else 0,
            )

    for index, name in enumerate(headers, start=1):
        width = _WIDE.get(name, _DEFAULT_WIDTH if index <= len(PLAYER_COLUMNS) else _COMPETITION_WIDTH)
        sheet.column_dimensions[get_column_letter(index)].width = width


_REPORT_COLUMNS: tuple[str, ...] = (
    "PlayerName",
    "AAI ID",
    "Category",
    "Benchmark Row",
    "Competitions",
    "Scores (newest first)",
    "Notes",
)


def _write_report_sheet(sheet: Worksheet, data: WorkbookData,
                        run_notes: Sequence[str] = ()) -> None:
    """How each athlete was matched, categorised and benchmarked.

    *run_notes* describe the whole run rather than one athlete - which scores
    were in scope, and why. They go above the table, because a reader who does
    not know a two-year window was applied will read every number here as
    covering the archive.
    """
    first = 1
    for note in run_notes:
        cell = sheet.cell(row=first, column=1, value=note)
        cell.font = Font(bold=True)
        first += 1
    if run_notes:
        first += 1                              # a blank row before the table

    _write_header(sheet, _REPORT_COLUMNS, row=first)
    order = {c.key: i for i, c in enumerate(data.competitions)}

    for row_index, athlete in enumerate(data.athletes, start=first + 1):
        ordered = sorted(athlete.scores_by_competition.items(), key=lambda kv: order.get(kv[0], 0))
        values = (
            athlete.name,
            athlete.aai_id,
            athlete.category,
            athlete.benchmark_label,
            athlete.metrics.competition_count,
            # Full precision, because Sheet1 rounds competition cells to whole
            # numbers and a multi-round average is often a repeating fraction.
            ", ".join(f"{score:.2f}" for _, score in ordered),
            "; ".join(athlete.notes),
        )
        for column_index, value in enumerate(values, start=1):
            sheet.cell(row=row_index, column=column_index, value=value)

    for index, name in enumerate(_REPORT_COLUMNS, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = (
            42.0 if name in {"Scores (newest first)", "Notes", "Benchmark Row"} else 20.0
        )


def _write_excluded_sheet(sheet: Worksheet, dropped: Sequence[DroppedScore]) -> None:
    columns = ("AAI ID", "Player Name", "Competition", "Date", "Score", "Reason")
    _write_header(sheet, columns)
    for row_index, item in enumerate(dropped, start=2):
        record = item.as_row()
        for column_index, name in enumerate(columns, start=1):
            sheet.cell(row=row_index, column=column_index, value=record[name])
    for index, name in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = (
            46.0 if name in {"Competition", "Reason"} else 16.0
        )


def _write_conflicts_sheet(sheet: Worksheet, conflicts: Sequence[Any]) -> None:
    """AAI ids that name more than one athlete, for the source data to be fixed."""
    columns = ("AAI ID", "Dominant Name", "Rows", "Other Name", "Other Rows", "Handling")
    _write_header(sheet, columns)
    for row_index, conflict in enumerate(conflicts, start=2):
        record = conflict.as_row()
        for column_index, name in enumerate(columns, start=1):
            sheet.cell(row=row_index, column=column_index, value=record[name])
    for index, name in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = (
            30.0 if "Name" in name or name == "Handling" else 14.0
        )


def write_workbook(
    data: WorkbookData,
    path: Path,
    dropped: Sequence[DroppedScore] = (),
    conflicts: Sequence[Any] = (),
    run_notes: Sequence[str] = (),
) -> Path:
    """Write one distance's performance analysis to *path*."""
    workbook = Workbook()
    _write_main_sheet(workbook.active, data)
    workbook.active.title = "Sheet1"
    _write_report_sheet(workbook.create_sheet("Athlete Report"), data,
                        run_notes)

    athlete_ids = {a.aai_id for a in data.athletes}
    relevant = [item for item in dropped if item.aai_id in athlete_ids]
    if relevant:
        _write_excluded_sheet(workbook.create_sheet("Excluded Scores"), relevant)

    affecting = [c for c in conflicts if c.aai_id in athlete_ids]
    if affecting:
        _write_conflicts_sheet(workbook.create_sheet("ID Conflicts"), affecting)

    ensure_dir(path.parent)
    workbook.save(long_path(path))
    logger.info(
        "Wrote %s: %d athletes, %d competition columns",
        path.name,
        data.athlete_count,
        len(data.competitions),
    )
    return path
