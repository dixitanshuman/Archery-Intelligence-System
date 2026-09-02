"""Fill the finishing positions a ranking tournament decides but does not print.

A ranking tournament does not stop at the podium. After the semi-finals it
shoots off every remaining place in pairs - 5th-6th, 7th-8th, and on down to
15th-16th - so the finishing order is settled to sixteenth on the day. The
bracket records those matches. The ranking column that would summarise them is
sometimes short, sometimes absent, and in one event missing altogether.

**A placement match decides exactly the two places it names.** The winner of
the 5th-6th match finished fifth and the loser sixth; there is nothing to infer
and no tie to break. That is the whole derivation, and it is why this can be
done for every event at once rather than argued case by case.

Scope is the ranking tournaments - ``NRT``, ``Final NRT`` and
``Final Women NRT`` - classified from the competition name by
:func:`classify_competition`, so the script needs no database to know what it
is looking at. Selection trials also shoot placement matches and are
deliberately left alone: they are a different competition with a different
draw, and nobody has asked for their order.

**Nothing is overwritten and nothing is guessed.** A position already recorded
is left exactly as it is, whatever this would have derived. A match whose
winner was never resolved - a tie the document left open - is reported and
skipped rather than settled by score, because a placement match that went to a
shoot-off is decided by the shoot-off and not by the total. Two matches
claiming one position, or one archer claiming two, are reported and both are
skipped: that is a contradiction in the bracket and wants a human.

    python derive_nrt_placings.py --dry-run
    python derive_nrt_placings.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key
from extractors.archery.competition import classify_competition

PATH = Path("Results/Master_Results_Elimination.xlsx")
SUFFIX = ".before-placings.xlsx"

#: Round label -> the two positions it decides, winner first. The podium rounds
#: are here too, so an event whose Final was extracted but whose ranking column
#: was not still gets its first four; `derive_medals.py` runs before this and
#: will normally have taken them already.
FROM_MATCH: dict[str, tuple[int, int]] = {
    "Final": (1, 2),
    "3rd-4th": (3, 4),
    "5th-6th": (5, 6),
    "7th-8th": (7, 8),
    "9th-10th": (9, 10),
    "11th-12th": (11, 12),
    "13th-14th": (13, 14),
    "15th-16th": (15, 16),
}

MEDAL = {1: "Gold", 2: "Silver", 3: "Bronze"}

#: The ranking tournaments. A Khelo India *national ranking* tournament
#: classifies as plain "NRT" and is included; the Khelo India *Games* do not
#: and are not.
NRT_TYPES = frozenset({"NRT", "Final NRT", "Final Women NRT"})


def event_key(row: dict) -> tuple:
    return (
        clean_text(row.get("Comp_Name")), str(row.get("Comp_Date")),
        clean_text(row.get("Event Name")), clean_text(row.get("Gender")),
        clean_text(row.get("Event Level")),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--all-types", action="store_true",
                        help="every competition, not only ranking tournaments")
    args = parser.parse_args()

    book = load_workbook(PATH)
    matches = book["Matches"]
    ranks = book["Final Ranks"]
    m_head = [str(c.value).strip() if c.value is not None else ""
              for c in matches[1]]
    r_head = [str(c.value).strip() if c.value is not None else ""
              for c in ranks[1]]
    m_at = {name: i for i, name in enumerate(m_head)}
    r_at = {name: i for i, name in enumerate(r_head)}

    # What each placement match says, kept as the pair it is: a match decides
    # both its places or neither, so a contradiction on one side must not leave
    # the other half written on its own with a hole beside it.
    decided: dict[tuple, list[tuple[str, list[tuple[int, str, str | None]]]]]
    decided = defaultdict(list)
    template: dict[tuple, list] = {}
    known_ids: dict[tuple, dict[str, str]] = defaultdict(dict)
    unresolved: list[tuple[tuple, str]] = []

    for row in matches.iter_rows(min_row=2, values_only=True):
        record = dict(zip(m_head, row))
        name = clean_text(record.get("Comp_Name")) or ""
        if not args.all_types and classify_competition(name) not in NRT_TYPES:
            continue
        key = event_key(record)
        template.setdefault(key, list(row))
        for id_column, name_column in (("aai-id1", "archer1"),
                                       ("aai-id2", "archer2")):
            printed = clean_text(record.get(name_column))
            found = clean_text(record.get(id_column))
            if printed and found:
                known_ids[key].setdefault(name_key(printed), found)

        places = FROM_MATCH.get(clean_text(record.get("Round")) or "")
        if not places:
            continue
        one = clean_text(record.get("archer1"))
        two = clean_text(record.get("archer2"))
        winner = clean_text(record.get("winner"))
        if not winner:
            # A tie the document never settled. Deciding it here would mean
            # inventing the shoot-off that actually decided it.
            if one and two:
                unresolved.append((key, clean_text(record.get("Round")) or ""))
            continue
        loser = two if name_key(winner) == name_key(one or "") else one
        sides = [(places[0], winner,
                  clean_text(record.get("aai-winner"))
                  or known_ids[key].get(name_key(winner)))]
        if loser:
            sides.append((places[1], loser,
                          known_ids[key].get(name_key(loser))))
        decided[key].append((clean_text(record.get("Round")) or "", sides))

    # Positions already recorded, so nothing is overwritten.
    held: dict[tuple, set[int]] = defaultdict(set)
    held_names: dict[tuple, set[str]] = defaultdict(set)
    held_at: dict[tuple, dict[int, str]] = defaultdict(dict)
    for row in ranks.iter_rows(min_row=2, values_only=True):
        record = dict(zip(r_head, row))
        position = record.get("Position")
        key = event_key(record)
        who = clean_text(record.get("Athlete Name"))
        if isinstance(position, int):
            held[key].add(position)
            if who:
                held_at[key][position] = who
        if who:
            held_names[key].add(name_key(who))

    # Where the bracket and the recorded column name different archers for the
    # same place. Reported, never corrected: the recorded column is what the
    # document printed, and replacing it is the operator's call. Measured over
    # the whole archive the two agree 2,670 times and differ 30, in 11 events,
    # almost always by a single place - a printed list that skipped a vacant
    # position and shifted everything below it.
    disagreements: list[str] = []
    for key, pairs in sorted(decided.items()):
        for _round_name, sides in pairs:
            for position, who, _aai in sides:
                recorded = held_at[key].get(position)
                if recorded and name_key(who) != name_key(recorded):
                    disagreements.append(
                        f"   {key[0][:34]:36} {key[2][:8]:9}{key[3][:6]:7}"
                        f"{key[4][:10]:11} {position:>3}  "
                        f"bracket {who[:24]:26} recorded {recorded[:24]}")

    added: list[tuple] = []
    conflicts: list[str] = []
    for key, pairs in sorted(decided.items()):
        taken = set(held_names[key])
        claimed: dict[int, str] = {}
        for round_name, sides in sorted(pairs, key=lambda p: p[1][0][0]):
            where = f"{key[0][:38]} {key[2]} {key[3]} {key[4]}"
            trouble = ""
            for position, who, _aai in sides:
                if position in held[key]:
                    # Already recorded. Not a contradiction: the printed column
                    # stands, and the other half of the match may still be
                    # missing and fillable.
                    continue
                if position in claimed and claimed[position] != name_key(who):
                    trouble = (f"   {round_name}: position {position} already "
                               f"claimed by another match at {where}")
                elif name_key(who) in taken:
                    trouble = (f"   {round_name}: {who[:26]} would hold two "
                               f"positions at {where}")
                if trouble:
                    break
            if trouble:
                # Both places go, not just the disputed one: half a match
                # written leaves a hole beside it that looks like missing data
                # rather than the contradiction it is.
                conflicts.append(trouble)
                continue
            for position, who, aai in sides:
                if position in held[key]:
                    continue
                claimed[position] = name_key(who)
                taken.add(name_key(who))
                added.append((key, position, who, aai))

    added.sort(key=lambda a: (a[0], a[1]))
    for key, position, who, aai in added:
        print(f"   {key[0][:38]:40} {key[2][:8]:9}{key[3][:6]:7}"
              f"{key[4][:10]:11} {position:>3}  {who[:28]:30} "
              f"{str(aai or '-')}")

    if conflicts:
        print(f"\n   {len(conflicts)} contradiction(s), all skipped:")
        for line in conflicts[:12]:
            print(line)

    if disagreements:
        print(f"\n   {len(disagreements)} place(s) where the bracket and the "
              f"recorded column name different archers.")
        print("   Nothing is changed here; this is for a human to settle:")
        for line in disagreements[:12]:
            print(line)
        if len(disagreements) > 12:
            print(f"      ... and {len(disagreements) - 12} more")

    if unresolved:
        by_round: dict[str, int] = defaultdict(int)
        for _key, round_name in unresolved:
            by_round[round_name] += 1
        print(f"\n   {len(unresolved)} placement match(es) with no winner "
              f"recorded, so their two places are left empty:")
        for round_name, count in sorted(by_round.items()):
            print(f"      {round_name:<12} {count}")

    missing_id = [a for a in added if not a[3]]
    if missing_id:
        print(f"\n   {len(missing_id)} archer(s) with no AAI id:")
        for key, position, who, _aai in missing_id[:10]:
            print(f"      {position:>3}  {who[:30]} at {key[0][:42]}")

    print(f"\n   {len(added)} placing(s) to add across "
          f"{len({a[0] for a in added})} event(s)")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        book.close()
        return 0
    if not added:
        book.close()
        print("\nnothing to add")
        return 0

    for key, position, who, aai in added:
        source = template[key]
        new: list = [None] * len(r_head)
        for column in r_head:
            if column in m_at and column in r_at:
                new[r_at[column]] = source[m_at[column]]
        new[r_at["record_type"]] = "Elimination Ranks"
        new[r_at["record_index"]] = None
        new[r_at["Phase"]] = "Individual Elimination"
        new[r_at["Category"]] = (
            f"{key[2]} {'Women' if key[3] == 'Female' else 'Men'} {key[4]}"
        )
        new[r_at["Position"]] = position
        new[r_at["Athlete Name"]] = who
        new[r_at["AAI ID"]] = aai
        new[r_at["Medal"]] = MEDAL.get(position)
        ranks.append(new)

    backup = PATH.with_name(PATH.stem + SUFFIX)
    if not backup.exists():
        shutil.copy(PATH, backup)
    book.save(PATH)
    book.close()
    print(f"\n{len(added)} placing(s) added")
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
