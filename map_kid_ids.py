"""Map Khelo India KID codes to AAI ids.

    python map_kid_ids.py                 build or refresh Results/kid_id_map.xlsx
    python map_kid_ids.py --apply         also fill AAI_ID in the master from it
    python map_kid_ids.py --list          show the map, change nothing

Khelo India documents number their archers with a code like ``ARAA250F07`` and
print no AAI number anywhere. Until now those rows reached the master with an
empty ``AAI_ID`` and were filled by matching on **name** - which is how one
archer's results were once filed under another's id. This builds the join on an
identifier instead.

**The code checks itself, which is what makes the match trustworthy.** A KID is
``ARAA<serial><M|F><YY>``: the letter is the archer's gender and the last two
digits their birth year. Measured across the two Khelo India documents in this
corpus, the letter agrees with the roster on 119 of 119 archers and the year with
the printed date of birth on 146 of 150. So a name match is only accepted when
the roster's gender matches the letter *and* the roster's birth year matches the
digits - three independent agreements, not one.

A KID that cannot be resolved that way is written to the map with an empty
``aai_id`` and the reason, for an operator to fill in by hand. Nothing is
guessed: this file is read on every run, exactly like ``id_corrections.csv``.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook, load_workbook

from config import Settings
from utils.names import name_tokens
from utils.paths import long_path

_RULE = "=" * 78

#: ``ARAA250F07`` -> serial 250, gender F, birth year 07.
KID_SHAPE = re.compile(r"^[A-Z]{3,5}(\d{2,4})([MF])(\d{2})$")

MAP_SHEET = "KID Map"
COLUMNS = (
    "kid",
    "name_in_document",
    "gender_from_kid",
    "birth_year_from_kid",
    "aai_id",
    "roster_name",
    "evidence",
)


def key(name: str) -> str:
    return " ".join(sorted(name_tokens(name)))


@dataclass(slots=True)
class Candidate:
    aai_id: str
    name: str
    gender: str
    birth_year: int | None


def decode(kid: str) -> tuple[str, int] | None:
    """``("Female", 2007)`` for ``ARAA250F07``, or ``None`` if it is not a KID."""
    match = KID_SHAPE.match(kid.strip().upper())
    if not match:
        return None
    gender = "Female" if match.group(2) == "F" else "Male"
    two = int(match.group(3))
    # Archers in this corpus are born 1985-2015; a two-digit year above 30 can
    # only be the twentieth century.
    year = 2000 + two if two <= 30 else 1900 + two
    return gender, year


def birth_year(value: object) -> int | None:
    """The year out of a roster date of birth.

    The column holds ISO *strings* (``'2005-08-04'``) rather than real dates, so
    reading ``.year`` off it silently returns nothing - which made every archer
    look undated and resolved not one KID.
    """
    if value is None:
        return None
    year = getattr(value, "year", None)
    if isinstance(year, int):
        return year
    match = re.search(r"\b(19|20)\d{2}\b", str(value))
    return int(match.group(0)) if match else None


def read_roster(path: Path) -> dict[str, list[Candidate]]:
    """Roster archers grouped by name key."""
    out: dict[str, list[Candidate]] = defaultdict(list)
    if not path.exists():
        return out
    workbook = load_workbook(long_path(path), read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows, ())]
        index = {name: position for position, name in enumerate(header)}
        for row in rows:
            name = row[index["player_name"]]
            if not name:
                continue
            dob = row[index["dob"]]
            out[key(str(name))].append(
                Candidate(
                    aai_id=str(row[index["aai_member_id"]] or "").strip(),
                    name=str(name).strip(),
                    gender=str(row[index["gender"]] or "").strip(),
                    birth_year=birth_year(dob),
                )
            )
    finally:
        workbook.close()
    return out


def read_kids(master: Path, sheet_name: str) -> dict[str, str]:
    """``{kid: name as the document printed it}`` from the master."""
    found: dict[str, str] = {}
    workbook = load_workbook(long_path(master), read_only=True, data_only=True)
    try:
        sheet = workbook[sheet_name]
        rows = sheet.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows, ())]
        if "KID" not in header:
            return found
        index = {name: position for position, name in enumerate(header)}
        for row in rows:
            if str(row[index["record_type"]] or "").strip() != "Results":
                continue
            kid = str(row[index["KID"]] or "").strip().upper()
            if kid:
                found.setdefault(kid, str(row[index["Name"]] or "").strip())
    finally:
        workbook.close()
    return found


def resolve(
    kid: str, printed_name: str, roster: dict[str, list[Candidate]]
) -> tuple[str, str, str]:
    """``(aai_id, roster_name, evidence)``; the id is empty when unresolved."""
    decoded = decode(kid)
    if decoded is None:
        return "", "", f"{kid} is not shaped like a KID"
    gender, year = decoded

    candidates = roster.get(key(printed_name), [])
    if not candidates:
        return "", "", "no archer of this name in the roster"

    agreeing = [
        c
        for c in candidates
        if c.gender.casefold() == gender.casefold() and c.birth_year == year
    ]
    if len(agreeing) == 1:
        one = agreeing[0]
        return (
            one.aai_id,
            one.name,
            f"name, gender ({gender}) and birth year ({year}) all agree",
        )
    if len(agreeing) > 1:
        return "", "", f"{len(agreeing)} archers match name, gender and birth year"

    # Fall back to reporting *why* nothing agreed, which is the useful part.
    by_gender = [c for c in candidates if c.gender.casefold() == gender.casefold()]
    if not by_gender:
        return "", "", f"roster has this name but not as {gender}"
    years = sorted({c.birth_year for c in by_gender if c.birth_year})
    return "", "", f"KID says born {year}; roster says {years or 'no date'}"


def load_existing(path: Path) -> dict[str, dict[str, str]]:
    """Rows already in the map, so an operator's hand-filled id is never lost."""
    if not path.exists():
        return {}
    workbook = load_workbook(long_path(path), read_only=True, data_only=True)
    try:
        sheet = workbook[MAP_SHEET] if MAP_SHEET in workbook.sheetnames else workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows, ())]
        index = {name: position for position, name in enumerate(header)}
        out: dict[str, dict[str, str]] = {}
        for row in rows:
            kid = str(row[index["kid"]] or "").strip().upper() if "kid" in index else ""
            if kid:
                out[kid] = {
                    column: str(row[index[column]] or "").strip()
                    for column in COLUMNS
                    if column in index
                }
        return out
    finally:
        workbook.close()


