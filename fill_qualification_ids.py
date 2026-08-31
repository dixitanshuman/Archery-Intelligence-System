"""Identify the qualification rows that ``clean_master.py`` could not.

That script fills an id when the name matches exactly one archer on the roster.
What it leaves behind is 124 rows across 109 names, and they are left for three
different reasons - so they need three different kinds of evidence, not a looser
version of the same one.

*The id is in the name.* A handful of rows have no name at all: the scan put
the registration code in the name column and dropped the archer, leaving
``AAI2991 -``. There is nothing to match, but there is nothing to guess either
- the id is printed right there. It is taken only if the roster holds it, and
the archer's real name is restored from the roster at the same time.

*The archer is elsewhere in the same competition.* Qualification, elimination
and round robin are three readings of one event. An archer whose qualification
row lost its id very often kept it in the bracket or the round robin of the
same document. That is the strongest evidence available here, because it does
not leave the competition.

*The roster holds exactly one archer of that name and gender.* The weakest of
the three and the only one that reaches outside the document, so it is applied
last and requires the gender to agree.

Anything still ambiguous is written to ``Logs/qualification_ids_to_decide.txt``
for a person, with every candidate and the reason it could not be settled.

    python fill_qualification_ids.py --dry-run
    python fill_qualification_ids.py
"""

from __future__ import annotations

import argparse
import collections
import re
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook


MASTER = Path("Results/Master_Results.xlsx")
ELIM = Path("Results/Master_Results_Elimination.xlsx")
ROBIN = Path("Results/Master_Results_RoundRobin.xlsx")
ROSTER = Path("Results/player_profile_master.xlsx")
TO_DECIDE = Path("Logs/qualification_ids_to_decide.txt")

#: A registration code sitting where the archer's name should be. The trailing
#: junk (``A-``, ``I-``, ``-``) is the wreckage of the name the scan lost.
_ID_AS_NAME = re.compile(r"^(?:AA[AI])[-\s]?0*(\d{3,6})\b", re.IGNORECASE)

#: Names that are not people, so nothing should ever be filled for them.
_NOT_A_PERSON = re.compile(
    r"^(total|none|nan|-|#ref!?|[a-z\s]*\d+\.\d+.*)$", re.IGNORECASE
)


def _rows(path: Path, sheet: str) -> tuple[list[str], list[dict]]:
    book = load_workbook(path, read_only=True, data_only=True)
    table = book[sheet]
    stream = table.iter_rows(values_only=True)
    head = [str(c).strip() for c in next(stream)]
    out = [dict(zip(head, r)) for r in stream]
    book.close()
    return head, out


def _txt(row: dict, field: str) -> str:
    return str(row.get(field) or "").strip()


def _same_archer(one: str, other: str) -> bool:
    """Whether two spellings inside one competition are the same archer.

    Deliberately not :func:`utils.names.same_person`, which is tuned for
    searching a twelve-thousand-name roster and lets an initial stand for a
    name. Inside one document that is far too loose, and it is loosest exactly
    where the risk is highest: a bare ``Rahul`` matches ``Rahul Meena``,
    ``Rahul Kumar`` and every other Rahul, and this corpus has nine of them in
    one competition.

    So the parts of the two names must be the same set, with one allowance -
    a name the page truncated is a subset of the full one (``BANAVATH PRIYA``
    of ``BANAVATH PRIYA VAISHNAVI``). A **single-word** name gets no allowance
    at all: it can only match another single-word name, because everything
    longer is a superset of it and matching those is how a wrong id is written.
    """
    first = {part for part in one.casefold().split() if part}
    second = {part for part in other.casefold().split() if part}
    if not first or not second:
        return False
    if len(first) == 1 or len(second) == 1:
        return first == second
    return first <= second or second <= first


