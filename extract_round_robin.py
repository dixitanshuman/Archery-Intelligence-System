"""Read every round-robin page in the corpus and write it to its own master.

Two sheets, the same split the elimination master uses.

``Round Robin`` is one row per archer **per match** - the tidy shape. Every
question worth asking of this stage is arithmetic over those rows: arrow
average by match, consistency across the eleven, form late in the event. A wide
table with eleven repeating blocks answers none of them without unpicking it
first.

``Round Robin Standings`` is one row per archer, holding what the sheet itself
totalled.

Keeping the sheet's own totals is not duplication - it is the check. Every row
written has had its per-match scores, arrows and match points summed and
compared against the totals the document printed independently, and **a table
is only written if every archer in it agrees**. A table that disagrees is
reported and skipped, because a round robin half-read is worse than one not
read at all: the averages would look plausible and be wrong.

On the two documents that split the round robin across a spread the totals come
from the facing page, and the reader will only attach them to an archer whose
computed score and arrow count appear there - so for those rows the check has
already happened by the time this sees them, and a failure shows up here as
totals that are missing rather than as totals that disagree. The match-point
count stays an independent check on every layout: it is summed from the blocks
and compared against a figure the sheet printed for itself.

    python extract_round_robin.py --dry-run
    python extract_round_robin.py
"""

from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path

from openpyxl import Workbook

from config import ExtractionConfig
from extractors.archery.document_header import parse_document_header
from extractors.archery.headings import age_from_text, with_level
from extractors.archery.round_robin import (
    RoundRobinTable,
    looks_like_round_robin,
    read_round_robin,
)
from extractors.loaders.pdf_loader import PdfLoader

OUT = Path("Results/Master_Results_RoundRobin.xlsx")

MATCH_COLUMNS = (
    "Comp_Name", "Comp_Date", "Venue", "Gender", "Event Name", "Event Level",
    "Event Distance", "AAI_ID", "Name", "Unit", "Match No", "Score", "Arrows",
    "Arrow Average", "Bonus/Penalty", "Match Point", "Won", "Page", "source_file",
)

STANDING_COLUMNS = (
    "Comp_Name", "Comp_Date", "Venue", "Gender", "Event Name", "Event Level",
    "Event Distance", "AAI_ID", "Name", "Unit", "Matches Played", "Matches Won",
    "Total Score", "Total Arrows", "Arrow Average", "Arrow Average Rank",
    "Arrow Average Point", "Bonus/Penalty Total", "Match Points",
    "Event-2 Total Points", "Event-2 Rank", "Page", "source_file",
)


def _reconciles(table: RoundRobinTable) -> bool:
    """Whether every archer's matches sum to what the sheet printed."""
    if not table.rows:
        return False
    for row in table.rows:
        if row.total_score is None or row.total_arrows is None:
            return False
        if row.computed_score != row.total_score:
            return False
        if row.computed_arrows != row.total_arrows:
            return False
        if row.match_points is not None and row.matches_won != row.match_points:
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    matches: list[list] = []
    standings: list[list] = []
    written = skipped = 0
    problems: list[str] = []

    for path in sorted(glob.glob("Results/Complete/*.pdf")):
        source = Path(path)
        try:
            with PdfLoader().load(source, ExtractionConfig()) as document:
                header, _ = parse_document_header(document)
                for page in document.pages:
                    if not looks_like_round_robin(page.text or ""):
                        continue
                    table = read_round_robin(document, page.number)
                    if table is None or not table.rows:
                        continue
                    if not _reconciles(table):
                        skipped += 1
                        problems.append(
                            f"{source.name[:44]} p{page.number}: "
                            f"{len(table.rows)} archer(s) do not sum to the "
                            "sheet's own totals"
                        )
                        continue
                    written += 1
                    category = table.category
                    # A heading naming no age category parses as Senior. Where
                    # the competition names one, that is what the page means -
                    # one junior trial heads its pool sheets "RECURVE MEN" and
                    # the default filed 528 of its matches under Senior events
                    # the competition never ran, split from its own
                    # qualification rows. The file name is consulted too: this
                    # document's internal title names no age at all.
                    if category is not None and table.heading_is_bare:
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
                    for row in table.rows:
                        base = identity + [row.aai_id, row.name, row.unit]
                        for cell in row.matches:
                            matches.append(base + [
                                cell.number, cell.score, cell.arrows,
                                cell.arrow_average, cell.bonus, cell.point,
                                "Yes" if cell.was_won else "No",
                                table.page, source.name,
                            ])
                        standings.append(base + [
                            len(row.matches), row.matches_won, row.total_score,
                            row.total_arrows, row.arrow_average,
                            row.average_rank, row.average_point,
                            row.bonus_total, row.match_points,
                            row.total_points, row.rank,
                            table.page, source.name,
                        ])
        except Exception as exc:  # noqa: BLE001 - report, never abort the sweep
            problems.append(f"{source.name[:44]}: {exc!r}"[:140])

    print(f"tables written : {written}")
    print(f"tables skipped : {skipped}")
    print(f"match rows     : {len(matches)}")
    print(f"standing rows  : {len(standings)}")
    if problems:
        print(f"\n{len(problems)} page(s) not written:")
        for line in problems[:14]:
            print(f"   {line}")
        if len(problems) > 14:
            print(f"   ... and {len(problems) - 14} more")

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0

    book = Workbook()
    sheet = book.active
    sheet.title = "Round Robin"
    sheet.append(list(MATCH_COLUMNS))
    for row in matches:
        sheet.append(row)
    standing = book.create_sheet("Round Robin Standings")
    standing.append(list(STANDING_COLUMNS))
    for row in standings:
        standing.append(row)
    book.save(OUT)
    print(f"\nwritten to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
