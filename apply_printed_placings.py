"""Finishing positions a document prints, that its extraction did not recover.

    python apply_printed_placings.py --dry-run
    python apply_printed_placings.py

The ranking tournaments print every archer's finishing place on the bracket
page itself - "Jiya yadav 14th" - and where the extraction missed one of those,
the bracket cannot be trusted to supply it instead. Measured against the PDFs
on 2026-09-14, every disagreement between a recorded placing and the one the
bracket implies was the bracket's fault:

* **a winner guessed from half a score.** 87 matches in the archive have two
  archers and one score, and every one was given to whoever had a number. In
  recurve that is provably wrong eleven times - a set match is won at six, and
  "4 - ?" cannot be a win - and in compound it is simply unknown.
* **placement rounds named by slot, not by page.** An absent or disqualified
  archer shifts every place below them up by one, so a match the page decides
  8th/9th was labelled 9th-10th.

So where a page prints the place, the page is used, and the rule saying so is
kept here with the evidence for it, because a re-extraction regenerates Final
Ranks from the PDFs and a placing typed into the workbook would silently
disappear with it.

**It runs before the bracket derivations, deliberately.** ``derive_placings.py``
never overwrites a recorded position; applied after it, a mislabelled bracket
could take a place first and the printed answer would be refused. Applied
before it, the printed place is simply recorded and the derivation leaves it
alone.

**Nothing is overwritten and nothing is invented.** A rule for a position
already held by another archer is reported and skipped; so is a rule for an
archer already placed elsewhere in that event, and so are two rules claiming
the same place. The event must already exist in Final Ranks - its other rows
supply the competition, venue and document the new row belongs to - so a rule
cannot create an event. A rule with no evidence is refused: this file rewrites
results, and a guess does not belong in it.

Rules live in ``printed_placings.csv``, keyed on the source document's filename
rather than the competition name, because two competitions in this archive
share a name a year apart.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

_RULE = "=" * 74
RULES_FILE = Path(__file__).resolve().parent / "printed_placings.csv"
PATH = Path("Results/Master_Results_Elimination.xlsx")
SUFFIX = ".before-printed-placings.xlsx"

#: What these rows are called in the sheet, so a reader can tell a placing the
#: operator confirmed from the page apart from one the extraction produced.
RECORD_TYPE = "Printed Placing"

MEDAL = {1: "Gold", 2: "Silver", 3: "Bronze"}

#: Copied from the event's existing rows: they say which competition, venue,
#: distance and document the new placing belongs to.
_INHERITED = ("source_file", "source_sha256", "min_confidence", "Comp_Name",
              "Comp_Date", "Venue", "Phase", "Event Name", "Event Level",
              "Event Distance", "Gender", "Category")


@dataclass(frozen=True, slots=True)
class Rule:
    source_file: str
    event_name: str
    gender: str
    event_level: str
    position: int
    aai_id: str
    athlete_name: str
    page: int | None
    evidence: str

    @property
    def event(self) -> tuple[str, str, str, str]:
        return (self.source_file, self.event_name, self.gender, self.event_level)


def _text(value) -> str:
    return str(value if value is not None else "").strip()


def read_rules(path: Path = RULES_FILE) -> tuple[list[Rule], list[str]]:
    """The rules, and a line for each one refused as malformed."""
    rules: list[Rule] = []
    refused: list[str] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for line, row in enumerate(csv.DictReader(handle), start=2):
            where = f"line {line}"
            try:
                position = int(_text(row.get("position")))
            except ValueError:
                refused.append(f"{where}: position {row.get('position')!r} is not a number")
                continue
            if not 1 <= position <= 16:
                refused.append(f"{where}: position {position} is outside 1-16")
                continue
            missing = [name for name in ("source_file", "event_name", "gender",
                                         "event_level", "aai_id", "athlete_name",
                                         "evidence") if not _text(row.get(name))]
            if missing:
                refused.append(f"{where}: no {', '.join(missing)}")
                continue
            page = _text(row.get("page"))
            rules.append(Rule(
                source_file=_text(row["source_file"]),
                event_name=_text(row["event_name"]),
                gender=_text(row["gender"]),
                event_level=_text(row["event_level"]),
                position=position,
                aai_id=_text(row["aai_id"]),
                athlete_name=_text(row["athlete_name"]),
                page=int(page) if page.isdigit() else None,
                evidence=_text(row["evidence"]),
            ))
    return rules, refused


def plan(rules: list[Rule], head: list[str],
         rows: list[tuple]) -> tuple[list[list], list[str]]:
    """What to append to Final Ranks, and why each other rule was not applied.

    Pure: reads the rows it is given and writes nothing, so every refusal can
    be tested without a workbook.
    """
    at = {name: i for i, name in enumerate(head)}

    def key_of(row: tuple) -> tuple[str, str, str, str]:
        return (_text(row[at["source_file"]]), _text(row[at["Event Name"]]),
                _text(row[at["Gender"]]), _text(row[at["Event Level"]]))

    template: dict[tuple, tuple] = {}
    held: dict[tuple, dict[int, str]] = defaultdict(dict)
    placed: dict[tuple, dict[str, int]] = defaultdict(dict)
    for row in rows:
        key = key_of(row)
        template.setdefault(key, row)
        position = row[at["Position"]]
        aai = _text(row[at["AAI ID"]])
        if isinstance(position, int):
            held[key][position] = aai
            if aai:
                placed[key][aai] = position

    # Two rules for one place, or one archer twice, contradict each other.
    # Neither is applied: choosing between them would be guessing.
    by_place: dict[tuple, list[Rule]] = defaultdict(list)
    by_archer: dict[tuple, list[Rule]] = defaultdict(list)
    for rule in rules:
        by_place[(rule.event, rule.position)].append(rule)
        by_archer[(rule.event, rule.aai_id)].append(rule)
    contradicted = {id(r) for group in (*by_place.values(), *by_archer.values())
                    if len({(x.position, x.aai_id) for x in group}) > 1
                    for r in group}

    added: list[list] = []
    report: list[str] = []
    for rule in rules:
        where = (f"{rule.source_file[:38]} | {rule.event_name} {rule.gender} "
                 f"{rule.event_level} | {rule.position}")
        if id(rule) in contradicted:
            report.append(f"   CONTRADICTED  {where}: another rule claims this "
                          f"place or this archer")
            continue
        if rule.event not in template:
            report.append(f"   NO EVENT      {where}: no Final Ranks rows for "
                          f"this event to attach to")
            continue
        holder = held[rule.event].get(rule.position)
        if holder is not None:
            if holder == rule.aai_id:
                report.append(f"   already there {where}: {rule.athlete_name}")
            else:
                report.append(f"   HELD          {where}: recorded as {holder or 'an archer with no id'}, "
                              f"left alone")
            continue
        elsewhere = placed[rule.event].get(rule.aai_id)
        if elsewhere is not None:
            report.append(f"   PLACED        {where}: {rule.athlete_name} is "
                          f"already recorded {elsewhere}, left alone")
            continue

        source = template[rule.event]
        row = [None] * len(head)
        for name in _INHERITED:
            if name in at:
                row[at[name]] = source[at[name]]
        row[at["record_type"]] = RECORD_TYPE
        row[at["Position"]] = rule.position
        row[at["Athlete Name"]] = rule.athlete_name
        row[at["AAI ID"]] = rule.aai_id
        row[at["Medal"]] = MEDAL.get(rule.position)
        row[at["Page"]] = rule.page
        added.append(row)
        held[rule.event][rule.position] = rule.aai_id
        placed[rule.event][rule.aai_id] = rule.position
        report.append(f"   add           {where}: {rule.athlete_name} ({rule.aai_id})")
    return added, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    print(f"\n{_RULE}\nPRINTED PLACINGS" + ("  ·  DRY RUN" if args.dry_run else ""))
    print(_RULE)

    rules, refused = read_rules()
    print(f"\n  {len(rules)} rule(s) in {RULES_FILE.name}")
    for line in refused:
        print(f"   REFUSED       {line}")

    book = load_workbook(PATH)
    sheet = book["Final Ranks"]
    head = [_text(c.value) for c in sheet[1]]
    rows = list(sheet.iter_rows(min_row=2, values_only=True))
    added, report = plan(rules, head, rows)
    print()
    for line in report:
        print(line)
    print(f"\n  {len(added)} placing(s) to add")

    if args.dry_run or not added:
        book.close()
        print(("\n--dry-run: nothing written" if args.dry_run
               else "\nnothing to write") + f"\n{_RULE}\n")
        return 1 if refused else 0

    shutil.copy2(PATH, PATH.with_suffix(SUFFIX))
    for row in added:
        sheet.append(row)
    book.save(PATH)
    book.close()
    print(f"  written; backup kept as {PATH.with_suffix(SUFFIX).name}")
    print(f"\nnow run: python build_database.py --refresh\n{_RULE}\n")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
