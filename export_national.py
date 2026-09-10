"""Download the national tables out of Postgres, for checking against the PDFs.

The international sibling of this script is ``export_international.py``; this
one covers everything else - the 42 national result documents and the tables
built from them. Nothing reads these files back in. They exist so a person can
put a spreadsheet next to a PDF and look.

    python export_national.py                  # everything, into Downloads/
    python export_national.py --list           # what would be written
    python export_national.py --out some/dir   # somewhere else

Three shapes of the same data are written, because verifying against a source
document and auditing a table are different jobs:

``tables/`` and ``csv/``
    The base tables exactly as stored, one file each. These carry event ids
    rather than event names, so they are the reference copy rather than the
    readable one. CSV is there as well because Excel will reinterpret a value
    like an id or a date on the way in, and the CSV cannot.

``views/``
    The same rows with the competition, category and athlete flattened into
    every row. This is what to read.

``by_competition/``
    One workbook per source PDF - 42 of them, named for the document - holding
    only that competition's rows, split into a sheet per result type. Open the
    PDF, open the workbook of the same name, and the pages line up.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from database.connection import connect

#: Where a download lands. Not Results/ - that is the corpus, this is a copy
#: somebody asked for and can delete.
OUT = Path("Downloads")

#: Excel stops at 1,048,576 rows. Nothing national comes close, but the check
#: is cheap and a silent truncation would not be.
SHEET_LIMIT = 500_000

#: The base tables, in the order a reader would want them: what was extracted,
#: then who, then the results, then the reference data the results point at.
TABLES = (
    "source_documents",
    "competitions",
    "events",
    "athletes",
    "athlete_aliases",
    "qualification_results",
    "elimination_matches",
    "final_ranks",
    "round_robin_matches",
    "round_robin_standings",
    "trial_standings",
    "benchmark_anchors",
    "benchmark_samples",
    "benchmark_categories",
    "benchmark_runs",
    "competition_types",
    "elimination_rounds",
    "age_levels",
    "data_quality_issues",
    "load_runs",
    "schema_migrations",
)

#: The readable views. The ``v_archer_*`` four union national and
#: international rows, so they are filtered - see ``_view_sql``.
VIEWS = (
    "v_qualification",
    "v_matches",
    "v_match_participants",
    "v_final_ranks",
    "v_round_robin",
    "v_round_robin_standings",
    "v_trial_standings",
    "v_events",
    "v_competition_summary",
    "v_athlete_summary",
    "v_medal_table",
    "v_archer_qualification",
    "v_archer_matches",
    "v_archer_placings",
    "v_archer_career",
)

#: Views carrying rows from both archives. Exporting them whole would hand
#: somebody international results in a file labelled national.
_MIXED = {"v_archer_qualification", "v_archer_matches", "v_archer_placings"}

#: Per-competition workbook: sheet name -> the query, keyed on competition_id.
#: Ordered as the PDF orders them - the qualification round first, then the
#: brackets, then where everybody finished.
PER_COMPETITION = (
    # The view drops the four columns a PDF check leans on hardest - the rank
    # the document prints, the X and 10 counts, and the shoot-off arrow - so
    # the base table is joined back in. printed_rank leads the ordering
    # because that, not the computed rank, is the order of the page.
    ("Qualification", """
        select v.category_label, v.distance_m, v.round_no,
               q.printed_rank, v.rank_in_event as computed_rank,
               v.name_as_printed, v.athlete_name, v.aai_id,
               v.state_association, v.score_1, v.score_2, v.total,
               q.x_count, q.ten_count, q.shoot_off_arrow,
               q.distances_recorded, v.entries_in_event,
               v.athlete_id, v.event_id, v.result_id
          from v_qualification v
          join qualification_results q on q.result_id = v.result_id
         where v.competition_id = %(cid)s
         order by v.category_label, v.round_no, q.printed_rank nulls last,
                  v.rank_in_event nulls last, v.total desc
    """),
    ("Eliminations", """
        select category_label, round, athlete1_name, score_1, score_2,
               athlete2_name, went_to_shoot_off, shoot_off_1, shoot_off_2,
               winner_name, athlete1_id, athlete2_id, winner_athlete_id,
               event_id, match_id
          from v_matches where competition_id = %(cid)s
         order by category_label, round_order, match_id
    """),
    # ``page`` is on the base table only, and it is what turns a disputed row
    # into a page number to open.
    ("Final Ranks", """
        select v.category_label, v.position, v.medal, v.athlete_name,
               v.aai_id, v.state_association, f.page,
               v.athlete_id, v.event_id, v.final_rank_id
          from v_final_ranks v
          join final_ranks f on f.final_rank_id = v.final_rank_id
         where v.competition_id = %(cid)s
         order by v.category_label, v.position
    """),
    ("Round Robin", """
        select category_label, unit, match_no, athlete_name, name_as_printed,
               aai_id, score, arrows, arrow_average, bonus_penalty,
               match_point, won, page, athlete_id, event_id
          from v_round_robin where competition_id = %(cid)s
         order by category_label, unit, match_no, athlete_name
    """),
    ("RR Standings", """
        select category_label, unit, athlete_name, name_as_printed, aai_id,
               matches_played, matches_won, total_score, total_arrows,
               arrow_average, arrow_average_rank, arrow_average_point,
               bonus_penalty_total, match_points, event_2_total_points,
               event_2_rank, page, athlete_id, event_id
          from v_round_robin_standings where competition_id = %(cid)s
         order by category_label, unit, match_points desc nulls last
    """),
    ("Trial Standings", """
        select category_label, unit, rank, rank_as_printed, selected,
               athlete_name, name_as_printed, aai_id, event_1_points,
               event_2_points, event_3_points, total_points, page,
               athlete_id, event_id
          from v_trial_standings where competition_id = %(cid)s
         order by category_label, unit, rank nulls last
    """),
    ("Events", """
        select event_id, category_label, bow_style, gender, age_level,
               distance_m
          from v_events where competition_id = %(cid)s
         order by category_label
    """),
    # Everybody the competition mentions, once, with where it mentions them.
    # The result sheets carry a name per row; this carries a person per row,
    # which is the shape an identity mistake shows up in - one archer under two
    # ids, or two archers under one.
    ("Athletes", """
        with appearing as (
            select q.athlete_id, 'qualification' as part
              from qualification_results q
              join events e on e.event_id = q.event_id
             where e.competition_id = %(cid)s
            union all
            select m.athlete1_id, 'match' from elimination_matches m
              join events e on e.event_id = m.event_id
             where e.competition_id = %(cid)s
            union all
            select m.athlete2_id, 'match' from elimination_matches m
              join events e on e.event_id = m.event_id
             where e.competition_id = %(cid)s
            union all
            select f.athlete_id, 'final rank' from final_ranks f
              join events e on e.event_id = f.event_id
             where e.competition_id = %(cid)s
            union all
            select r.athlete_id, 'round robin' from round_robin_matches r
              join events e on e.event_id = r.event_id
             where e.competition_id = %(cid)s
            union all
            select t.athlete_id, 'trial standing' from trial_standings t
              join events e on e.event_id = t.event_id
             where e.competition_id = %(cid)s
        )
        select a.aai_id, a.display_name, a.state_association,
               a.gender::text as gender, a.date_of_birth, a.is_provisional,
               count(*) filter (where p.part = 'qualification') as qualification,
               count(*) filter (where p.part = 'match') as matches,
               count(*) filter (where p.part = 'final rank') as final_ranks,
               count(*) filter (where p.part = 'round robin') as round_robin,
               count(*) filter (where p.part = 'trial standing') as trial_standings,
               a.athlete_id
          from appearing p
          join athletes a on a.athlete_id = p.athlete_id
         group by a.athlete_id, a.aai_id, a.display_name, a.state_association,
                  a.gender, a.date_of_birth, a.is_provisional
         order by a.aai_id nulls last, a.display_name
    """),
)

_HEADER_FILL = PatternFill("solid", fgColor="1F3864")
_HEADER_FONT = Font(color="FFFFFF", bold=True)


def _view_sql(name: str) -> str:
    """The query behind a view export, filtered where the view is mixed."""
    if name in _MIXED:
        return f"select * from {name} where archive = 'National'"
    if name == "v_archer_career":
        # One row per archer with national_* and international_* side by side.
        # Only the archers with a national round belong in a national export.
        return "select * from v_archer_career where national_rounds > 0"
    return f"select * from {name}"


def safe_name(name: str, limit: int = 90) -> str:
    """A filename Windows will accept, short enough to survive a deep path."""
    cleaned = re.sub(r'[<>:"/\\|?*]', "", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned[:limit].strip(" .")


def _style(sheet, columns: int) -> None:
    """Freeze the header and make it readable. Nothing clever - this is a
    spreadsheet somebody will scroll through next to a PDF."""
    sheet.freeze_panes = "A2"
    for index in range(1, columns + 1):
        cell = sheet.cell(row=1, column=index)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        sheet.column_dimensions[get_column_letter(index)].width = 18


def _cell(value):
    """openpyxl writes dates, numbers and strings; everything else - enums,
    arrays, json - has to arrive as text or the save fails."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        # The timestamps are timestamptz and psycopg hands them back in the
        # session's zone; Excel has no notion of one, and refuses the value
        # outright. Dropping the offset keeps the local wall clock, which is
        # the reading these columns are ever used for.
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return value
    return str(value)


