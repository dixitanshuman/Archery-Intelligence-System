"""Identify blank-id archers by name **and** date of birth.

    python match_by_dob.py              propose matches, write nothing
    python match_by_dob.py --write      append the confident ones to blank_id_fills.csv

Some documents print no identifier at all. The 38th National Games lists
``T.NO. NAME DOB STATE/UT`` and nothing else, so 32 of its rows reach the master
with an empty ``AAI_ID``.

Name alone cannot settle those - it is what put one archer's results under
another's id earlier in this project. But these documents print a **date of
birth**, and the roster holds one too, so the pair identifies an archer far more
tightly than either half: "Kiran" matches five archers, "Kiran born 2006-11-07"
matches one.

Only an exact date match counts, and only when it leaves exactly one archer of
that name. A year-only agreement is reported but never written, because two
archers of the same name born in the same year is precisely the case this is
supposed to be careful about.

Proposals are appended to ``blank_id_fills.csv``, which ``fill_blank_ids.py``
applies - so the bracket veto still runs over them, and nothing here writes to
the master directly.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from openpyxl import load_workbook

from config import Settings
from utils.names import name_tokens
from utils.paths import long_path

_RULE = "=" * 78

#: ``26.06.1989``, ``26-06-1989`` or ``26/06/1989`` sitting in a results row.
_DOB = re.compile(r"\b(\d{2})[./-](\d{2})[./-]((?:19|20)\d{2})\b")

#: The archer's name is what stands between the row's leading target number and
#: the date of birth. Kept deliberately loose - initials, dots and mixed case all
#: occur - and bounded so a whole line cannot be swallowed as a name.
_ROW = re.compile(
    r"^\s*\d{1,3}[A-Z]?\s+([A-Za-z][A-Za-z.\s]{2,44}?)\s*(\d{2}[./-]\d{2}[./-](?:19|20)\d{2})"
)


def key(name: str) -> str:
    return " ".join(sorted(name_tokens(name)))


@dataclass(frozen=True, slots=True)
class Archer:
    aai_id: str
    name: str
    gender: str
    dob: str


def iso(day: str, month: str, year: str) -> str:
    return f"{year}-{month}-{day}"


def read_roster(path: Path) -> dict[str, list[Archer]]:
    out: dict[str, list[Archer]] = defaultdict(list)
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
            text = dob.isoformat() if hasattr(dob, "isoformat") else str(dob or "")
            out[key(str(name))].append(
                Archer(
                    aai_id=str(row[index["aai_member_id"]] or "").strip(),
                    name=str(name).strip(),
                    gender=str(row[index["gender"]] or "").strip(),
                    dob=text[:10],
                )
            )
    finally:
        workbook.close()
    return out


def blank_rows(master: Path, sheet_name: str) -> dict[str, list[dict]]:
    """Blank-id result rows, grouped by the document they came from."""
    out: dict[str, list[dict]] = defaultdict(list)
    workbook = load_workbook(long_path(master), read_only=True, data_only=True)
    try:
        sheet = workbook[sheet_name]
        rows = sheet.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows, ())]
        index = {name: position for position, name in enumerate(header)}
        for row in rows:
            if str(row[index["record_type"]] or "").strip() != "Results":
                continue
            if str(row[index["AAI_ID"]] or "").strip():
                continue
            out[str(row[index["source_file"]] or "")].append(
                {
                    "name": str(row[index["Name"]] or "").strip(),
                    "gender": str(row[index["Gender"]] or "").strip(),
                    "event": str(row[index["Event Name"]] or "").strip(),
                    "level": str(row[index["Event Level"]] or "").strip(),
                }
            )
    finally:
        workbook.close()
    return out


def dates_in(pdf_path: Path) -> dict[str, set[str]]:
    """``{name key: {iso dob}}`` for every results row the document prints."""
    found: dict[str, set[str]] = defaultdict(set)
    with pdfplumber.open(long_path(pdf_path)) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").splitlines():
                line = " ".join(line.split())
                match = _ROW.match(line)
                if not match:
                    continue
                name, raw = match.group(1).strip(), match.group(2)
                parts = _DOB.search(raw)
                if name and parts:
                    found[key(name)].add(iso(*parts.groups()))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--write", action="store_true", help="append confident matches to blank_id_fills.csv"
    )
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    roster = read_roster(settings.paths.player_profile_path)
    pending = blank_rows(settings.paths.master_excel_path, settings.excel.master_sheet_name)

    print(_RULE)
    print("  MATCHING BLANK IDS ON NAME + DATE OF BIRTH")
    print(_RULE)

    proposals: list[list[str]] = []
    weak = 0
    for source, rows in sorted(pending.items()):
        pdf_path = settings.paths.complete_dir / source
        if not pdf_path.exists():
            continue
        printed = dates_in(pdf_path)
        if not printed:
            print(f"  {source[:60]:<60} prints no dates of birth")
            continue

        matched: list[str] = []
        for row in rows:
            name_key = key(row["name"])
            dates = printed.get(name_key)
            candidates = roster.get(name_key, [])
            if not dates or not candidates:
                continue

            exact = [c for c in candidates if c.dob in dates]
            if len(exact) == 1:
                one = exact[0]
                matched.append(f"{row['name'][:26]:<26} {one.dob}  -> {one.aai_id}")
                proposals.append(
                    [
                        row["name"], row["gender"], row["event"], row["level"], one.aai_id,
                        f"name and date of birth {one.dob} both match; sole archer of "
                        f"that name born that day",
                    ]
                )
            elif exact:
                weak += 1

        print(f"  {source[:60]:<60} {len(matched)} of {len(rows)} matched")
        for line in matched:
            print(f"      {line}")

    # One rule per category, not one per row.
    unique: dict[tuple, list[str]] = {}
    for row in proposals:
        unique.setdefault((key(row[0]), row[1], row[2], row[3]), row)

    print(f"\n  distinct rule(s) proposed : {len(unique)}")
    if weak:
        print(f"  rejected, same name and date : {weak}")

    if not unique:
        print(_RULE)
        return 0

    if not args.write:
        print("\n  Nothing written. Re-run with --write to append these to")
        print("  blank_id_fills.csv, then run fill_blank_ids.py.")
        print(_RULE)
        return 0

    target = Path(__file__).resolve().parent / "blank_id_fills.csv"
    existing = target.read_text(encoding="utf-8-sig").rstrip().splitlines()
    seen = {
        (key(line.split(",")[0]), *line.split(",")[1:4])
        for line in existing[1:]
        if line.count(",") >= 4
    }
    added = 0
    with target.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        for signature, row in unique.items():
            if signature in seen:
                continue
            writer.writerow(row)
            added += 1
    print(f"\n  appended {added} rule(s) to {target.name}")
    print("  Now run: python fill_blank_ids.py")
    print(_RULE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
