"""Remove duplicated qualification rows from the master workbook.

    python dedupe_master.py --dry-run    report what would go, write nothing
    python dedupe_master.py              back up, then rewrite without the copies

**Why the duplicates exist.** ``main.py --reprocess`` bypasses the ledger's
duplicate check, and the master append is unconditional, so every reprocess of a
document appends its qualification rows again. The bracket-fixing loop -
``main.py --file "<name>" --all --reprocess`` - therefore added a full copy of a
document's qualification rows each time it ran. Twelve documents carry more than
one run id; one was reprocessed five times.

**What counts as the same result.** One archer, one competition, one event, one
round. The archer is their AAI id where they have one and their name where they
do not - keying on the id alone would merge every id-less archer in an event into
a single row, and keying on the name alone would merge two archers who share a
name.

**Which copy is kept.** The most recently extracted one, so a document
re-extracted after an extractor fix keeps the corrected values rather than the
original ones. Where copies disagree they are listed before anything is written,
because a disagreement means the two runs read the page differently and that is
worth seeing rather than resolving silently.

The workbook is backed up to ``Master_Results.before-dedupe.xlsx`` first. The
original is never deleted.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from config import Settings
from utils.paths import long_path

_RULE = "=" * 74

#: The columns that identify one result. Order matters only for readability.
_KEY_COLUMNS = (
    "Comp_Name",
    "Comp_Date",
    "Event Name",
    "Event Level",
    "Event Distance",
    "Round",
)

#: The columns compared to decide whether two copies actually agree.
_VALUE_COLUMNS = ("Score 1", "Score 2", "Total")


def identity(row: dict) -> str:
    """How this row names its archer: the AAI id, or the name where there is none."""
    aai = str(row.get("AAI_ID") or "").strip()
    if aai:
        return aai
    return "name:" + str(row.get("Name") or "").strip().casefold()


def result_key(row: dict) -> tuple:
    """One archer, one competition, one event, one round."""
    return (
        identity(row),
        str(row.get("Name") or "").strip().casefold(),
        *(str(row.get(column) or "").strip() for column in _KEY_COLUMNS),
    )


def values(row: dict) -> tuple:
    return tuple(row.get(column) for column in _VALUE_COLUMNS)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--dry-run", action="store_true", help="report only; write nothing"
    )
    parser.add_argument("--master", type=Path, help="override the master workbook path")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    master = args.master or settings.paths.master_excel_path
    if not master.exists():
        print(f"No master workbook at {master}", file=sys.stderr)
        return 2

    workbook = load_workbook(long_path(master))
    sheet = workbook[settings.excel.master_sheet_name]
    header = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]

    # (row values, position) grouped by the result they describe. Position is the
    # tie-breaker when two copies carry the same extraction timestamp.
    groups: dict[tuple, list[tuple[int, list]]] = defaultdict(list)
    other: list[list] = []
    total = 0

    for index, raw in enumerate(sheet.iter_rows(min_row=2, values_only=True)):
        row = dict(zip(header, raw))
        if str(row.get("record_type") or "").strip() != "Results":
            other.append(list(raw))
            continue
        total += 1
        groups[result_key(row)].append((index, list(raw)))

    extracted_at = header.index("extracted_at") if "extracted_at" in header else None

    kept: list[tuple[int, list]] = []
    removed = 0
    disagreements: list[tuple[tuple, list]] = []

    for key, copies in groups.items():
        if len(copies) > 1:
            distinct = {values(dict(zip(header, raw))) for _, raw in copies}
            if len(distinct) > 1:
                disagreements.append((key, sorted(distinct, key=str)))
        # Newest extraction wins; position breaks a tie.
        chosen = max(
            copies,
            key=lambda item: (
                str(item[1][extracted_at]) if extracted_at is not None else "",
                item[0],
            ),
        )
        kept.append(chosen)
        removed += len(copies) - 1

    kept.sort(key=lambda item: item[0])

    print(_RULE)
    print("  MASTER DEDUPLICATION")
    print(_RULE)
    print(f"  workbook            : {master.name}")
    print(f"  qualification rows  : {total:,}")
    print(f"  distinct results    : {len(groups):,}")
    print(f"  redundant copies    : {removed:,}")
    print(f"  non-result rows kept: {len(other)}")

    if disagreements:
        print(f"\n  {len(disagreements)} result(s) whose copies DISAGREE on the scores.")
        print("  The most recent extraction is kept for each; check these by hand:")
        for key, distinct in disagreements[:20]:
            print(f"    {key[0]} | {key[2][:44]} | {key[4]} {key[5]} R{key[7]}")
            for value in distinct:
                print(f"        {value}")
        if len(disagreements) > 20:
            print(f"    ... and {len(disagreements) - 20} more")
    else:
        print("\n  Every set of copies agrees exactly - nothing is being chosen between.")

    if removed == 0:
        print("\n" + _RULE)
        print("  NOTHING TO DO")
        print(_RULE)
        return 0

    if args.dry_run:
        print(f"\n  Dry run: {removed:,} row(s) would be removed, nothing written.")
        print(_RULE)
        return 0

    backup = master.with_name(master.stem + ".before-dedupe.xlsx")
    shutil.copy2(long_path(master), long_path(backup))
    print(f"\n  backed up to        : {backup.name}")

    # Rewritten wholesale rather than deleted in place: deleting individual rows
    # while iterating is error-prone, and rebuilding is simpler and safer.
    sheet.delete_rows(2, sheet.max_row)
    for raw in other:
        sheet.append(raw)
    for _, raw in kept:
        sheet.append(raw)

    workbook.save(long_path(master))
    print(f"  rows now            : {len(other) + len(kept):,}")
    print("\n" + _RULE)
    print("  DEDUPLICATION COMPLETE")
    print(_RULE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
