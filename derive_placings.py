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

**How deep the order goes is a decision, not a discovery.** A ranking
tournament records every place to sixteenth, a selection trial eight, and every
other competition only the podium - even where its 3rd-4th match also decides
fourth. That is :data:`CEILING`, set by the operator. The kind of competition
comes from :func:`classify_competition` reading the name, so this needs no
database to know what it is looking at.

**Nothing is overwritten and nothing is guessed.** A position already recorded
is left exactly as it is, whatever this would have derived. A match whose
winner was never resolved - a tie the document left open - is reported and
skipped rather than settled by score, because a placement match that went to a
shoot-off is decided by the shoot-off and not by the total. Two matches
claiming one position, or one archer claiming two, are reported and both are
skipped: that is a contradiction in the bracket and wants a human.

**A round's label is its slot in the draw, and the ranking can close a gap.**
When an archer is absent or disqualified, the page's published ranking closes
the gap they leave, so everyone below finishes one place higher than the draw
slot they shot in. At the 1st NTPC Jaipur 2025 Compound Women Junior, M#29 is
the draw's 9th-10th match and its winner is published 8th; the labels are left
as the draw has them, by the operator's decision of 2026-09-14. So wherever
both archers of a placement match are recorded one place higher than its label
- by the same amount, and never less further down - the event is read as a
closed gap: from that place down the recorded ranking is not compared against
the labels and no place is derived from them. A match whose winner and loser
moved in *different* directions is a swapped winner, not a gap, and is still
reported.

    python derive_placings.py --dry-run
    python derive_placings.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from apply_trial_final_ranks import RECORD_TYPE as TRIAL_STANDING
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

#: How deep the finishing order is recorded, by kind of competition. Set by the
#: operator, not inferred: a ranking tournament shoots every place to
#: sixteenth, a selection trial runs an eight-archer draw and settles eight,
#: and everywhere else only the podium is wanted even where a 3rd-4th match
#: also decides fourth.
#:
#: A Khelo India *national ranking* tournament classifies as plain "NRT" and
#: gets sixteen; the Khelo India *Games* do not and get three.
CEILING: dict[str, int] = {
    "NRT": 16,
    "Final NRT": 16,
    "Final Women NRT": 16,
    "Selection Trial": 8,
}
DEFAULT_CEILING = 3


def event_key(row: dict) -> tuple:
    return (
        clean_text(row.get("Comp_Name")), str(row.get("Comp_Date")),
        clean_text(row.get("Event Name")), clean_text(row.get("Gender")),
        clean_text(row.get("Event Level")),
    )


