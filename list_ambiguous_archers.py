"""Elimination archers the roster holds more than one candidate for.

These are the rows no automatic rule should decide. "Pooja" is six different
archers on the national roster and "Amit Kumar" is nine, so matching on the name
alone would file somebody's match under a stranger. The id is left blank and the
question comes here.

**One question per competition, not per name.** The same spelling in two
tournaments can be two different archers, and treating it as one hides that: a
``Kirti`` at the National Games and a ``Kirti`` at a ranking tournament have to
be answered separately.

Three kinds of evidence are gathered, in the order they are worth trusting:

*The state or unit printed beside the archer.* Brackets print it in front of
every name and the roster records a state association for every athlete, so it
cuts six Poojas down to the one from the right state. This is the operator's
suggestion and the strongest filter short of an id itself. It is read from the
per-document workbooks, because ``unit1``/``unit2`` are working columns the
master does not carry.

*The same competition's own tables.* Every id printed anywhere in the document -
the qualification table, the entry list at the front of an NRT, the Indian Round
pages extraction skips - names archers who were actually there.

*Date of birth against the age category.* A sub-junior born in 1984 is not the
archer in question.

    python list_ambiguous_archers.py             every ambiguous slot
    python list_ambiguous_archers.py --narrowed  only where the evidence leaves one
"""

from __future__ import annotations

import argparse
import collections
import glob
import re
import sys

from openpyxl import load_workbook

from config import Settings
from utils.names import search_roster

QUALIFICATION = "Results/Master_Results.xlsx"
INDIVIDUAL = "Results/Individual Elimination Excels/*.xlsx"
_NOT_AN_ARCHER = re.compile(r"^(bye|ab|dns|dq|dqf|-|none|)$", re.IGNORECASE)

#: Units that are services or academies rather than states, so no roster
#: state_association will ever equal them.
_NOT_A_STATE = {
    "aipscb", "sscb", "rspb", "pspb", "itbp", "crpf", "ssb", "cisf", "bsf",
    "army", "navy", "air force", "sai", "aai",
}


def _norm(value: object) -> str:
    return " ".join(str(value or "").split())


def _key(value: object) -> str:
    return _norm(value).casefold()


def _slots() -> list[dict]:
    """Every elimination archer slot with no AAI id, with the unit beside it."""
    found: list[dict] = []
    for path in sorted(glob.glob(INDIVIDUAL)):
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            if "Eliminations" not in book.sheetnames:
                continue
            sheet = book["Eliminations"]
            stream = sheet.iter_rows(values_only=True)
            header = [str(c).strip() for c in next(stream)]
            at: dict[str, int] = {}
            for position, name in enumerate(header):
                at.setdefault(name, position)
            if "unit1" not in at:
                continue
            for row in stream:
                for name_col, id_col, unit_col in (
                    ("archer1", "aai-id1", "unit1"),
                    ("archer2", "aai-id2", "unit2"),
                ):
                    name = _norm(row[at[name_col]])
                    if _NOT_AN_ARCHER.match(name) or _norm(row[at[id_col]]):
                        continue
                    found.append({
                        "name": name,
                        "unit": _norm(row[at[unit_col]]),
                        "comp": _norm(row[at["Comp_Name"]]),
                        "date": _norm(row[at["Comp_Date"]]),
                        "gender": _norm(row[at["Gender"]]),
                        "event": _norm(row[at["Event Name"]]),
                        "level": _norm(row[at["Event Level"]]),
                    })
        finally:
            book.close()
    return found