def _write_sheet(sheet, cur) -> int:
    """Pour a cursor into a worksheet. Returns the row count."""
    headers = [d[0] for d in cur.description]
    sheet.append(headers)
    rows = 0
    for row in cur:
        sheet.append([_cell(v) for v in row.values()])
        rows += 1
    _style(sheet, len(headers))
    return rows


def _export_one(conn, name: str, sql: str, out_dir: Path, *, as_csv: bool) -> tuple[Path, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    if as_csv:
        path = out_dir / f"{name}.csv"
        with conn.cursor() as cur, path.open("w", newline="", encoding="utf-8-sig") as fh:
            cur.execute(sql)
            writer = csv.writer(fh)
            writer.writerow([d[0] for d in cur.description])
            count = 0
            for row in cur:
                writer.writerow(["" if v is None else v for v in row.values()])
                count += 1
        return path, count

    with conn.cursor() as cur:
        cur.execute(f"select count(*) as n from ({sql}) as counted")
        total = int(cur.fetchone()["n"])
    if total > SHEET_LIMIT:
        return _export_one(conn, name, sql, out_dir, as_csv=True)

    path = out_dir / f"{name}.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.title = name[:31]
    with conn.cursor() as cur:
        cur.execute(sql)
        count = _write_sheet(sheet, cur)
    book.save(path)
    return path, count


def competitions(conn) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute("""
            select c.competition_id, c.name, c.comp_date, c.date_to, c.venue,
                   c.competition_type, c.season, c.pages, c.bracket_pages,
                   s.filename, s.source_document_id
              from competitions c
              join source_documents s
                on s.source_document_id = c.source_document_id
             order by c.comp_date, c.competition_id
        """)
        return cur.fetchall()


def export_competition(conn, comp: dict, out_dir: Path, *,
                       stem: str | None = None) -> tuple[Path, dict[str, int]]:
    """One workbook for one PDF.

    *stem* names the file, defaulting to the id and the document's own name.
    `build_verification_packs.py` passes the name of the folder it is putting
    the workbook in, so the workbook and the PDF beside it read alike.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = stem or f"{comp['competition_id']:02d} {safe_name(Path(comp['filename']).stem)}"
    path = out_dir / f"{stem}.xlsx"

    book = Workbook()
    cover = book.active
    cover.title = "Competition"

    counts: dict[str, int] = {}
    for title, sql in PER_COMPETITION:
        with conn.cursor() as cur:
            cur.execute(sql, {"cid": comp["competition_id"]})
            rows = cur.fetchall()
            headers = [d[0] for d in cur.description]
        if not rows:
            # An empty sheet in every workbook would bury the ones that matter.
            continue
        sheet = book.create_sheet(title[:31])
        sheet.append(headers)
        for row in rows:
            sheet.append([_cell(v) for v in row.values()])
        _style(sheet, len(headers))
        counts[title] = len(rows)

    # The cover is filled last because it states the row counts, and those are
    # not known until the sheets are written. It stays the first sheet
    # regardless: `book.active` exists before any of them.
    cover.append(["field", "value"])
    for key in ("competition_id", "name", "comp_date", "date_to", "venue",
                "competition_type", "season", "pages", "bracket_pages",
                "source_document_id", "filename"):
        cover.append([key, _cell(comp.get(key))])
    cover.append([])
    cover.append(["rows in this workbook", ""])
    for title, _sql in PER_COMPETITION:
        # Every sheet is named even where it holds nothing, so an absent sheet
        # reads as "this competition has none of these" rather than as an
        # export that quietly skipped a table.
        cover.append([title, counts.get(title, 0)])
    _style(cover, 2)
    cover.column_dimensions["A"].width = 22
    cover.column_dimensions["B"].width = 110

    book.save(path)
    return path, counts


def _readme(today: date, out: Path, tables: list[tuple[str, int]],
            views: list[tuple[str, int]],
            comps: list[tuple[dict, Path, dict]]) -> Path:
    path = out / "README.md"
    lines = [
        "# National tables",
        "",
        f"Exported {today.isoformat()} from the local PostgreSQL database "
        "`archery_analysis`.",
        "",
        "Everything here is the national archive: the 42 result PDFs and the "
        "tables built from them. The World Archery tables (`wa_*`) are a "
        "separate archive and are not included - `export_international.py` "
        "writes those.",
        "",
        "## What is where",
        "",
        "| Folder | What it holds |",
        "| --- | --- |",
        "| `by_competition/` | One workbook per source PDF, named for the "
        "document. This is the folder to verify from. |",
        "| `views/` | Every result table with the competition, category and "
        "athlete flattened into the row. |",
        "| `tables/` | The base tables exactly as stored, ids and all. |",
        "| `csv/` | The same base tables as CSV, so no value is reinterpreted "
        "by Excel on the way in. |",
        "",
        "## By competition",
        "",
        "Each workbook opens on a `Competition` sheet naming the PDF it came "
        "from, then a sheet per result type. A sheet is absent when the "
        "competition has no rows of that type - a ranking tournament has no "
        "trial standings, and most have no round robin.",
        "",
        "| # | Date | Competition | Rows by sheet | File |",
        "| --- | --- | --- | --- | --- |",
    ]
    for comp, comp_path, counts in comps:
        summary = ", ".join(f"{k} {v:,}" for k, v in counts.items()) or "-"
        lines.append(
            f"| {comp['competition_id']} | {comp['comp_date']} | "
            f"{comp['name']} | {summary} | `{comp_path.name}` |"
        )
    lines += ["", "## Views", "", "| View | Rows |", "| --- | --- |"]
    for name, count in views:
        lines.append(f"| `{name}` | {count:,} |")
    lines += ["", "## Base tables", "", "| Table | Rows |", "| --- | --- |"]
    for name, count in tables:
        lines.append(f"| `{name}` | {count:,} |")
    lines += [
        "",
        "## Two things to know before checking a number",
        "",
        "- `v_archer_qualification`, `v_archer_matches`, `v_archer_placings` "
        "and `v_archer_career` also carry international rows. They are "
        "filtered to the national archive here, so their counts are smaller "
        "than the same view queried whole.",
        "- `printed_rank` in `qualification_results` is the rank the PDF "
        "prints. `rank_in_event` in `v_qualification` is computed from the "
        "score. They can disagree, and where they do the PDF is the one to "
        "trust.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=None,
                        help="where to write; defaults to Downloads/<date>")
    parser.add_argument("--list", action="store_true",
                        help="show what would be written, then stop")
    parser.add_argument("--skip-per-competition", action="store_true",
                        help="tables and views only")
    args = parser.parse_args(argv)

    today = date.today()
    out = args.out or OUT / f"national_tables_{today.isoformat()}"
    rule = "=" * 72

    with connect(readonly=True) as conn:
        if args.list:
            print(f"\n{rule}\nWOULD EXPORT\n{rule}")
            for group, names in (("table", TABLES), ("view", VIEWS)):
                for name in names:
                    sql = _view_sql(name) if group == "view" else f"select * from {name}"
                    with conn.cursor() as cur:
                        cur.execute(f"select count(*) as n from ({sql}) as c")
                        print(f"  {group:5}  {name:28} {int(cur.fetchone()['n']):>10,}")
            print(f"  {'pdf':5}  {'per-competition workbooks':28} "
                  f"{len(competitions(conn)):>10,}")
            print(f"{rule}\n")
            return 0

        print(f"\n{rule}\nEXPORTING THE NATIONAL TABLES\n{rule}")
        print(f"  into  {out.resolve()}\n")

        tables: list[tuple[str, int]] = []
        print("  base tables")
        for name in TABLES:
            sql = f"select * from {name}"
            _, count = _export_one(conn, name, sql, out / "tables", as_csv=False)
            _export_one(conn, name, sql, out / "csv", as_csv=True)
            tables.append((name, count))
            print(f"    {count:>10,}  {name}")

        views: list[tuple[str, int]] = []
        print("\n  views")
        for name in VIEWS:
            _, count = _export_one(conn, name, _view_sql(name), out / "views",
                                   as_csv=False)
            views.append((name, count))
            print(f"    {count:>10,}  {name}")

        comps: list[tuple[dict, Path, dict]] = []
        if not args.skip_per_competition:
            print("\n  per competition")
            for comp in competitions(conn):
                comp_path, counts = export_competition(
                    conn, comp, out / "by_competition")
                comps.append((comp, comp_path, counts))
                print(f"    {sum(counts.values()):>10,}  {comp_path.name}")

        readme = _readme(today, out, tables, views, comps)

    print(f"\n{rule}")
    print(f"  {len(tables)} tables, {len(views)} views, "
          f"{len(comps)} competition workbooks")
    print(f"  manifest: {readme}")
    print(rule + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
