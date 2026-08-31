"""Give each of two archers sharing one AAI number a number of their own.

The loader reports ``shared_aai_id`` when a number arrives under two names it
cannot reconcile, and splits them into two athletes rather than merging two
people. That keeps both archers' results, but it leaves the second one with no
identifier at all, so nothing joins to them: not the roster, not a later
document, not the next load.

The operator's decision, recorded in ``Logs/shared_id_decisions.txt``, is to
suffix both: the archer the number is filed under on the roster becomes
``AAI-3707a`` and the other ``AAI-3707b``. Both halves are suffixed rather than
only the second, so a reader can see at a glance that neither is the number as
the source printed it. One of them really does hold the bare number; which one
is not knowable from this corpus, and a suffix says so where a bare id would
quietly claim otherwise.

**As of 2026-08-21 this script has nothing to do, and that is the correct
outcome.** All thirty-nine turned out to be defects rather than genuinely shared
numbers: eleven were one document losing a digit (``fix_truncated_ids.py``),
three were a scan damaging a name past the point ``same_person`` could recognise
it (``confirmed_aliases.csv`` and ``fill_missing_athlete_ids.py``), and the
remaining twenty-five were one document printing the wrong number against an
archer who already held one of their own (``fix_misprinted_ids.py``). Run all of
those first.

It is kept because the case it handles is real and will recur, and because it is
the check that proves the others were right: it recomputes the groups from the
workbooks every run, so if a number still names two archers it says so. A
suffix is a last resort, not a first response - reach for it only once the
documents have been asked and cannot answer.

What decides which spelling is which archer is the loader's own rule, so the
split matches what the database already did: a spelling that
:func:`utils.names.same_person` accepts as the roster name, or that
``confirmed_aliases.csv`` records against this number, is the ``a`` archer.
Everything else is ``b``. A number that turns out to name *three* archers is
reported and skipped, because ``a``/``b`` cannot express it.

The roster gets both rows - the existing one renamed to ``a``, a new one added
for ``b`` - because an id with no roster entry resolves to nobody and the split
would have achieved nothing. The ``b`` row carries the name and gender its
results printed and nothing else: their date of birth and state are not in this
corpus, and inventing them would be worse than leaving them blank.

    python apply_shared_id_splits.py --dry-run
    python apply_shared_id_splits.py
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, load_confirmed_aliases, name_key
from utils.names import same_person

DECISIONS = Path("Logs/shared_id_decisions.txt")
ROSTER = Path("Results/player_profile_master.xlsx")

#: The ``vs`` lines of section B. Section A is the confirmed-alias list and is
#: matched by ``=`` instead, so this picks out exactly the ids to split.
_SPLIT_LINE = re.compile(r"^\s+[\d.]+\s+((?:AAI|PROV)-\S+)\s+.*\svs\s")

#: workbook, sheet, and the id/name column pairs that must move together.
SHEETS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("Results/Master_Results.xlsx", "Master", [("AAI_ID", "Name")]),
    ("Results/Master_Results_Elimination.xlsx", "Matches",
     [("aai-id1", "archer1"), ("aai-id2", "archer2"), ("aai-winner", "winner")]),
    ("Results/Master_Results_Elimination.xlsx", "Final Ranks",
     [("AAI ID", "Athlete Name")]),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin", [("AAI_ID", "Name")]),
    ("Results/Master_Results_RoundRobin.xlsx", "Round Robin Standings",
     [("AAI_ID", "Name")]),
]

SUFFIX = ".before-idsplit.xlsx"


def read_ids() -> list[str]:
    if not DECISIONS.exists():
        raise SystemExit(f"{DECISIONS} not found; nothing says which ids to split")
    out: list[str] = []
    for line in DECISIONS.read_text(encoding="utf-8").splitlines():
        found = _SPLIT_LINE.match(line)
        if found and found.group(1) not in out:
            out.append(found.group(1))
    return out


def read_roster() -> tuple[dict[str, int], list[str], list[list]]:
    """``(aai_id -> row index, header, rows)`` for the roster sheet."""
    book = load_workbook(ROSTER, read_only=True, data_only=True)
    sheet = book.worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    head = [str(c).strip() if c is not None else "" for c in next(rows)]
    body = [list(r) for r in rows]
    book.close()
    at = head.index("aai_member_id")
    index: dict[str, int] = {}
    for position, row in enumerate(body):
        value = clean_text(row[at])
        if value:
            index.setdefault(value, position)
    return index, head, body


def survey(
    ids: set[str],
) -> tuple[dict[str, dict[str, list[str]]], dict[tuple[str, str], Counter]]:
    """For each id, the spellings it appears under and the genders they printed.

    Spellings are keyed id -> name key -> every printed form, so the most common
    spelling can be chosen for the roster. Genders are keyed on the *pair*,
    because the two archers under one id are frequently not the same sex and a
    per-id count would hand the wrong one to the new roster row.
    """
    spellings: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    genders: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for path_text, sheet_name, columns in SHEETS:
        path = Path(path_text)
        if not path.exists():
            continue
        book = load_workbook(path, read_only=True, data_only=True)
        sheet = book[sheet_name]
        rows = sheet.iter_rows(values_only=True)
        head = [str(c).strip() if c is not None else "" for c in next(rows)]
        at = {name: i for i, name in enumerate(head)}
        for row in rows:
            for id_column, name_column in columns:
                if id_column not in at:
                    continue
                value = clean_text(row[at[id_column]])
                if value not in ids:
                    continue
                printed = clean_text(row[at[name_column]])
                if not printed:
                    continue
                spellings[value][name_key(printed)].append(printed)
                gender = clean_text(row[at["Gender"]]) if "Gender" in at else None
                if gender:
                    genders[(value, name_key(printed))][gender] += 1
        book.close()
    return spellings, genders


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    ids = read_ids()
    roster_index, roster_head, roster_rows = read_roster()
    aliases = load_confirmed_aliases()
    spellings, genders = survey(set(ids))
    name_at = roster_head.index("player_name")
    id_at = roster_head.index("aai_member_id")
    gender_at = roster_head.index("gender")

    plan: dict[str, dict[str, str]] = {}   # id -> name_key -> a or b
    new_rows: list[tuple[str, str, str]] = []  # id+b, name, gender
    skipped: list[str] = []

    for aai in ids:
        position = roster_index.get(aai)
        if position is None:
            skipped.append(f"{aai}: no roster row, so there is no 'a' archer to name")
            continue
        held = clean_text(roster_rows[position][name_at]) or ""
        groups = spellings.get(aai, {})
        second = [
            key for key in groups
            if not (same_person(held, groups[key][0]) or (aai, key) in aliases)
        ]
        if not second:
            skipped.append(f"{aai}: only names {held} now; nothing to split")
            continue
        if len(second) > 1:
            names = ", ".join(sorted(groups[k][0] for k in second))
            skipped.append(f"{aai}: names three or more archers ({held}; {names})")
            continue

        other = second[0]
        plan[aai] = {key: ("b" if key == other else "a") for key in groups}
        printed = Counter(groups[other]).most_common(1)[0][0]
        gender = genders.get((aai, other), Counter()).most_common(1)
        new_rows.append((f"{aai}b", printed, gender[0][0] if gender else ""))
        print(f"   {aai:12} a={held[:30]:32} b={printed[:34]}")

    for line in skipped:
        print(f"   SKIPPED {line}")
    if not plan:
        print("\nnothing to split")
        return 0

    rewritten = 0
    touched: dict[str, int] = {}
    for path_text, sheet_name, columns in SHEETS:
        path = Path(path_text)
        if not path.exists():
            continue
        book = load_workbook(path)
        sheet = book[sheet_name]
        head = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
        at = {name: i for i, name in enumerate(head)}
        changed = 0
        for row in sheet.iter_rows(min_row=2):
            for id_column, name_column in columns:
                if id_column not in at:
                    continue
                cell = row[at[id_column]]
                value = clean_text(cell.value)
                if value not in plan:
                    continue
                printed = clean_text(row[at[name_column]].value)
                side = plan[value].get(name_key(printed or ""))
                if not side:
                    continue
                cell.value = f"{value}{side}"
                changed += 1
        if changed:
            touched[f"{path.name}::{sheet_name}"] = changed
            rewritten += changed
            if not args.dry_run:
                backup = path.with_name(path.stem + SUFFIX)
                if not backup.exists():
                    shutil.copy(path, backup)
                book.save(path)
        book.close()

    print()
    for where, count in touched.items():
        print(f"   {where:52} {count:>5} cell(s)")
    print(f"   roster{'':46} {len(plan):>5} renamed, {len(new_rows):>3} added")

    if args.dry_run:
        print(f"\n--dry-run: {rewritten} cell(s) would be rewritten")
        return 0

    book = load_workbook(ROSTER)
    sheet = book.worksheets[0]
    for row in sheet.iter_rows(min_row=2):
        value = clean_text(row[id_at].value)
        if value in plan:
            row[id_at].value = f"{value}a"
    for new_id, printed, gender in new_rows:
        blank: list[str | None] = [None] * len(roster_head)
        blank[id_at] = new_id
        blank[name_at] = printed
        blank[gender_at] = gender or None
        sheet.append(blank)
    backup = ROSTER.with_name(ROSTER.stem + SUFFIX)
    if not backup.exists():
        shutil.copy(ROSTER, backup)
    book.save(ROSTER)
    book.close()

    print(f"\n{rewritten} cell(s) rewritten, {len(new_rows)} roster row(s) added")
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
