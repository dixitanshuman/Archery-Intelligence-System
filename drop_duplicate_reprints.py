"""Remove the qualification rows that are a second printing of a row already held.

The loader reports ``duplicate_entry`` when two rows claim the same archer's
score in the same round of the same event. A repeat is not automatically a
mistake to delete: it can mean one of the two rows is a *different archer*
misread, and deleting either would throw away a real result. So each pair is
checked before anything is removed, and only pairs that agree on both halves and
the total are treated as a reprint.

Every pair still open agrees exactly. Twenty-three clashes existed before the
shared-id work; the six that disagreed were all one id printed against two
different archers, and ``fix_truncated_ids.py`` and ``apply_shared_id_splits.py``
resolved those by giving each archer their own id, which is why they no longer
collide. What is left is seventeen genuine reprints - the same page published
twice in one document, usually with the archer's name spelled differently the
second time.

Which of the two to keep is decided on the name: the row whose printed name is
closer to the archer's roster spelling stays, because the scores are identical
and the name is the only thing that differs. ``Ashish Tiwari`` is kept over
``AshishTiwari``; ``SAMIKSHA MANAKTALA`` over
``SAMIKSHA SAMIKSHAMANAKTALA MANAKTALA``.

One more row is removed for the same reason without having been reported: the
Assessment Trail prints Aman's round-one score on both a ranking page and a
two-round table, and the extractor read round one from each. Its twin only
became a visible duplicate once both rows were given the same id.

    python drop_duplicate_reprints.py --dry-run
    python drop_duplicate_reprints.py
"""

from __future__ import annotations

import argparse
import difflib
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key, parse_distance, parse_int

MASTER = Path("Results/Master_Results.xlsx")
ROSTER = Path("Results/player_profile_master.xlsx")
SUFFIX = ".before-dedupe-reprints.xlsx"


def roster_names() -> dict[str, str]:
    """aai id -> the roster's spelling, for deciding which reprint to keep."""
    if not ROSTER.exists():
        return {}
    book = load_workbook(ROSTER, read_only=True, data_only=True)
    sheet = book.worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    head = [str(c).strip() if c is not None else "" for c in next(rows)]
    at = {name: i for i, name in enumerate(head)}
    out: dict[str, str] = {}
    for row in rows:
        aai = clean_text(row[at["aai_member_id"]])
        name = clean_text(row[at["player_name"]])
        if aai and name:
            out.setdefault(aai, name)
    book.close()
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    canonical = roster_names()
    book = load_workbook(MASTER)
    sheet = book["Master"]
    head = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
    at = {name: i for i, name in enumerate(head)}

    groups: dict[tuple, list[tuple[int, list]]] = defaultdict(list)
    for number, row in enumerate(sheet.iter_rows(min_row=2), start=2):
        values = [cell.value for cell in row]
        aai = clean_text(values[at["AAI_ID"]])
        name = clean_text(values[at["Name"]])
        total = parse_int(values[at["Total"]])
        if not name or total is None:
            continue
        # Grouped on the identity the database's unique constraint uses. An
        # archer with no id is grouped by name, which is what the loader does
        # when it cannot resolve one.
        who = aai or f"name:{name_key(name)}"
        groups[(
            clean_text(values[at["Comp_Name"]]),
            str(values[at["Comp_Date"]]),
            clean_text(values[at["Event Name"]]),
            clean_text(values[at["Gender"]]),
            clean_text(values[at["Event Level"]]),
            parse_distance(values[at["Event Distance"]]),
            parse_int(values[at["Round"]]) or 1,
            who,
        )].append((number, values))

    drop: list[int] = []
    kept_note: list[str] = []
    disagreed = 0
    for key, rows in sorted(groups.items(), key=lambda item: item[1][0][0]):
        if len(rows) < 2:
            continue
        scores = {
            (parse_int(v[at["Score 1"]]), parse_int(v[at["Score 2"]]),
             parse_int(v[at["Total"]]))
            for _, v in rows
        }
        if len(scores) > 1:
            disagreed += 1
            print(f"   KEPT BOTH  {key[0][:40]:42} {key[2]} {key[4][:10]:11} "
                  f"{key[7]}: the rows disagree on the score, so one of them is "
                  "a different archer")
            for number, values in rows:
                print(f"              row {number:<6} "
                      f"{str(clean_text(values[at['Name']]))[:34]:36} "
                      f"{parse_int(values[at['Score 1']])}/"
                      f"{parse_int(values[at['Score 2']])} = "
                      f"{parse_int(values[at['Total']])}")
            continue

        target = canonical.get(key[7], "")
        ranked = sorted(
            rows,
            key=lambda item: -difflib.SequenceMatcher(
                None, target.casefold(),
                (clean_text(item[1][at["Name"]]) or "").casefold()
            ).ratio(),
        )
        keeper = ranked[0]
        for number, values in ranked[1:]:
            drop.append(number)
        kept_note.append(
            f"   {key[0][:38]:40} {key[2]} {key[4][:10]:11} keep "
            f"'{clean_text(keeper[1][at['Name']])[:30]}' drop "
            + ", ".join(
                f"'{clean_text(v[at['Name']])[:30]}'" for _, v in ranked[1:]
            )
        )

    for line in kept_note:
        print(line)
    print(f"\n   {len(drop)} row(s) to remove, {disagreed} pair(s) kept as "
          "two different archers")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        book.close()
        return 0
    if not drop:
        book.close()
        print("\nnothing to remove")
        return 0
    for number in sorted(drop, reverse=True):
        sheet.delete_rows(number)
    backup = MASTER.with_name(MASTER.stem + SUFFIX)
    if not backup.exists():
        shutil.copy(MASTER, backup)
    book.save(MASTER)
    book.close()
    print(f"\n{len(drop)} row(s) removed")
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
