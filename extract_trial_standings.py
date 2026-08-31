"""Read every selection trial's combined standing and write it to its own master.

A selection trial is decided on the sum of three events, not on any one of them,
and the page that adds them up is the only place that total exists. It is not
derivable from the three phases this project already stores: the curve that
turns an Event-1 rank into 5.5 points is applied by hand and is not the same
curve in every document.

**The page is found by its shape, not by its heading.** Every document heads it
differently - ``E1 + E2 + E3``, ``EVENT-03 FINAL RESULT``, and in six of the
eleven ``MATCH - 3 FINAL RESULT``, because there the deciding phase is a single
match rather than a bracket. Chasing those spellings is a losing game, so what
identifies the page is the table itself: eight archers, ranked one to eight,
totals in descending order. Checked against every page of all 42 documents,
that shape occurs on the standing pages and nowhere else - no false positives.

The headings are still read, but only as a backstop: a page that announces
itself as a standing and then fails to parse is reported. Without that, a table
this reader cannot handle would vanish in silence rather than be counted.

Scope is selection trials only, taken from ``Comp Type`` in
``Master_Competitions.xlsx`` rather than from the filename - one trial is filed
as "Assessment Trail", spelled with an A, and matching on "trial" would miss it.
That document is excluded anyway: it runs no E1+E2+E3 at all, but three robin
rounds added on a differently shaped page.

    python extract_trial_standings.py --dry-run
    python extract_trial_standings.py
"""

from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook

from config import ExtractionConfig
from extractors.archery.document_header import parse_document_header
from extractors.archery.headings import age_from_text, with_level
from extractors.archery.trial_standings import (
    looks_like_trial_standings,
    read_trial_standings,
)
from extractors.loaders.pdf_loader import PdfLoader

OUT = Path("Results/Master_Results_TrialStandings.xlsx")
SHEET = "Trial Standings"
COMPETITIONS = Path("Results/Master_Competitions.xlsx")
TRIAL = "Selection Trial"

#: Runs no combined standing - three robin rounds on a page of its own shape.
EXCLUDED = ("Assessment Trail",)

#: The trials select a team of four; the table ranks eight. Both are kept - the
#: rank is what says which - but this is the line the selectors drew.
SELECTED_TO = 4

COLUMNS = (
    "Comp_Name", "Comp_Date", "Venue", "Gender", "Event Name", "Event Level",
    "Event Distance", "AAI_ID", "Name", "Unit", "Rank", "Rank As Printed",
    "Selected", "Event-1 Points", "Event-2 Points", "Event-3 Points",
    "Total Points", "Page", "source_file",
)


def _selection_trials() -> set[str]:
    """The source files registered as selection trials, less the exclusions."""
    book = load_workbook(COMPETITIONS, read_only=True, data_only=True)
    stream = book["Competitions"].iter_rows(values_only=True)
    header = [str(cell).strip() for cell in next(stream)]
    source_at, type_at = header.index("source_file"), header.index("Comp Type")
    names = {
        str(row[source_at]).strip()
        for row in stream
        if str(row[type_at] or "").strip() == TRIAL and row[source_at]
    }
    book.close()
    return {n for n in names if not any(bad in n for bad in EXCLUDED)}



