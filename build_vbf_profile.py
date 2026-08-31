"""Extract the VBF athletes from the player profile master into their own file.

    python build_vbf_profile.py                 # match, ask about anything unclear
    python build_vbf_profile.py --report        # report only, never prompt, write nothing
    python build_vbf_profile.py --list other.csv

Writes ``Results/Player_Profile_VBF.xlsx`` with exactly the columns of the
profile master, in the same order, carrying only the requested athletes.

The squad list lives in ``vbf_athletes.csv`` so it can be updated without
touching this file::

    player_name,aai_id,note
    Akshita Akshita,AAI-0300,confirmed - four roster entries are named Akshita
    Aman Patil,,

Leave ``aai_id`` blank to have the athlete matched by name. Fill it in to pin a
specific record - which is what happens automatically when you answer a
question, so each athlete is only ever asked about once.

Matching is by :func:`analysis.identity.search_roster`: exact first, then "every
part of the requested name appears in the roster name", then the same allowing
small misspellings. It never guesses between several candidates and never
settles for a near-miss - both stop and ask.
"""

from __future__ import annotations

import argparse
import csv
import sys
from copy import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from analysis.identity import search_roster
from analysis.sources import SourceSpec, read_sheet, resolve_sources
from config import Settings
from core.errors import DocumentExtractionError
from utils.logger import get_logger, setup_logging
from utils.paths import long_path

logger = get_logger("build_vbf_profile")

_RULE = "=" * 74
LIST_FILE = "vbf_athletes.csv"
OUTPUT_FILE = "Player_Profile_VBF.xlsx"

ID_COLUMN = "aai_member_id"
NAME_COLUMN = "player_name"

#: Only the profile master is needed, so the discovery spec is narrowed to it.
PROFILE_SPEC = SourceSpec(
    key="profiles",
    description="Player profile master",
    must_contain=("player", "profile"),
    must_not_contain=("before-", "vbf"),
    required_columns=(ID_COLUMN, NAME_COLUMN),
)


@dataclass(slots=True)
class Request:
    """One athlete asked for, and how the search went."""

    name: str
    aai_id: str = ""
    note: str = ""
    tier: str = ""
    candidates: list[str] = field(default_factory=list)
    resolved: str = ""

    @property
    def status(self) -> str:
        if self.resolved:
            return "matched"
        if len(self.candidates) > 1:
            return "ambiguous"
        return "not found"


def load_requests(path: Path) -> list[Request]:
    """Read the squad list, keeping its order."""
    if not path.is_file():
        raise SystemExit(f"No athlete list at {path}. Expected a CSV with a player_name column.")

    requests: list[Request] = []
    with open(long_path(path), newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("player_name") or "").strip()
            if not name or name.startswith("#"):
                continue
            requests.append(
                Request(
                    name=name,
                    aai_id=(row.get("aai_id") or "").strip(),
                    note=(row.get("note") or "").strip(),
                )
            )
    if not requests:
        raise SystemExit(f"{path.name} lists no athletes.")
    return requests


