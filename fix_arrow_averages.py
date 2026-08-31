"""Restore the decimal point four round robin standings lost.

Four pool tables print an arrow average with the point in the wrong place::

    Shubham Das   1648 over 167 arrows   printed 9868.3

1648 / 167 is 9.8683 - the same digits, the same order, the point moved four
places. An arrow average is bounded by ten, because ten is the highest an arrow
can score, so 9868.3 is not a value the sport can produce. The correction is not
a judgement about which number is right; it is reading the number that is there.

Two more rows disagree with total / arrows and are **left alone**, because they
are not this defect. Agastay Singh prints 9.2985 where 1425 / 153 is 9.3137, and
Mohit Dagar 9.5929 where 1614 / 168 is 9.6071. In both, total divided by the
printed average comes to the arrow count plus exactly 0.25 - the same quarter in
both - and both archers' eleven match lines add up to precisely the printed total
and arrow count. So the scan read the page correctly and the page's own
arithmetic is doing something this project cannot see. Overwriting it would
replace a document's number with a guess, and the loader goes on reporting them.

    python fix_arrow_averages.py --dry-run
    python fix_arrow_averages.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key, parse_number

PATH = Path("Results/Master_Results_RoundRobin.xlsx")
SHEET = "Round Robin Standings"
SUFFIX = ".before-avgfix.xlsx"

#: An arrow cannot score more than ten, so nothing above this is a real average.
CEILING = 11.0

#: How close the repaired value must come to total / arrows to be accepted.
TOLERANCE = 0.0001


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    book = load_workbook(PATH)
    sheet = book[SHEET]
    head = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
    at = {name: i for i, name in enumerate(head)}

    fixed = 0
    left = 0
    for row in sheet.iter_rows(min_row=2):
        printed = parse_number(row[at["Arrow Average"]].value)
        total = parse_number(row[at["Total Score"]].value)
        arrows = parse_number(row[at["Total Arrows"]].value)
        name = clean_text(row[at["Name"]].value) or "?"
        if printed is None or not total or not arrows:
            continue
        computed = total / arrows
        if abs(printed - computed) <= 0.01:
            continue
        if printed <= CEILING:
            left += 1
            print(f"   left alone  {name[:28]:30} printed {printed}, "
                  f"{total:.0f}/{arrows:.0f} = {computed:.4f} - not a decimal point")
            continue

        # Walk the point back and require it to land on the computed value.
        shifted = printed
        steps = 0
        while shifted > CEILING and steps < 6:
            shifted /= 10
            steps += 1
        if abs(shifted - round(computed, 4)) > TOLERANCE:
            left += 1
            print(f"   left alone  {name[:28]:30} printed {printed} shifts to "
                  f"{shifted}, but {total:.0f}/{arrows:.0f} = {computed:.4f}")
            continue
        row[at["Arrow Average"]].value = round(computed, 4)
        fixed += 1
        print(f"   {name[:28]:30} {printed} -> {round(computed, 4)}  "
              f"({total:.0f} over {arrows:.0f} arrows)")

    print(f"\n   {fixed} corrected, {left} left as printed")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        book.close()
        return 0
    if not fixed:
        book.close()
        print("\nnothing to correct")
        return 0
    backup = PATH.with_name(PATH.stem + SUFFIX)
    if not backup.exists():
        shutil.copy(PATH, backup)
    book.save(PATH)
    book.close()
    print("\nnow run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
