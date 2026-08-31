"""Repair corrupted AAI ids in the master workbook using the player roster.

Some athletes appear in the master under two ids that are really one id read
two ways:

* a **leading zero dropped** - ``AAI-012342`` and ``AAI-12342``
* an id **truncated** - ``AAI-01127`` and ``AAI-011271``
* **digits transposed** - ``AAI-2856`` and ``AAI-8256``

``Results/player_profile_master.xlsx`` says which ids actually exist and who
they belong to, so it settles these: of the competing ids, the one the roster
knows under that name wins, and the master is rewritten to use it.

Where two ids for a name are *both* real players, nothing is changed - two
archers genuinely share a name.

Run it:

    python fix_ids.py               # walk through it, asking before writing
    python fix_ids.py --dry-run     # report only

The workbook is backed up before anything is written.
"""

from __future__ import annotations

import argparse
import itertools
import re
import shutil
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from config import Settings
from utils.paths import long_path, path_exists

_PUNCTUATION = re.compile(r"[^a-z0-9 ]+")
_WHITESPACE = re.compile(r"\s+")
_LEADING_ID = re.compile(r"^\s*(?:AAI\s*-\s*\d{3,7}|[A-Z]{3,5}\d{2,4}[MF]\d{2})\s*", re.I)

#: Where the roster lives, relative to the results directory.
ROSTER_FILENAME = "player_profile_master.xlsx"


def normalise_name(name: object) -> str:
    """Reduce a name to a comparable form: lowercase, no punctuation, single spaces."""
    text = _LEADING_ID.sub("", str(name or "").strip())
    text = _PUNCTUATION.sub(" ", text.lower())
    return _WHITESPACE.sub(" ", text).strip()


def digits_of(aai: str) -> str:
    """The numeric part of an id, ``AAI-012342`` -> ``012342``."""
    return re.sub(r"\D", "", aai)


def relationship(first: str, second: str) -> str | None:
    """How two ids for one athlete differ, or ``None`` if unrelated.

    Only these three patterns are treated as corruption. Anything else is taken
    to be two different people who happen to share a name.
    """
    a, b = digits_of(first), digits_of(second)
    if a.lstrip("0") == b.lstrip("0"):
        return "leading zero"
    if a.startswith(b) or b.startswith(a):
        return "truncated"
    if len(a) == len(b) and sorted(a) == sorted(b):
        if sum(1 for x, y in zip(a, b) if x != y) == 2:
            return "transposed"
    return None


def load_roster(path: Path) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Return ``id -> name`` and ``normalised name -> ids`` from the roster."""
    workbook = load_workbook(long_path(path), read_only=True)
    sheet = workbook[workbook.sheetnames[0]]

    rows = sheet.iter_rows(values_only=True)
    header = [str(h or "").strip().lower() for h in next(rows)]
    try:
        id_at = header.index("aai_member_id")
        name_at = header.index("player_name")
    except ValueError as exc:
        raise SystemExit(f"Roster is missing an expected column: {exc}") from exc

    by_id: dict[str, str] = {}
    by_name: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        aai = str(row[id_at] or "").strip().upper()
        name = str(row[name_at] or "").strip()
        if not aai or not name:
            continue
        by_id[aai] = name
        by_name[normalise_name(name)].add(aai)

    workbook.close()
    return by_id, by_name


def _confirm(question: str) -> bool:
    """Ask a yes/no question; anything but a clear yes means no."""
    try:
        return input(f"{question} [yes/no]: ").strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def fix(master: Path, roster_path: Path, *, preview: bool) -> int:
    """Repair id variants in *master* using *roster_path*."""
    for path in (master, roster_path):
        if not path_exists(path):
            print(f"Not found: {path}")
            return 1

    by_id, by_name = load_roster(roster_path)
    print(f"Roster: {len(by_id)} players from {roster_path.name}")

    workbook = load_workbook(long_path(master))
    sheet = workbook["Master"] if "Master" in workbook.sheetnames else workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    header = list(rows[0])
    try:
        id_at, name_at = header.index("AAI_ID"), header.index("Name")
    except ValueError as exc:
        print(f"Master workbook is missing an expected column: {exc}")
        return 1

    data = [list(r) for r in rows[1:]]
    print(f"Master: {len(data)} rows from {master.name}\n")

    # Group the master's rows by athlete name, collecting the ids used.
    ids_for_name: dict[str, set[str]] = defaultdict(set)
    rows_for_name: dict[str, list[list]] = defaultdict(list)
    for row in data:
        aai = str(row[id_at] or "").strip().upper()
        if not aai:
            continue
        name = normalise_name(row[name_at])
        if not name:
            continue
        ids_for_name[name].add(aai)
        rows_for_name[name].append(row)

    contested = {n: v for n, v in ids_for_name.items() if len(v) > 1}
    print(f"Names carrying more than one id: {len(contested)}\n")

    repaired = shared = unresolved = 0
    changed_rows = 0

    for name in sorted(contested):
        candidates = sorted(contested[name])
        kinds = {
            relationship(a, b) for a, b in itertools.combinations(candidates, 2)
        }
        # Which of these ids does the roster actually know under this name?
        confirmed = [
            aai
            for aai in candidates
            if aai in by_id and normalise_name(by_id[aai]) == name
        ]

        if len(confirmed) > 1:
            shared += 1
            continue  # Two real archers with the same name; leave alone.

        if kinds == {None}:
            shared += 1
            continue  # Unrelated ids and the roster cannot separate them.

        if len(confirmed) != 1:
            unresolved += 1
            print(
                f"  ? {name[:30]:32s} {candidates}  "
                f"- roster confirms {len(confirmed)} of them"
            )
            continue

        correct = confirmed[0]
        wrong = [aai for aai in candidates if aai != correct]
        kind = ", ".join(sorted(k for k in kinds if k))
        affected = [r for r in rows_for_name[name] if str(r[id_at]).strip().upper() != correct]

        print(
            f"  fix {name[:28]:30s} {wrong} -> {correct}  "
            f"({kind}, {len(affected)} rows)"
        )
        for row in affected:
            row[id_at] = correct
        repaired += 1
        changed_rows += len(affected)

    print(
        f"\nRepaired: {repaired} names, {changed_rows} rows"
        f"\nLeft alone - two real archers share the name: {shared}"
        f"\nCould not resolve from the roster: {unresolved}"
    )

    if preview:
        print("\nPreview only - nothing written.")
        return 0
    if not changed_rows:
        print("\nNothing to change.")
        return 0
    if not _confirm(f"\nWrite {changed_rows} corrected rows to {master.name}?"):
        print("Left unchanged.")
        return 0

    backup = master.with_name(master.stem + ".before-idfix.xlsx")
    shutil.copy2(long_path(master), long_path(backup))
    sheet.delete_rows(2, sheet.max_row)
    for row in data:
        sheet.append(row)
    workbook.save(long_path(master))

    print(f"Backed up to {backup.name}")
    print(f"Wrote {len(data)} rows to {master.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="report only")
    parser.add_argument("--master", type=Path, help="path to the master workbook")
    parser.add_argument("--roster", type=Path, help="path to the player profile file")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    master = args.master or settings.paths.master_excel_path
    roster = args.roster or settings.paths.master_excel_path.parent / ROSTER_FILENAME
    return fix(master, roster, preview=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
