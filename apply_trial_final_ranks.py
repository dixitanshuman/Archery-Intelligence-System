"""A selection trial's final ranking is its combined standing, not its bracket.

The operator's rule, 2026-09-08: **for a selection trial, the final rank is the
last table, the one that ranks eight archers.** That table is the whole point of
a trial - it adds Event-1, Event-2 and Event-3 together and the sum decides who
is selected - and it is a different ordering from any single phase within it.

The two genuinely disagree, which is why this exists rather than being a
formatting detail. At the 1st Open Selection Trial the bracket's podium reads
Dhiraj, Yashdeep Bhoge, Aarav Punia; the standing reads Dhiraj, Atanu Das,
Yashdeep Bhoge. Atanu Das finished second in the trial and is not on the
bracket's podium at all, because he lost a match and still out-scored the field
across the three events.

So for selection trials only, the bracket-derived rows in `Final Ranks` are
replaced by the standing. **Medals go with them.** A trial awards selection,
not medals; the gold/silver/bronze on those rows were the bracket's, and
keeping them beside a different ordering would say an archer finished second
and won gold in the same event.

Every other competition type is untouched. A ranking tournament's placings
still come from its bracket, via `derive_medals.py` and `derive_placings.py`,
and this runs after both so it replaces their work for trials rather than
racing it.

**The masters stay the system of record.** This rewrites the Excel sheet, and
Postgres is rebuilt from it by `build_database.py --refresh` afterwards.

    python apply_trial_final_ranks.py --dry-run
    python apply_trial_final_ranks.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

RESULTS = Path("Results")
COMPETITIONS = RESULTS / "Master_Competitions.xlsx"
STANDINGS = RESULTS / "Master_Results_TrialStandings.xlsx"
ELIMINATION = RESULTS / "Master_Results_Elimination.xlsx"
SUFFIX = ".before-trial-final-ranks.xlsx"

#: The competition type this rule applies to, read from the competition master
#: rather than from the filename: one trial is filed as "Assessment Trail",
#: spelled with an A, and matching on the name would miss it.
TRIAL = "Selection Trial"

#: What the standing's rows are called in the Phase column. The elimination
#: rows say "Individual Elimination"; these did not come from a bracket and
#: must not claim to have.
PHASE = "Combined Standing"

#: What the rows this writes are called in Final Ranks. ``derive_placings.py``
#: reads it to tell a combined standing from a placing the bracket decided.
RECORD_TYPE = "Trial Standing"


def read_sheet(path: Path, title: str) -> tuple[list[str], list[tuple]]:
    book = load_workbook(path, read_only=True)
    sheet = book[title]
    rows = sheet.iter_rows(values_only=True)
    header = [str(h or "").strip() for h in next(rows)]
    body = list(rows)
    book.close()
    return header, body


def key_of(row: tuple, index: dict[str, int]) -> tuple[str, str]:
    """A competition is its name *and* its date.

    Two documents in this archive are both called "4th NTPC National Ranking
    Archery Tournament", a year apart. Keying on the name alone has conflated
    them before.
    """
    return (str(row[index["Comp_Name"]] or "").strip(),
            str(row[index["Comp_Date"]] or "").strip())


def category_of(bow: str, gender: str, level: str) -> str:
    """The elimination master's own spelling: "Recurve Women Senior"."""
    side = "Men" if str(gender).strip().lower().startswith("m") else "Women"
    return f"{bow} {side} {level}".strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    header, rows = read_sheet(COMPETITIONS, "Competitions")
    index = {name: i for i, name in enumerate(header)}
    trials = {key_of(row, index) for row in rows
              if str(row[index["Comp Type"]] or "").strip() == TRIAL}
    if not trials:
        print("no selection trials in the competition master")
        return 1
    print(f"  {len(trials)} selection trial(s)")

    stand_header, stand_rows = read_sheet(STANDINGS, "Trial Standings")
    si = {name: i for i, name in enumerate(stand_header)}
    by_competition: dict[tuple[str, str], list[tuple]] = defaultdict(list)
    for row in stand_rows:
        by_competition[key_of(row, si)].append(row)
    print(f"  {len(stand_rows)} standing row(s) across "
          f"{len(by_competition)} competition(s)")

    final_header, final_rows = read_sheet(ELIMINATION, "Final Ranks")
    fi = {name: i for i, name in enumerate(final_header)}

    kept = [row for row in final_rows if key_of(row, fi) not in trials]
    removed = len(final_rows) - len(kept)

    # Built in the Final Ranks column order, so the sheet stays one shape.
    written: list[list] = []
    covered: set[tuple[str, str]] = set()
    for competition, standing in sorted(by_competition.items()):
        if competition not in trials:
            print(f"    skipped, not typed as a trial: {competition[0][:48]}")
            continue
        covered.add(competition)
        for row in standing:
            values = {
                "source_file": row[si["source_file"]],
                "record_type": RECORD_TYPE,
                "Comp_Name": row[si["Comp_Name"]],
                "Comp_Date": row[si["Comp_Date"]],
                "Venue": row[si["Venue"]],
                "Phase": PHASE,
                "Event Name": row[si["Event Name"]],
                "Event Level": row[si["Event Level"]],
                "Event Distance": row[si["Event Distance"]],
                "Gender": row[si["Gender"]],
                "Category": category_of(str(row[si["Event Name"]] or ""),
                                        str(row[si["Gender"]] or ""),
                                        str(row[si["Event Level"]] or "")),
                "Position": row[si["Rank"]],
                "Athlete Name": row[si["Name"]],
                "AAI ID": row[si["AAI_ID"]],
                # A trial awards selection, not medals.
                "Medal": None,
                "Page": row[si["Page"]],
                "min_confidence": 1,
            }
            written.append([values.get(name) for name in final_header])

    missing = trials - covered
    print(f"\n  {removed} bracket-derived row(s) removed from the trials")
    print(f"  {len(written)} standing row(s) written in their place")
    if missing:
        print(f"\n  {len(missing)} trial(s) have no standing and keep whatever "
              f"they had:")
        for name, day in sorted(missing):
            print(f"    {day}  {name[:58]}")

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return 0

    shutil.copy2(ELIMINATION, ELIMINATION.with_suffix(SUFFIX))
    book = load_workbook(ELIMINATION)
    sheet = book["Final Ranks"]
    if sheet.max_row > 1:
        sheet.delete_rows(2, sheet.max_row - 1)
    for row in kept:
        sheet.append(row)
    for row in written:
        sheet.append(row)
    book.save(ELIMINATION)
    book.close()

    print(f"\n  Final Ranks: {len(final_rows)} -> {len(kept) + len(written)} row(s)")
    print(f"  backup kept as {ELIMINATION.with_suffix(SUFFIX).name}")
    print("\nnow run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
