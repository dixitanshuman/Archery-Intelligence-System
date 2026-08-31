"""Repair the final placings whose archer column holds something else.

Thirteen placings carry no AAI id. Nine of them are not damaged names at all -
they are the *state* column read as the archer, so the 3rd Khelo India women's
compound event finishes with Delhi second and Telangana third. Reading pages 12
and 13 of that document settles every one, and the state each row printed turns
out to match the real archer's state in all nine cases, which is what a column
slip looks like.

The same slip cost that event seven placings outright. Where the unit read was
``Maharashtra`` or ``ESIC CSCB`` the extractor recognised a non-person and
dropped the row, which is the right instinct applied to the wrong column - so
the event has no gold medallist at all. Those seven are added back from the same
two pages.

The remaining four are ordinary damage. ``Krati Sw:`` is Krati Swami, tenth in
the senior compound women at the 2nd NTPC 2025; ``sig eueuy`` is Ananya Bisht,
sixteenth in the sub-junior recurve girls at the same competition. Both names
are printed intact in their own brackets, and both archers already carry an id
elsewhere in the same document. The two ``Harsh kumar`` rows are the ambiguity
the roster could not settle - two archers of that name - and both are filled by
``fill_missing_athlete_ids.py``, which holds every decision taken from a ranking
page rather than a bracket.

    python fix_final_ranks.py --dry-run
    python fix_final_ranks.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

from database.loader import clean_text

PATH = Path("Results/Master_Results_Elimination.xlsx")
SHEET = "Final Ranks"
SUFFIX = ".before-rankfix.xlsx"

VIJAYAWADA = "3rd Khelo India National Ranking for Women Archery Tourn"
DEHRADUN = "2nd NTPC National Ranking Archery Tournament-2025"

#: (competition fragment, event, gender, level, position) -> (name, aai id)
#: Everything here is read off the document's own ranking column.
REPAIRS: dict[tuple[str, str, str, str, int], tuple[str, str]] = {
    (VIJAYAWADA, "Compound", "Female", "Senior", 2): ("Akshita", "AAI-0300"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 3): ("Taniparthi Chikitha", "AAI-4445"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 4): ("B MANASA NAYANA", "AAI-5345"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 5): ("Maya Bishnoi", "AAI-3391"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 8): ("S.P.DIKSHITHA", "AAI-4247"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 9): ("ANJANI KUMARI", "AAI-6123"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 10): ("Trisha Deb", "AAI-0209"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 11): ("Madhumita kumari", "AAI-0192"),
    (VIJAYAWADA, "Compound", "Female", "Senior", 14): ("Nibedita Ghosh", "AAI-8720"),
    (DEHRADUN, "Compound", "Female", "Senior", 10): ("Krati Swami", "AAI-3698"),
    (DEHRADUN, "Recurve", "Female", "Sub Junior", 16): ("Ananya Bisht", "AAI-011972"),
}

#: The placings the same slip removed, with the page each is printed on.
#: position -> (name, aai id, medal, page)
ADDITIONS: dict[int, tuple[str, str, str | None, int]] = {
    1: ("PATHAN MAHEK JAKIRKHAN", "AAI-0339", "Gold", 12),
    6: ("Purva Bokade", "AAI-1140", None, 12),
    7: ("Purvasha Shende", "AAI-1386", None, 12),
    12: ("VINAYA BABA NARNAWARE", "AAI-0337", None, 13),
    13: ("Reshma Banerjee", "AAI-6153", None, 13),
    15: ("Mansi vijay thete", "AAI-0327", None, 13),
    16: ("Neera sihoria", "AAI-1700", None, 13),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    book = load_workbook(PATH)
    sheet = book[SHEET]
    head = [str(c.value).strip() if c.value is not None else "" for c in sheet[1]]
    at = {name: i for i, name in enumerate(head)}

    def identity(row) -> tuple[str, str, str, str, int] | None:
        position = clean_text(row[at["Position"]].value)
        if not position or not str(position).isdigit():
            return None
        return (
            clean_text(row[at["Comp_Name"]].value) or "",
            clean_text(row[at["Event Name"]].value) or "",
            clean_text(row[at["Gender"]].value) or "",
            clean_text(row[at["Event Level"]].value) or "",
            int(position),
        )

    repaired = 0
    template = None
    for row in sheet.iter_rows(min_row=2):
        key = identity(row)
        if key is None:
            continue
        if VIJAYAWADA in key[0] and key[1:4] == ("Compound", "Female", "Senior"):
            template = [cell.value for cell in row]
        found = next(
            (value for wanted, value in REPAIRS.items()
             if wanted[1:] == key[1:] and wanted[0] in key[0]),
            None,
        )
        # Only a placing that carries no id is repaired. Two competitions in
        # this corpus share the first thirty characters of their name, and an
        # earlier version of this matched both - so the guard is not academic.
        if found is None or clean_text(row[at["AAI ID"]].value):
            continue
        name, aai = found
        row[at["Athlete Name"]].value = name
        row[at["AAI ID"]].value = aai
        repaired += 1
        print(f"   {key[0][:44]:46} {key[1]} {key[2]} {key[3][:10]:11} "
              f"pos {key[4]:>2} -> {name} {aai}")

    if repaired != len(REPAIRS):
        print(f"   [WARN] {len(REPAIRS)} repair(s) on file but {repaired} row(s) matched")

    added = 0
    if template is None:
        print("\n   no template row for the Vijayawada event; nothing added")
    else:
        for position, (name, aai, medal, page) in sorted(ADDITIONS.items()):
            new = list(template)
            new[at["Position"]] = position
            new[at["Athlete Name"]] = name
            new[at["AAI ID"]] = aai
            new[at["Medal"]] = medal
            new[at["Page"]] = page
            new[at["record_index"]] = None
            sheet.append(new)
            added += 1
            print(f"   added   pos {position:>2}  {name[:32]:34} {aai:11} "
                  f"{medal or '':7} page {page}")

    print(f"\n   {repaired} placing(s) repaired, {added} added")
    if args.dry_run:
        print("\n--dry-run: nothing written")
        book.close()
        return 0
    backup = PATH.with_name(PATH.stem + SUFFIX)
    if not backup.exists():
        shutil.copy(PATH, backup)
    book.save(PATH)
    book.close()
    print("\nnow run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
