"""Correct an athlete's recorded bow on the national roster.

The roster records the category an archer registered under, which is not always
the one they compete in now. AAI-8333 POOJA is filed as Indian Round and shoots
recurve - the operator's correction of 2026-08-20 - and that matters here
because the bow is one of the things used to tell two archers of the same name
apart. A wrong bow argues against the right archer.

The roster is AAI's file rather than this project's, so every change is listed
here with who asked for it and when, the workbook is backed up before it is
touched, and ``--dry-run`` shows the change without making it.

    python fix_roster_category.py --dry-run
    python fix_roster_category.py
"""

from __future__ import annotations

import argparse
import shutil
import sys

from openpyxl import load_workbook

from config import Settings

#: aai id, column, new value, why.
CORRECTIONS: list[tuple[str, str, str, str]] = [
    (
        "AAI-8333",
        "playing_category",
        "Recurve",
        "Operator's correction 2026-08-20: registered under Indian Round but "
        "competes in recurve - she is the Pooja in the recurve brackets of the "
        "4th NTPC NRT and the Final NTPC Khelo India tournament.",
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="report the change without writing it")
    args = parser.parse_args()

    path = Settings().paths.player_profile_path
    book = load_workbook(path)
    sheet = book[book.sheetnames[0]]
    header = [str(c.value or "").strip() for c in sheet[1]]
    at = {name: position + 1 for position, name in enumerate(header)}
    if "aai_member_id" not in at:
        print(f"no 'aai_member_id' column; found {header}")
        return 2

    changed = 0
    for aai_id, column, value, why in CORRECTIONS:
        if column not in at:
            print(f"  no {column!r} column, skipped")
            continue
        for row in range(2, sheet.max_row + 1):
            if str(sheet.cell(row=row, column=at["aai_member_id"]).value or "").strip() != aai_id:
                continue
            cell = sheet.cell(row=row, column=at[column])
            was = str(cell.value or "").strip()
            name = str(sheet.cell(row=row, column=at["player_name"]).value or "").strip()
            if was == value:
                print(f"  {aai_id} {name}: {column} already {value!r}")
                break
            print(f"  {aai_id} {name}: {column} {was!r} -> {value!r}")
            print(f"      {why}")
            if not args.dry_run:
                cell.value = value
            changed += 1
            break
        else:
            print(f"  {aai_id}: not on the roster")

    if args.dry_run:
        print(f"\nDry run: {changed} change(s) would be made.")
        return 0
    if changed:
        shutil.copy(path, path.with_suffix(".xlsx.bak"))
        book.save(path)
    print(f"\n{changed} change(s) written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
