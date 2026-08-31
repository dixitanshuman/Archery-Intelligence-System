"""Collect everything still waiting on the operator into one file.

Four questions were left open across four tables, and answering them from four
scripts' output is how an answer gets applied to the wrong row. They are
gathered here with the evidence each needs: who the candidates are, where the
archer was seen, and what the document itself says.

A section that has nothing left in it is omitted rather than printed empty, and
the counts in the headings are computed rather than written down. A file called
``WAITING ON YOU`` that lists four resolved headings is worse than no file: it
takes a re-read of the whole thing to discover there is nothing to do.

Writes ``Logs/morning_list.txt``. Nothing is changed.
"""

from __future__ import annotations

import collections
import sys
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

OUT = Path("Logs/morning_list.txt")
QUAL = Path("Results/Master_Results.xlsx")
ELIM = Path("Results/Master_Results_Elimination.xlsx")
ROBIN = Path("Results/Master_Results_RoundRobin.xlsx")
ROSTER = Path("Results/player_profile_master.xlsx")
TO_DECIDE = Path("Logs/qualification_ids_to_decide.txt")


def _rows(path: Path, sheet: str) -> list[dict]:
    book = load_workbook(path, read_only=True, data_only=True)
    table = book[sheet]
    stream = table.iter_rows(values_only=True)
    head = [str(c).strip() for c in next(stream)]
    out = [dict(zip(head, r)) for r in stream]
    book.close()
    return out


def _t(row: dict, field: str) -> str:
    return str(row.get(field) or "").strip()


def elimination_slots() -> tuple[int, list[str]]:
    """Bracket slots naming an archer the document could not identify."""
    body: list[str] = []
    count = 0
    for row in _rows(ELIM, "Matches"):
        for name_col, id_col in (("archer1", "aai-id1"), ("archer2", "aai-id2")):
            if not _t(row, name_col) or _t(row, id_col):
                continue
            count += 1
            other = "archer2" if name_col == "archer1" else "archer1"
            body += [
                f"   {_t(row, name_col)!r}",
                f"   {_t(row, 'Comp_Name')}  {_t(row, 'Comp_Date')}",
                f"   {_t(row, 'Event Name')} {_t(row, 'Gender')} "
                f"{_t(row, 'Event Level')}, {_t(row, 'Round')}",
                f"   played {_t(row, other)!r} "
                f"({_t(row, 'score 1')} - {_t(row, 'score 2')}), "
                f"winner {_t(row, 'winner')!r}",
                "",
            ]
    return count, body


def final_placings() -> tuple[int, list[str]]:
    body: list[str] = []
    count = 0
    for row in _rows(ELIM, "Final Ranks"):
        if _t(row, "AAI ID"):
            continue
        count += 1
        body += [
            f"   {_t(row, 'Athlete Name')[:30]:32} position "
            f"{_t(row, 'Position'):>4}  {_t(row, 'Event Name')} "
            f"{_t(row, 'Gender')} {_t(row, 'Event Level')}",
            f"        {_t(row, 'Comp_Name')[:56]}  {_t(row, 'Comp_Date')}"
            f"  page {_t(row, 'Page')}",
        ]
    if body:
        body += [
            "",
            "   A placing whose archer column holds a STATE is a column slip,",
            "   not a damaged name - check the bracket page before deleting it.",
        ]
    return count, body


def round_robin_archers() -> tuple[int, list[str]]:
    body: list[str] = []
    roster = _rows(ROSTER, "Sheet1")
    by_name: dict[str, list[tuple[str, str, str]]] = collections.defaultdict(list)
    for r in roster:
        by_name[" ".join(_t(r, "player_name").casefold().split())].append(
            (_t(r, "aai_member_id"), _t(r, "state_association"), _t(r, "dob"))
        )
    count = 0
    for row in _rows(ROBIN, "Round Robin Standings"):
        if _t(row, "AAI_ID"):
            continue
        count += 1
        name = _t(row, "Name")
        body += [
            f"   {name[:28]:30} {_t(row, 'Unit')[:16]:18} "
            f"{_t(row, 'Event Name')} {_t(row, 'Gender')} {_t(row, 'Event Level')}",
            f"        {_t(row, 'Comp_Name')[:56]}  {_t(row, 'Comp_Date')}",
        ]
        for aai, state, dob in by_name.get(" ".join(name.casefold().split()), [])[:4]:
            body.append(f"        candidate: {aai:12} {state[:22]:24} born {dob}")
    return count, body


def qualification_names() -> tuple[int, list[str]]:
    count = sum(
        1 for row in _rows(QUAL, "Master")
        if _t(row, "Name") and not _t(row, "AAI_ID") and _t(row, "Total")
    )
    if not count:
        return 0, []
    if TO_DECIDE.exists():
        return count, [TO_DECIDE.read_text(encoding="utf-8")]
    return count, ["   (run fill_qualification_ids.py first)"]


SECTIONS = (
    ("QUALIFICATION NAMES WITH NO AAI ID", qualification_names,
     "Their documents print no number, or the roster holds several of that name."),
    ("BRACKET SLOTS WITH NO AAI ID", elimination_slots,
     "The bracket prints the archer's state; the roster prints their number."),
    ("FINAL PLACINGS WITH NO AAI ID", final_placings, ""),
    ("ROUND ROBIN ARCHERS WITH NO AAI ID", round_robin_archers,
     "The pool sheets print no numbers. Their competition's start list does."),
)


def main() -> int:
    out: list[str] = [f"WAITING ON YOU - {date.today():%Y-%m-%d}", "=" * 70, ""]
    open_sections = 0
    for number, (title, build, note) in enumerate(SECTIONS, start=1):
        count, body = build()
        if not count:
            continue
        open_sections += 1
        out += [f"{number}. {title} ({count})", "-" * 70]
        if note:
            out += [f"   {note}", ""]
        out += body
        out.append("")

    if not open_sections:
        out += ["Nothing is waiting on you.", ""]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"written to {OUT}  ({open_sections} open section(s), {len(out)} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
