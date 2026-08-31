"""Download international tables out of Postgres, on demand.

Postgres holds the international results; this is how a copy of them leaves it.
Spreadsheets are an output here rather than a stage in the pipeline - nothing
reads them back in - so they are produced when somebody wants to look at
something and not otherwise.

    python export_international.py                     # the four result tables
    python export_international.py --table wa_athletes # just one
    python export_international.py --list              # what can be exported
    python export_international.py --sql "select ..."  # anything else
    python export_international.py --all               # including the arrows

Views are exportable as well as tables, and are usually the better choice: the
``v_wa_*`` views carry the competition and category flattened into every row,
where the raw tables carry an event id that means nothing on its own.

**Format follows size.** Anything that could exceed Excel's 1,048,576-row limit
is written as CSV automatically - the two arrow tables run to millions of rows,
and a workbook would either fail or, worse, silently truncate.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from openpyxl import Workbook

from database.connection import connect

OUT = Path("Results/international_export")

#: The everyday exports: results with their context already joined in.
DEFAULT_TABLES = (
    "v_wa_qualification",
    "v_wa_match_participants",
    "v_wa_final_ranks",
    "wa_athletes",
)

#: Everything worth exporting, in dependency order.
KNOWN = DEFAULT_TABLES + (
    "wa_competitions", "wa_events", "wa_elimination_matches",
    "wa_qualification", "wa_final_ranks", "v_wa_events",
    "v_india_international", "wa_match_arrows", "wa_qualification_arrows",
)

#: Beyond this a workbook is the wrong container - Excel stops at 1,048,576
#: rows and truncating a million arrows without saying so would be worse than
#: refusing. CSV has no such limit.
SHEET_LIMIT = 500_000


def _export(conn, name: str, sql: str, out_dir: Path) -> tuple[Path, int]:
    with conn.cursor() as cur:
        cur.execute(f"select count(*) as n from ({sql}) as counted")
        total = int(cur.fetchone()["n"])

    out_dir.mkdir(parents=True, exist_ok=True)
    if total > SHEET_LIMIT:
        path = out_dir / f"{name}.csv"
        with conn.cursor() as cur, path.open("w", newline="", encoding="utf-8") as fh:
            cur.execute(sql)
            writer = csv.writer(fh)
            writer.writerow([d[0] for d in cur.description])
            for row in cur:
                writer.writerow(list(row.values()))
        return path, total

    path = out_dir / f"{name}.xlsx"
    book = Workbook(write_only=True)
    sheet = book.create_sheet(name[:31])
    with conn.cursor() as cur:
        cur.execute(sql)
        sheet.append([d[0] for d in cur.description])
        for row in cur:
            sheet.append(list(row.values()))
    book.save(path)
    return path, total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--table", action="append", dest="tables",
                        help="table or view to export; repeatable")
    parser.add_argument("--all", action="store_true",
                        help="export everything, arrows included")
    parser.add_argument("--sql", help="export the result of an arbitrary query")
    parser.add_argument("--name", default="query",
                        help="file name to use with --sql")
    parser.add_argument("--list", action="store_true",
                        help="show what can be exported, with row counts")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    rule = "=" * 72
    with connect(readonly=True) as conn:
        if args.list:
            print(f"\n{rule}\nEXPORTABLE\n{rule}")
            for name in KNOWN:
                with conn.cursor() as cur:
                    try:
                        cur.execute(f"select count(*) as n from {name}")
                        count = int(cur.fetchone()["n"])
                    except Exception:
                        conn.rollback()
                        continue
                mark = " *" if name in DEFAULT_TABLES else "  "
                print(f" {mark} {name:28} {count:>12,}")
            print("\n  * exported by default")
            print(rule + "\n")
            return 0

        if args.sql:
            targets = [(args.name, args.sql)]
        else:
            names = args.tables or (KNOWN if args.all else DEFAULT_TABLES)
            targets = [(n, f"select * from {n}") for n in names]

        print(f"\n{rule}\nEXPORTING FROM POSTGRES\n{rule}")
        for name, sql in targets:
            try:
                path, total = _export(conn, name, sql, args.out)
            except Exception as exc:
                conn.rollback()
                print(f"  FAILED {name}: {str(exc)[:70]}")
                continue
            print(f"  {total:>12,}  {path}")
        print(rule + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
