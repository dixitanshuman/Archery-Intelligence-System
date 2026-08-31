"""How much of the elimination data identifies an archer, and what does not.

The qualification master reached zero unidentified rows; this asks the same of
the elimination one. A match row carries three identities - the two archers and
the winner - and a placing carries one, and a row missing any of them cannot be
joined to an athlete's record, so it is invisible to every question the
database is meant to answer.

Run it with no arguments to read the master, or give it a path to read a
snapshot instead.

The names are grouped rather than listed one per row, because they repeat: one
misread name appears in every round its archer played, so a handful of reading
faults account for most of the blanks. The counts say which are worth fixing.
"""

from __future__ import annotations

import collections
import re
import sys

from openpyxl import load_workbook

MATCHES = "Results/Master_Results_Elimination.xlsx"

#: Names that identify nobody by design rather than by fault.
_NOT_AN_ARCHER = re.compile(r"^(bye|ab|dns|dq|dqf|-|none|)$", re.IGNORECASE)


def _rows(path: str, sheet: str) -> tuple[list[str], list[tuple]]:
    book = load_workbook(path, read_only=True, data_only=True)
    table = book[sheet]
    stream = table.iter_rows(values_only=True)
    header = [str(cell).strip() for cell in next(stream)]
    out = list(stream)
    book.close()
    return header, out


def _index(header: list[str]) -> dict[str, int]:
    seen: dict[str, int] = {}
    for position, name in enumerate(header):
        seen.setdefault(name, position)
    return seen


def _text(row: tuple, at: int | None) -> str:
    if at is None or at >= len(row) or row[at] is None:
        return ""
    return str(row[at]).strip()


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else MATCHES

    header, rows = _rows(path, "Matches")
    at = _index(header)
    unnamed: collections.Counter[str] = collections.Counter()
    per_document: collections.Counter[str] = collections.Counter()
    blank_rows = 0
    total_slots = filled_slots = 0

    for row in rows:
        hurt = False
        for name_column, id_column in (("archer1", "aai-id1"), ("archer2", "aai-id2")):
            name = _text(row, at.get(name_column))
            if _NOT_AN_ARCHER.match(name):
                continue
            total_slots += 1
            if _text(row, at.get(id_column)):
                filled_slots += 1
                continue
            hurt = True
            unnamed[name] += 1
            per_document[_text(row, at.get("Comp_Name"))[:46]] += 1
        if hurt:
            blank_rows += 1

    print("MATCHES")
    print(f"  {len(rows)} row(s), {total_slots} archer slot(s)")
    share = filled_slots * 100.0 / max(total_slots, 1)
    print(f"  {filled_slots} identified ({share:.2f}%), {total_slots - filled_slots} not")
    print(f"  {blank_rows} row(s) carry at least one unidentified archer")

    header, rows = _rows(path, "Final Ranks")
    at = _index(header)
    placing_blank = 0
    placing_total = 0
    placing_names: collections.Counter[str] = collections.Counter()
    for row in rows:
        name = _text(row, at.get("Athlete Name"))
        if _NOT_AN_ARCHER.match(name):
            continue
        placing_total += 1
        if not _text(row, at.get("AAI ID")):
            placing_blank += 1
            placing_names[name] += 1

    print("\nFINAL RANKS")
    share = (placing_total - placing_blank) * 100.0 / max(placing_total, 1)
    print(f"  {placing_total} placing(s), {placing_total - placing_blank} identified "
          f"({share:.2f}%), {placing_blank} not")

    print(f"\nUNIDENTIFIED NAMES IN MATCHES - {len(unnamed)} distinct")
    for name, count in unnamed.most_common(30):
        print(f"  {count:4d}  {name!r}")
    if len(unnamed) > 30:
        print(f"  ... and {len(unnamed) - 30} more")

    if placing_names:
        print(f"\nUNIDENTIFIED NAMES IN FINAL RANKS - {len(placing_names)} distinct")
        for name, count in placing_names.most_common(20):
            print(f"  {count:4d}  {name!r}")

    print("\nBY COMPETITION")
    for name, count in per_document.most_common(12):
        print(f"  {count:4d}  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
