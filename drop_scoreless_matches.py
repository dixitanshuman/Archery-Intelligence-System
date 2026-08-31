"""Delete the elimination matches whose scores the scan never recovered.

272 matches carry an archer on each side and no score on one or both. They are
concentrated in two documents - 93 in the 1ST NTPC tournament and 64 in the 4th
- where the score column did not survive the scan. No amount of matching
recovers them; only reading the page images would, through the ``Page Matches``
mechanism.

The operator's decision on 2026-08-21 was to drop them.

**197 of the 272 still name a winner**, so this discards working progression
data along with the missing scores - which is why the workbook is copied first.
Restoring is a file rename away if that trade turns out to be the wrong one.

    python drop_scoreless_matches.py --dry-run
    python drop_scoreless_matches.py
"""

from __future__ import annotations

import argparse
import collections
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

ELIM = Path("Results/Master_Results_Elimination.xlsx")
BACKUP = ELIM.with_name(ELIM.stem + ".before-scoredrop.xlsx")


def _missing(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    book = load_workbook(ELIM)
    table = book["Matches"]
    head = [str(c.value).strip() for c in table[1]]
    at = {name: i for i, name in enumerate(head)}
    for needed in ("score 1", "score 2", "winner", "Comp_Name", "Round"):
        if needed not in at:
            print(f"Matches has no {needed!r} column; found {head}")
            return 2

    doomed = [
        row for row in table.iter_rows(min_row=2)
        if _missing(row[at["score 1"]].value) or _missing(row[at["score 2"]].value)
    ]
    total = table.max_row - 1
    with_winner = sum(1 for r in doomed if not _missing(r[at["winner"]].value))

    print(f"{total} match(es) in the sheet")
    print(f"{len(doomed)} missing a score -> to be deleted")
    print(f"   of those, {with_winner} name a winner that will go with them\n")
    for label, counter in (
        ("by competition", collections.Counter(
            str(r[at["Comp_Name"]].value or "")[:46] for r in doomed)),
        ("by round", collections.Counter(
            str(r[at["Round"]].value or "") for r in doomed)),
    ):
        print(f"   {label}:")
        for key, n in counter.most_common(8):
            print(f"      {n:4}  {key}")
        print()

    if args.dry_run:
        print("--dry-run: nothing written")
        return 0
    if not doomed:
        print("nothing to delete")
        return 0

    shutil.copy(ELIM, BACKUP)
    # Deleted bottom-up so the surviving rows keep their indices while we go.
    for row in sorted(doomed, key=lambda r: r[0].row, reverse=True):
        table.delete_rows(row[0].row, 1)
    book.save(ELIM)
    print(f"deleted {len(doomed)} row(s); {table.max_row - 1} remain")
    print(f"previous copy kept as {BACKUP.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
