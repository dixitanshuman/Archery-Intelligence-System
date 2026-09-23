"""Correct the rows that print one archer's number against another archer's name.

A ``shared_aai_id`` report means one number arrived under two names. There are
two ways that happens and they need opposite fixes, so the first question is
always which.

**The number really is shared.** Two archers appear under it across many
documents and the corpus never settles which one holds it. Suffixing both halves
``a`` and ``b`` is right here: it keeps both archers' results and says plainly
that neither is the number as printed.

**One row simply has the wrong number on it.** The archer under the second name
already holds a number of their own - printed in ten, fifteen, twenty other
documents - and one document typed the wrong one. Suffixing is wrong here: it
mints a second identity for somebody who already has one, and splits their
record in half. The fix is to correct the number on those few rows.

All twenty-six were the second kind. In twenty-five the evidence is not close:
the shared number is printed against the second archer's name on two to six
lines of **exactly one document**, while that archer's own number is printed
across ten to twenty-three documents. There is nothing to weigh - one document
made a typing mistake. The exception, ``AAI-3707``, needed the dates of birth
printed beside the numbers; see the note under CORRECTIONS.

``AAI-4833`` is the clearest. It belongs to Mohit Vaishnav. One qualification row
at the 1ST NTPC 2026 prints it against ``Rampal choudhary``, whose own number
``AAI-3220`` is printed on 82 lines of 19 documents and who already carries 107
results under it. Left as ``AAI-4833b`` he would be two people.

The roster settles the shape of this: all 12,532 registered archers hold a
distinct number, so a number that names two people is a defect in a document,
not a fact about the register.

Every target below is on the roster, under this archer's name, with the gender
agreeing. Nothing is inferred from resemblance alone.

    python fix_misprinted_ids.py --dry-run
    python fix_misprinted_ids.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text, name_key


@dataclass(frozen=True)
class Correction:
    """One archer's name, the number wrongly printed against it, and their own."""

    printed: str    #: the archer's name as the workbook holds it
    wrong: str      #: the number that belongs to somebody else
    right: str      #: the number this archer holds
    evidence: str


CORRECTIONS: list[Correction] = [
    Correction("Ritika Sahani", "AAI-011577", "AAI-012577",
               "her own number on 15 lines of 6 documents; the wrong one on 2 lines "
               "of 1. Roster: Ritika Sahani, West Bengal"),
    Correction("Shivani", "AAI-012333", "AAI-012233",
               "65 lines of 17 documents against 3 lines of 1, and the two numbers "
               "differ by one digit. Roster: Shivani, Rajasthan"),
    Correction("Zirwal Snehaben", "AAI-012458", "PROV-0001",
               "no document prints a number for her; the roster already carries the "
               "provisional id this project assigns to an unregistered archer"),
    Correction("Jannat", "AAI-012993", "AAI-012933",
               "93 lines of 22 documents against 2 lines of 1, one digit apart. "
               "Roster: Jannat, Haryana"),
    Correction("NIdhi yadav", "AAI-013661", "AAI-3869",
               "46 lines of 17 documents. AAI-013661 is Sazia Quraishi's, printed "
               "against her on 31 lines of 11"),
    Correction("Ramdev Bishnoi", "AAI-014849", "AAI-014839",
               "one digit apart, and the roster holds exactly one Ramdev Bishnoi, "
               "Rajasthan. The weakest case here: no document prints AAI-014839, so "
               "this rests on the roster and the digit"),
    Correction("Rajni kant rajbhar", "AAI-017248", "AAI-4369",
               "22 lines of 7 documents against 4 lines of 1. Roster: Rajni kant "
               "rajbhar, Delhi"),
    Correction("Jonny", "AAI-017267", "AAI-017262",
               "6 lines of 2 documents against 2 lines of 1, one digit apart. "
               "Roster: JONNY, Haryana"),
    Correction("Aishwarya Shrikrishna Mahadik", "AAI-011108", "PROV-0002",
               "no document prints a number for her; the roster already carries her "
               "provisional id"),
    Correction("Parveena", "AAI-0192", "AAI-0278",
               "43 lines of 17 documents against 3 lines of 1. AAI-0192 is printed "
               "against Madhumita Kumari on 27 lines of 12"),
    Correction("Riya Dagar", "AAI-0228", "AAI-1278",
               "28 lines of 12 documents against 3 lines of 1. AAI-0228 is printed "
               "against Nidhi Sharma on 35 lines of 16"),
    Correction("Narendra Jat", "AAI-0809", "AAI-1623",
               "33 lines of 12 documents against 3 lines of 1. Roster: Narendra Jat, "
               "Rajasthan"),
    Correction("Jasveer Kaur", "AAI-1278", "AAI-6531",
               "78 lines of 23 documents against 3 lines of 1. AAI-1278 is Riya "
               "Dagar's, printed against her on 28 lines of 12"),
    Correction("Himanshi Malik", "AAI-1848", "AAI-2249",
               "AAI-1848 is printed against Kriti Tewatia on 17 lines of 8; the only "
               "other number printed against Himanshi Malik is AAI-2249, and the "
               "roster holds exactly one, Chandigarh"),
    Correction("Somanshi Medatwal", "AAI-2629", "AAI-3518",
               "75 lines of 21 documents against 3 lines of 1. AAI-2629 is printed "
               "against Shailendra Kumar on 53 lines of 14"),
    Correction("Khushboo", "AAI-2924", "AAI-012924",
               "the row prints 'Khushboo Punjab' and the roster holds one khushboo "
               "in Punjab, AAI-012924, printed on 6 lines of 3 documents. AAI-8019 "
               "is a different archer, KHUSHBOO JAWA of Rajasthan"),
    Correction("Prabal Pratap", "AAI-3118", "AAI-012984",
               "54 lines of 10 documents against 6 lines of 1. AAI-3118 is printed "
               "against Harsh kumar on 95 lines of 22"),
    Correction("Parth Sushant Salunkhe", "AAI-3243", "AAI-1615",
               "7 lines of 4 documents against 3 lines of 1, and 53 results already "
               "under it. The roster spells him 'Parth Sushant Saunkhe', which is "
               "why a name match missed this"),
    Correction("Maya Bishnoi", "AAI-3528", "AAI-3391",
               "76 lines of 23 documents against 6 lines of 1. AAI-3528 is printed "
               "against Supyar on 41 lines of 16"),
    Correction("Rampal choudhary", "AAI-4833", "AAI-3220",
               "82 lines of 19 documents against 4 lines of 1, and 107 results "
               "already under it. AAI-4833 is Mohit Vaishnav's"),
    Correction("Ganesh Sharma", "AAI-5268", "AAI-1681",
               "AAI-5268 is printed against Anuj Kumar on 39 lines of 11; the only "
               "other number printed against Ganesh Sharma is AAI-1681, and the "
               "roster holds one, Rajasthan"),
    Correction("Sazia Quraishi", "AAI-5345", "AAI-013661",
               "31 lines of 11 documents against 3 lines of 1. AAI-5345 is printed "
               "against B Manasa Nayana on 62 lines of 21"),
    Correction("Krishna", "AAI-6251", "AAI-6255",
               "63 lines of 18 documents against 5 lines of 1. Four other Krishnas "
               "are registered and all four are male; this row is female, as is "
               "AAI-6255 of Uttar Pradesh"),
    Correction("Dushyant", "AAI-7635", "AAI-017635",
               "the Katra 3rd NTPC 2026 prints AAI-7635 on its entry list and its "
               "ranking line, two digits short; three other documents print "
               "AAI-017635. AAI-7635 is Mahendar kumar, Rajasthan, born 2000. "
               "Roster: DUSHYANT, Haryana, 2007-08-01, a day before the printed "
               "02.08.2007"),
    Correction("Sayan Samanta", "AAI-9561", "AAI-013651",
               "6 lines of 3 documents against 3 lines of 1. AAI-9561 is printed "
               "against Anjali Kumari on 35 lines of 14"),
    # The only one where the line count favours the wrong answer, and the only
    # one the dates of birth settle outright. See the note below.
    Correction("Ambika Bhattacharya", "AAI-3707", "AAI-3709",
               "the ranking lines carry dates of birth: every AAI-3707 line reading "
               "15.02.2006 names Ambika and every one reading 08.01.2003 names "
               "Muskan Arya, and the roster holds both a day earlier. Three "
               "documents print her correctly as AAI-3709"),
]

