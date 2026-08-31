"""Record the spellings the operator confirmed are one archer, 2026-08-21.

The loader reports ``shared_aai_id`` when one id arrives under two names it
cannot reconcile, and splits them into separate athletes rather than guessing.
That is the right default - merging two real people silently is not recoverable
- but it means a scan-damaged spelling is re-reported on every load until
somebody says otherwise.

The operator reviewed the 27 whose two spellings resemble each other and
confirmed all of them, including the two put to them as genuinely uncertain:
``Ramsha``/``Raksha yadav`` and ``Disha``/``Tisha Rani``, either of which could
have been two people rather than one letter misread.

Written to ``confirmed_aliases.csv``, which the loader now reads. Each row is
scoped to the id it was confirmed against, never a global rename.

    python confirm_shared_id_aliases.py --dry-run
    python confirm_shared_id_aliases.py
"""

from __future__ import annotations

import argparse
import csv
import difflib
import re
import sys
from pathlib import Path

import psycopg

from database.loader import name_key
from database.settings import DatabaseSettings

ALIASES = Path("confirmed_aliases.csv")

#: How alike two spellings must be to have been in the batch the operator saw.
#: 0.65 is where the list was cut when it was put to them; it admits
#: ``ARNAV MANIK MASAL``/``Amav Masal`` (0.67) and stops short of
#: ``ARJUN MAHESH KADAM``/``Aishwarya Shrikrishna Mahadik`` (0.38).
THRESHOLD = 0.65

_SHARED = re.compile(r"(AAI-\S+|PROV-\S+) is used by both '([^']+)' and '([^']+)'")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    settings = DatabaseSettings.load()
    with psycopg.connect(settings.database_url) as conn:
        messages = [
            m for (m,) in conn.execute(
                "select message from data_quality_issues "
                "where code = 'shared_aai_id' and resolved_at is null "
                "order by message"
            ).fetchall()
        ]

    existing: set[tuple[str, str]] = set()
    rows: list[list[str]] = []
    if ALIASES.exists():
        with ALIASES.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, ["aai_id", "alias_name", "note"])
            for row in reader:
                if len(row) >= 2:
                    existing.add((row[0].strip(), name_key(row[1])))
                    rows.append(row)
    else:
        header = ["aai_id", "alias_name", "note"]

    added = 0
    for message in messages:
        found = _SHARED.search(message)
        if not found:
            continue
        aai, held, other = found.groups()
        if difflib.SequenceMatcher(
            None, held.casefold(), other.casefold()
        ).ratio() < THRESHOLD:
            continue
        if (aai, name_key(other)) in existing:
            print(f"   already on file: {aai} {other}")
            continue
        rows.append([aai, other,
                     f"confirmed 2026-08-21: {aai} {held} also appears as {other}"])
        existing.add((aai, name_key(other)))
        print(f"   {aai:12} {held[:32]:34} = {other[:32]}")
        added += 1

    if args.dry_run:
        print(f"\n--dry-run: {added} alias(es) would be added")
        return 0
    if not added:
        print("\nnothing to add")
        return 0

    with ALIASES.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"\n{added} alias(es) added; {len(rows)} row(s) in {ALIASES}")
    print("now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