def closed_gap(pairs: list[tuple[str, list[tuple[int, str, str | None]]]],
               recorded: dict[int, tuple[str, str | None]]) -> int | None:
    """The first place from which a published ranking has closed a gap.

    *pairs* is one event's placement matches, each as its round and its
    ``(label position, archer, aai)`` sides, winner first. *recorded* is the
    event's Final Ranks, position to ``(archer, aai)``. Returns the label
    position of the first match that sits below the gap, or ``None`` where the
    event shows no closed gap.

    The shift a match shows is its label's place minus the place the archer is
    recorded at. A gap reads as a shift of at least one, the same for winner
    and loser, and never smaller further down the ranking - vacancies above a
    place only accumulate. It must be seen on at least one match with *both*
    archers recorded: one archer a place off is as likely a misplaced name as a
    closed gap, and that stays a contradiction.
    """
    by_aai = {aai: p for p, (_n, aai) in recorded.items() if aai}
    by_name = {name_key(n): p for p, (n, _a) in recorded.items() if n}

    def found(name: str, aai: str | None) -> int | None:
        if aai and aai in by_aai:
            return by_aai[aai]
        return by_name.get(name_key(name))

    observed: list[tuple[int, int, bool]] = []
    for _round, sides in pairs:
        places = [(position, found(who, aai)) for position, who, aai in sides]
        shifts = {label - at for label, at in places if at is not None}
        if not shifts:
            continue
        if len(shifts) > 1:
            return None  # winner and loser moved differently: a swap, not a gap
        (shift,) = shifts
        if shift < 0:
            return None  # a closed gap moves archers up, never down
        both = len(sides) == 2 and all(at is not None for _l, at in places)
        observed.append((sides[0][0], shift, both))

    observed.sort()
    in_order = [shift for _p, shift, _b in observed]
    if in_order != sorted(in_order):
        return None
    if not any(shift > 0 and both for _p, shift, both in observed):
        return None
    return min(p for p, shift, _b in observed if shift > 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--all-types", action="store_true",
                        help="every competition, not only ranking tournaments")
    parser.add_argument(
        "--overwrite-disagreements", action="store_true",
        help="replace a recorded placing where the bracket names someone else")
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
        ceiling = (16 if args.all_types
                   else CEILING.get(classify_competition(name),
                                    DEFAULT_CEILING))
        key = event_key(record)
        template.setdefault(key, list(row))
        for id_column, name_column in (("aai-id1", "archer1"),
                                       ("aai-id2", "archer2")):
            printed = clean_text(record.get(name_column))
            found = clean_text(record.get(id_column))
            if printed and found:
                known_ids[key].setdefault(name_key(printed), found)

        places = FROM_MATCH.get(clean_text(record.get("Round")) or "")
        if not places or places[0] > ceiling:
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
        # The loser's place can fall outside the ceiling while the winner's
        # sits inside it: a 3rd-4th match decides fourth, and outside a ranking
        # tournament fourth is not recorded. Truncating is not a contradiction.
        if loser and places[1] <= ceiling:
            sides.append((places[1], loser,
                          known_ids[key].get(name_key(loser))))
        decided[key].append((clean_text(record.get("Round")) or "", sides))

    # Positions already recorded, so nothing is overwritten.
    held: dict[tuple, set[int]] = defaultdict(set)
    held_names: dict[tuple, set[str]] = defaultdict(set)
    #: What the recorded ranking says, for comparing against the bracket.
    held_at: dict[tuple, dict[int, tuple[str, str | None]]] = defaultdict(dict)
    for row in ranks.iter_rows(min_row=2, values_only=True):
        record = dict(zip(r_head, row))
        position = record.get("Position")
        key = event_key(record)
        who = clean_text(record.get("Athlete Name"))
        if isinstance(position, int):
            # Held either way, so a standing is never written over.
            held[key].add(position)
            # But a selection trial's combined standing is decided on the sum
            # of its three events, and is a different order from its bracket
            # by design (ea020f4). Compared against the bracket it read as 226
            # disagreements that were none, burying the real ones - so it is
            # not compared. A trial with no standing keeps its bracket-derived
            # rows, and those are still compared like any other.
            standing = clean_text(record.get("record_type")) == TRIAL_STANDING
            if who and not standing:
                held_at[key][position] = (who, clean_text(record.get("AAI ID")))
        if who:
            held_names[key].add(name_key(who))

    # Where the bracket and the recorded column name different archers for the
    # same place. Reported, never corrected: the recorded column is what the
    # document printed, and replacing it is the operator's call. Measured over
    # the whole archive the two agree 2,670 times and differ 30, in 11 events,
    # almost always by a single place - a printed list that skipped a vacant
    # position and shifted everything below it.
    # Where the bracket and the recorded column differ, and whether the
    # difference is a person or a spelling.
    #
    # **The AAI id decides, never the name.** The ranking column prints a
    # shorter form than the bracket does - "VINAYA BABA" for the bracket's
    # "VINAYA BABA NARNAWARE" - so comparing names calls the same archer two
    # people. Of the 59 places where the names differ, 27 carry the same id and
    # are one archer written two ways; only 31 are a genuinely different
    # archer. Acting on the name comparison would have "corrected" a first
    # place away from the archer who won it.
    disagreements: list[str] = []
    repairs: list[str] = []
    undecided: list[str] = []
    #: (event, position) -> what the bracket says should stand there.
    corrections: dict[tuple, dict[int, tuple[str, str | None]]] = defaultdict(dict)
    #: Same archer, fuller name. Safe to take whatever the operator decided
    #: about the disagreements, so these are applied by --overwrite too.
    renames: dict[tuple, dict[int, tuple[str, str | None]]] = defaultdict(dict)

    # Events whose published ranking closes a gap, and the place it starts at.
    # From there down a label is a draw slot, not a finishing place, so it is
    # neither compared against the ranking nor used to derive one.
    gaps = {key: first for key, pairs in decided.items()
            if (first := closed_gap(pairs, held_at[key])) is not None}

    def below_gap(key: tuple, sides: list) -> bool:
        return key in gaps and sides[0][0] >= gaps[key]

    for key, pairs in sorted(decided.items()):
        for _round_name, sides in pairs:
            if below_gap(key, sides):
                continue
            for position, who, aai in sides:
                recorded = held_at[key].get(position)
                if not recorded or name_key(who) == name_key(recorded[0]):
                    continue
                where = (f"   {key[0][:34]:36} {key[2][:8]:9}{key[3][:6]:7}"
                         f"{key[4][:10]:11} {position:>3}  ")
                line = (f"{where}bracket {who[:24]:26} "
                        f"recorded {recorded[0][:24]}")
                if not aai or not recorded[1]:
                    undecided.append(line + "   (no id on one side)")
                elif aai == recorded[1]:
                    repairs.append(f"{where}{recorded[0][:24]:26} -> {who[:30]}")
                    renames[key][position] = (who, aai)
                else:
                    disagreements.append(line)
                    corrections[key][position] = (who, aai)

    # An event is corrected whole or not at all. Applying part of a one-place
    # cascade would leave two archers on the same place, which is worse than
    # the offset it set out to fix.
    refused: list[str] = []
    displaced: list[str] = []
    for key in list(corrections):
        ids = [aai for _n, aai in corrections[key].values()]
        if len(ids) != len(set(ids)):
            refused.append(f"   {key[0][:40]} {key[2]} {key[3]} {key[4]}: "
                           f"the bracket names one archer for two places")
            del corrections[key]
            continue
        # Whoever the bracket does not name anywhere in this event loses the
        # place the printed column gave them, and gets no other. Say so.
        keeps = set(ids)
        keeps |= {aai for p, (_n, aai) in held_at[key].items()
                  if p not in corrections[key]}
        for position in sorted(corrections[key]):
            was = held_at[key].get(position)
            if was and was[1] and was[1] not in keeps:
                displaced.append(
                    f"   {was[0][:24]:26} {was[1]:<12} was {position:>3} at "
                    f"{key[0][:32]} {key[2]} {key[3]} {key[4]}")

    added: list[tuple] = []
    conflicts: list[str] = []
    for key, pairs in sorted(decided.items()):
        taken = set(held_names[key])
        claimed: dict[int, str] = {}
        for round_name, sides in sorted(pairs, key=lambda p: p[1][0][0]):
            if below_gap(key, sides):
                continue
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

    if gaps:
        print(f"\n   {len(gaps)} event(s) whose published ranking closes a gap "
              f"left by an absent or disqualified archer - from the place "
              f"shown, the matches keep their draw labels and decide no place:")
        for key, first in sorted(gaps.items()):
            print(f"   {key[0][:38]:40} {key[2][:8]:9}{key[3][:6]:7}"
                  f"{key[4][:10]:11} from {first}")

    if conflicts:
        print(f"\n   {len(conflicts)} contradiction(s), all skipped:")
        for line in conflicts[:12]:
            print(line)

    if disagreements:
        verb = ("will be corrected to the bracket"
                if args.overwrite_disagreements
                else "left exactly as recorded")
        print(f"\n   {len(disagreements)} place(s) held by a different archer "
              f"in the bracket, by AAI id - {verb}:")
        for line in disagreements[:12]:
            print(line)
        if len(disagreements) > 12:
            print(f"      ... and {len(disagreements) - 12} more")

    if repairs:
        print(f"\n   {len(repairs)} place(s) where it is the same archer under "
              f"a shorter name; the bracket prints it in full"
              + (":" if args.overwrite_disagreements else ", left alone:"))
        for line in repairs[:8]:
            print(line)
        if len(repairs) > 8:
            print(f"      ... and {len(repairs) - 8} more")

    if undecided:
        print(f"\n   {len(undecided)} place(s) undecidable - no AAI id on one "
              f"side, so nothing can say whether it is one archer or two:")
        for line in undecided[:6]:
            print(line)

    if refused:
        print(f"\n   {len(refused)} event(s) not corrected, the bracket "
              f"contradicting itself:")
        for line in refused:
            print(line)

    if displaced and args.overwrite_disagreements:
        print(f"\n   {len(displaced)} archer(s) lose a placing the printed "
              f"column gave them and the bracket does not:")
        for line in displaced[:12]:
            print(line)
        if len(displaced) > 12:
            print(f"      ... and {len(displaced) - 12} more")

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

    if args.overwrite_disagreements:
        for key, fixes in renames.items():
            corrections[key].update(fixes)
    to_correct = (sum(len(v) for v in corrections.values())
                  if args.overwrite_disagreements else 0)
    print(f"\n   {len(added)} placing(s) to add across "
          f"{len({a[0] for a in added})} event(s)")
    if args.overwrite_disagreements:
        print(f"   {to_correct} placing(s) to correct across "
              f"{len(corrections)} event(s) "
              f"({len(disagreements)} a different archer, "
              f"{len(repairs)} a fuller name)")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        book.close()
        return 0
    if not added and not to_correct:
        book.close()
        print("\nnothing to add")
        return 0

    corrected = 0
    if args.overwrite_disagreements:
        for index, row in enumerate(
                ranks.iter_rows(min_row=2, values_only=True), start=2):
            record = dict(zip(r_head, row))
            position = record.get("Position")
            if not isinstance(position, int):
                continue
            wanted = corrections.get(event_key(record), {}).get(position)
            if not wanted:
                continue
            who, aai = wanted
            ranks.cell(row=index, column=r_at["Athlete Name"] + 1).value = who
            ranks.cell(row=index, column=r_at["AAI ID"] + 1).value = aai
            if position in MEDAL:
                ranks.cell(row=index,
                           column=r_at["Medal"] + 1).value = MEDAL[position]
            corrected += 1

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
    print(f"\n{len(added)} placing(s) added"
          + (f", {corrected} corrected to the bracket" if corrected else ""))
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
