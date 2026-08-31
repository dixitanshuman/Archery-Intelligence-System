"""Spell every AAI id the way the roster spells it.

Eleven archers appear in the masters under two ids that are the same number
with different zero-padding - ``AAI-013969`` and ``AAI-13969``, ``AAI-011522``
and ``AAI-11522``. Nothing downstream can tell those are one person: they group
as two, so an archer's results split in half and their averages are computed
over the wrong denominator. It is the quietest kind of wrong, because every
individual row looks fine.

The roster decides, because it is where ids come from. Any id in a master whose
exact spelling the roster does not hold, but whose *digits* match a roster id,
is rewritten to the roster's spelling. An id the roster has never heard of is
left alone and reported - that is a different problem and guessing at it here
would hide it.

``PROV`` ids are left strictly alone. ``PROV-0063`` and ``AAI-0063`` share
their digits and are not remotely the same archer.

    python normalise_aai_ids.py --dry-run
    python normalise_aai_ids.py
"""

from __future__ import annotations

import argparse
import collections
import re
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

ROSTER = Path("Results/player_profile_master.xlsx")

#: Every sheet and column that holds an archer id.
TARGETS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("Results/Master_Results.xlsx", "Master", ("AAI_ID",)),
    ("Results/Master_Results_Elimination.xlsx", "Matches",
     ("aai-id1", "aai-id2", "aai-winner")),
    ("Results/Master_Results_Elimination.xlsx", "Final Ranks", ("AAI ID",)),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin", ("AAI_ID",)),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin Standings",
     ("AAI_ID",)),
)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value).lstrip("0")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    book = load_workbook(ROSTER, read_only=True, data_only=True)
    sheet = book["Sheet1"]
    stream = sheet.iter_rows(values_only=True)
    next(stream)
    known: set[str] = set()
    by_digits: dict[str, set[str]] = collections.defaultdict(set)
    for row in stream:
        aai = str(row[0] or "").strip()
        if aai.upper().startswith("AAI"):
            known.add(aai)
            by_digits[_digits(aai)].add(aai)
    book.close()
    print(f"roster holds {len(known)} AAI id(s)\n")

    changes: collections.Counter[tuple[str, str]] = collections.Counter()
    unknown: collections.Counter[str] = collections.Counter()

    for path, name, columns in TARGETS:
        target = Path(path)
        work = load_workbook(target)
        table = work[name]
        head = [str(c.value).strip() for c in table[1]]
        at = {label: i for i, label in enumerate(head)}
        touched = 0
        for row in table.iter_rows(min_row=2):
            for column in columns:
                if column not in at:
                    continue
                cell = row[at[column]]
                value = str(cell.value or "").strip()
                if not value or not value.upper().startswith("AAI"):
                    continue  # blank, or a PROV id which is left alone
                if value in known:
                    continue
                candidates = by_digits.get(_digits(value), set())
                if len(candidates) == 1:
                    correct = next(iter(candidates))
                    changes[(value, correct)] += 1
                    if not args.dry_run:
                        cell.value = correct
                    touched += 1
                else:
                    unknown[value] += 1
        if touched and not args.dry_run:
            backup = target.with_name(target.stem + ".before-idnorm.xlsx")
            if not backup.exists():
                shutil.copy(target, backup)
            work.save(target)
        print(f"   {name:24} {touched:5} cell(s) "
              f"{'would be' if args.dry_run else ''} rewritten")

    print(f"\n{len(changes)} distinct id(s) respelled:")
    for (was, now), n in changes.most_common():
        print(f"   {was:14} -> {now:14} ({n} cell(s))")

    if unknown:
        print(f"\n{len(unknown)} id(s) the roster does not hold, left alone:")
        for value, n in unknown.most_common(14):
            print(f"   {value:16} ({n} cell(s))")

    if args.dry_run:
        print("\n--dry-run: nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
