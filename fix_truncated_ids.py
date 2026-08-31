"""Repair the ids one document printed a digit short.

``32ndNTPC Senior 10th to 19th December, 2025.pdf`` prints each archer's AAI
number twice and does not agree with itself. The start list on page 10 reads::

    46 AAI-014707 Rekha Mahato West Bengal

and the ranking table on page 14, for the same archer on the same target::

    46C AAI-01470 Rekha Mahato West Bengal 308 315 623 12 2 33

One digit short. The extractor read the ranking table, and leading-zero
normalisation then turned ``AAI-01470`` into ``AAI-1470`` - which is a real
number belonging to a different archer, Yash Vardhan Mehta. That is how eleven
of the thirty-nine ``shared_aai_id`` reports were manufactured: not two archers
sharing a number, but one document losing a digit.

Eight more rows in the same document are truncated without colliding with
anybody, so nothing reported them and they are wrong today. All eighteen are
repaired here, because the defect is the same defect and fixing only the ones
that happened to collide would leave the rest to be rediscovered.

The evidence for each is the document's own start list: every long form below
is printed in it against this name, and every one of them is on the roster with
a matching gender. Nothing here is inferred from similarity.

Scoped to this one document. The same short id appearing in another document is
somebody else's number and is left alone.

    python fix_truncated_ids.py --dry-run
    python fix_truncated_ids.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key

#: The one document with the defect, matched on a fragment of the file name.
DOCUMENT = "32ndNTPC Senior"

#: printed name -> (what the ranking table said, what the start list says)
REPAIRS: dict[str, tuple[str, str]] = {
    "Aifida Kharsohphoh": ("AAI-01232", "AAI-012327"),
    "Bharti": ("AAI-1133", "AAI-011336"),
    "Deepa": ("AAI-1373", "AAI-013736"),
    "Dilsha Rejeesh": ("AAI-01264", "AAI-012643"),
    "Gunjan Kumari": ("AAI-01255", "AAI-012553"),
    "Japman Kaur Bhuller": ("AAI-01309", "AAI-013096"),
    "Karina Chanu Soraisham": ("AAI-1489", "AAI-014893"),
    "Khushbubahen Umedbhai Marge": ("AAI-1134", "AAI-011347"),
    "Madhvi Chauhan": ("AAI-01127", "AAI-011271"),
    "Mohika Mathur": ("AAI-1212", "AAI-012121"),
    "Navneet": ("AAI-1057", "AAI-010570"),
    "Navydisha Kokil Kapoor": ("AAI-1121", "AAI-011210"),
    "Neha Minj": ("AAI-01776", "AAI-017761"),
    "Rekha Mahato": ("AAI-1470", "AAI-014707"),
    "Saniya Subash": ("AAI-1767", "AAI-017673"),
    # The scan shredded this one's name as well as her id, so it reads
    # 'SarsvatibenHirlabhaiRathva tib' in the workbook. The start list on page
    # 9 prints 'AAI-017280 Sarsvatiben Hirlabhai Rathva Gujarat'; the ranking
    # page prints 'AAI 01728 - Sarsvatiben Hir'. Same defect, found by hand
    # because a damaged name cannot be matched by name.
    "SarsvatibenHirlabhaiRathva tib": ("AAI-1728", "AAI-017280"),
    "Susmita Majumder": ("AAI-1227", "AAI-012277"),
    "V.Vaishnavi Dheepshika": ("AAI-01836", "AAI-018363"),
}

#: Names the same defect also damaged. Rewritten alongside the id, because a
#: name nothing can match is a second way to lose the same archer.
RENAMES: dict[str, str] = {
    "SarsvatibenHirlabhaiRathva tib": "Sarsvatiben Hirlabhai Rathva",
}

#: workbook, sheet, and the id/name column pairs to rewrite together.
SHEETS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("Results/Master_Results.xlsx", "Master", [("AAI_ID", "Name")]),
    ("Results/Master_Results_Elimination.xlsx", "Matches",
     [("aai-id1", "archer1"), ("aai-id2", "archer2"), ("aai-winner", "winner")]),
    ("Results/Master_Results_Elimination.xlsx", "Final Ranks",
     [("AAI ID", "Athlete Name")]),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin", [("AAI_ID", "Name")]),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin Standings",
     [("AAI_ID", "Name")]),
]

SUFFIX = ".before-truncfix.xlsx"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    by_key = {name_key(name): pair for name, pair in REPAIRS.items()}
    by_rename = {name_key(name): better for name, better in RENAMES.items()}
    changed_total = 0
    touched: dict[str, int] = {}

    for path_text, sheet_name, columns in SHEETS:
        path = Path(path_text)
        if not path.exists():
            print(f"   missing: {path}")
            continue
        book = load_workbook(path)
        sheet = book[sheet_name]
        head = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
        at = {name: i for i, name in enumerate(head)}
        if "source_file" not in at:
            book.close()
            continue

        changed = 0
        for row in sheet.iter_rows(min_row=2):
            source = clean_text(row[at["source_file"]].value) or ""
            if DOCUMENT not in source:
                continue
            for id_column, name_column in columns:
                if id_column not in at or name_column not in at:
                    continue
                cell = row[at[id_column]]
                current = clean_text(cell.value)
                printed = clean_text(row[at[name_column]].value)
                if not current or not printed:
                    continue
                pair = by_key.get(name_key(printed))
                if not pair or current != pair[0]:
                    continue
                cell.value = pair[1]
                changed += 1
                better = by_rename.get(name_key(printed))
                if better:
                    row[at[name_column]].value = better
                    changed += 1

        if changed:
            touched[f"{path.name}::{sheet_name}"] = changed
            changed_total += changed
            if not args.dry_run:
                backup = path.with_name(path.stem + SUFFIX)
                if not backup.exists():
                    shutil.copy(path, backup)
                book.save(path)
        book.close()

    for where, count in touched.items():
        print(f"   {where:52} {count:>4} cell(s)")
    if args.dry_run:
        print(f"\n--dry-run: {changed_total} cell(s) would be rewritten")
        return 0
    if not changed_total:
        print("\nnothing to repair")
        return 0
    print(f"\n{changed_total} cell(s) rewritten")
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
