"""Name the winner of the twenty-three matches that record none.

All twenty-three are ties. The score column reads 147-147 or 5-5, so nothing in
the row separates the two archers - which is why the extractor, correctly,
declined to invent a winner rather than pick the archer printed first.

Twenty-one of them do carry the shoot-off arrows, and those settle it. A tied
match is decided by a single arrow, and where both archers shoot ten the one
closer to the centre wins: X is an inner ten and beats a plain 10. The rule is
checked against this corpus rather than assumed - the workbook already holds 52
X-against-10 shoot-offs whose winner is recorded, and the archer who shot the X
won all 52. There is no counterexample.

The other two record no shoot-off arrows at all, so the row cannot decide them.
Both are settled from the ranking column of the page they came from, which names
the two archers in finishing order:

* ``Mohit Dagar`` beat ``Sahil Priyanshu Banwar`` for fifth in the sub-junior
  compound boys at Guwahati 2024 - the bracket's rank column reads
  ``Mohit Dagar 5th`` and ``Sahil Priyanshu Banwar 6th``, and the final ranking
  page agrees.
* ``Subbiksha V K`` beat ``Sakshi Chaudhary`` for third in the senior compound
  women at the Final NTPC 2025. That page does print the arrows - 144(9) against
  144(X) - and its rank column says ``Subbiksha V K 3rd``. The shoot-off values
  are written back into the row as well, because they were on the page and the
  row lost them.

Winners are written by name only where the archer carries no id on the row, and
with the id as well where they do, so ``aai-winner`` never disagrees with the
archer it names.

    python fill_match_winners.py --dry-run
    python fill_match_winners.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key, parse_int

PATH = Path("Results/Master_Results_Elimination.xlsx")
SHEET = "Matches"
SUFFIX = ".before-winners.xlsx"

#: An inner ten. Beats a plain ten, loses to nothing.
_INNER = "X"

#: The two matches whose row records no shoot-off, decided from the page's own
#: ranking column: (archer1, archer2) -> (winner, shoot-off 1, shoot-off 2).
FROM_THE_PAGE: dict[tuple[str, str], tuple[str, str | None, str | None]] = {
    ("Mohit Dagar", "Sahil Priyanshu Banwar"): ("Mohit Dagar", None, None),
    ("Sakshi Chaudhary", "Subbiksha V K"): ("Subbiksha V K", "9", "X"),
}


def beats(one: str | None, two: str | None) -> int:
    """1 if the first arrow wins, 2 if the second, 0 if neither."""
    if not one or not two:
        return 0
    left, right = one.strip().upper(), two.strip().upper()
    if left == right:
        return 0
    if left == _INNER:
        return 1
    if right == _INNER:
        return 2
    if left.isdigit() and right.isdigit():
        return 1 if int(left) > int(right) else 2
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    by_pair = {
        (name_key(a), name_key(b)): value for (a, b), value in FROM_THE_PAGE.items()
    }
    book = load_workbook(PATH)
    sheet = book[SHEET]
    head = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
    at = {name: i for i, name in enumerate(head)}

    filled = arrows = 0
    undecided: list[str] = []
    for row in sheet.iter_rows(min_row=2):
        if clean_text(row[at["winner"]].value):
            continue
        one = clean_text(row[at["archer1"]].value)
        two = clean_text(row[at["archer2"]].value)
        if not one or not two:
            continue

        shoot_one = clean_text(row[at["shoot-off archer1"]].value)
        shoot_two = clean_text(row[at["shoot-off archer2"]].value)
        side = beats(shoot_one, shoot_two)
        why = f"shoot-off {shoot_one} against {shoot_two}"

        if side == 0:
            found = by_pair.get((name_key(one), name_key(two)))
            if found is None:
                undecided.append(
                    f"{one} vs {two} in {clean_text(row[at['Round']].value)} "
                    f"at {clean_text(row[at['Comp_Name']].value)}"
                )
                continue
            winner, shoot_one, shoot_two = found
            side = 1 if name_key(winner) == name_key(one) else 2
            why = "the page's ranking column"
            if shoot_one and shoot_two:
                row[at["shoot-off archer1"]].value = shoot_one
                row[at["shoot-off archer2"]].value = shoot_two
                arrows += 1

        winner_name = one if side == 1 else two
        winner_id = clean_text(row[at["aai-id1" if side == 1 else "aai-id2"]].value)
        row[at["winner"]].value = winner_name
        if winner_id:
            row[at["aai-winner"]].value = winner_id
        # A tie decided by one arrow is still a shoot-off, whatever the column said.
        row[at["shoot-off"]].value = "Yes"
        filled += 1
        score = f"{parse_int(row[at['score 1']].value)}-{parse_int(row[at['score 2']].value)}"
        print(f"   {clean_text(row[at['Round']].value)[:8]:9} {one[:24]:26} {score:9} "
              f"{two[:24]:26} -> {winner_name[:24]:26} ({why})")

    print(f"\n   {filled} winner(s) named, {arrows} shoot-off(s) restored")
    for line in undecided:
        print(f"   STILL UNDECIDED  {line}")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        book.close()
        return 0
    if not filled:
        book.close()
        print("\nnothing to fill")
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