def _competition(row: dict) -> tuple[str, str]:
    return (_txt(row, "Comp_Name").casefold(), _txt(row, "Comp_Date"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # --- what the roster knows -------------------------------------------
    _, roster = _rows(ROSTER, "Sheet1")
    roster_name = {_txt(r, "aai_member_id"): _txt(r, "player_name") for r in roster}
    roster_gender = {
        _txt(r, "aai_member_id"): _txt(r, "gender").casefold()[:1] for r in roster
    }
    by_name: dict[str, set[str]] = collections.defaultdict(set)
    for r in roster:
        by_name[" ".join(_txt(r, "player_name").casefold().split())].add(
            _txt(r, "aai_member_id")
        )

    # --- who else was at the same competition, already identified --------
    # name -> *every* id printed under it, not the last one. Two archers can
    # share a spelling inside one competition - this corpus has nine Rahuls in
    # a single document - and a name that maps to one id only because the
    # others were overwritten is not evidence of anything.
    seen: dict[tuple[str, str], dict[str, set[str]]] = collections.defaultdict(
        lambda: collections.defaultdict(set)
    )
    _, elim = _rows(ELIM, "Matches")
    for row in elim:
        for name_col, id_col in (("archer1", "aai-id1"), ("archer2", "aai-id2")):
            name, aai = _txt(row, name_col), _txt(row, id_col)
            if name and aai:
                seen[_competition(row)][name].add(aai)
    _, rr = _rows(ROBIN, "Round Robin Standings")
    for row in rr:
        name, aai = _txt(row, "Name"), _txt(row, "AAI_ID")
        if name and aai:
            seen[_competition(row)][name].add(aai)

    # --- the rows that need one -------------------------------------------
    head, qual = _rows(MASTER, "Master")
    wanted = [r for r in qual if not _txt(r, "AAI_ID") and _txt(r, "Name")]
    print(f"{len(wanted)} row(s) carry a name but no id\n")

    #: normalised name -> (id, how we know, restored name or "")
    decided: dict[str, tuple[str, str, str]] = {}
    undecided: list[tuple[str, str]] = []

    grouped: dict[str, list[dict]] = collections.defaultdict(list)
    for row in wanted:
        grouped[_txt(row, "Name")].append(row)

    for name, rows_for in sorted(grouped.items()):
        if _NOT_A_PERSON.match(name):
            undecided.append((name, "not a person's name"))
            continue

        # 1. the id is printed in the name column
        code = _ID_AS_NAME.match(name)
        if code:
            digits = code.group(1)
            candidates = [
                aai for aai in roster_name
                if re.sub(r"\D", "", aai).lstrip("0") == digits.lstrip("0")
            ]
            if len(candidates) == 1:
                aai = candidates[0]
                decided[name] = (aai, "id printed in the name column",
                                 roster_name[aai])
                continue
            undecided.append((
                name,
                f"code {digits} matches {len(candidates)} roster id(s)",
            ))
            continue

        # 2. the same archer, identified, elsewhere in the same competition
        hits: set[str] = set()
        for row in rows_for:
            pool = seen.get(_competition(row), {})
            for other, ids in pool.items():
                if _same_archer(name, other):
                    hits |= ids
        if len(hits) == 1:
            decided[name] = (hits.pop(), "identified in the same competition", "")
            continue
        if len(hits) > 1:
            undecided.append((
                name, f"{len(hits)} different ids in the same competition: "
                      f"{', '.join(sorted(hits))}"))
            continue

        # 3. the roster holds exactly one archer of that name and gender
        gender = {_txt(r, "Gender").casefold()[:1] for r in rows_for} - {""}
        pool = by_name.get(" ".join(name.casefold().split()), set())
        if gender:
            pool = {a for a in pool if roster_gender.get(a, "") in gender}
        if len(pool) == 1:
            decided[name] = (pool.pop(), "the only archer of that name and gender", "")
            continue
        if pool:
            undecided.append((
                name, f"roster holds {len(pool)}: {', '.join(sorted(pool))}"))
        else:
            undecided.append((name, "no archer of that name on the roster"))

    filled = sum(len(grouped[n]) for n in decided)
    left = sum(len(grouped[n]) for n, _ in undecided)
    print(f"identified   {len(decided):4} name(s)  ({filled} rows)")
    print(f"undecided    {len(undecided):4} name(s)  ({left} rows)\n")
    for name, (aai, why, restored) in sorted(decided.items()):
        shown = f" -> name restored to {restored!r}" if restored else ""
        print(f"   {name[:34]:36} {aai:13} {why}{shown}")

    # --- the operator's morning list --------------------------------------
    TO_DECIDE.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Qualification rows still without an AAI id.",
        "",
        f"{len(undecided)} name(s), {left} row(s). Reply with the id for any you",
        "recognise; the rest can stay blank.",
        "",
    ]
    for name, why in sorted(undecided):
        where = sorted({_txt(r, "Comp_Name")[:44] for r in grouped[name]})
        lines.append(f"{name!r}  ({len(grouped[name])} row(s))")
        lines.append(f"    why: {why}")
        for place in where[:3]:
            lines.append(f"    seen: {place}")
        lines.append("")
    TO_DECIDE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{len(undecided)} name(s) written to {TO_DECIDE}")

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0
    if not decided:
        print("\nnothing to write")
        return 0

    shutil.copy(MASTER, MASTER.with_name(MASTER.stem + ".before-qualids.xlsx"))
    book = load_workbook(MASTER)
    table = book["Master"]
    columns = [str(c.value).strip() for c in table[1]]
    at = {name: i for i, name in enumerate(columns)}
    wrote = renamed = 0
    for row in table.iter_rows(min_row=2):
        if str(row[at["AAI_ID"]].value or "").strip():
            continue
        name = str(row[at["Name"]].value or "").strip()
        found = decided.get(name)
        if not found:
            continue
        aai, _, restored = found
        row[at["AAI_ID"]].value = aai
        wrote += 1
        if restored:
            row[at["Name"]].value = restored
            renamed += 1
    book.save(MASTER)
    print(f"\n{wrote} id(s) written, {renamed} name(s) restored from the roster")
    return 0


if __name__ == "__main__":
    sys.exit(main())