def _qualification() -> dict[tuple, dict[str, str]]:
    """``{(comp, date, gender, event, level): {aai id: name}}``."""
    book = load_workbook(QUALIFICATION, read_only=True, data_only=True)
    sheet = book["Master"]
    stream = sheet.iter_rows(values_only=True)
    header = [str(c).strip() for c in next(stream)]
    at: dict[str, int] = {}
    for position, name in enumerate(header):
        at.setdefault(name, position)

    found: dict[tuple, dict[str, str]] = collections.defaultdict(dict)
    for row in stream:
        aai_id = _norm(row[at["AAI_ID"]])
        name = _norm(row[at["Name"]])
        if not aai_id or not name:
            continue
        key = (
            _norm(row[at["Comp_Name"]]), _norm(row[at["Comp_Date"]]),
            _norm(row[at["Gender"]]), _norm(row[at["Event Name"]]),
            _norm(row[at["Event Level"]]),
        )
        found[key][aai_id] = name
    book.close()
    return found


def _roster() -> tuple[dict[str, str], dict[str, dict]]:
    book = load_workbook(
        Settings().paths.player_profile_path, read_only=True, data_only=True
    )
    sheet = book[book.sheetnames[0]]
    stream = sheet.iter_rows(values_only=True)
    header = [str(c).strip() for c in next(stream)]
    people = [dict(zip(header, row)) for row in stream]
    book.close()
    names = {
        _norm(p["aai_member_id"]): _norm(p["player_name"])
        for p in people if _norm(p["aai_member_id"])
    }
    detail = {_norm(p["aai_member_id"]): p for p in people if _norm(p["aai_member_id"])}
    return names, detail


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--narrowed", action="store_true",
                        help="only where the evidence leaves a single candidate")
    parser.add_argument("--unsettled", action="store_true",
                        help="only where it does not, so an id is still needed")
    args = parser.parse_args()

    qualification = _qualification()
    names, detail = _roster()

    grouped: collections.Counter[tuple] = collections.Counter()
    for slot in _slots():
        grouped[(
            slot["name"], slot["unit"], slot["comp"], slot["date"],
            slot["gender"], slot["event"], slot["level"],
        )] += 1

    settled = unsettled = settled_rows = unsettled_rows = 0

    for group, count in grouped.most_common():
        name, unit, comp, date, gender, event, level = group
        _, hits = search_roster(name, names)
        if len(hits) < 2:
            continue

        by_state = [
            key for key in hits
            if _key(detail[key].get("state_association")) == _key(unit)
        ]
        entrants = qualification.get((comp, date, gender, event, level), {})
        _, here = search_roster(name, entrants) if entrants else ("", [])
        both = [key for key in by_state if key in here]

        narrowed = both or by_state or [k for k in hits if k in here]
        if args.narrowed and len(narrowed) != 1:
            continue
        if args.unsettled and len(narrowed) == 1:
            continue

        if len(narrowed) == 1:
            settled += 1
            settled_rows += count
        else:
            unsettled += 1
            unsettled_rows += count

        print(f"\n{name!r} of {unit!r} - {count} row(s)")
        print(f"    {comp[:54]} {date}")
        print(f"    {gender} {event} {level}")
        if _key(unit) in _NOT_A_STATE:
            print("    (a services or academy unit - no roster state will equal it)")

        listed = sorted(set(hits))
        for position, key in enumerate(listed):
            if position == 10:
                print(f"      ... and {len(listed) - 10} more roster candidate(s)")
                break
            person = detail[key]
            marks = []
            if key in by_state:
                marks.append("STATE MATCHES")
            if key in here:
                marks.append("IN THIS EVENT")
            flag = ("   <- " + " + ".join(marks)) if marks else ""
            print(
                f"      {key:12} {_norm(person.get('player_name')):30} "
                f"{_norm(person.get('gender')):7} "
                f"{_norm(person.get('dob')):11} "
                f"{_norm(person.get('playing_category')):13} "
                f"{_norm(person.get('state_association')):16}{flag}"
            )

    print(f"\n{'=' * 78}")
    print(f"{settled} slot(s) narrowed to a single archer ({settled_rows} row(s))")
    print(f"{unsettled} slot(s) still need an id ({unsettled_rows} row(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
