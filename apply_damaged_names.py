"""The operator's answers to the damaged elimination names, 2026-08-20.

Each of these was put to them with its page, its bracket, and whatever the
document itself could be made to say. Written to the ``Decisions`` sheet of
``Elimination ID Decisions.xlsx``, which the extractor reads, so they survive
re-extraction and the reasoning survives with them.

Two kinds of row:

*An identification.* The name as the scan prints it, and the archer it is.

*A drop.* Five values are not names at all - a state read into the archer
column, and one line of upside-down text. The operator's instruction was to
drop them provided the match is not a final or a bronze; each was checked and
none is. Dropping removes the row, which also removes the **opponent's**
appearance in that match - the cost of deleting a match rather than repairing
it, and accepted deliberately.

    python apply_damaged_names.py --dry-run
    python apply_damaged_names.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

DECISIONS = Path("Results/Elimination ID Decisions.xlsx")

#: name as printed, aai id, bow, gender, why
IDENTIFIED: list[tuple[str, str, str, str, str]] = [
    # --- the unit read into the middle of the name ----------------------
    ("BUDDE SHANMUKHI NAGA Andhra Pradesh SAI", "AAI-2781", "Compound", "Women",
     "'BUDDE SHANMUKHI NAGA SAI' with her state read into the middle."),
    ("BUDDE SHANMUKHI Andhra Pradesh NAGA SAI", "AAI-2781", "Compound", "Women",
     "The same archer, the state landing one word earlier."),
    ("Chingakham Achanba Singh Arunachal Prades", "AAI-8027", "Recurve", "Men",
     "'Chingakham Achanba Singh' with a truncated state run onto the end."),
    ("KONDAPAVULURI Andhra Pradesh YUKTHA SRI", "AAI-8539", "Recurve", "Women",
     "'KONDAPAVULURI YUKTHA SRI' with her state read into the middle."),
    ("YANAMADALA MEGHANA Telangana 1300", "AAI-014017", "Compound", "Women",
     "'YANAMADALA MEGHANA' with her state and a stray number run onto the end."),
    # --- letters spaced apart by the scan --------------------------------
    ("Las i h ram Du li na Dev i", "AAI-0580", "Compound", "Women",
     "'Laishram Dulina Devi' (0.95 alike), Manipur - and the unit cell read "
     "'M anpur i', which corroborates it."),
    ("Wang kh em Maesor l", "AAI-0953", "Recurve", "Women",
     "'Wangkhem malesori devi' (0.84 alike), Manipur; the unit cell held the "
     "rest of her name, 'iD ev i'."),
    ("Mdh a uravars hii Mn uruganan th am", "AAI-4226", "Compound", "Women",
     "'Madhuravarshini Muruganantham', Tamilnadu."),
    # --- the document prints a fuller name than the roster holds ---------
    ("Bhagora Bhargaviben Vargishkuma", "AAI-4003", "Recurve", "Women",
     "The National Games prints 'Bhargaviben'; the roster has BHAGORA "
     "BHARGAVI VARGISHKUMAR, Gujarat."),
    ("Bhagora Bhargaviben Vargishkum", "AAI-4003", "Recurve", "Women",
     "The same archer, truncated a letter shorter."),
    ("Shukmani Gajanan Babrekar", "AAI-2227", "Recurve", "Men",
     "The National Games prints the middle name 'Gajanan'; the roster has "
     "Shukmani Babrekar."),
    ("Purvasha Sudhir Shende", "AAI-1386", "Compound", "Women",
     "The National Games prints the middle name 'Sudhir'; the roster has "
     "Purvasha Shende, Maharashtra."),
    # --- named by the operator -------------------------------------------
    ("Samriddhi", "AAI-7897", "Recurve", "Women",
     "Operator's decision: SAMRIDDHI of Rajasthan, which the bracket's unit "
     "cell also gives."),
    ("T Chikitha", "AAI-4445", "Compound", "Women",
     "Operator's decision: Taniparthi Chikitha, Telangana."),
    ("(10)Varsha", "AAI-2060", "Compound", "Women",
     "Operator's decision. The '(10)' is a shoot-off arrow printed against "
     "the name; the reader now strips those, and this row is kept in case an "
     "older extraction is ever replayed."),
    ("Sazia Quraishi", "AAI-013661", "Compound", "Women",
     "Operator's decision. She IS on the roster - AAI-013661, West Bengal, "
     "born 2009-07-23 - so this is a matching failure rather than a missing "
     "athlete, and nothing needs adding to AAI's list."),
]

#: name as printed, bow, gender, why - dropped rather than identified.
DROPPED: list[tuple[str, str, str, str]] = [
    ("Uttarakhand", "Recurve", "Men",
     "A state read into the archer column, page 6 of the March 2025 "
     "tournament. R16, so not a final or a bronze."),
    ("Delhi", "Compound", "Women",
     "A state read as the archer with her name in the unit cell, page 26 of "
     "the February 2025 tournament. Lower bracket."),
    ("West", "Compound", "Women",
     "Half of 'West Bengal' read as the archer, page 45 of the March 2025 "
     "tournament. Quarter-final."),
    ("Manpur i", "Recurve", "Women",
     "'Manipur' read as the archer with her name in the unit cell, page 28 of "
     "the December 2025 championship. R32."),
    ("sig eueuy", "Recurve", "Women",
     "Upside-down text, page 34 of the February 2025 tournament. 15th-16th, "
     "so not a final or a bronze."),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    book = load_workbook(DECISIONS)
    sheet = book["Decisions"]
    header = [str(c.value or "").strip().casefold() for c in sheet[1]]
    at = {name: position for position, name in enumerate(header)}
    for needed in ("name", "aai_id", "event_name", "gender", "action", "note"):
        if needed not in at:
            print(f"Decisions has no {needed!r} column; found {header}")
            return 2

    existing = {
        (str(r[at["name"]].value or "").strip().casefold(),
         str(r[at["event_name"]].value or "").strip().casefold(),
         str(r[at["gender"]].value or "").strip().casefold())
        for r in sheet.iter_rows(min_row=2)
    }

    added = 0
    for name, aai, bow, gender, why in IDENTIFIED:
        key = (name.casefold(), bow.casefold(), gender.casefold())
        if key in existing:
            print(f"  already on file: {name}")
            continue
        row = [None] * len(header)
        row[at["name"]], row[at["aai_id"]] = name, aai
        row[at["event_name"]], row[at["gender"]] = bow, gender
        row[at["note"]] = f"Operator's decision 2026-08-20. {why}"
        print(f"  {name[:40]:42} -> {aai}")
        if not args.dry_run:
            sheet.append(row)
        added += 1

    for name, bow, gender, why in DROPPED:
        key = (name.casefold(), bow.casefold(), gender.casefold())
        if key in existing:
            print(f"  already on file: {name}")
            continue
        row = [None] * len(header)
        row[at["name"]], row[at["action"]] = name, "drop"
        row[at["event_name"]], row[at["gender"]] = bow, gender
        row[at["note"]] = f"Operator's decision 2026-08-20. {why}"
        print(f"  {name[:40]:42} -> DROP")
        if not args.dry_run:
            sheet.append(row)
        added += 1

    if args.dry_run:
        print(f"\nDry run: {added} row(s) would be added.")
        return 0
    shutil.copy(DECISIONS, DECISIONS.with_suffix(".xlsx.bak"))
    book.save(DECISIONS)
    print(f"\n{added} row(s) added. Re-run main.py to apply them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
