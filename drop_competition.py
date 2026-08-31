"""Remove one competition from the Excel masters, by source file.

The masters are the system of record, so a competition is removed here and the
database is then rebuilt from them. ``build_database.py --refresh`` is what
propagates the removal - a plain ``--load`` can add and correct but never
delete, so refresh is not optional after this.

Written for the Assessment Trail, which is filed as a selection trial but runs
nothing a selection trial runs: no E1+E2+E3 standing, but three robin rounds
(TOP 8, then the remaining TOP 6, then the remaining TOP 4) added on a page of
its own shape. It carries qualification rows and no brackets at all, so it
contributes no medals and no matches, and every rule written for trials has to
carve it out as an exception.

Every sheet with a ``source_file`` column is searched, so a competition cannot
survive in a master this script did not know to look at.

    python drop_competition.py "Assessment Trail" --dry-run
    python drop_competition.py "Assessment Trail"
"""

from __future__ import annotations

import argparse
import glob
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

SUFFIX = ".before-competition-drop.xlsx"
KEYS = ("source_file", "Comp_Name")


def _masters() -> list[Path]:
    return [
        Path(p) for p in sorted(glob.glob("Results/Master_*.xlsx"))
        if ".before-" not in p and ".bak" not in p and ".reextracted" not in p
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fragment", help="text identifying the competition")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    total = 0
    touched: list[tuple[Path, str, int]] = []

    for path in _masters():
        book = load_workbook(path)
        changed = 0
        for sheet in book.worksheets:
            header = [str(cell.value).strip() if cell.value else "" for cell in sheet[1]]
            columns = [i for i, name in enumerate(header, start=1) if name in KEYS]
            if not columns:
                continue
            doomed = [
                row for row in range(sheet.max_row, 1, -1)
                if any(args.fragment in str(sheet.cell(row, col).value or "")
                       for col in columns)
            ]
            for row in doomed:
                if not args.dry_run:
                    sheet.delete_rows(row)
            if doomed:
                changed += len(doomed)
                touched.append((path, sheet.title, len(doomed)))
        if changed and not args.dry_run:
            shutil.copy2(path, path.with_suffix(SUFFIX))
            book.save(path)
        total += changed
        book.close()

    for path, sheet, count in touched:
        print(f"   {path.name[:44]:46} [{sheet:22}] {count:>5} row(s)")
    print(f"\n   {total} row(s) matching {args.fragment!r}")

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0
    if not total:
        print("\nnothing to remove")
        return 1
    print(f"\nbackups kept beside each file as *{SUFFIX}")
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
