"""Clean the master workbook after extraction.

Two passes over ``Results/Master_Results.xlsx``:

1. **Drop header rows that were read as athletes.** A few tables put the
   shooting distance where the scores go, so the row survives extraction with a
   name containing "Total" and scores of 70, 60 or 50 - the distances, not
   results.

2. **Fill in missing AAI ids by name.** Some documents identify athletes only by
   name, or by a KID code, leaving ``AAI_ID`` blank. Where the same athlete
   appears elsewhere *with* an id, that id is copied across. A name shared by
   several archers is never guessed at.

3. **Offer the rest for identification.** Names still without an id are listed
   and numbered so you can supply any you recognise.

4. **Ask what to do with the remainder.** Deleting the rows that still have no
   id is offered, not assumed.

Run it:

    python clean_master.py              # walks through the steps, asking as it goes
    python clean_master.py --dry-run    # report only, ask nothing, write nothing

It asks before deleting rows that still have no id, and again before writing.
The workbook is backed up first, and a name that maps to more than one AAI id is
reported rather than guessed at.
"""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from config import Settings
from utils.names import name_tokens
from utils.paths import long_path, path_exists

#: Values that are shooting distances rather than scores.
DISTANCE_VALUES = frozenset({50, 60, 70})

#: A name containing this word alongside distance-like scores is a table header.
_HEADER_WORD = re.compile(r"\btotals?\b", re.IGNORECASE)

_PUNCTUATION = re.compile(r"[^a-z0-9 ]+")
_WHITESPACE = re.compile(r"\s+")


def normalise_name(name: object) -> str:
    """Reduce a name to a comparable form.

    Case, punctuation and spacing vary between tables for the same athlete
    ("BHAJAN KAUR", "Bhajan  Kaur", "Bhajan-Kaur"), so all three are stripped
    before matching.
    """
    text = str(name or "").strip().lower()
    text = _PUNCTUATION.sub(" ", text)
    return _WHITESPACE.sub(" ", text).strip()


def is_header_row(name: object, score_1: object, score_2: object) -> bool:
    """Whether a row is a mis-read table header rather than an athlete.

    Requires both signals - the word "Total" in the name *and* distance-like
    scores - so an archer whose name happens to contain the word, or a genuine
    low score, is not discarded.
    """
    if not _HEADER_WORD.search(str(name or "")):
        return False
    return _as_int(score_1) in DISTANCE_VALUES or _as_int(score_2) in DISTANCE_VALUES


#: A registration code printed at the start of a name: an AAI number, or a
#: Khelo India KID code such as "ARAA429M05".
_LEADING_ID = re.compile(r"^\s*(?:AAI\s*-\s*\d{3,7}|[A-Z]{3,5}\d{2,4}[MF]\d{2})\s*", re.I)


def _strip_leading_id(name: str) -> str:
    """Remove a registration code from the front of a name.

    ``ARAA429M05Harshit Kumar`` becomes ``Harshit Kumar``. Returns the name
    unchanged when nothing is left over, so a cell holding only a code is not
    silently blanked.
    """
    stripped = _LEADING_ID.sub("", name).strip()
    return stripped if any(char.isalpha() for char in stripped) else name


