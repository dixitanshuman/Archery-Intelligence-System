"""One folder per competition: the PDF, and every row the database holds for it.

Made for checking the archive by hand. `export_national.py` writes the same
per-competition workbooks into one flat folder, which is the right shape for
auditing a table; this is the right shape for auditing a *document*. Open a
folder, put the PDF on one screen and the workbook on the other, and everything
either agrees or it does not.

    python build_verification_packs.py                  # all 42, into Verify/
    python build_verification_packs.py --list           # what would be written
    python build_verification_packs.py --only indora    # one, by name or venue
    python build_verification_packs.py --no-pdf         # workbooks only

Each folder holds two files with the same name:

``<date> c<id> <competition> - <city>.pdf``
    A **copy** of the source document, from ``Results/Complete``. A copy, not a
    move: the original is the ingestion record and must not be disturbed by
    someone reading it. Its exact original filename is on the workbook's
    ``Competition`` sheet, because the name here is shortened to survive
    Windows' path limit.

``<date> c<id> <competition> - <city>.xlsx``
    ``Competition`` (what the document is, and how many rows each sheet below
    holds), then ``Qualification``, ``Eliminations``, ``Final Ranks``,
    ``Round Robin``, ``RR Standings``, ``Trial Standings``, ``Events`` and
    ``Athletes``. A sheet is absent where the competition has no rows of that
    type - the cover names it with a zero, so an absence is legible rather than
    a silence.

**The row counts are checked against the base tables before the pack ships.**
Every sheet comes from a view, and a view joins; a join that lost rows would
produce a pack that looks complete and is not. Each sheet's count is compared
with a direct count on the table behind it and a mismatch is printed as a
MISMATCH line rather than left to be discovered by a person counting a page.

Nothing is read back in. ``Verify/`` is a copy that can be deleted and rebuilt,
and it is git-ignored for the same reason ``Downloads/`` is.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from datetime import date
from pathlib import Path

from database.connection import connect
from export_national import (
    PER_COMPETITION, competitions, export_competition, safe_name,
)
from rita_reporter.weather import resolve_venue
from utils.paths import long_path

#: Where the packs go. Not ``Results/`` - that is the corpus.
OUT = Path("Verify")

#: Where the processed documents live, in the order they are looked for.
SOURCES = (Path("Results") / "Complete", Path("Results") / "Incomplete")

#: How long a folder name may be. The project directory is 57 characters, the
#: folder name is repeated in the two filenames inside it, and Windows stops at
#: 260: 57 + 80 + 80 + separators leaves room to spare. Source filenames run to
#: 190 characters, so they cannot be used as they are.
STEM_LIMIT = 80

#: Sheet title -> the table it must agree with. ``Athletes`` is one row per
#: person rather than per row of anything, so it has nothing to agree with.
BEHIND = {
    "Qualification": "qualification_results",
    "Eliminations": "elimination_matches",
    "Final Ranks": "final_ranks",
    "Round Robin": "round_robin_matches",
    "RR Standings": "round_robin_standings",
    "Trial Standings": "trial_standings",
    "Events": "events",
}

#: Typographic dashes, which are legal in a Windows filename but a nuisance in
#: one - they do not survive a copy-paste into a terminal.
_DASHES = re.compile(r"[‐-―]")


def city_of(venue: str | None) -> str:
    """The place, out of a venue string that may name a stadium and a state.

    Rita's gazetteer answers this already and answers it correctly, having been
    checked by hand against every venue in the archive: the free text is typed
    by different people, so `Jagatpura Archery Range , Jaipur Rajasthan` and
    `JAGATPURA ARCHERY RANGE, JAIPUR, RAJASTHAN` are the same range, and
    `DDA Yamuna Sports Complex, Delhi` is Delhi rather than a complex.

    Its labels are not consistently ordered - three name the ground then the
    city ("Army Sports Institute, Pune"), two name the town then the region
    ("Indora, Himachal Pradesh") - so neither end of the label is reliably the
    place. The **shorter** part is, in every one of them: a ground's name and a
    state's name are both longer than a city's.

    The fallback is for a venue the gazetteer has never seen, which today is
    none of them. It takes the part before the state, and is a guess.
    """
    resolved = resolve_venue(venue or "")
    if resolved is not None:
        return min((p.strip() for p in resolved[0].split(",")), key=len)[:24]
    parts = [p.strip(" ,.") for p in (venue or "").split(",") if p.strip(" ,.")]
    if not parts:
        return ""
    place = parts[-2] if len(parts) >= 2 else parts[0]
    return re.sub(r"^(at|held at)\s+", "", place, flags=re.I)[:24].strip()


def pack_name(comp: dict) -> str:
    """``2025-03-16 c23 4th NTPC National Ranking ... - Indora``.

    The date leads so the folders sort chronologically, the id follows because
    two competitions in this archive carry the same name a year apart, and the
    city is on the end because the name alone does not always say where.
    """
    head = f"{comp['comp_date']} c{comp['competition_id']:02d} "
    city = city_of(comp.get("venue"))
    tail = f" - {city}" if city else ""
    room = max(16, STEM_LIMIT - len(head) - len(tail))
    name = _DASHES.sub("-", str(comp.get("name") or "").strip())
    name = re.sub(r"\s+", " ", name)[:room].strip(" ,-")
    return safe_name(f"{head}{name}{tail}", STEM_LIMIT)


def find_pdf(filename: str) -> Path | None:
    for folder in SOURCES:
        candidate = folder / filename
        if long_path(candidate).exists():
            return candidate
    return None


def copy_pdf(source: Path, target: Path) -> str:
    """Copy the document, unless an identical copy is already there.

    Re-running this on all 42 would otherwise move 165 MB for nothing. Size is
    a weak test of sameness in general; here the only thing that writes into
    the folder is this script, copying that one file.
    """
    src, dst = long_path(source), long_path(target)
    if dst.exists() and dst.stat().st_size == src.stat().st_size:
        return "already there"
    shutil.copy2(src, dst)
    return f"{dst.stat().st_size / 1_048_576:.1f} MB"


def base_counts(conn, competition_id: int) -> dict[str, int]:
    """How many rows each table really holds for this competition."""
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for title, table in BEHIND.items():
            if table == "events":
                cur.execute("select count(*) as n from events "
                            "where competition_id = %(cid)s",
                            {"cid": competition_id})
            else:
                cur.execute(
                    f"select count(*) as n from {table} t "
                    "join events e on e.event_id = t.event_id "
                    "where e.competition_id = %(cid)s",
                    {"cid": competition_id})
            counts[title] = int(cur.fetchone()["n"])
    return counts


def disagreements(written: dict[str, int], expected: dict[str, int]) -> list[str]:
    return [f"{title}: workbook {written.get(title, 0)}, table {count}"
            for title, count in expected.items()
            if written.get(title, 0) != count]


def index(out: Path, packs: list[tuple[dict, str, dict[str, int], list[str]]]) -> Path:
    """A README naming every folder and what is in it."""
    path = out / "README.md"
    titles = [title for title, _sql in PER_COMPETITION]
    lines = [
        "# Verification packs",
        "",
        f"Built {date.today().isoformat()} from the local PostgreSQL database "
        "`archery_analysis`, which is itself built from the workbooks in "
        "`Results/`. One folder per competition, each holding a copy of the "
        "source PDF and a workbook of every row the database holds for it.",
        "",
        "The PDF is the authority. Where the two disagree, the database is "
        "wrong - note it, and the fix belongs in the Excel masters, which "
        "`build_database.py --refresh` then projects back into Postgres.",
        "",
        "## What to know before checking a number",
        "",
        "- **`printed_rank` is the rank the page prints; `computed_rank` is the "
        "rank the score implies.** They disagree wherever a document prints a "
        "rank the totals do not support, and the page is the one carried. "
        "Reports use the printed rank where there is one.",
        "- **A competition with no `Qualification` sheet is not necessarily "
        "wrong.** The Final ranking tournaments are bracket-only documents.",
        "- **`Athletes` is one row per person**, with a count of where the "
        "competition mentions them. An archer appearing twice under different "
        "ids, or two archers under one id, shows up here and nowhere else.",
        "- Data quality issues are recorded for the archive as a whole rather "
        "than per document, so they are not in these workbooks. "
        "`export_national.py` writes that table.",
        "",
        "## The packs",
        "",
        "| Date | Competition | Type | Pages | " + " | ".join(titles) + " |",
        "| --- | --- | --- | --- | " + " | ".join("---" for _ in titles) + " |",
    ]
    for comp, _stem, counts, problems in packs:
        cells = " | ".join(f"{counts.get(title, 0):,}" if counts.get(title) else "-"
                           for title in titles)
        flag = "  **MISMATCH**" if problems else ""
        lines.append(
            f"| {comp['comp_date']} | {comp['name']}{flag} | "
            f"{comp['competition_type'] or '-'} | {comp['pages'] or '-'} | "
            f"{cells} |")

    troubled = [(comp, problems) for comp, _s, _c, problems in packs if problems]
    if troubled:
        lines += ["", "## Counts that did not agree", "",
                  "A sheet holding fewer rows than the table behind it means a "
                  "join in the view dropped something. Do not verify against "
                  "these until it is explained.", ""]
        for comp, problems in troubled:
            lines.append(f"- **{comp['name']}** ({comp['comp_date']}): "
                         + "; ".join(problems))
    else:
        lines += ["", "Every sheet's row count agreed with the table behind "
                      "it.", ""]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=OUT,
                        help=f"where to write; defaults to {OUT}/")
    parser.add_argument("--list", action="store_true",
                        help="show the folders that would be written, then stop")
    parser.add_argument("--only", default=None,
                        help="only competitions whose name, venue or filename "
                             "contains this (case-insensitive)")
    parser.add_argument("--no-pdf", action="store_true",
                        help="workbooks only, no document copied")
    args = parser.parse_args(argv)

    rule = "=" * 74
    with connect(readonly=True) as conn:
        wanted = competitions(conn)
        if args.only:
            needle = args.only.lower()
            wanted = [c for c in wanted
                      if needle in f"{c['name']} {c['venue']} {c['filename']}".lower()]
            if not wanted:
                print(f"nothing matches {args.only!r}")
                return 1

        if args.list:
            print(f"\n{rule}\nWOULD WRITE {len(wanted)} PACK(S) INTO "
                  f"{args.out}\n{rule}")
            for comp in wanted:
                stem = pack_name(comp)
                found = find_pdf(comp["filename"])
                mark = "" if found else "   <-- PDF NOT FOUND"
                print(f"  {stem}{mark}")
            print(f"{rule}\n")
            return 0

        print(f"\n{rule}\nVERIFICATION PACKS\n{rule}")
        print(f"  into  {args.out.resolve()}\n")

        packs: list[tuple[dict, str, dict[str, int], list[str]]] = []
        no_pdf: list[str] = []
        for comp in wanted:
            stem = pack_name(comp)
            folder = args.out / stem
            folder.mkdir(parents=True, exist_ok=True)

            _path, counts = export_competition(conn, comp, folder, stem=stem)
            problems = disagreements(counts, base_counts(conn, comp["competition_id"]))

            note = "no pdf asked for"
            if not args.no_pdf:
                source = find_pdf(comp["filename"])
                if source is None:
                    note = "PDF NOT FOUND"
                    no_pdf.append(comp["filename"])
                else:
                    note = copy_pdf(source, folder / f"{stem}.pdf")

            packs.append((comp, stem, counts, problems))
            print(f"  {stem}")
            print(f"      {sum(counts.values()):>6,} rows, "
                  f"{len(counts)} sheet(s), {note}")
            for problem in problems:
                print(f"      MISMATCH  {problem}")

        readme = index(args.out, packs)

    total = sum(sum(counts.values()) for _c, _s, counts, _p in packs)
    troubled = [comp["name"] for comp, _s, _c, problems in packs if problems]
    print(f"\n{rule}")
    print(f"  {len(packs)} folder(s), {total:,} rows")
    print(f"  count checks: {len(packs) - len(troubled)} of {len(packs)} agreed "
          f"with the tables behind them")
    if troubled:
        print(f"  MISMATCH in {len(troubled)}: {', '.join(n[:40] for n in troubled)}")
    if no_pdf:
        print(f"  {len(no_pdf)} document(s) not found on disk:")
        for name in no_pdf:
            print(f"      {name[:70]}")
    print(f"  index: {readme}")
    print(rule + "\n")
    return 1 if (troubled or no_pdf) else 0


if __name__ == "__main__":
    sys.exit(main())
