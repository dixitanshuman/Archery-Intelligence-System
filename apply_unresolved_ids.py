"""The operator's ids for the nine qualification rows the loader could not resolve.

Each of these names matches several archers on the roster, so the loader
refused to pick one and did not load the row at all. The operator supplied the
id for each on 2026-08-21.

Rows are matched on competition, date and category rather than on the name
alone, because two of these are the *same name at the same competition*: two
different Kirans shot the Khelo India University Games. Their ids were given
against a list whose entries were indistinguishable, so the split is made on
the one signal that does separate them - the roster has AAI-5518 registered
Recurve and AAI-2775 Indian Round, and the two rows are a Recurve 70m and a
Compound 50m. That is weak evidence on its own (archers in this corpus do shoot
outside the category they registered in) but it is the only evidence there is,
and it is recorded here so it can be corrected rather than rediscovered.

    python apply_unresolved_ids.py --dry-run
    python apply_unresolved_ids.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

MASTER = Path("Results/Master_Results.xlsx")

#: name, comp date, event name, distance, aai id, why
DECISIONS: list[tuple[str, str, str, str, str, str]] = [
    ("Atharva Sharma", "01-02-2025", "Recurve", "70m", "AAI-8256",
     "the elder of two Rajasthan archers of this name"),
    ("Kiran", "01-02-2025", "Compound", "50m", "AAI-7669",
     "Kiran of Delhi, at the 38th National Games"),
    ("Kiran", "24-11-2025", "Recurve", "70m", "AAI-5518",
     "the roster registers AAI-5518 as Recurve"),
    ("Kiran", "24-11-2025", "Compound", "50m", "AAI-2775",
     "the other Kiran of Haryana at the same games"),
    ("Manjot Kaur", "24-11-2025", "Recurve", "70m", "AAI-7439", ""),
    ("Nitesh", "10-08-2024", "Recurve", "70m", "AAI-1281", ""),
    ("Parneet Kaur", "24-11-2025", "Compound", "50m", "AAI-2068", ""),
    ("RAKESH KUMAR", "24-11-2025", "Recurve", "70m", "AAI-2206", ""),
    ("Rakesh Kumar", "14-01-2025", "Recurve", "70m", "AAI-2206",
     "the same archer, a year earlier as a Junior"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    book = load_workbook(MASTER)
    table = book["Master"]
    head = [str(c.value).strip() for c in table[1]]
    at = {name: i for i, name in enumerate(head)}

    written = 0
    for name, when, event, distance, aai, why in DECISIONS:
        hits = [
            row for row in table.iter_rows(min_row=2)
            if str(row[at["Name"]].value or "").strip().casefold() == name.casefold()
            and str(row[at["Comp_Date"]].value or "").strip() == when
            and str(row[at["Event Name"]].value or "").strip() == event
            and str(row[at["Event Distance"]].value or "").strip() == distance
            and not str(row[at["AAI_ID"]].value or "").strip()
        ]
        if len(hits) != 1:
            print(f"   SKIPPED {name} {when} {event} {distance}: "
                  f"matched {len(hits)} row(s), expected 1")
            continue
        print(f"   {name[:16]:18} {when} {event:9} {distance:5} -> {aai}"
              + (f"   ({why})" if why else ""))
        if not args.dry_run:
            hits[0][at["AAI_ID"]].value = aai
        written += 1

    if args.dry_run:
        print(f"\n--dry-run: {written} row(s) would be filled")
        return 0
    if not written:
        print("\nnothing to write")
        return 0
    shutil.copy(MASTER, MASTER.with_name(MASTER.stem + ".before-unresolved.xlsx"))
    book.save(MASTER)
    print(f"\n{written} row(s) filled")
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