def save_requests(path: Path, requests: list[Request]) -> None:
    """Write the list back, so answers given once are never asked again."""
    with open(long_path(path), "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["player_name", "aai_id", "note"])
        for request in requests:
            writer.writerow([request.name, request.resolved or request.aai_id, request.note])


def describe(profile: dict[str, Any]) -> str:
    """A one-line description with enough detail to tell two people apart."""
    parts = [
        str(profile.get(NAME_COLUMN) or "").strip(),
        f"({profile.get(ID_COLUMN)})",
    ]
    for column, label in (("dob", ""), ("gender", ""), ("state_association", "")):
        value = str(profile.get(column) or "").strip()
        if value:
            parts.append(f"{label}{value}")
    category = str(profile.get("playing_category") or "").strip()
    if category:
        parts.append(category)
    return "  ".join(parts)


def ask_for_id(request: Request, profiles: dict[str, dict], interactive: bool) -> str:
    """Show the problem and take an AAI id, or return '' when not answered."""
    print()
    if request.candidates:
        print("Unable to uniquely identify athlete:")
        print()
        print(f"Name: {request.name}")
        print()
        print("Possible matches found:")
        print()
        for index, key in enumerate(request.candidates, start=1):
            print(f"  {index}. {describe(profiles[key])}")
    else:
        print("No matching athlete found:")
        print()
        print(f"Name: {request.name}")
        print()
        print("  Nothing on the roster matches that name closely enough to be safe.")

    print()
    if not interactive:
        print("  Re-run without --report to answer, or add the id to the list file.")
        return ""

    print("Please provide the correct AAI ID (or press Enter to skip):")
    try:
        answer = input("  AAI ID> ").strip()
    except EOFError:
        return ""

    if not answer:
        return ""
    if not answer.upper().startswith("AAI-"):
        answer = f"AAI-{answer.lstrip('-')}"
    if answer not in profiles:
        print(f"  {answer} is not in the profile master. Ignoring it.")
        return ""
    print(f"  Using {describe(profiles[answer])}")
    return answer


def match(requests: list[Request], profiles: dict[str, dict], interactive: bool) -> None:
    """Resolve every request to a profile id, asking where necessary."""
    roster = {key: str(row.get(NAME_COLUMN) or "") for key, row in profiles.items()}

    for request in requests:
        if request.aai_id:
            if request.aai_id in profiles:
                request.resolved = request.aai_id
                request.tier = "pinned"
                continue
            print(f"\n  {request.name}: pinned id {request.aai_id} is not in the profile master.")
            request.aai_id = ""

        request.tier, request.candidates = search_roster(request.name, roster)
        if len(request.candidates) == 1:
            request.resolved = request.candidates[0]
            continue

        answer = ask_for_id(request, profiles, interactive)
        if answer:
            request.resolved = answer
            request.tier = "answered"
            request.note = request.note or "resolved by operator"


def write_output(
    source_path: Path, sheet_name: str, columns: list[str], rows: list[dict], target: Path
) -> Path:
    """Write the subset, mirroring the master's columns, widths and header style."""
    source = load_workbook(long_path(source_path))
    source_sheet = source[sheet_name]

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = source_sheet.title

    for index, name in enumerate(columns, start=1):
        origin = source_sheet.cell(row=1, column=index)
        cell = sheet.cell(row=1, column=index, value=name)
        # copy.copy rather than the style objects' own .copy(), which openpyxl
        # deprecated; styles are shared objects and must not be aliased.
        cell.font = copy(origin.font)
        cell.fill = copy(origin.fill)
        cell.alignment = copy(origin.alignment)
        cell.border = copy(origin.border)
        cell.number_format = origin.number_format

    for row_index, record in enumerate(rows, start=2):
        for column_index, name in enumerate(columns, start=1):
            cell = sheet.cell(row=row_index, column=column_index, value=record.get(name))
            cell.number_format = source_sheet.cell(row=2, column=column_index).number_format

    # Iterate the widths the master actually defines. Indexing
    # ``column_dimensions`` creates an entry on access, which would give
    # undefined columns a default width the original never had.
    for letter, dimension in source_sheet.column_dimensions.items():
        if dimension.width:
            sheet.column_dimensions[letter].width = dimension.width

    source.close()
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(long_path(target))
    return target


def report(requests: list[Request], written: int) -> None:
    print(f"\n{_RULE}")
    print("SUMMARY")
    print(_RULE)
    matched = [r for r in requests if r.status == "matched"]
    ambiguous = [r for r in requests if r.status == "ambiguous"]
    missing = [r for r in requests if r.status == "not found"]

    print(f"  athletes requested   : {len(requests)}")
    print(f"  successfully matched : {len(matched)}")
    print(f"  ambiguous matches    : {len(ambiguous)}")
    print(f"  athletes not found   : {len(missing)}")
    print(f"  records written      : {written}")

    if ambiguous:
        print("\n  ambiguous:")
        for request in ambiguous:
            print(f"    {request.name:26} {len(request.candidates)} candidates")
    if missing:
        print("\n  not found:")
        for request in missing:
            print(f"    {request.name}")
    print(_RULE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--list", dest="list_file", help=f"athlete list CSV (default {LIST_FILE})")
    parser.add_argument("--output", help=f"output filename (default {OUTPUT_FILE})")
    parser.add_argument(
        "--report", action="store_true", help="report only; never prompt, never write"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    settings.paths.ensure_directories()
    setup_logging(settings.logging, settings.paths, verbose=args.verbose)

    root = settings.paths.project_root
    results = settings.paths.master_excel_path.parent
    list_path = Path(args.list_file) if args.list_file else root / LIST_FILE

    try:
        source = resolve_sources((results, root), (PROFILE_SPEC,))["profiles"]
    except DocumentExtractionError as exc:
        print(f"\n{exc}\n")
        return 2

    print(f"\nProfile master : {source.path.name} [{source.sheet}]")
    print(f"Athlete list   : {list_path.name}")

    records = read_sheet(source)
    columns = list(source.columns)
    profiles: dict[str, dict] = {}
    for row in records:
        key = str(row.get(ID_COLUMN) or "").strip()
        if key:
            profiles.setdefault(key, row)
    print(f"Roster         : {len(profiles):,} athletes, {len(columns)} columns")

    requests = load_requests(list_path)
    match(requests, profiles, interactive=not args.report)

    resolved = [r for r in requests if r.resolved]
    if not args.report and any(r.tier == "answered" for r in requests):
        save_requests(list_path, requests)
        print(f"\n  Answers saved to {list_path.name}")

    print(f"\n{_RULE}")
    print("MATCHES")
    print(_RULE)
    for request in requests:
        if request.resolved:
            print(f"  {request.name:26} [{request.tier:24}] {describe(profiles[request.resolved])}")

    # Keep the squad list's order, and never write the same athlete twice.
    rows: list[dict] = []
    seen: set[str] = set()
    for request in resolved:
        if request.resolved in seen:
            print(f"\n  NOTE {request.name} resolves to an athlete already included; kept once.")
            continue
        seen.add(request.resolved)
        rows.append(profiles[request.resolved])

    unresolved = [r for r in requests if not r.resolved]
    if unresolved:
        report(requests, written=0)
        print(
            f"\n{len(unresolved)} athlete(s) unresolved, so {OUTPUT_FILE} was not written.\n"
            f"Add their AAI ids to {list_path.name}, or re-run without --report to answer.\n"
        )
        return 1

    if args.report:
        report(requests, written=0)
        print("\nReport only: nothing written.\n")
        return 0

    target = results / (args.output or OUTPUT_FILE)
    try:
        written_path = write_output(source.path, source.sheet, columns, rows, target)
    except PermissionError:
        print(f"\n  LOCKED {target.name} - close it in Excel and re-run.\n")
        return 2

    report(requests, written=len(rows))
    print(f"\n  {written_path}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