def _as_int(value: object) -> int | None:
    try:
        return int(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


_ID_ENTRY = re.compile(r"(\d+)\s*[=:\s]\s*(AAI[-\s]?\d{3,7})", re.IGNORECASE)


def _ask_for_ids(
    names: list[str],
    display: dict[str, str],
    counts: dict[str, int],
    candidates: dict[str, set[str]],
) -> dict[str, str]:
    """Walk the unidentified names one at a time, asking for an id.

    Type the digits only - ``AAI-`` is added for you. Enter skips a name, and
    ``q`` stops asking and skips everything remaining.
    """
    print(
        f"\n   {len(names)} names have no AAI id. For each one, type the number "
        "only\n   (the AAI- prefix is added). Press Enter to skip, or q to stop "
        "asking."
    )

    supplied: dict[str, str] = {}
    for position, name in enumerate(names, start=1):
        hint = ""
        if name in candidates:
            hint = f"  [seen as {', '.join(sorted(candidates[name]))}]"
        label = display.get(name, name)[:38]
        print(f"\n   {position}/{len(names)}  {label}  ({counts[name]} rows){hint}")

        try:
            reply = input("      AAI- ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if reply.lower() in {"q", "quit", "stop"}:
            print("      Stopping; the rest are left unidentified.")
            break
        if not reply:
            continue

        digits = re.sub(r"\D", "", reply)
        if not digits:
            print("      Not a number; skipped.")
            continue

        supplied[name] = f"AAI-{digits}"
        print(f"      -> AAI-{digits}")

    return supplied


def _confirm(question: str) -> bool:
    """Ask a yes/no question. Anything but a clear yes means no."""
    while True:
        try:
            reply = input(f"{question} [yes/no]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return False
        if reply in {"y", "yes"}:
            return True
        if reply in {"n", "no", ""}:
            return False
        print("   Please answer yes or no.")


def clean(master: Path, *, preview: bool) -> int:
    """Clean *master* in place. Returns a process exit code."""
    if not path_exists(master):
        print(f"No master workbook at {master}")
        return 1

    workbook = load_workbook(long_path(master))
    sheet = workbook["Master"] if "Master" in workbook.sheetnames else workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if len(rows) < 2:
        print("Master workbook has no data rows.")
        return 0

    header = list(rows[0])
    try:
        column = {name: header.index(name) for name in ("AAI_ID", "Name", "Score 1", "Score 2")}
    except ValueError as exc:
        print(f"Master workbook is missing an expected column: {exc}")
        return 1

    data = [list(r) for r in rows[1:]]
    print(f"{len(data)} data rows in {master.name}\n")

    # --- pass 1: drop mis-read header rows and names that are not people ---
    # ``excluded_names.csv`` records the state and club headings that a few
    # tables print where an archer belongs - "Delhi", "Rajasthan", "RSPB". They
    # were being deleted by hand and coming straight back on the next
    # re-extraction, because the file was read only by the database loader and
    # the rating engine, never by the tool that cleans the master.
    excluded = load_excluded_names()
    dropped = [
        row
        for row in data
        if is_header_row(row[column["Name"]], row[column["Score 1"]], row[column["Score 2"]])
        or " ".join(name_tokens(str(row[column["Name"]] or ""))) in excluded
    ]
    kept = [row for row in data if row not in dropped] if dropped else data
    if dropped:
        print(f"1. Header rows to delete: {len(dropped)}")
        for row in dropped[:10]:
            print(
                f"     {str(row[column['Name']])[:38]:40s} "
                f"{row[column['Score 1']]}+{row[column['Score 2']]}"
            )
        if len(dropped) > 10:
            print(f"     ... and {len(dropped) - 10} more")
    else:
        print("1. Header rows to delete: none")

    # --- pass 1b: strip registration codes glued to the front of a name ---
    # Some tables print the code hard against the name ("ARAA429M05Harshit
    # Kumar"), and the whole run-together string ends up in the Name column.
    # Stripping it here also lets the name match its properly-read twin in
    # pass 2, so the AAI id can be recovered.
    renamed = 0
    for row in kept:
        original = str(row[column["Name"]] or "")
        cleaned = _strip_leading_id(original)
        if cleaned and cleaned != original:
            row[column["Name"]] = cleaned
            renamed += 1
    print(f"\n1b. Names with a registration code stripped off the front: {renamed}")

    # --- pass 2: fill missing AAI ids from matching names -----------------
    by_name: dict[str, set[str]] = defaultdict(set)
    for row in kept:
        aai = str(row[column["AAI_ID"]] or "").strip()
        if aai:
            by_name[normalise_name(row[column["Name"]])].add(aai)

    filled = ambiguous = unmatched = 0
    ambiguous_names: dict[str, set[str]] = {}
    unmatched_names: set[str] = set()

    for row in kept:
        if str(row[column["AAI_ID"]] or "").strip():
            continue
        name = normalise_name(row[column["Name"]])
        candidates = by_name.get(name, set())

        if len(candidates) == 1:
            row[column["AAI_ID"]] = next(iter(candidates))
            filled += 1
        elif len(candidates) > 1:
            ambiguous += 1
            ambiguous_names[name] = candidates
        else:
            unmatched += 1
            if name:
                unmatched_names.add(name)

    print(f"\n2. Missing AAI ids filled from a matching name: {filled}")
    if ambiguous:
        print(f"   Not filled - name maps to several ids ({ambiguous} rows):")
        for name, ids in list(ambiguous_names.items())[:8]:
            print(f"     {name[:36]:38s} -> {sorted(ids)}")
    if unmatched:
        print(f"   Not filled - no matching name anywhere ({unmatched} rows,"
              f" {len(unmatched_names)} distinct names)")

    # --- pass 3: offer the rest for manual identification -----------------
    blank_rows = [row for row in kept if not str(row[column["AAI_ID"]] or "").strip()]
    by_blank_name: dict[str, list[list]] = defaultdict(list)
    for row in blank_rows:
        by_blank_name[normalise_name(row[column["Name"]])].append(row)

    names = sorted(by_blank_name)
    display = {n: str(by_blank_name[n][0][column["Name"]]) for n in names}
    counts = {n: len(by_blank_name[n]) for n in names}
    print(f"\n3. Still without an AAI id: {len(blank_rows)} rows, {len(names)} names")

    if preview:
        for number, name in enumerate(names, start=1):
            hint = ambiguous_names.get(name)
            suffix = f"   candidates: {', '.join(sorted(hint))}" if hint else ""
            print(f"   {number:3d}. {display[name][:34]:36s} ({counts[name]:2d} rows){suffix}")
        supplied: dict[str, str] = {}
    else:
        supplied = _ask_for_ids(names, display, counts, ambiguous_names)

    manual = 0
    for name, aai in supplied.items():
        for row in by_blank_name[name]:
            row[column["AAI_ID"]] = aai
            manual += 1
    if manual:
        print(f"\n   Filled from your input: {manual} rows across {len(supplied)} names")

    # --- pass 4: what to do with whatever still has no id -----------------
    still_blank = [row for row in kept if not str(row[column["AAI_ID"]] or "").strip()]
    delete_blank = False
    if still_blank and not preview:
        delete_blank = _confirm(
            f"\n4. {len(still_blank)} rows still have no AAI id. Delete them?"
        )
    if delete_blank:
        kept = [row for row in kept if str(row[column["AAI_ID"]] or "").strip()]
        print(f"   Deleting {len(still_blank)} rows.")
    elif still_blank:
        print(f"   Keeping {len(still_blank)} rows with a blank AAI id.")

    removed = len(dropped) + (len(still_blank) if delete_blank else 0)
    print(f"\nResult: {len(data)} rows in, {len(kept)} rows out "
          f"({removed} deleted, {filled + manual} ids filled)")

    if preview:
        print("\nPreview only - nothing written.")
        return 0

    if not (dropped or filled or manual or delete_blank):
        print("\nNothing to change.")
        return 0

    if not _confirm(f"\nWrite {len(kept)} rows to {master.name}?"):
        print("Left unchanged.")
        return 0

    backup = master.with_name(master.stem + ".before-clean.xlsx")
    shutil.copy2(long_path(master), long_path(backup))

    # Rewritten wholesale rather than deleted in place: deleting individual
    # rows from openpyxl while iterating is error-prone, and the row count here
    # is small enough that rebuilding is simpler and safer.
    sheet.delete_rows(2, sheet.max_row)
    for row in kept:
        sheet.append(row)
    workbook.save(long_path(master))

    print(f"\nBacked up to {backup.name}")
    print(f"Wrote {len(kept)} rows to {master.name}")
    return 0


def load_excluded_names() -> set[str]:
    """Name values that are not people, from ``excluded_names.csv``.

    One definition, shared with the database loader and the rating engine, so a
    heading excluded in one place is excluded everywhere.
    """
    path = Path(__file__).resolve().parent / "excluded_names.csv"
    if not path.exists():
        return set()
    out: set[str] = set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)  # the header row is a column name, not a rule
        for row in reader:
            if row and row[0].strip() and not row[0].startswith("#"):
                out.add(" ".join(name_tokens(row[0])))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would change and ask nothing",
    )
    parser.add_argument("--master", type=Path, help="path to the master workbook")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    return clean(args.master or settings.paths.master_excel_path, preview=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
