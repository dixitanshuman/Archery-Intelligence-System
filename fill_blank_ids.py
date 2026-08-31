"""Fill AAI ids that a document left blank, where the evidence is decisive.

    python fill_blank_ids.py --dry-run    show what would change
    python fill_blank_ids.py              back up, then write

``clean_master.py`` already fills a blank id when the same *name* carries one
elsewhere. This handles what it cannot: a name that maps to several archers, so
the fill has to be told which one - and told per **category**, not per name.

Keying on the name alone would be wrong here. Three different archers named
"Kiran" appear in this corpus - one Female Recurve, two shooting Indian Round -
and one id applied to every "Kiran" row would merge them. Every rule therefore
carries the gender, bow style and age level it applies to, and only rows
matching all four are touched.

Rules live in ``blank_id_fills.csv``, one per line, each with the evidence that
justified it - a bracket in the same document that printed the id, or a roster
narrowed to exactly one archer of that name, gender and bow style. A rule with
no evidence recorded is a guess, and guesses do not belong in a file that
rewrites results.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from config import Settings
from utils.names import name_tokens
from utils.paths import long_path

_RULE = "=" * 74
RULES_FILE = Path(__file__).resolve().parent / "blank_id_fills.csv"


def key(name: str) -> str:
    return " ".join(sorted(name_tokens(name)))


def load_rules() -> dict[tuple, tuple[str, str, str]]:
    """(name key, gender, event, level) -> (aai id, evidence, corrected name).

    ``corrected_name`` is optional and almost always blank. It exists for the
    handful of rows where the extractor put the *identifier* in the Name column
    - "AAI-55.8" is not a name, and the document plainly prints "Aman" beside
    it. Leaving that in place would mean an archer whose name is an id.
    """
    if not RULES_FILE.exists():
        return {}
    out: dict[tuple, tuple[str, str, str]] = {}
    with RULES_FILE.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if not (row.get("player_name") or "").strip():
                continue
            out[(
                key(row["player_name"]),
                (row["gender"] or "").strip().casefold(),
                (row["event_name"] or "").strip().casefold(),
                (row["event_level"] or "").strip().casefold(),
            )] = (
                (row["aai_id"] or "").strip(),
                (row.get("evidence") or "").strip(),
                (row.get("corrected_name") or "").strip(),
            )
    return out


def bracket_ids(settings: Settings) -> dict[tuple, set[str]]:
    """(competition, name key, bow, level, gender) -> the ids the brackets printed.

    A document that prints an archer's id in its own brackets is the best
    evidence there is about who they are - better than any roster lookup, which
    is a guess made from outside the document. This is used to *veto* a rule,
    never to supply one: a fill that contradicts the bracket is refused.
    """
    path = settings.paths.elimination_master_excel_path
    out: dict[tuple, set[str]] = defaultdict(set)
    if not path.exists():
        return out
    workbook = load_workbook(long_path(path), read_only=True, data_only=True)
    try:
        sheet = workbook[settings.excel.elimination_sheet_name]
        rows = sheet.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows, [])]
        index = {name: position for position, name in enumerate(header)}
        for row in rows:
            for id_column, name_column in (("aai-id1", "archer1"), ("aai-id2", "archer2")):
                aai = row[index[id_column]]
                name = row[index[name_column]]
                if not aai or not name:
                    continue
                out[(
                    row[index["Comp_Name"]],
                    key(str(name)),
                    str(row[index["Event Name"]]),
                    str(row[index["Event Level"]]),
                    str(row[index["Gender"]]),
                )].add(str(aai))
    finally:
        workbook.close()
    return out


def contradicted(printed: set[str] | None, proposed: str) -> bool:
    """Whether the brackets name this archer as somebody else.

    Absent bracket evidence is not a contradiction - most competitions print no
    id for most archers, and refusing every fill that lacks one would refuse
    almost all of them. Only a bracket naming a *different* id vetoes.
    """
    return bool(printed) and proposed not in printed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="report only")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    master = settings.paths.master_excel_path
    rules = load_rules()

    print(_RULE)
    print("  FILLING BLANK AAI IDS")
    print(_RULE)
    print(f"  rules loaded : {len(rules)}")
    if not rules:
        print(f"  Nothing in {RULES_FILE.name}.")
        return 0

    workbook = load_workbook(long_path(master))
    sheet = workbook[settings.excel.master_sheet_name]
    header = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
    column = {name: index for index, name in enumerate(header)}

    brackets = bracket_ids(settings)
    changed: list[tuple[str, str, str]] = []
    refused: list[tuple[str, str, str]] = []
    renamed: list[tuple[str, str]] = []
    used: dict[tuple, int] = defaultdict(int)

    for row in sheet.iter_rows(min_row=2):
        values = [cell.value for cell in row]
        if str(values[column["record_type"]] or "").strip() != "Results":
            continue
        if str(values[column["AAI_ID"]] or "").strip():
            continue
        candidate = (
            key(str(values[column["Name"]] or "")),
            str(values[column["Gender"]] or "").strip().casefold(),
            str(values[column["Event Name"]] or "").strip().casefold(),
            str(values[column["Event Level"]] or "").strip().casefold(),
        )
        rule = rules.get(candidate)
        if not rule:
            continue
        aai, evidence, corrected = rule

        # Veto: if this document's own brackets name the archer with a
        # different id, the rule is wrong and the row is left blank. This
        # caught a roster-narrowed guess of AAI-016076 for an archer the
        # Youth Games brackets clearly identified as AAI-9196.
        printed = brackets.get((
            values[column["Comp_Name"]],
            candidate[0],
            str(values[column["Event Name"]] or ""),
            str(values[column["Event Level"]] or ""),
            str(values[column["Gender"]] or ""),
        ))
        if contradicted(printed, aai):
            refused.append(
                (str(values[column["Name"]]), aai, ", ".join(sorted(printed)))
            )
            continue

        row[column["AAI_ID"]].value = aai
        printed_name = str(values[column["Name"]])
        if corrected:
            row[column["Name"]].value = corrected
            renamed.append((printed_name, corrected))
        used[candidate] += 1
        changed.append((printed_name, aai, evidence))

    print(f"  rows filled  : {len(changed)}\n")
    for name, aai, evidence in changed:
        print(f"    {name[:30]:<30} -> {aai:<12} {evidence[:60]}")

    if renamed:
        print(
            f"\n  {len(renamed)} name(s) repaired - "
            "the Name column held an identifier:"
        )
        for was, now in renamed:
            print(f"    {was[:28]:<28} -> {now}")

    if refused:
        print(
            f"\n  {len(refused)} row(s) REFUSED - the document's brackets disagree:"
        )
        for name, wanted, printed in refused:
            print(f"    {name[:28]:<28} rule says {wanted:<12} brackets say {printed}")
        print("    Fix the rule in blank_id_fills.csv; the rows were left blank.")

    unused = [k for k in rules if k not in used]
    if unused:
        print(f"\n  {len(unused)} rule(s) matched nothing (already filled, or the "
              "category changed):")
        for k in unused:
            print(f"    {k[0]} | {k[1]} {k[2]} {k[3]}")

    if not changed:
        print("\n" + _RULE)
        print("  NOTHING TO DO")
        print(_RULE)
        return 0

    if args.dry_run:
        print("\n  Dry run: nothing written.")
        print(_RULE)
        return 0

    backup = master.with_name(master.stem + ".before-blankids.xlsx")
    shutil.copy2(long_path(master), long_path(backup))
    workbook.save(long_path(master))
    print(f"\n  backed up to : {backup.name}")
    print("\n" + _RULE)
    print("  BLANK IDS FILLED")
    print(_RULE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