def _split_glued_units(rows: list[list], columns: tuple[str, ...]) -> int:
    """Separate a unit that was scanned into the same cell as the name.

    Two rows in the corpus arrive as ``BHAGORA BHARGAVI VAGujarat`` with no
    unit at all: the name column overflowed into the unit column and the scan
    reported one cell. The name is genuinely clipped by that overflow and
    cannot be restored from the page, but the unit can - it is intact, just
    attached to the wrong value.

    The vocabulary comes from the run itself: every unit that appeared in a
    properly separated row. Nothing is guessed, and a name ending in a word
    that is not a unit anywhere in this corpus is left alone.
    """
    name_at = columns.index("Name")
    unit_at = columns.index("Unit")
    units = {str(row[unit_at]).strip() for row in rows if row[unit_at]}
    units = {unit for unit in units if unit}
    if not units:
        return 0

    # Longest first: 'Andhra Pradesh' must win over any shorter unit ending it.
    ordered = sorted(units, key=len, reverse=True)
    repaired = 0
    for row in rows:
        if row[unit_at] or not row[name_at]:
            continue
        name = str(row[name_at])
        for unit in ordered:
            if len(name) > len(unit) and name.casefold().endswith(unit.casefold()):
                row[name_at] = name[: -len(unit)].strip()
                row[unit_at] = unit
                repaired += 1
                break
    return repaired


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    trials = _selection_trials()
    rows: list[list] = []
    written = 0
    problems: list[str] = []
    no_phases = 0
    seen: set[str] = set()

    for path in sorted(glob.glob("Results/Complete/*.pdf")):
        source = Path(path)
        if source.name not in trials:
            continue
        seen.add(source.name)
        with PdfLoader().load(source, ExtractionConfig()) as document:
            header, _ = parse_document_header(document)
            for page in document.pages:
                table = read_trial_standings(document.words(page.number), page.number)
                if table is None or not table.reconciles:
                    # Only worth reporting if the page said it was a standing.
                    if looks_like_trial_standings(page.text or ""):
                        problems.append(
                            f"{source.name[:46]} p{page.number}: "
                            f"{len(table.rows) if table else 0} row(s), ranks "
                            f"{sorted(r.rank for r in table.rows) if table else []}"
                        )
                    continue
                written += 1
                category = table.category
                # A heading naming no age category parses as Senior. Where the
                # competition title names one - "Selection Trial for the Junior
                # Archery Team" - that is what the page means, and taking the
                # default instead files the standing under a Senior event the
                # document never ran, split from its own qualification rows.
                if category is not None and table.heading_is_bare:
                    # The title inside the document and the name of the file do
                    # not always agree, and either may be the one that names the
                    # age. This trial heads its pages "Asia Cup Stage 1 World
                    # Ranking Tournament" - no age at all - while the file it
                    # arrived as says "for the Junior Archery Team", which is
                    # what the qualification extractor read and what put its
                    # qualification rows under Junior events.
                    titled = (age_from_text(header.comp_name if header else "")
                              or age_from_text(source.stem))
                    if titled:
                        category = with_level(category, titled)
                identity = [
                    header.comp_name if header else "",
                    header.comp_date if header else "",
                    header.venue if header else "",
                    category.gender if category else "",
                    category.event_name if category else "",
                    category.event_level if category else "",
                    category.event_distance if category else "",
                ]
                for row in sorted(table.rows, key=lambda r: r.rank):
                    if row.event_1_points is None:
                        no_phases += 1
                    rows.append(identity + [
                        row.aai_id, row.name, row.unit, row.rank,
                        row.rank_as_printed or None,
                        "Y" if row.rank <= SELECTED_TO else "N",
                        row.event_1_points, row.event_2_points, row.event_3_points,
                        row.total_points, table.page, source.name,
                    ])

    repaired = _split_glued_units(rows, COLUMNS)
    missing = sorted(trials - seen)
    selected = sum(1 for r in rows if r[COLUMNS.index("Selected")] == "Y")

    print(f"   {len(seen)}/{len(trials)} selection trial document(s) read")
    print(f"   {written} table(s), {len(rows)} row(s), {selected} selected (top {SELECTED_TO})")
    if repaired:
        print(f"   {repaired} row(s) had a unit scanned into the name cell and "
              "were separated")
    if no_phases:
        print(f"   {no_phases} row(s) kept without a phase split - more than one "
              "triple in the row summed to the total")
    for line in problems:
        print(f"   UNPARSED {line}")
    for name in missing:
        print(f"   NOT FOUND {name[:70]}")

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0
    if not rows:
        print("\nnothing to write")
        return 1

    book = Workbook()
    sheet = book.active
    sheet.title = SHEET
    sheet.append(list(COLUMNS))
    for row in rows:
        sheet.append(row)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    book.save(OUT)
    print(f"\nwritten to {OUT}")
    print("now run: python build_database.py --migrate && "
          "python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
