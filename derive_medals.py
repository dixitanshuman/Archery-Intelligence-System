"""Make sure every event that ran a bracket records a gold, a silver and a bronze.

Positions beyond third are useful and the ranking tournaments print them to
sixteenth, but the podium is what every competition has in common and what any
analysis of a championship actually asks for. Forty-one events had a full
bracket and no gold at all - among them every National Championship in the
corpus, whose ranking pages were never extracted.

**The bracket already knows.** The winner of the Final is the gold, the loser
the silver, and the winner of the bronze match the bronze. That is not an
assumption: measured against the 216 events whose placings *were* extracted, the
Final winner matches the recorded gold 217 times out of 220, the loser matches
the silver 216 of 221, and the bronze match winner matches the bronze 215 of
217. Every one of the handful of disagreements is the same archer under a
shorter name in the ranking column - ``BHARGAVI`` against the bracket's
``BHAGORA BHARGAVI VARGISHKUMAR``, and one ``PRAGAT1`` for ``PRAGATI``. So the
bracket is not merely as good as the ranking column, it is better: it prints the
name in full and the scan has not eaten it.

Derivation cannot reach three cases, and those are read off the page instead.

*The Indian Round championships head their bronze match ``BRONZE MEDAL MATCH``*
rather than ``3rd-4th``, so the extractor never filed it as a place decider. All
eight events have a Final, so only the bronze is missing, and the same page
prints it in words beside the podium.

*One bronze match was filed under the wrong round.* The 3rd NTPC Khelo India
senior recurve women's M#26 came through as ``Lower bracket``, so it decided
nothing as far as the derivation was concerned.

*Two brackets were extracted only in part.* The 3rd Khelo India compound
sub-junior women and the 1ST NTPC 2026 junior compound men have no Final row at
all. Both documents carry the result elsewhere - a ranking column with AAI ids
in the first, a results page reading ``1 AAI-8863 LOVEPREET SINGH 147-146`` in
the second - and the bracket's own M#25 box was left blank on the day.

Nothing here overwrites a placing that already exists. A position already
recorded is left exactly as it is.

    python derive_medals.py --dry-run
    python derive_medals.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key

PATH = Path("Results/Master_Results_Elimination.xlsx")
SUFFIX = ".before-medals.xlsx"

#: round label -> the positions it decides, winner first.
FROM_MATCH = {"Final": (1, 2), "3rd-4th": (3, 4)}

MEDAL = {1: "Gold", 2: "Silver", 3: "Bronze"}

#: What the bracket cannot supply, read from the document instead. Keyed on
#: (competition fragment, bow, gender, level) -> {position: printed name}.
#: The AAI id is looked up from the same event's own matches rather than typed
#: here, so a name that appears in the bracket keeps the id the bracket gave it.
FROM_THE_PAGE: dict[tuple[str, str, str, str], dict[int, str]] = {
    # -- the eight 'BRONZE MEDAL MATCH' events -----------------------------
    ("31st NTPC Senior Indian Round", "Recurve", "Male", "Senior"): {3: "Atul Verma"},
    ("31st NTPC Senior Indian Round", "Recurve", "Female", "Senior"): {3: "Simranjeet kaur"},
    ("31st NTPC Senior Indian Round", "Compound", "Male", "Senior"): {3: "Aman saini"},
    ("31st NTPC Senior Indian Round", "Compound", "Female", "Senior"): {3: "Jasveer Kaur"},
    ("32ndNTPC Senior Indian Round", "Recurve", "Male", "Senior"): {3: "Agastay Singh"},
    ("32ndNTPC Senior Indian Round", "Recurve", "Female", "Senior"): {3: "Gatha Anandrao Khadake"},
    ("32ndNTPC Senior Indian Round", "Compound", "Male", "Senior"): {3: "Sahil Rajesh Jadhav"},
    ("32ndNTPC Senior Indian Round", "Compound", "Female", "Senior"): {3: "Madhura Dhamangaonkar"},
    # -- the two part-extracted brackets ------------------------------------
    # Junior, as page 16 prints it. Filed under Sub Junior until 2026-09-16,
    # which put Sandiya on the Sub Junior podium - an event she never shot -
    # because gold was the one place there left empty. The Sub Junior champion
    # is in printed_placings.csv.
    ("3rd Khelo India National Ranking for Women", "Compound", "Female", "Junior"): {
        1: "Sandiya", 2: "KAMINENI RISHI KEERTHANA", 3: "BANAVATH PRIYA VAISHNAVI",
    },
    ("1ST NTPC National Ranking Archery Tournament", "Compound", "Male", "Junior"): {
        1: "LOVEPREET SINGH", 2: "Swarit Rajan Dhavan", 3: "Manav Ganeshrao Jadhav",
    },
    # The bronze match (M#26) was extracted, but under 'Lower bracket' rather
    # than '3rd-4th', so nothing marked it as a place decider. The page names
    # her third: 5(10) against Amandeep Kaur's 5(9).
    ("3rd NTPC Khelo India National Ranking for Women", "Recurve", "Female", "Senior"): {
        3: "BHAGORA BHARGAVI VARGISHKUMAR",
    },
}

#: Ids for the hand-read archers whose name never appears in their own event's
#: extracted matches, so nothing else can supply one.
FROM_THE_PAGE_IDS = {
    "Sandiya": "AAI-014753",
    "KAMINENI RISHI KEERTHANA": "AAI-4647",
    "BANAVATH PRIYA VAISHNAVI": "AAI-011955",
    "LOVEPREET SINGH": "AAI-8863",
    "Swarit Rajan Dhavan": "AAI-013646",
}


def event_key(row: dict) -> tuple:
    return (
        clean_text(row.get("Comp_Name")), str(row.get("Comp_Date")),
        clean_text(row.get("Event Name")), clean_text(row.get("Gender")),
        clean_text(row.get("Event Level")),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    book = load_workbook(PATH)
    matches = book["Matches"]
    ranks = book["Final Ranks"]
    m_head = [str(c.value).strip() if c.value is not None else "" for c in matches[1]]
    r_head = [str(c.value).strip() if c.value is not None else "" for c in ranks[1]]
    m_at = {name: i for i, name in enumerate(m_head)}
    r_at = {name: i for i, name in enumerate(r_head)}

    # What the bracket says, and one template row per event to inherit from.
    podium: dict[tuple, dict[int, tuple[str, str | None]]] = defaultdict(dict)
    template: dict[tuple, list] = {}
    known_ids: dict[tuple, dict[str, str]] = defaultdict(dict)
    for row in matches.iter_rows(min_row=2, values_only=True):
        record = dict(zip(m_head, row))
        key = event_key(record)
        template.setdefault(key, list(row))
        for column, name_column in (("aai-id1", "archer1"), ("aai-id2", "archer2")):
            printed = clean_text(record.get(name_column))
            found = clean_text(record.get(column))
            if printed and found:
                known_ids[key].setdefault(name_key(printed), found)
        places = FROM_MATCH.get(clean_text(record.get("Round")) or "")
        winner = clean_text(record.get("winner"))
        if not places or not winner:
            continue
        one = clean_text(record.get("archer1"))
        two = clean_text(record.get("archer2"))
        loser = two if name_key(winner) == name_key(one or "") else one
        podium[key][places[0]] = (winner, clean_text(record.get("aai-winner")))
        if loser:
            podium[key][places[1]] = (loser, known_ids[key].get(name_key(loser)))

    # Positions already recorded, so nothing is overwritten.
    held: dict[tuple, set[int]] = defaultdict(set)
    for row in ranks.iter_rows(min_row=2, values_only=True):
        record = dict(zip(r_head, row))
        position = record.get("Position")
        if isinstance(position, int):
            held[event_key(record)].add(position)

    added: list[tuple] = []
    for key, places in sorted(podium.items()):
        for position in (1, 2, 3):
            if position in held[key] or position not in places:
                continue
            name, aai = places[position]
            added.append((key, position, name, aai, "the bracket"))

    for (fragment, bow, gender, level), places in FROM_THE_PAGE.items():
        matched = [
            key for key in template
            if fragment in (key[0] or "") and key[2] == bow
            and key[3] == gender and key[4] == level
        ]
        if len(matched) != 1:
            print(f"   [WARN] {fragment} {bow} {gender} {level}: "
                  f"{len(matched)} event(s) matched")
            continue
        key = matched[0]
        for position, name in sorted(places.items()):
            if position in held[key] or any(
                a[0] == key and a[1] == position for a in added
            ):
                continue
            aai = known_ids[key].get(name_key(name)) or FROM_THE_PAGE_IDS.get(name)
            added.append((key, position, name, aai, "the document"))

    added.sort(key=lambda a: (a[0], a[1]))
    for key, position, name, aai, why in added:
        print(f"   {key[0][:40]:42} {key[2]} {key[3][:6]:7}{key[4][:10]:11} "
              f"{MEDAL[position]:7} {name[:30]:32} {str(aai or '-'):11} ({why})")

    missing_id = [a for a in added if not a[3]]
    if missing_id:
        print(f"\n   {len(missing_id)} medallist(s) with no AAI id:")
        for key, position, name, _aai, _why in missing_id:
            print(f"      {MEDAL[position]:7} {name} at {key[0][:44]}")

    print(f"\n   {len(added)} placing(s) to add")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        book.close()
        return 0
    if not added:
        book.close()
        print("\nnothing to add")
        return 0

    for key, position, name, aai, _why in added:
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
        new[r_at["Athlete Name"]] = name
        new[r_at["AAI ID"]] = aai
        new[r_at["Medal"]] = MEDAL[position]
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
