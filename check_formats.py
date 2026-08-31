"""Judge every extracted bracket against its competition type's format.

The operator's rule is that a competition's *name* fixes its *type*, the type
fixes its *format*, and only then can a round be interpreted. This reads the
extracted matches back and asks, for each bracket, whether what came out is a
shape that format can produce.

Three things are separated, because they mean different things:

*Over* - a round holding more matches than the format plays. Always a reading
error: a sixteen-archer draw has two semi-finals and cannot have four.

*Unknown round* - a round the format does not play at all. Either the document
was classified under the wrong type, or a column heading was misread.

*Short* - a round holding fewer. Usually the document itself: a bye, a
walkover, or a category that never filled its draw.
"""
from __future__ import annotations

import collections
import sys

from openpyxl import load_workbook

from validate_eliminations import _shape_for

MATCHES = sys.argv[1] if len(sys.argv) > 1 else "Results/Master_Results_Elimination.xlsx"
COMPETITIONS = "Results/Master_Competitions.xlsx"


def _rows(path: str, sheet: str) -> list[dict]:
    book = load_workbook(path, read_only=True, data_only=True)
    table = book[sheet]
    stream = table.iter_rows(values_only=True)
    header = [str(cell).strip() for cell in next(stream)]
    out = [dict(zip(header, row)) for row in stream]
    book.close()
    return out


def _key(row: dict) -> tuple[str, str, str]:
    return tuple(str(row.get(f) or "").strip() for f in ("Comp_Name", "Comp_Date", "Venue"))


def main() -> None:
    types = {_key(r): str(r.get("Comp Type") or "").strip() for r in _rows(COMPETITIONS, "Competitions")}
    matches = _rows(MATCHES, "Matches")

    brackets: dict[tuple, collections.Counter] = collections.defaultdict(collections.Counter)
    for row in matches:
        category = " ".join(
            str(row.get(f) or "").strip()
            for f in ("Event Name", "Gender", "Event Level")
        )
        brackets[(_key(row), category)][str(row.get("Round") or "").strip()] += 1

    by_type: dict[str, list] = collections.defaultdict(list)
    for (comp, category), counts in brackets.items():
        by_type[types.get(comp, "<unclassified>")].append((comp, category, counts))

    totals = collections.Counter()
    for kind in sorted(by_type):
        entries = sorted(by_type[kind], key=lambda e: (e[0][0], e[1]))
        clean = over = unknown = short = 0
        detail: list[str] = []
        for comp, category, counts in entries:
            shape = _shape_for(kind, comp[0])
            if shape is None:
                totals["no shape on file"] += 1
                continue
            hot = [f"{r} {n}/{shape[r]}" for r, n in sorted(counts.items())
                   if r in shape and n > shape[r]]
            odd = [f"{r} {n}" for r, n in sorted(counts.items()) if r not in shape]
            lean = [f"{r} {n}/{shape[r]}" for r, n in sorted(counts.items())
                    if r in shape and n < shape[r]]
            if hot:
                over += 1
            if odd:
                unknown += 1
            if lean and not hot and not odd:
                short += 1
            if not hot and not odd and not lean:
                clean += 1
            if hot or odd:
                detail.append(
                    f"      {comp[0][:44]:46s} {comp[1]:11s} {category:28s} "
                    + ("OVER " + ", ".join(hot) + "  " if hot else "")
                    + ("UNKNOWN " + ", ".join(odd) if odd else "")
                )
        print(f"\n{kind}  -  {len(entries)} bracket(s)")
        print(f"   exact {clean}   short {short}   OVER {over}   UNKNOWN round {unknown}")
        for line in detail[:40]:
            print(line)
        if len(detail) > 40:
            print(f"      ... and {len(detail) - 40} more")
        totals["exact"] += clean
        totals["short"] += short
        totals["over"] += over
        totals["unknown"] += unknown

    print("\n" + "=" * 78)
    print("  ".join(f"{k}: {v}" for k, v in totals.items()))
    print("=" * 78)


if __name__ == "__main__":
    main()
