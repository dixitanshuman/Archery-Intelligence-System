"""Write the operator's answers to the ambiguous elimination archers.

Each entry below was put to the operator with its evidence - the state printed
beside the archer in the bracket, the ids the same competition printed
elsewhere, and the roster's date of birth - and confirmed on 2026-08-20. They
are written to the ``Decisions`` sheet of ``Elimination ID Decisions.xlsx``,
which the extractor reads, so a re-extraction keeps them and the reasoning
survives in the note column.

Keyed by name, bow and gender rather than by competition: every one of these
resolved to the same archer in every competition it appeared in, and where two
tournaments had disagreed they would need separate handling.

    python apply_ambiguous_ids.py --dry-run
    python apply_ambiguous_ids.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

DECISIONS = Path("Results/Elimination ID Decisions.xlsx")
SHEET = "Decisions"

#: name, aai id, bow, gender, why.
ANSWERS: list[tuple[str, str, str, str, str]] = [
    ("Kirti", "AAI-010209", "Recurve", "Women",
     "Haryana on the bracket matches the roster's Haryana, and the same "
     "competitions' entry lists name AAI-010209. A fuzzy match to "
     "'Kirtisharma' (AAI-7130) is ruled out by the state."),
    ("Harpreet Kaur", "AAI-4944", "Recurve", "Women",
     "Rajasthan on the bracket matches the roster; AAI-011499 is Punjab."),
    ("Komalika Bari", "AAI-5502", "Recurve", "Women",
     "Jharkhand, and named in the National Games entry list. NOTE: AAI-7845 "
     "holds the same name, date of birth and state - a duplicate roster "
     "record AAI should merge."),
    ("Parneet Kaur", "AAI-2068", "Compound", "Women",
     "Named in the National Games entry list; AAI-7549 and AAI-8758 are also "
     "Punjab but did not shoot it."),
    ("Angel", "AAI-013040", "Compound", "Women",
     "Haryana on the bracket; the other two Angels are Delhi."),
    ("Nikita", "AAI-7138", "Recurve", "Women",
     "Haryana on the bracket; the others are Uttarakhand and Uttar Pradesh."),
    ("Pooja", "AAI-8333", "Recurve", "Women",
     "Operator's decision 2026-08-20. Haryana on the bracket leaves AAI-0480 "
     "and AAI-8333; AAI-0480 is a Para archer born 1997, so the junior and "
     "sub-junior rows are AAI-8333."),
    ("Priyansh", "AAI-2184", "Compound", "Men",
     "Delhi on the bracket, and named in the National Games entry list."),
    ("Harshit Kumar", "AAI-1277", "Recurve", "Men",
     "Uttarakhand on the bracket, and in the entry list; AAI-5006 is Delhi."),
    ("Amit Kumar", "AAI-0635", "Recurve", "Men",
     "Madhya Pradesh on the bracket, and in the entry list - one of nine "
     "Amit Kumars on the roster."),
    ("Deepak Kumar", "AAI-011091", "Compound", "Men",
     "Jharkhand on the bracket, and in the entry list. NOTE: AAI-8144 shares "
     "the date of birth 2003-05-03 but is Bihar."),
    ("Amit", "AAI-4013", "Compound", "Men",
     "Named in the National Games entry list; shot for the Services Sports "
     "Control Board, which no roster state can match."),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would be written, write nothing")
    args = parser.parse_args()

    book = load_workbook(DECISIONS)
    sheet = book[SHEET]
    header = [str(c.value or "").strip().casefold() for c in sheet[1]]
    at = {name: position for position, name in enumerate(header)}
    for needed in ("name", "aai_id", "event_name", "gender", "note"):
        if needed not in at:
            print(f"{SHEET}: no {needed!r} column; found {header}")
            return 2

    existing = {
        (
            str(row[at["name"]].value or "").strip().casefold(),
            str(row[at["event_name"]].value or "").strip().casefold(),
            str(row[at["gender"]].value or "").strip().casefold(),
        )
        for row in sheet.iter_rows(min_row=2)
    }

    written = skipped = 0
    for name, aai_id, bow, gender, why in ANSWERS:
        key = (name.casefold(), bow.casefold(), gender.casefold())
        if key in existing:
            print(f"  already on file: {name} ({bow} {gender})")
            skipped += 1
            continue
        row = [None] * len(header)
        row[at["name"]] = name
        row[at["aai_id"]] = aai_id
        row[at["event_name"]] = bow
        row[at["gender"]] = gender
        row[at["note"]] = f"Operator's decision 2026-08-20. {why}"
        print(f"  {name:16} {bow:9} {gender:6} -> {aai_id}")
        if not args.dry_run:
            sheet.append(row)
        written += 1

    if args.dry_run:
        print(f"\nDry run: {written} decision(s) would be added, {skipped} already there.")
        return 0

    shutil.copy(DECISIONS, DECISIONS.with_suffix(".xlsx.bak"))
    book.save(DECISIONS)
    print(f"\n{written} decision(s) added, {skipped} already there. "
          "Re-run main.py to apply them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
