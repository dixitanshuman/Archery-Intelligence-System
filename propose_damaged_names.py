"""Unidentified elimination names, matched against the same bracket's own archers.

The names left without an AAI id are not ambiguous - they are damaged. A scan
reads ``Mokshada Poharkar`` as ``Mokshada Poharlcar``, ``BIDESHA RAI`` as
``BIDESHA RA1``, ``Prince Rajput`` as ``Prince Raiput``. No roster lookup finds
those, so the row identifies nobody.

The repair is usually sitting a few rows away. An archer plays several matches
in a bracket and the scan does not damage every one of them, so the correct
spelling - already carrying its id - is generally in the same category of the
same competition. Comparing a damaged name against *those* names is far safer
than comparing it against a roster of twelve thousand: the candidate set is a
few dozen archers who were demonstrably there.

The comparison is a character-level ratio deliberately, not the token matching
used elsewhere. What is wrong here is spelling, letter by letter - ``rl`` for
``rk``, ``1`` for ``I`` - which token rules cannot see.

Nothing is written. Each proposal is printed with its score and its evidence,
for a person to accept.

    python propose_damaged_names.py            proposals at the default threshold
    python propose_damaged_names.py --all      every unidentified name, matched or not
"""

from __future__ import annotations

import argparse
import collections
import difflib
import glob
import re
import sys

from openpyxl import load_workbook

INDIVIDUAL = "Results/Individual Elimination Excels/*.xlsx"
_NOT_AN_ARCHER = re.compile(r"^(bye|ab|dns|dq|dqf|-|none|)$", re.IGNORECASE)

#: How alike two spellings must be before this is worth putting to a person.
#: 0.82 admits "Mokshada Poharlcar"/"Mokshada Poharkar" (0.94) and rejects
#: "Sandiya"/"Saloni Kirar" (0.42).
THRESHOLD = 0.82


def _norm(value: object) -> str:
    return " ".join(str(value or "").split())


def _bracket_key(row: dict) -> tuple:
    return (
        row["Comp_Name"], row["Comp_Date"],
        row["Event Name"], row["Gender"], row["Event Level"],
    )


def _read() -> tuple[dict, dict]:
    """Damaged slots and the identified archers of every bracket."""
    damaged: dict[tuple, dict] = {}
    known: dict[tuple, dict[str, str]] = collections.defaultdict(dict)

    for path in sorted(glob.glob(INDIVIDUAL)):
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            if "Eliminations" not in book.sheetnames:
                continue
            sheet = book["Eliminations"]
            stream = sheet.iter_rows(values_only=True)
            header = [str(c).strip() for c in next(stream)]
            at: dict[str, int] = {}
            for position, name in enumerate(header):
                at.setdefault(name, position)
            if "unit1" not in at:
                continue
            for raw in stream:
                row = {k: _norm(raw[v]) for k, v in at.items() if v < len(raw)}
                key = _bracket_key(row)
                for name_col, id_col, unit_col in (
                    ("archer1", "aai-id1", "unit1"),
                    ("archer2", "aai-id2", "unit2"),
                ):
                    name, aai = row.get(name_col, ""), row.get(id_col, "")
                    if _NOT_AN_ARCHER.match(name):
                        continue
                    if aai:
                        known[key][name] = aai
                    else:
                        damaged.setdefault(
                            (key, name),
                            {"unit": row.get(unit_col, ""), "page": row.get("Page", ""),
                             "count": 0},
                        )
                        damaged[(key, name)]["count"] += 1
        finally:
            book.close()
    return damaged, known


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true",
                        help="list unmatched names too")
    parser.add_argument("--threshold", type=float, default=THRESHOLD)
    args = parser.parse_args()

    damaged, known = _read()
    proposed = unmatched = 0

    for (key, name), detail in sorted(damaged.items(), key=lambda kv: -kv[1]["count"]):
        pool = known.get(key, {})
        best = difflib.get_close_matches(name, pool.keys(), n=3, cutoff=args.threshold)
        if not best:
            unmatched += 1
            if args.all:
                print(f"\n{name!r} of {detail['unit']!r} - {detail['count']} row(s), "
                      f"page {detail['page']}")
                print(f"    {key[0][:46]} {key[1]}  |  {key[2]} {key[3]} {key[4]}")
                print(f"    nothing in this bracket resembles it")
            continue

        proposed += 1
        print(f"\n{name!r} of {detail['unit']!r} - {detail['count']} row(s), "
              f"page {detail['page']}")
        print(f"    {key[0][:46]} {key[1]}  |  {key[2]} {key[3]} {key[4]}")
        for candidate in best:
            ratio = difflib.SequenceMatcher(None, name, candidate).ratio()
            print(f"      {ratio:.2f}  {pool[candidate]:12} {candidate}")

    print(f"\n{'=' * 78}")
    print(f"{proposed} name(s) resemble an identified archer in their own bracket")
    print(f"{unmatched} name(s) do not - run with --all to see them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