def write_map(path: Path, rows: list[dict[str, str]]) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = MAP_SHEET
    sheet.append(list(COLUMNS))
    for row in sorted(rows, key=lambda r: r["kid"]):
        sheet.append([row.get(column, "") for column in COLUMNS])
    sheet.freeze_panes = "A2"
    workbook.save(long_path(path))


def apply_to_master(master: Path, sheet_name: str, mapping: dict[str, str]) -> int:
    """Fill a blank ``AAI_ID`` from the KID map. Returns how many rows changed."""
    workbook = load_workbook(long_path(master))
    sheet = workbook[sheet_name]
    header = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
    if "KID" not in header or "AAI_ID" not in header:
        return 0
    kid_at = header.index("KID")
    aai_at = header.index("AAI_ID")

    changed = 0
    for row in sheet.iter_rows(min_row=2):
        if str(row[header.index("record_type")].value or "").strip() != "Results":
            continue
        if str(row[aai_at].value or "").strip():
            continue  # never overwrite an id already there
        kid = str(row[kid_at].value or "").strip().upper()
        resolved = mapping.get(kid)
        if kid and resolved:
            row[aai_at].value = resolved
            changed += 1

    if changed:
        backup = master.with_name(master.stem + ".before-kidmap.xlsx")
        shutil.copy2(long_path(master), long_path(backup))
        workbook.save(long_path(master))
        print(f"  backed up to  : {backup.name}")
    workbook.close()
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--apply", action="store_true", help="fill blank AAI_ID in the master too"
    )
    parser.add_argument("--list", action="store_true", help="show the map, write nothing")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    master = settings.paths.master_excel_path
    map_path = master.parent / "kid_id_map.xlsx"

    kids = read_kids(master, settings.excel.master_sheet_name)
    if not kids:
        print(
            "No KID codes in the master. Re-extract the Khelo India documents "
            "so the KID column is populated, then run this again.",
            file=sys.stderr,
        )
        return 2

    roster = read_roster(settings.paths.player_profile_path)
    existing = load_existing(map_path)

    rows: list[dict[str, str]] = []
    resolved = kept = unresolved = 0
    for kid, printed in sorted(kids.items()):
        decoded = decode(kid)
        was = existing.get(kid, {})
        # An id an operator typed in by hand always wins over anything derived.
        if was.get("aai_id") and "by hand" in was.get("evidence", ""):
            rows.append({**was, "kid": kid, "name_in_document": printed})
            kept += 1
            continue

        aai_id, roster_name, evidence = resolve(kid, printed, roster)
        if aai_id:
            resolved += 1
        else:
            unresolved += 1
        rows.append(
            {
                "kid": kid,
                "name_in_document": printed,
                "gender_from_kid": decoded[0] if decoded else "",
                "birth_year_from_kid": str(decoded[1]) if decoded else "",
                "aai_id": aai_id,
                "roster_name": roster_name,
                "evidence": evidence,
            }
        )

    print(_RULE)
    print("  KID -> AAI ID MAP")
    print(_RULE)
    print(f"  KID codes in the master : {len(kids)}")
    print(f"  resolved on three agreements : {resolved}")
    if kept:
        print(f"  kept from a hand-filled entry: {kept}")
    print(f"  unresolved                   : {unresolved}")

    if args.list:
        for row in sorted(rows, key=lambda r: (not r["aai_id"], r["kid"])):
            mark = row["aai_id"] or "-"
            print(f"    {row['kid']:<13} {mark:<12} {row['name_in_document'][:30]:<30} "
                  f"{row['evidence'][:40]}")
        print(_RULE)
        return 0

    write_map(map_path, rows)
    print(f"\n  written to    : {map_path.name}")

    if unresolved:
        print(f"\n  {unresolved} KID(s) need an id filled in by hand. Open the map, put")
        print("  the AAI id in the 'aai_id' column and write 'by hand' in 'evidence',")
        print("  and it will be kept on every later run.")
        for row in rows:
            if not row["aai_id"]:
                print(f"    {row['kid']:<13} {row['name_in_document'][:34]:<34} "
                      f"{row['evidence'][:36]}")

    if args.apply:
        mapping = {r["kid"]: r["aai_id"] for r in rows if r["aai_id"]}
        changed = apply_to_master(master, settings.excel.master_sheet_name, mapping)
        print(f"\n  master rows filled from the map: {changed}")

    print("\n" + _RULE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
