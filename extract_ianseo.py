"""Load an ianseo-published competition into the masters.

    python extract_ianseo.py --folder "<ianseo pdfs>" --document "<AAI pdf>"
    python extract_ianseo.py ... --write        append to the masters

**Why this exists.** The senior nationals at Shillong was published by ianseo,
and the Archery Association of India's own 82-page compilation of it is 77 pages
of that same ianseo output pasted in unchanged. Only its three medal-tally pages
print a registration number, and the ordinary extractor needs one on every row.
So the results are read from ianseo's sheets - see
:mod:`extractors.archery.ianseo` - and the identifiers are assembled here.

**Where each identifier comes from, strongest evidence first.** Nothing is
written without one of these, and which rule settled an archer is reported.

``medal tally``
    The AAI document's own pages 3-5 print ``AAI NO. NAME DOB ... STATE`` for
    every medallist. Name and date of birth both agreeing with a printed number
    is as good as reading the number off the archer's own row.

``name and date of birth``
    The register holds a date of birth, and the entry list prints one for all
    791 entrants. "Khushi Kumari" matches two archers in this very competition;
    "Khushi Kumari born 2006-08-14" matches one. Only an exact date counts, and
    only when it leaves exactly one archer of that name - the rule
    ``match_by_dob.py`` already uses, for the same reason.

``name and date of birth, register a day early``
    The register's dates are not all trustworthy to the day. Every archer this
    run could not otherwise place turned out to match a register entry dated
    exactly one day earlier - Chetan 11 February against 12 February, Vikram
    Kumar 29 August against 30 August, Ansh Pal, Daphishisha Jamu and both
    Khushi Kumaris the same - which is the one-day-early register defect this
    project has already met once. Six out of six is not coincidence, so a
    single day's difference is allowed, and only when it still leaves exactly
    one archer of that name. Exact dates are tried first and win.

    This is what tells the two Khushi Kumaris of Recurve Women apart: one born
    31 March 2014 in Jharkhand, one 12 September 2008 in Uttar Pradesh, each
    matching her own register entry a day early. Which is why the rules that
    work on a date run before the ones that work on a name.

``printed elsewhere in the corpus``
    The archer appears in other documents that *do* print a number, and every
    one of them prints the same number. ``fill_missing_athlete_ids.py`` already
    records this as evidence in its own right, and it outranks anything
    inferred because it was read off a page. Measured here it changes six
    archers that name-and-state had put under another archer's number.

    The number must also exist in the register. ``Anish Raj`` is printed
    ``AAI-0111883`` in the corpus and the register knows only ``AAI-011883``;
    a number nobody is registered against is a misprint, not evidence, and the
    weaker rules are allowed to have their say instead.

``name and state``
    Where the register records no date of birth, a name that is unique within
    the archer's own state association is accepted. The unit is printed on
    every ianseo row, so this is evidence from the page rather than a
    resemblance.

``name alone, unique in the register``
    Accepted only when the whole register holds exactly one archer with that
    name. A name matching two archers is left blank instead, because guessing
    is what once filed one archer's results under another's number.

Anything left is written with a blank ``AAI_ID``, exactly as the National Games
documents are, and listed at the end of the run for the operator to settle.

**Brackets are not read here.** Qualification, final placings and medals are.
The match-by-match detail is a separate sweep, as the round robin and trial
standings are, and the project already tops a finished document up with
brackets alone.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Final, Iterable, Sequence

from openpyxl import load_workbook

from config import Settings
from extractors.archery.ianseo import (
    BracketMatch,
    Category,
    Entry,
    QualificationRow,
    RankingRow,
    parse_brackets,
    parse_entries,
    parse_final_ranking,
    parse_qualification,
)
from utils.names import name_tokens

#: The individual sheets, in the order the events are reported: qualification,
#: final ranking, elimination bracket.
INDIVIDUAL: Final[tuple[tuple[str, str, str], ...]] = (
    ("IQRM", "IFRM", "IBRM"),
    ("IQRW", "IFRW", "IBRW"),
    ("IQCM", "IFCM", "IBCM"),
    ("IQCW", "IFCW", "IBCW"),
)

#: ``AAI-2184  PRIYANSH  22.03.2003`` on a medal-tally line.
_TALLY_LINE: Final[re.Pattern[str]] = re.compile(
    r"(?P<id>AAI-\s?\d+)\s+(?P<name>.+?)\s+(?P<dob>\d{2}\.\d{2}\.\d{4})"
)

_MEDALS: Final[dict[int, str]] = {1: "Gold", 2: "Silver", 3: "Bronze"}

_PHASE: Final[str] = "Individual Elimination"

#: How wrong a register date of birth is allowed to be. See the docstring.
_ONE_DAY: Final[timedelta] = timedelta(days=1)


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------


def _key(name: str) -> str:
    """A name reduced to its parts, order ignored, for comparison only."""
    return " ".join(sorted(name_tokens(name)))


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for pattern in ("%d %b %Y", "%d.%m.%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


@dataclass(frozen=True, slots=True)
class Identified:
    aai_id: str
    evidence: str


@dataclass
class Register:
    """The archer register, indexed the three ways the rules need."""

    by_name_dob: dict[tuple[str, date], set[str]]
    by_name_state: dict[tuple[str, str], set[str]]
    by_name: dict[str, set[str]]
    names: dict[str, str]

    def holds(self, identifier: str) -> bool:
        return identifier in self.names

    @classmethod
    def load(cls, path: Path) -> "Register":
        book = load_workbook(path, read_only=True, data_only=True)
        sheet = book[book.sheetnames[0]]
        rows = sheet.iter_rows(values_only=True)
        header = [str(c or "").strip() for c in next(rows)]
        index = {name: position for position, name in enumerate(header)}
        by_name_dob: dict[tuple[str, date], set[str]] = defaultdict(set)
        by_name_state: dict[tuple[str, str], set[str]] = defaultdict(set)
        by_name: dict[str, set[str]] = defaultdict(set)
        names: dict[str, str] = {}
        for row in rows:
            identifier = str(row[index["aai_member_id"]] or "").strip()
            name = str(row[index["player_name"]] or "").strip()
            if not identifier or not name:
                continue
            key = _key(name)
            if not key:
                continue
            names[identifier] = name
            by_name[key].add(identifier)
            born = _as_date(row[index["dob"]])
            if born:
                by_name_dob[(key, born)].add(identifier)
            state = str(row[index["state_association"]] or "").strip().casefold()
            if state:
                by_name_state[(key, state)].add(identifier)
        book.close()
        return cls(dict(by_name_dob), dict(by_name_state), dict(by_name), names)


def corpus_ids(master: Path, sheet_name: str) -> dict[str, set[str]]:
    """Every registration number the qualification master prints, by name.

    A name the corpus prints exactly one number against is settled by that
    number; a name it prints several against is settled by nothing, and the
    caller falls through to the weaker rules.
    """
    printed: dict[str, set[str]] = defaultdict(set)
    book = load_workbook(master, read_only=True, data_only=True)
    sheet = book[sheet_name]
    rows = sheet.iter_rows(values_only=True)
    header = [str(cell or "") for cell in next(rows)]
    name_at, id_at = header.index("Name"), header.index("AAI_ID")
    for row in rows:
        name, identifier = row[name_at], row[id_at]
        if name and identifier:
            key = _key(str(name))
            if key:
                printed[key].add(str(identifier).strip())
    book.close()
    return dict(printed)


def medal_tally_ids(document: Path) -> dict[tuple[str, date], str]:
    """Registration numbers from the AAI document's medal-tally pages."""
    import pdfplumber

    found: dict[tuple[str, date], str] = {}
    with pdfplumber.open(str(document)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if "AAI NO." not in text.upper():
                continue
            for line in text.splitlines():
                match = _TALLY_LINE.search(line)
                if not match:
                    continue
                born = _as_date(match.group("dob"))
                key = _key(match.group("name"))
                if born and key:
                    found[(key, born)] = match.group("id").replace(" ", "")
    return found


class Resolver:
    """Puts a registration number on a name, and says how it got there."""

    def __init__(self, register: Register, tally: dict[tuple[str, date], str],
                 entries: Sequence[Entry],
                 corpus: dict[str, set[str]] | None = None) -> None:
        self._register = register
        self._tally = tally
        self._corpus = corpus or {}
        #: The entry list keyed by the archer's own target assignment.
        #:
        #: Keying it by name instead cost real data. Recurve Women at Shillong
        #: held two archers called Khushi Kumari - different dates of birth,
        #: different states - so a name-keyed index could offer only one date
        #: for both, both resolved to one number, and the loader threw one
        #: away as a duplicate entry. Every ``(event, target)`` in the list is
        #: unique, every qualification row matches one, and on all 520 rows the
        #: name in the list agrees with the name on the result. So the target
        #: is the join, and each archer is looked up as herself.
        self._by_target: dict[tuple[str, str], Entry] = {
            (entry.event, entry.target): entry for entry in entries
        }
        #: How many entrants in an event share a name, so the rules that work
        #: on a name alone can stand aside where it identifies nobody.
        self._name_counts: Counter[tuple[str, str]] = Counter(
            (entry.event, _key(entry.name)) for entry in entries
        )
        self.counts: Counter[str] = Counter()

    def entry(self, event: str, target: str) -> Entry | None:
        return self._by_target.get((event, target))

    def resolve(self, name: str, unit: str, *, event: str = "", target: str = "") -> Identified:
        key = _key(name)
        entry = self.entry(event, target)
        born = _as_date(entry.date_of_birth) if entry else None
        shared_name = self._name_counts[(event, key)] > 1 if event else False

        if born and (key, born) in self._tally:
            return self._tagged(self._tally[(key, born)], "medal tally")

        if born:
            candidates = self._register.by_name_dob.get((key, born), set())
            if len(candidates) == 1:
                return self._tagged(next(iter(candidates)), "name and date of birth")
            # The register's one-day-early defect. See the module docstring:
            # the archers this run could not otherwise place all matched a
            # register entry dated the day before, and allowing that single
            # day is what distinguishes the two Khushi Kumaris from each other.
            earlier = self._register.by_name_dob.get((key, born - _ONE_DAY), set())
            if len(earlier) == 1:
                return self._tagged(
                    next(iter(earlier)), "name and date of birth, register a day early"
                )

        # Below here nothing but the name is being matched, so where two
        # entrants in this event share it, every remaining rule would give
        # both archers one number. They are left unidentified instead.
        if shared_name:
            return self._tagged("", "two entrants in this event share the name")

        printed = self._corpus.get(key, set())
        if len(printed) == 1:
            only = next(iter(printed))
            if self._register.holds(only):
                return self._tagged(only, "printed elsewhere in the corpus")

        state = entry.country.casefold() if entry else ""
        if state:
            candidates = self._register.by_name_state.get((key, state), set())
            if len(candidates) == 1:
                return self._tagged(next(iter(candidates)), "name and state")

        candidates = self._register.by_name.get(key, set())
        if len(candidates) == 1:
            return self._tagged(next(iter(candidates)), "name alone, unique")

        if not candidates:
            return self._tagged("", "no archer of that name in the register")
        return self._tagged("", f"{len(candidates)} archers share that name")

    def _tagged(self, identifier: str, evidence: str) -> Identified:
        self.counts[evidence] += 1
        return Identified(identifier, evidence)


# ---------------------------------------------------------------------------
# Reading the competition
# ---------------------------------------------------------------------------


@dataclass
class Event:
    category: Category
    qualification: list[QualificationRow]
    ranking: list[RankingRow]
    matches: list[BracketMatch] = field(default_factory=list)

    @property
    def label(self) -> str:
        return f"{self.ianseo_event} {self.category.level}"

    @property
    def ianseo_event(self) -> str:
        """The event as the entry list names it: "Recurve Women"."""
        gender = "Men" if self.category.gender == "Male" else "Women"
        return f"{self.category.bow_style} {gender}"


def read_events(folder: Path, *, level: str, brackets: bool = False) -> list[Event]:
    events: list[Event] = []
    for qualification_code, ranking_code, bracket_code in INDIVIDUAL:
        qualification_pdf = folder / f"{qualification_code}.pdf"
        ranking_pdf = folder / f"{ranking_code}.pdf"
        if not qualification_pdf.exists():
            raise SystemExit(f"missing {qualification_pdf}")
        category, rows = parse_qualification(qualification_pdf, level=level)
        _, places = (
            parse_final_ranking(ranking_pdf, level=level)
            if ranking_pdf.exists()
            else (category, [])
        )
        matches: list[BracketMatch] = []
        if brackets:
            bracket_pdf = folder / f"{bracket_code}.pdf"
            if bracket_pdf.exists():
                _, matches = parse_brackets(bracket_pdf, level=level)
        events.append(Event(category, rows, places, matches))
    return events


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _append(path: Path, sheet_name: str, rows: Iterable[Sequence[object]]) -> int:
    book = load_workbook(path)
    sheet = book[sheet_name]
    written = 0
    for row in rows:
        sheet.append(list(row))
        written += 1
    book.save(path)
    book.close()
    return written


def _next_index(path: Path, sheet_name: str, column: str = "record_index") -> int:
    book = load_workbook(path, read_only=True, data_only=True)
    sheet = book[sheet_name]
    rows = sheet.iter_rows(values_only=True)
    header = [str(c or "") for c in next(rows)]
    position = header.index(column)
    highest = 0
    for row in rows:
        value = row[position]
        if isinstance(value, int):
            highest = max(highest, value)
    book.close()
    return highest + 1


def _amend_competition(path: Path, sheet_name: str, sha256: str,
                       updates: dict[str, object]) -> bool:
    """Bring one competition row's own columns up to date.

    Used by the bracket top-up, which adds matches to a competition already in
    the archive and so must correct the counts written when it had none.

    The row is found by the checksum of the document it came from, never by
    name: two championships in this archive differ only by an ordinal inside a
    sixteen-word title.
    """
    book = load_workbook(path)
    sheet = book[sheet_name]
    header = [str(cell.value or "").strip() for cell in sheet[1]]
    if "source_sha256" not in header:
        book.close()
        return False
    sha_at = header.index("source_sha256")
    for row in sheet.iter_rows(min_row=2):
        if str(row[sha_at].value or "").strip() != sha256:
            continue
        for name, value in updates.items():
            if name in header:
                row[header.index(name)].value = value
        book.save(path)
        book.close()
        return True
    book.close()
    return False


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--folder", required=True, type=Path,
                        help="directory holding the ianseo sheets (IQRM.pdf and friends)")
    parser.add_argument("--document", required=True, type=Path,
                        help="the AAI PDF: the archive document and the id source")
    parser.add_argument("--name", required=True, help="competition name for the masters")
    parser.add_argument("--date", required=True, help="start date, DD-MM-YYYY")
    parser.add_argument("--venue", required=True)
    parser.add_argument("--type", default="National Championship")
    parser.add_argument("--level", default="Senior")
    parser.add_argument("--brackets", action="store_true",
                        help="read the elimination brackets and write only those, "
                             "topping up a competition whose results are already in")
    parser.add_argument("--write", action="store_true",
                        help="append to the masters; without it nothing is written")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    paths = settings.paths
    run_id = f"ianseo{args.folder.name}-{datetime.now():%Y%m%dT%H%M%S}"
    extracted_at = datetime.now().astimezone().isoformat(timespec="seconds")

    events = read_events(args.folder, level=args.level, brackets=args.brackets)
    entries = parse_entries(args.folder / "ENA.pdf") if (args.folder / "ENA.pdf").exists() else []
    tally = medal_tally_ids(args.document)
    register = Register.load(paths.project_root / "Results" / "player_profile_master.xlsx")
    corpus = corpus_ids(paths.master_excel_path, settings.excel.master_sheet_name)
    resolver = Resolver(register, tally, entries, corpus)

    print(f"ianseo folder : {args.folder}")
    print(f"document      : {args.document.name[:66]}")
    print(f"entry list    : {len(entries)} entrants with a date of birth")
    print(f"medal tally   : {len(tally)} printed registration numbers")
    print(f"corpus        : {len(corpus)} names already printed against a number")
    print(f"register      : {len(register.names)} archers")
    print()

    source_file = args.document.name
    source_sha = _sha256(args.document)
    base = [source_file, source_sha]
    meta = [args.name, args.date, args.venue]

    qualification_rows: list[list[object]] = []
    placing_rows: list[list[object]] = []
    unresolved: list[tuple[str, str, str, str]] = []
    conflicts: list[tuple[str, str, str, str]] = []
    identified: dict[tuple[str, str], str] = {}

    index = _next_index(paths.master_excel_path, settings.excel.master_sheet_name)
    for event in events:
        category = event.category
        gender = category.gender
        for row in event.qualification:
            found = resolver.resolve(
                row.name, row.noc,
                event=event.ianseo_event, target=row.target,
            )
            # Keyed by the unit as well as the name, so that the two Khushi
            # Kumaris of Recurve Women keep their own numbers. Keyed by name
            # alone, the second overwrote the first, both final placings were
            # filed under one archer and the loader dropped one of them.
            identified[(event.label, _key(row.name), row.noc)] = found.aai_id
            if not found.aai_id:
                unresolved.append((event.label, row.name, row.noc, found.evidence))
            else:
                # Where the corpus prints exactly one number for this name and
                # it is not the one chosen, say so. It happens when that number
                # is in no register entry, so the corpus rule stood aside; the
                # operator settles it in identity_pins.csv, not a rule here.
                printed = corpus.get(_key(row.name), set())
                if len(printed) == 1 and found.aai_id not in printed:
                    conflicts.append(
                        (row.name, row.noc, found.aai_id, next(iter(printed)))
                    )
            qualification_rows.append([
                *base, "Results", index, extracted_at, run_id, 1,
                *meta,
                found.aai_id, None, row.name, gender,
                category.event_distance, category.level, category.bow_style,
                1, row.score_1, row.score_2, row.total, row.printed_rank,
                row.x_count, row.ten_count, row.shoot_off or None,
            ])
            index += 1

    index = _next_index(paths.elimination_master_excel_path,
                        settings.excel.elimination_ranks_sheet_name)
    for event in events:
        category = event.category
        for place in event.ranking:
            aai_id = identified.get((event.label, _key(place.name), place.noc), "")
            placing_rows.append([
                *base, "Elimination Ranks", index, extracted_at, run_id, 1,
                *meta,
                _PHASE, category.bow_style, category.level,
                category.event_distance, category.gender, event.label,
                place.position, place.name, aai_id,
                _MEDALS.get(place.position), place.page,
            ])
            index += 1

    match_rows: list[list[object]] = []
    if args.brackets:
        index = _next_index(paths.elimination_master_excel_path,
                            settings.excel.elimination_sheet_name)
        for event in events:
            category = event.category
            for match in event.matches:
                first = identified.get((event.label, _key(match.archer1), match.noc1), "")
                second = identified.get((event.label, _key(match.archer2), match.noc2), "")
                winner_id = ""
                if _key(match.winner) == _key(match.archer1):
                    winner_id = first
                elif _key(match.winner) == _key(match.archer2):
                    winner_id = second
                match_rows.append([
                    *base, "Eliminations", index, extracted_at, run_id, 1,
                    *meta,
                    category.gender, category.event_distance, category.level,
                    category.bow_style, match.round_name,
                    first, match.archer1, second, match.archer2,
                    match.score1, match.score2,
                    "Yes" if match.went_to_a_shoot_off else "No",
                    # The ``+`` says who was nearer the centre, which the
                    # winner column already records; the archive stores the
                    # arrow itself.
                    match.shoot_off_1.rstrip("+") or None,
                    match.shoot_off_2.rstrip("+") or None,
                    winner_id, match.winner,
                ])
                index += 1

    for event in events:
        print(f"  {event.label:<26} qualification {len(event.qualification):>4}"
              f"   placings {len(event.ranking):>4}"
              + (f"   matches {len(event.matches):>4}" if args.brackets else ""))
    print()
    print("IDENTIFICATION")
    for evidence, count in resolver.counts.most_common():
        print(f"  {count:>4}  {evidence}")
    # Column 10 is AAI_ID: seven provenance columns, then Comp_Name,
    # Comp_Date and Venue. Counting column 14 counted the distance, which is
    # never blank, and reported every run as 100% identified.
    if match_rows:
        # Columns 15 and 17 are aai-id1 and aai-id2, and 24 is aai-winner:
        # seven provenance columns, three of competition, four of event, the
        # round, then the two archers with a number each side of a name.
        named = sum(1 for row in match_rows if row[15]) + sum(
            1 for row in match_rows if row[17]
        )
        winners = sum(1 for row in match_rows if row[24])
        print()
        print(f"  {len(match_rows)} matches: {named} of "
              f"{len(match_rows) * 2} archers carry a number, "
              f"{winners} winners named")

    resolved = len(qualification_rows) - len(unresolved)
    print(f"\n  {resolved} of {len(qualification_rows)} qualification rows carry a number "
          f"({resolved / max(1, len(qualification_rows)):.1%})")

    if conflicts:
        print(f"\nCONFLICTS WITH THE CORPUS ({len(conflicts)}) - worth a pin")
        for name, unit, chosen, printed in conflicts:
            print(f"  {name[:30]:<30} {unit:<8} chosen {chosen:<12} corpus prints {printed}")

    if unresolved:
        print(f"\nUNRESOLVED ({len(unresolved)})")
        for label, name, unit, why in unresolved[:40]:
            print(f"  {label:<24} {name[:30]:<30} {unit:<8} {why}")
        if len(unresolved) > 40:
            print(f"  ... {len(unresolved) - 40} more")

    if not args.write:
        print("\nDry run: nothing written. Pass --write to append to the masters.")
        return 0

    if args.brackets:
        # A top-up: the competition, its qualification rows and its placings
        # are already in the master, so only the matches are appended and the
        # competition's own elimination columns are brought up to date. Writing
        # the results again would double every score in the archive.
        appended = _append(paths.elimination_master_excel_path,
                           settings.excel.elimination_sheet_name, match_rows)
        draws = sorted({
            len({m.archer1 for m in e.matches if m.round_name == "R64"}
                | {m.archer2 for m in e.matches if m.round_name == "R64"})
            for e in events if e.matches
        })
        contested = [e for e in events if e.matches]
        pages = max((m.page for e in events for m in e.matches), default=0)
        updated = _amend_competition(
            paths.project_root / "Results" / "Master_Competitions.xlsx",
            settings.excel.competition_sheet_name,
            source_sha,
            {
                "Elimination Matches": appended,
                "Draw Sizes": ", ".join(str(size) for size in draws),
                "Draw Check": "as expected",
                "Bracket Pages": pages * len(contested),
            },
        )
        print()
        print(f"Written: {appended} elimination matches"
              f"{'' if updated else ' (the competition row was not found)'}")
        print("Now run: python build_database.py --refresh")
        return 0

    written = _append(paths.master_excel_path, settings.excel.master_sheet_name,
                      qualification_rows)
    places = _append(paths.elimination_master_excel_path,
                     settings.excel.elimination_ranks_sheet_name, placing_rows)

    competition_index = _next_index(
        paths.project_root / "Results" / "Master_Competitions.xlsx", "Competitions")
    distances = sorted({e.category.event_distance for e in events})
    bows = sorted({e.category.bow_style for e in events})
    _append(paths.project_root / "Results" / "Master_Competitions.xlsx", "Competitions", [[
        *base, "Competition", competition_index, extracted_at, run_id, 1,
        *meta, args.type,
        ", ".join(bows), args.level, ", ".join(distances), len(events),
        written, 0, "", "not read", 0, 0,
    ]])

    print(f"\nWritten: {written} qualification rows, {places} placings, 1 competition")
    print("Now run: python build_database.py --refresh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
