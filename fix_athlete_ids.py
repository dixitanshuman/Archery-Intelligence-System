"""Reassign results filed under the wrong athlete's AAI id.

    python fix_athlete_ids.py --dry-run     # show what would change
    python fix_athlete_ids.py               # back up, then rewrite

Different problem from :mod:`fix_ids`, which repairs ids that are *misread* -
a dropped leading zero, transposed digits - by checking them against the roster.
Here both ids are real and correct; the results are simply filed under the wrong
one, because two archers were entered in a document under a single id.

Corrections come from ``id_corrections.csv`` so that adding one needs no code
change::

    wrong_aai_id,player_name,correct_aai_id,note
    AAI-2068,Avneet Kaur,AAI-4768,AAI-2068 is Parneet Kaur

Each correction is deliberately keyed on **both** the wrong id and the name. Name
alone is not enough: two different archers can share a name - the corpus has a
"Harsh Kumar" under AAI-3118 and another under AAI-4844 - and a name-only rule
would move the wrong athlete's whole history. Requiring the wrong id as well
means a correction can only ever touch the rows it was written for.

Spelling variants of the named athlete are matched (``Harsh kumar`` /
``HarshKumar``), because the same misfiling usually appears under several
spellings. Every workbook is backed up before it is written.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from analysis.identity import same_person
from config import Settings
from utils.paths import long_path, path_exists

_RULE = "=" * 78
CORRECTIONS_FILE = "id_corrections.csv"
_BACKUP_TAG = "before-idcorrections"

#: Workbooks the corrections apply to, and every (id column, name column) pair
#: in each. The elimination master carries three such pairs, not one: a match is
#: a contest between two archers and records the winner as well.
#:
#: Leaving it out was a real defect. The corrections reached the qualification
#: master alone, so eight archers ended up with one id in qualification and
#: another in elimination - 52 slots - and any join between the two datasets
#: silently dropped them. Joining those two is the whole point of the database.
_TARGETS = (
    ("Master_Results.xlsx", "Master", (("AAI_ID", "Name"),)),
    ("Master_Results_International.xlsx", "Master", (("AAI_ID", "Name"),)),
    (
        "Master_Results_Elimination.xlsx",
        "Matches",
        (("aai-id1", "archer1"), ("aai-id2", "archer2"), ("aai-winner", "winner")),
    ),
    # The Final Ranks sheet names these columns differently from the
    # qualification master - "AAI ID" with a space, and "Athlete Name". They
    # were written here in the qualification master's spelling, so no column
    # ever matched and every correction to a final placing was skipped without
    # a word. _MISSING_COLUMNS below is what stops that recurring.
    (
        "Master_Results_Elimination.xlsx",
        "Final Ranks",
        (("AAI ID", "Athlete Name"),),
    ),
)


@dataclass(frozen=True, slots=True)
class Correction:
    """One athlete's results filed under another athlete's id."""

    wrong_id: str
    player_name: str
    correct_id: str
    note: str = ""

    def applies_to(self, aai_id: str, name: str) -> bool:
        return aai_id == self.wrong_id and same_person(self.player_name, name)


def load_corrections(path: Path) -> list[Correction]:
    """Read the corrections table, skipping blank and commented lines."""
    if not path_exists(path):
        raise SystemExit(f"No corrections file at {path}")

    corrections: list[Correction] = []
    with open(long_path(path), newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            wrong = (row.get("wrong_aai_id") or "").strip()
            name = (row.get("player_name") or "").strip()
            correct = (row.get("correct_aai_id") or "").strip()
            if not wrong or not name or not correct or wrong.startswith("#"):
                continue
            if wrong == correct:
                raise SystemExit(f"Correction for {name!r} maps {wrong} to itself")
            corrections.append(Correction(wrong, name, correct, (row.get("note") or "").strip()))

    if not corrections:
        raise SystemExit(f"{path.name} lists no usable corrections")
    return corrections


def apply_to_workbook(
    path: Path,
    sheet_name: str,
    corrections: list[Correction],
    pairs: tuple[tuple[str, str], ...],
    *,
    preview: bool,
) -> list[tuple[int, str, str, str]]:
    """Rewrite mis-filed ids in one sheet. Returns the changes made.

    *pairs* names the (id column, name column) couples to walk. A sheet may hold
    several - an elimination row identifies two archers and their winner - and a
    correction has to reach every one of them or the row becomes internally
    inconsistent.
    """
    workbook = load_workbook(long_path(path))
    try:
        if sheet_name not in workbook.sheetnames:
            return []
        sheet = workbook[sheet_name]
        header = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
        present = [(i, n) for i, n in pairs if i in header and n in header]
        missing = [pair for pair in pairs if pair not in present]
        if missing:
            # Say so rather than return quietly. A pair naming columns the
            # sheet does not have is a mistake in _TARGETS, and returning []
            # makes it look exactly like a sheet with nothing to correct.
            print(
                f"    WARNING {path.name} [{sheet_name}]: no such column(s) "
                + ", ".join(f"{i!r}/{n!r}" for i, n in missing)
                + f"; the sheet has {header}"
            )
        if not present:
            return []

        changes: list[tuple[int, str, str, str]] = []
        for row in range(2, sheet.max_row + 1):
            for id_name, name_name in present:
                id_column = header.index(id_name) + 1
                name_column = header.index(name_name) + 1
                aai_id = str(sheet.cell(row=row, column=id_column).value or "").strip()
                name = str(sheet.cell(row=row, column=name_column).value or "").strip()
                if not aai_id or not name:
                    continue
                for correction in corrections:
                    if correction.applies_to(aai_id, name):
                        changes.append((row, name, aai_id, correction.correct_id))
                        if not preview:
                            sheet.cell(
                                row=row, column=id_column
                            ).value = correction.correct_id
                        break

        if changes and not preview:
            backup = path.with_name(f"{path.stem}.{_BACKUP_TAG}{path.suffix}")
            shutil.copy2(long_path(path), long_path(backup))
            workbook.save(long_path(path))
            print(f"  backed up to {backup.name}")
        return changes
    finally:
        workbook.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="report without writing")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    root = settings.paths.project_root
    results = settings.paths.master_excel_path.parent

    corrections = load_corrections(root / CORRECTIONS_FILE)
    print(f"\n{len(corrections)} correction(s) from {CORRECTIONS_FILE}:")
    for correction in corrections:
        print(f"  {correction.player_name:22} {correction.wrong_id} -> {correction.correct_id}")

    total = 0
    print(f"\n{_RULE}")
    for filename, sheet_name, pairs in _TARGETS:
        path = results / filename
        if not path_exists(path):
            print(f"{filename}: not present, skipped")
            continue
        try:
            changes = apply_to_workbook(
                path, sheet_name, corrections, pairs, preview=args.dry_run
            )
        except PermissionError:
            print(f"{filename}: LOCKED - close it in Excel and re-run")
            return 2

        print(f"{filename} [{sheet_name}]: {len(changes)} row(s) reassigned")
        for row, name, old, new in changes:
            print(f"    row {row:6}  {name:22} {old} -> {new}")
        total += len(changes)
    print(_RULE)

    if args.dry_run:
        print(f"\nDry run: {total} row(s) would change. Nothing written.\n")
    else:
        print(f"\n{total} row(s) reassigned. Re-run build_performance_analysis.py.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