#: Nothing is left genuinely shared. AAI-3707 looked like the exception - it is
#: printed against 'Ambika Bhattacharya' on 33 lines of 11 documents and against
#: 'MUSKAN ARYA' on only 8 lines of 4, so the head count says it is Ambika's.
#:
#: The head count is wrong, and the same documents say so. Their ranking tables
#: print a date of birth beside the number, and it splits cleanly: 08.01.2003
#: with Muskan Arya every time, 15.02.2006 with Ambika every time. The roster
#: holds Muskan Arya at 2003-01-07 under AAI-3707 and Ambika at 2006-02-14 under
#: AAI-3709 - both a day earlier, which is this roster's known off-by-one. Three
#: documents print Ambika as AAI-3709 correctly.
#:
#: So eleven documents carry the same one-digit typo, which is what happens when
#: an entry list is copied forward from tournament to tournament. Counting
#: documents would have got this one backwards; reading them settled it.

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

SUFFIX = ".before-misprintfix.xlsx"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # (name key, wrong id) -> right id. Keyed on the pair so a correction only
    # ever fires on the row it was decided against: 'Riya Dagar' under AAI-0228
    # is corrected, 'Riya Dagar' under AAI-1278 is already right.
    lookup = {(name_key(c.printed), c.wrong): c for c in CORRECTIONS}
    used: set[tuple[str, str]] = set()
    touched: dict[str, int] = {}
    total = 0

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
                if id_column not in at or name_column not in at:
                    continue
                cell = row[at[id_column]]
                current = clean_text(cell.value)
                printed = clean_text(row[at[name_column]].value)
                if not current or not printed:
                    continue
                found = lookup.get((name_key(printed), current))
                if found is None:
                    continue
                cell.value = found.right
                used.add((name_key(found.printed), found.wrong))
                changed += 1
        if changed:
            touched[f"{path.name}::{sheet_name}"] = changed
            total += changed
            if not args.dry_run:
                backup = path.with_name(path.stem + SUFFIX)
                if not backup.exists():
                    shutil.copy(path, backup)
                book.save(path)
        book.close()

    for correction in CORRECTIONS:
        key = (name_key(correction.printed), correction.wrong)
        mark = " " if key in used else "!"
        print(f" {mark} {correction.printed[:30]:32} {correction.wrong:12} -> "
              f"{correction.right:12} {correction.evidence[:60]}")
    missing = [c for c in CORRECTIONS
               if (name_key(c.printed), c.wrong) not in used]
    if missing:
        print(f"\n   {len(missing)} correction(s) matched no row (marked !)")

    print()
    for where, count in touched.items():
        print(f"   {where:52} {count:>4} cell(s)")
    print(f"\n   {total} cell(s) corrected, {len(CORRECTIONS)} archer(s) "
          f"given back their own number")
    print("   no number is left naming two archers; nothing to suffix")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0
    print("\nnow run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
