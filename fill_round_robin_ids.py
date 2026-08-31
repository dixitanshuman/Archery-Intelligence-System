"""Identify the round-robin archers whose own sheet prints no AAI id.

Ten of the eleven documents that hold a round robin print no ids on it at all,
which leaves 184 of 592 archers unidentified - nearly a third of the table, and
enough to make it unjoinable to everything else.

They are not hard to find, because they did not only shoot the round robin.
Every one of them shot the **qualification round of the same competition**,
where the sheet does print an id. So the candidate set is not a roster of
twelve thousand: it is the few dozen archers a specific document already proves
were there, which is the same reasoning that identified the elimination slots.

Two independent things must agree before an id is written:

*The competition.* The name has to match an archer in the qualification rows of
the same competition, on the same date.

*The unit.* The roster's state association for that id has to match the unit
the round-robin sheet printed. This is what makes the match safe rather than
merely plausible - ``Rahul`` of Rajasthan and ``Rahul`` of Haryana are
different people, and a name-only match would pick whichever came first.

A service board is the exception, because it is not a place: an archer shoots
for PSPB while staying registered in West Bengal, so the unit and the roster
are *expected* to differ and agreement cannot be asked for. There the evidence
is uniqueness instead - the competition has to hold exactly one archer of that
name. Nine Rahuls in one document is not evidence, and that one is left alone.

Where the unit disagrees, or where the name matches more than one archer,
nothing is written and the archer is listed for a person to decide.

    python fill_round_robin_ids.py --dry-run
    python fill_round_robin_ids.py
"""

from __future__ import annotations

import argparse
import collections
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

from utils.names import same_person

ROBIN = Path("Results/Master_Results_RoundRobin.xlsx")
QUAL = Path("Results/Master_Results.xlsx")
ROSTER = Path("Results/player_profile_master.xlsx")

#: Units that are not places. An archer shoots for a service board but stays
#: registered in the state they came from - Atanu Das shoots for PSPB and the
#: roster has him in West Bengal - so for these the unit carries no information
#: about the roster's state and cannot corroborate anything. It is not evidence
#: against the match either, which is what matters: requiring agreement here
#: would reject every service entry in the corpus.
_NOT_A_PLACE = {
    "sscb", "pspb", "rspb", "aipscb", "aai", "aai office", "ssb", "itbp",
    "crpf", "bsf", "cisf", "army", "navy", "air force", "indian navy",
    "indian army", "indian air force",
}

#: Units the sheets and the roster spell differently. Only the differences that
#: are spelling rather than fact - an archer who moved association is a
#: different question and is left to fail.
_UNIT_ALIASES = {
    "tamilnadu": "tamil nadu",
    "jammu kashmir": "jammu and kashmir",
    "jammu & kashmir": "jammu and kashmir",
    "aai office": "aai",
    "uttarakhand": "uttaranchal",
}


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


def _unit_key(value: str) -> str:
    squashed = " ".join(str(value or "").casefold().split())
    return _UNIT_ALIASES.get(squashed, squashed)


def _competition(row: dict) -> tuple[str, str]:
    return (_txt(row, "Comp_Name").casefold(), _txt(row, "Comp_Date"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # Who the roster says each id is.
    _, roster = _rows(ROSTER, "Sheet1")
    state_of = {
        _txt(r, "aai_member_id"): _unit_key(_txt(r, "state_association"))
        for r in roster
    }
    name_of = {_txt(r, "aai_member_id"): _txt(r, "player_name") for r in roster}

    # Who shot the qualification round of each competition, with their id.
    _, qual = _rows(QUAL, "Master")
    entered: dict[tuple[str, str], dict[str, str]] = collections.defaultdict(dict)
    for row in qual:
        aai = _txt(row, "AAI_ID")
        name = _txt(row, "Name")
        if aai and name:
            entered[_competition(row)][name] = aai

    head, standings = _rows(ROBIN, "Round Robin Standings")
    wanted = [r for r in standings if not _txt(r, "AAI_ID")]
    print(f"{len(wanted)} archer(s) of {len(standings)} carry no id\n")

    #: (name, unit, competition) -> id, for every archer we can prove.
    found: dict[tuple[str, str, tuple[str, str]], str] = {}
    unresolved: list[tuple[dict, str]] = []

    for row in wanted:
        comp = _competition(row)
        name, unit = _txt(row, "Name"), _unit_key(_txt(row, "Unit"))
        pool = entered.get(comp, {})
        hits = {
            aai for other, aai in pool.items() if same_person(name, other)
        }
        if not hits:
            unresolved.append((row, "no archer of that name in the same competition"))
            continue
        if unit in _NOT_A_PLACE:
            # A board tells us nothing about the roster's state, so the
            # evidence has to be that the competition holds exactly one archer
            # of this name. Nine Rahuls is not evidence.
            if len(hits) == 1:
                found[(name, unit, comp)] = hits.pop()
            else:
                unresolved.append((
                    row, f"{len(hits)} archers of that name in the competition, "
                         "and a board cannot narrow it"))
            continue

        agreeing = {aai for aai in hits if state_of.get(aai, "") == unit}
        if len(agreeing) == 1:
            found[(name, unit, comp)] = agreeing.pop()
            continue
        if not agreeing:
            unresolved.append((
                row,
                f"{len(hits)} name match(es) but none from {unit!r} "
                f"(roster says {sorted(state_of.get(a, '?') for a in hits)})",
            ))
        else:
            unresolved.append((row, f"{len(agreeing)} archers of that name and unit"))

    print(f"identified   {len(found):4}")
    print(f"unresolved   {len(unresolved):4}\n")
    for (name, unit, comp), aai in sorted(found.items())[:12]:
        print(f"   {name[:26]:28} {unit[:16]:18} -> {aai:12} {name_of.get(aai, '')[:24]}")
    if len(found) > 12:
        print(f"   ... and {len(found) - 12} more")

    if unresolved:
        print(f"\n{len(unresolved)} left for a person:")
        for row, why in unresolved[:16]:
            print(f"   {_txt(row, 'Name')[:24]:26} {_txt(row, 'Unit')[:14]:16} "
                  f"{_txt(row, 'Comp_Name')[:26]:28} {why[:52]}")
        if len(unresolved) > 16:
            print(f"   ... and {len(unresolved) - 16} more")

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0
    if not found:
        print("\nnothing to write")
        return 0

    shutil.copy(ROBIN, ROBIN.with_suffix(".before-ids.xlsx"))
    book = load_workbook(ROBIN)
    written = 0
    for sheet in ("Round Robin", "Round Robin Standings"):
        table = book[sheet]
        head = [str(c.value).strip() for c in table[1]]
        at = {name: i for i, name in enumerate(head)}
        for row in table.iter_rows(min_row=2):
            if str(row[at["AAI_ID"]].value or "").strip():
                continue
            key = (
                str(row[at["Name"]].value or "").strip(),
                _unit_key(str(row[at["Unit"]].value or "")),
                (str(row[at["Comp_Name"]].value or "").strip().casefold(),
                 str(row[at["Comp_Date"]].value or "").strip()),
            )
            aai = found.get(key)
            if aai:
                row[at["AAI_ID"]].value = aai
                written += 1
    book.save(ROBIN)
    print(f"\n{written} cell(s) filled across both sheets; "
          f"previous copy kept as {ROBIN.with_suffix('.before-ids.xlsx').name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
