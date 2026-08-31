"""The squad's performance against the benchmark table, as a workbook.

    python build_vbf_performance.py
    python build_vbf_performance.py --status     # report, write nothing

Writes ``Results/VBF Performance Report.xlsx``: every squad member scored
Potential, Average, Form and Final out of 100 against the benchmark anchors for
their exact category, national and international kept apart, one sheet for the
squad and one for each distance.

**It reads the same layer the dossiers do.** `vbf_dossier.data` already builds
each athlete's sections and scores them, so the workbook and the PDF cannot
disagree - a number a coach reads here is the number on that athlete's page.
The alternative was `build_performance_analysis.py`, which is the older path
and still expects ``Master_Results_International.xlsx``; that workbook was
retired with the legacy archive, and reviving it to feed a new report would
have meant maintaining a file the pipeline no longer produces.

**Every section is a row, not every athlete.** An archer who has shot Sub
Junior, Junior and Senior appears three times, because those are three
standards measured against three different benchmark tables. Summing or
averaging them would produce a number that describes no round anyone shot.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from benchmarks.rules import RANKS, RANK_ANCHORS
from config import Settings
from database.connection import fetch_all
from utils.logger import get_logger, setup_logging
from utils.paths import long_path
from vbf_dossier.data import Dossier, Segment, load_squad_dossiers

logger = get_logger("build_vbf_performance")

OUTPUT_NAME = "VBF Performance Report.xlsx"

_HEADER_FILL = PatternFill("solid", fgColor="FF2F2C26")
_HEADER_FONT = Font(bold=True, color="FFFFFFFF")
_CENTRE = Alignment(horizontal="center", vertical="center")
_LEFT = Alignment(horizontal="left", vertical="center")

#: Band colours for the Final column, matching the dossier pages exactly.
_BANDS = ((75, "FFE9F5EA"), (50, "FFFAF0DA"), (0, "FFFBEAE8"))

COLUMNS = (
    ("Player", 26), ("AAI ID", 12), ("State", 16), ("Gender", 9), ("Age", 6),
    ("Bow", 10), ("Section", 12), ("Distance", 9), ("Benchmark table", 9),
    ("Archive", 13), ("Comps", 7), ("Rounds", 7), ("Span", 11),
    ("Best", 7), ("Potential", 10), ("Average", 10), ("Form", 9),
    ("Final", 8),
    ("Potential score", 15), ("Average score", 14), ("Form score", 12),
    ("Level estimate", 14), ("World top 10%", 13), ("Gap to top 10%", 14),
    ("Bracket win %", 13), ("Arrow average", 13), ("Classification", 24),
)


def _band_fill(points: float | None) -> PatternFill | None:
    if points is None:
        return None
    value = round(points)
    for floor, colour in _BANDS:
        if value > floor or floor == 0:
            return PatternFill("solid", fgColor=colour)
    return None


def _rows_for(dossier: Dossier, segment: Segment) -> list[list]:
    """One row per archive that has any round in this section."""
    rows: list[list] = []
    for block in (segment.national, segment.international):
        if not block.has_data:
            continue
        level = segment.profile.level.headline
        gap = (None if level is None or segment.world_top is None
               else round(level - segment.world_top, 1))
        span = ("" if block.first is None else
                (str(block.first.year) if block.first.year == block.last.year
                 else f"{block.first.year}–{block.last.year}"))
        rows.append([
            dossier.name, dossier.aai_id, dossier.state, dossier.gender,
            dossier.age, segment.bow_style, segment.age_level,
            f"{segment.distance_m} m" if segment.distance_m else "",
            segment.category_code,
            block.archive.title(), block.competitions, block.rounds, span,
            block.best,
            _round(block.potential.points), _round(block.average.points),
            _round(block.form.points), _round(block.final_points),
            _round(block.potential.score, 1), _round(block.average.score, 1),
            _round(block.form.score, 1),
            _round(level, 1), _round(segment.world_top, 1), gap,
            _round(segment.stats.win_rate), _round(segment.stats.arrow_average, 2),
            segment.talent.classification,
        ])
    return rows


def _round(value, digits: int = 0):
    if value is None:
        return None
    return round(float(value), digits) if digits else round(float(value))


def _write_sheet(workbook: Workbook, title: str, rows: list[list],
                 note: str = "") -> None:
    sheet = workbook.create_sheet(title)
    start = 1
    if note:
        sheet.cell(row=1, column=1, value=note).font = Font(italic=True,
                                                            color="FF5B564C")
        sheet.merge_cells(start_row=1, start_column=1, end_row=1,
                          end_column=len(COLUMNS))
        start = 3

    for index, (name, width) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=start, column=index, value=name)
        cell.fill, cell.font, cell.alignment = _HEADER_FILL, _HEADER_FONT, _CENTRE
        sheet.column_dimensions[get_column_letter(index)].width = width

    final_column = [c for c, _ in COLUMNS].index("Final") + 1
    for offset, row in enumerate(rows, start=start + 1):
        for index, value in enumerate(row, start=1):
            cell = sheet.cell(row=offset, column=index, value=value)
            cell.alignment = _LEFT if index <= 3 else _CENTRE
        fill = _band_fill(row[final_column - 1])
        if fill is not None:
            cell = sheet.cell(row=offset, column=final_column)
            cell.fill = fill
            cell.font = Font(bold=True)

    sheet.freeze_panes = sheet.cell(row=start + 1, column=4)
    sheet.auto_filter.ref = (
        f"A{start}:{get_column_letter(len(COLUMNS))}{start + len(rows)}")


def _benchmark_sheet(workbook: Workbook) -> None:
    """The anchors the report was scored against, so it stands on its own.

    A points column means nothing without the table behind it, and that table
    changes: the scale was 100/95/90/50 until this revision. A reader six
    months from now needs to know which one produced these numbers.
    """
    sheet = workbook.create_sheet("Benchmarks in force")
    header = ["Category", "Code", "Distance", "Measure"] + [
        f"{RANK_ANCHORS[rank]} (rank {rank})" for rank in RANKS]
    for index, name in enumerate(header, start=1):
        cell = sheet.cell(row=1, column=index, value=name)
        cell.fill, cell.font, cell.alignment = _HEADER_FILL, _HEADER_FONT, _CENTRE
        sheet.column_dimensions[get_column_letter(index)].width = (
            30 if index == 1 else 14)

    anchors = fetch_all("""
        select c.label, c.category_code, c.distance_m, a.measure, a.anchor,
               a.score
        from benchmark_anchors a
        join benchmark_categories c on c.category_code = a.category_code
        order by c.sort_order, a.measure, a.anchor desc
    """)
    grouped: dict[tuple, dict] = {}
    for row in anchors:
        key = (row["label"], row["category_code"], row["distance_m"],
               row["measure"])
        grouped.setdefault(key, {})[int(row["anchor"])] = float(row["score"])

    names = {"P": "Potential", "A": "Average", "F": "Form"}
    for offset, (key, scores) in enumerate(grouped.items(), start=2):
        label, code, distance, measure = key
        values = [label, code, f"{distance} m", names.get(measure, measure)]
        values += [scores.get(RANK_ANCHORS[rank]) for rank in RANKS]
        for index, value in enumerate(values, start=1):
            cell = sheet.cell(row=offset, column=index, value=value)
            cell.alignment = _LEFT if index == 1 else _CENTRE


def build(*, status_only: bool = False) -> Path | None:
    dossiers = [d for d in load_squad_dossiers() if d.has_data]

    everything: list[list] = []
    for dossier in dossiers:
        for segment in dossier.segments:
            everything.extend(_rows_for(dossier, segment))

    national = [r for r in everything if r[9] == "National"]
    national.sort(key=lambda r: (r[17] is None, -(r[17] or 0)))

    print(f"\n{len(dossiers)} squad members with results")
    print(f"{len(everything)} rows - {len(national)} national, "
          f"{len(everything) - len(national)} international")
    scored = [r[17] for r in national if r[17] is not None]
    if scored:
        print(f"national Final: min {min(scored)}, max {max(scored)}, "
              f"median {sorted(scored)[len(scored) // 2]}")

    if status_only:
        print("\nStatus only; nothing written.\n")
        return None

    workbook = Workbook()
    workbook.remove(workbook.active)

    _write_sheet(workbook, "Squad", national,
                 "Every squad member's national record, one row per age "
                 "section, ranked by Final points. International rows are on "
                 "the 'International' sheet - the two are never pooled. "
                 "Points and Classification answer different questions and "
                 "will disagree: points are measured against the benchmark "
                 "table for the athlete's own age section, the classification "
                 "against the whole world field at that bow, gender and "
                 "distance. Compound is shot at 50 m at every age, so a "
                 "compound Sub Junior is classified against senior world "
                 "results - Ekta Rani reads Final 88 and DEVELOPMENT "
                 "REQUIRED for exactly that reason, and neither figure is "
                 "wrong.")

    for distance in ("50m", "60m", "70m"):
        label = f"{distance[:-1]} m"
        rows = [r for r in national if r[7] == label]
        if rows:
            _write_sheet(workbook, distance, rows,
                         f"National sections shot at {label}, ranked by Final "
                         f"points and scored against the {label} benchmark "
                         f"table.")

    abroad = [r for r in everything if r[9] == "International"]
    abroad.sort(key=lambda r: (r[17] is None, -(r[17] or 0)))
    if abroad:
        _write_sheet(workbook, "International", abroad,
                     "Sections with international rounds, scored against the "
                     "same benchmark table as the national rows beside them.")

    _benchmark_sheet(workbook)

    settings = Settings.from_env()
    path = settings.paths.master_excel_path.parent / OUTPUT_NAME
    try:
        workbook.save(long_path(path))
    except PermissionError:
        print(f"\n{OUTPUT_NAME} is open in Excel; nothing written.\n")
        return None
    print(f"\n{path}")
    print(f"  sheets: {', '.join(workbook.sheetnames)}\n")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--status", action="store_true",
                        help="report what would be written, write nothing")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    settings.paths.ensure_directories()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    try:
        build(status_only=args.status)
    except Exception as exc:            # noqa: BLE001 - reported, not swallowed
        print(f"\nFAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
