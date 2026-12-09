"""Reading ianseo's own result PDFs.

Every national document in this corpus so far has been the Archery Association
of India's compilation, whose rows carry an ``AAI ID NO.`` column. The senior
nationals at Shillong broke that: AAI's own compilation is 82 pages of which 77
are **ianseo output pasted in unchanged**, and only its three medal-tally pages
print a registration number at all.

ianseo's own PDFs are a better source than a scan of a compilation of them, so
this module reads them directly. What they offer that the AAI format does not:

* **Per-distance scores and their own ranks** - ``343 / 1  337 / 2`` - so the
  two halves of a 720 are read rather than inferred.
* **X and 10 counts in separate columns**, which the AAI sheets often omit.
* **Shoot-off and tie markers** (``SO 10``, ``CT``) printed beside the total.
* **A date of birth for every entrant** in the entry list, which is what makes
  an archer identifiable at all when no page prints a number.

What they do not offer is an identifier of any kind. Resolving that is
:mod:`extract_ianseo`'s job, not this module's; here a row carries the name and
unit exactly as printed and nothing is guessed.

**Columns are read from the header's own x positions.** The tables are
genuinely columnar - ianseo lays them out on a fixed grid - so unlike the AAI
documents there is no need to recover columns from the data. The header names
the column and says where it starts; a word belongs to the column whose anchor
it is nearest. That makes the parse robust to a long name running into the unit
beside it, which is the one thing that reliably breaks whitespace splitting.

The geometry is measured, not assumed: on the Shillong recurve men's sheet the
anchors are Rank 31.2, Target 80.4, Name 110.6, NOC 309.0, 70m-1 353.9, 70m-2
385.1, X 431.2, 10 456.0, Score 485.2.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Iterator, Sequence

from extractors.archery.layout import group_lines
from extractors.loaders.base import Word

__all__ = [
    "Category",
    "QualificationRow",
    "RankingRow",
    "Entry",
    "parse_qualification",
    "parse_final_ranking",
    "parse_entries",
    "parse_brackets",
    "read_category",
    "BracketMatch",
]

#: Bow styles ianseo names in a page heading, longest first so "Indian Round"
#: is matched before anything inside it could be.
_BOW_STYLES: Final[tuple[str, ...]] = ("Indian Round", "Recurve", "Compound", "Barebow")

#: The distance each bow style shoots in a senior 720. Read from the header
#: where the header says it (``70m-1``); this is the fallback for sheets that
#: name no distance, and the check that the two agree.
_NOMINAL_DISTANCE: Final[dict[str, str]] = {
    "Recurve": "70m",
    "Compound": "50m",
    "Barebow": "50m",
    "Indian Round": "50m",
}

_GENDERS: Final[dict[str, str]] = {"Men": "Male", "Women": "Female"}

#: ``70m-1``, ``50m-2`` - a distance column and which half of the round it is.
_DISTANCE_COLUMN: Final[re.Pattern[str]] = re.compile(
    r"^(?P<metres>\d{2,3})m-(?P<half>\d)$", re.IGNORECASE
)

#: One distance's score and that distance's own rank: ``343 / 1``, ``317 /7``.
#:
#: Read from the line rather than from the two distance columns, and this is
#: the one place where column anchors are the wrong tool. The first distance's
#: *rank* sits only 3.3pt left of the second distance's *score* - 372.8 against
#: 382.7 on the recurve men's sheet - so it falls on the far side of the
#: midpoint between the two column anchors and lands in the second column. Read
#: by column, Dhiraj Bommadevara's ``343 / 1  337 / 2`` becomes 343 and 1.
#: The slash cannot be misread, so the pair is taken from the text instead.
_HALF: Final[re.Pattern[str]] = re.compile(r"(?P<score>\d{2,3})\s*/\s*(?P<rank>\d{1,3})")

#: A shoot-off marker printed after the total: ``SO 10`` is a 10 shot off, and
#: the arrow value is worth keeping - it is how a tie was actually broken.
_SHOOT_OFF: Final[re.Pattern[str]] = re.compile(r"^SO$|^SO\s*(?P<arrow>\d{1,2})$", re.IGNORECASE)

#: Equal scores separated by neither X count nor shoot-off ("counted tie").
_TIE_MARKER: Final[re.Pattern[str]] = re.compile(r"^C\.?T\.?$", re.IGNORECASE)

#: A target assignment: ``13D``, ``4A``.
_TARGET: Final[re.Pattern[str]] = re.compile(r"^\d{1,3}[A-D]$", re.IGNORECASE)

#: ``08 Oct 2007`` as the entry list prints it.
_DOB: Final[re.Pattern[str]] = re.compile(r"\b\d{2} [A-Za-z]{3} \d{4}\b")


def _is_event(text: str) -> bool:
    """Does this name an individual event - a bow style and a gender?"""
    return any(
        bow.lower() in text.lower() for bow in _BOW_STYLES
    ) and any(re.search(rf"\b{word}\b", text, re.IGNORECASE) for word in _GENDERS)

#: Words that mark a line as the table's own furniture rather than a result.
_FURNITURE: Final[re.Pattern[str]] = re.compile(
    r"Report Created|Powered by|^Page \d|RESULTS|SUMMARY|Qualification Round|"
    r"Final Ranking|Elimination Round|Final Round|ENTRIES BY",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Category:
    """What event a sheet is for, read from its own heading."""

    bow_style: str
    gender: str
    #: ``Senior`` here; ianseo's Indian nationals sheets carry the age level in
    #: the competition title rather than the event heading, so the caller
    #: supplies it and this stays a plain string.
    level: str = "Senior"
    distance: str = ""

    @property
    def event_distance(self) -> str:
        return self.distance or _NOMINAL_DISTANCE.get(self.bow_style, "")


@dataclass(frozen=True, slots=True)
class QualificationRow:
    """One archer's qualification round, as the sheet prints it."""

    printed_rank: int | None
    target: str
    name: str
    noc: str
    score_1: int | None
    score_2: int | None
    total: int | None
    x_count: int | None
    ten_count: int | None
    shoot_off: str
    page: int
    raw: str


@dataclass(frozen=True, slots=True)
class RankingRow:
    """A finishing position from the final ranking sheet."""

    position: int
    name: str
    noc: str
    page: int


@dataclass(frozen=True, slots=True)
class Entry:
    """An entry list line: the only place a date of birth is printed."""

    name: str
    noc: str
    country: str
    date_of_birth: str
    target: str
    event: str


# ---------------------------------------------------------------------------
# Pages, lines and columns
# ---------------------------------------------------------------------------


def _words(path: Path) -> Iterator[tuple[int, Sequence[Word]]]:
    """Every page's words, in reading order, page number first.

    pdfplumber is used directly rather than through
    :class:`~extractors.loaders.pdf_loader.PdfLoader`. The loader exists to
    repair the AAI documents - overprinted glyphs, rotated headers, OCR
    fallback - and ianseo's PDFs are machine-generated text that needs none of
    it; going straight to the page keeps what is read identical to what is
    printed.
    """
    import pdfplumber  # imported here so the module costs nothing to import

    with pdfplumber.open(str(path)) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            yield number, [
                Word(
                    text=word["text"],
                    x0=float(word["x0"]),
                    x1=float(word["x1"]),
                    top=float(word["top"]),
                    bottom=float(word["bottom"]),
                    page=number,
                )
                for word in page.extract_words()
            ]


#: Columns whose data is left-aligned under its own heading. Everything else
#: on these sheets is a right-aligned number.
_TEXT_COLUMNS: Final[frozenset[str]] = frozenset(
    {"Name", "NOC", "Country", "Target", "Event", "Code"}
)

#: Kept clear of a left-aligned column's first glyph when using its anchor as
#: a boundary.
_EDGE: Final[float] = 1.0


@dataclass(frozen=True, slots=True)
class _Columns:
    """Where each named column starts, and where one column ends and the next
    begins.

    Two kinds of column need two different boundaries, and using one rule for
    both cost real data.

    **A right-aligned number starts left of its own heading.** ``343`` sits at
    351.5 under a ``70m-1`` heading at 353.9, so a boundary at the heading
    would put the score in the column before it. The midpoint between the two
    headings is the boundary that works.

    **A left-aligned name can run right up to the next column.** On the final
    ranking sheet the names are long and the midpoint between ``Name`` at 110.6
    and ``NOC`` at 309.0 falls at 209.8 - mid-name. ``CHINGSUBAM TENNIS SINGH``
    lost ``SINGH`` to the NOC column and stopped matching himself in the
    qualification sheet. For a left-aligned column the boundary is its own
    anchor, just clear of its first glyph, because the sheet itself must keep
    the columns from colliding.
    """

    names: tuple[str, ...]
    anchors: tuple[float, ...]

    @property
    def bounds(self) -> tuple[float, ...]:
        return tuple(
            self.anchors[i + 1] - _EDGE
            if self.names[i + 1] in _TEXT_COLUMNS
            else (self.anchors[i] + self.anchors[i + 1]) / 2
            for i in range(len(self.anchors) - 1)
        )

    def column_of(self, word: Word) -> str:
        return self.names[bisect_right(self.bounds, word.x0)]

    def group(self, words: Sequence[Word]) -> dict[str, list[Word]]:
        grouped: dict[str, list[Word]] = {name: [] for name in self.names}
        for word in words:
            grouped[self.column_of(word)].append(word)
        return grouped


def _header_columns(line: Sequence[Word], required: Sequence[str]) -> _Columns | None:
    """Read a header line into columns, or decide it is not the header."""
    texts = [word.text for word in line]
    if not all(any(r.lower() == t.lower() for t in texts) for r in required):
        return None
    ordered = sorted(line, key=lambda w: w.x0)
    return _Columns(
        names=tuple(word.text for word in ordered),
        anchors=tuple(word.x0 for word in ordered),
    )


def _lines(words: Sequence[Word]) -> list[Sequence[Word]]:
    return [tuple(sorted(line.words, key=lambda w: w.x0)) for line in group_lines(words)]


def _text(words: Sequence[Word]) -> str:
    return " ".join(word.text for word in words)


def _is_furniture(words: Sequence[Word]) -> bool:
    return bool(_FURNITURE.search(_text(words)))


def read_category(path: Path, *, level: str = "Senior") -> Category:
    """The event a sheet is for, from the second line of its first page."""
    for _, words in _words(path):
        for line in _lines(words):
            text = _text(line)
            for bow in _BOW_STYLES:
                if not text.lower().startswith(bow.lower()):
                    continue
                for word, gender in _GENDERS.items():
                    if re.search(rf"\b{word}\b", text, re.IGNORECASE):
                        # "Recurve Men Team" is a different event; the caller
                        # asks only for individual sheets, so a team heading
                        # here means the wrong file was handed over.
                        if re.search(r"\bteam\b", text, re.IGNORECASE):
                            raise ValueError(f"{path.name} is a team sheet: {text!r}")
                        return Category(bow_style=bow, gender=gender, level=level)
        break
    raise ValueError(f"{path.name}: no event heading found on page 1")


# ---------------------------------------------------------------------------
# Qualification
# ---------------------------------------------------------------------------


def _integer(words: Sequence[Word]) -> int | None:
    for word in words:
        if word.text.isdigit():
            return int(word.text)
    return None


def parse_qualification(path: Path, *, level: str = "Senior") -> tuple[Category, list[QualificationRow]]:
    """Read an individual qualification sheet (``IQRM.pdf`` and friends).

    The two distance columns print the score and that distance's own rank
    separated by a slash - ``343 / 1`` - and only the score is kept: the
    per-distance rank is derivable and the project's schema has nowhere to put
    it. The first integer in the column is the score, because the slash and the
    rank sort to its right.
    """
    category = read_category(path, level=level)
    rows: list[QualificationRow] = []
    distance = ""
    columns: _Columns | None = None

    for page, words in _words(path):
        # Each page repeats the table header, and the lines above it are the
        # page's own title block. Forgetting the header at a page boundary is
        # what let "Shillong, Meghalaya" arrive as a competitor.
        columns = None
        for line in _lines(words):
            if not line:
                continue
            header = _header_columns(line, ("Rank", "Name", "Score"))
            if header is not None:
                columns = header
                for name in header.names:
                    match = _DISTANCE_COLUMN.match(name)
                    if match:
                        distance = f"{int(match.group('metres'))}m"
                continue
            if columns is None or _is_furniture(line):
                continue

            grouped = columns.group(line)
            name = " ".join(w.text for w in grouped.get("Name", []))
            if not name:
                continue

            target_words = grouped.get("Target", [])
            target = next((w.text for w in target_words if _TARGET.match(w.text)), "")
            halves = [int(m.group("score")) for m in _HALF.finditer(_text(line))]
            score_1 = halves[0] if halves else None
            score_2 = halves[1] if len(halves) > 1 else None
            total = _integer(grouped.get("Score", []))

            # A row with no total at all is not a result: on these sheets that
            # is the "Total" line of a team sheet or a page footer that slipped
            # past the furniture test.
            if total is None:
                continue

            shoot_off = ""
            for word in grouped.get("Score", []):
                marker = _SHOOT_OFF.match(word.text)
                if marker:
                    shoot_off = marker.group("arrow") or "Yes"
                elif _TIE_MARKER.match(word.text):
                    shoot_off = shoot_off or "CT"
            trailing = [
                w.text
                for w in line
                if w.x0 > columns.anchors[-1] + 20 and not w.text.isdigit()
            ]
            for text in trailing:
                marker = _SHOOT_OFF.match(text)
                if marker:
                    shoot_off = marker.group("arrow") or "Yes"

            rows.append(
                QualificationRow(
                    printed_rank=_integer(grouped.get("Rank", [])),
                    target=target,
                    name=name,
                    noc=" ".join(w.text for w in grouped.get("NOC", [])),
                    score_1=score_1,
                    score_2=score_2,
                    total=total,
                    x_count=_integer(grouped.get("X", [])),
                    ten_count=_integer(grouped.get("10", [])),
                    shoot_off=shoot_off,
                    page=page,
                    raw=_text(line)[:200],
                )
            )

    if distance:
        category = Category(
            bow_style=category.bow_style,
            gender=category.gender,
            level=category.level,
            distance=distance,
        )
    return category, rows


# ---------------------------------------------------------------------------
# Final ranking
# ---------------------------------------------------------------------------


def parse_final_ranking(path: Path, *, level: str = "Senior") -> tuple[Category, list[RankingRow]]:
    """Read a final ranking sheet (``IFRM.pdf`` and friends).

    Shared places print the number once: rank 11 is followed by a line with no
    rank at all, and that archer is also 11th. The last number seen is
    therefore carried forward rather than treated as missing, which is the
    whole reason this is not a two-column text split.
    """
    category = read_category(path, level=level)
    rows: list[RankingRow] = []
    columns: _Columns | None = None
    carried: int | None = None

    for page, words in _words(path):
        # Each page repeats the table header, and the lines above it are the
        # page's own title block. Forgetting the header at a page boundary is
        # what let "Shillong, Meghalaya" arrive as a competitor.
        columns = None
        for line in _lines(words):
            if not line:
                continue
            header = _header_columns(line, ("Rank", "Name", "NOC"))
            if header is not None:
                columns = header
                continue
            if columns is None or _is_furniture(line):
                continue

            grouped = columns.group(line)
            name = " ".join(w.text for w in grouped.get("Name", []))
            if not name:
                continue
            printed = _integer(grouped.get("Rank", []))
            if printed is not None:
                carried = printed
            if carried is None:
                continue
            rows.append(
                RankingRow(
                    position=carried,
                    name=name,
                    noc=next((w.text for w in grouped.get("NOC", [])), ""),
                    page=page,
                )
            )
    return category, rows


# ---------------------------------------------------------------------------
# Entry list - the date of birth source
# ---------------------------------------------------------------------------


def parse_entries(path: Path) -> list[Entry]:
    """Read ``ENA.pdf``: every entrant with unit, date of birth and event.

    This is the only page in the whole publication that prints a date of birth,
    and without it an archer who appears nowhere else in the corpus cannot be
    told from a namesake. The parse is by column anchor like the others, so a
    unit name running into a long athlete name does not merge the two.
    """
    entries: list[Entry] = []
    columns: _Columns | None = None

    for _, words in _words(path):
        columns = None  # see the note in parse_qualification
        for line in _lines(words):
            if not line:
                continue
            header = _header_columns(line, ("Name", "NOC", "Event"))
            if header is not None:
                columns = header
                continue
            if columns is None or _is_furniture(line):
                continue
            grouped = columns.group(line)
            # The date is three separate words to pdfplumber, and which column
            # they land in differs between the dated and undated editions of
            # this sheet, so it is read from the line's text.
            match = _DOB.search(_text(line))
            dob = match.group(0) if match else ""
            name = " ".join(w.text for w in grouped.get("Name", []))
            event = " ".join(w.text for w in grouped.get("Event", []))
            # Every page repeats "11-18 Nov 2026 Entries" above the table, and
            # the date inside it satisfies the date-of-birth pattern, so the
            # header arrived as an entrant called "11-18" born 18 Nov 2026.
            # A real entry names its event; the header names none. With this
            # the parse returns 791 entrants, which is exactly what the
            # competition's own entry-count page totals.
            if not name or not dob or not _is_event(event):
                continue
            entries.append(
                Entry(
                    name=name,
                    noc=next((w.text for w in grouped.get("NOC", [])), ""),
                    country=" ".join(w.text for w in grouped.get("Country", [])),
                    date_of_birth=dob,
                    target=next(
                        (w.text for w in line if _TARGET.match(w.text)), ""
                    ),
                    event=" ".join(w.text for w in grouped.get("Event", [])),
                )
            )
    return entries


# ---------------------------------------------------------------------------
# Elimination brackets
# ---------------------------------------------------------------------------
#
# A bracket sheet is a ladder, and ianseo draws it on a fixed grid: each round
# occupies a column 83 points to the right of the one before, and an archer who
# wins is reprinted in the next column with his set points on the line beneath
# his name. Reading it is therefore a matter of knowing where the columns are
# and that a score belongs to the name above it.
#
# Measured on all four Shillong sheets, every page: the left-hand table holds
# the first round's archers - seed and qualification score from 36, name from
# 102, unit from 201 - and the bracket columns begin at 238, 321, 404 and 487.
# A cell's text starts at its column and runs right, so a long set list such as
# ``(27,28,27,28,29-T. 9+)`` spills across the empty space beside it; the next
# column's start, not the midpoint between them, is where one cell ends and the
# next begins. Getting that wrong loses the shoot-off arrow and nothing else,
# which is exactly the kind of error that would not be noticed.
#
# The column headings name the rounds - 1/32, 1/16, 1/8, Quarterfinals,
# Semifinals, Finals - so the round is read rather than counted. Both the
# elimination pages and the final-round page are read the same way; what
# differs is only which headings they carry.

#: Where each bracket column starts. Measured; a heading that does not land in
#: the column it labels raises rather than being quietly reassigned.
_BRACKET_COLUMNS: Final[tuple[float, ...]] = (238.0, 321.0, 404.0, 487.0)

#: How far right of its column's start a heading may sit. The widest measured
#: offset is 33 (``1/8`` at 437 over the column at 404).
_HEADING_REACH: Final[float] = 45.0

#: Slack on a column's left edge. The measured starts are whole numbers but the
#: words themselves sit a fraction to the left of them - the finals column
#: begins at 403.94, not 404 - and a boundary tested exactly left every third
#: column's first word, and so its archer's name, outside its own column.
_COLUMN_SLACK: Final[float] = 2.0

#: Two words belong to the same row of the ladder within this many points. The
#: name and set points of one archer are sometimes a point apart - "MRINAL
#: CHAUHAN" and its 6 sit at 243 while the seed and unit beside them sit at 242.
_ROW_TOLERANCE: Final[float] = 4.0

#: A winner's score is printed on the line below his name, 13 points down.
_SCORE_DROP: Final[float] = 20.0

#: ianseo's heading for each round, and what this archive calls it.
_ROUND_NAMES: Final[dict[str, str]] = {
    "1/32": "R64",
    "1/16": "R32",
    "1/8": "R16",
    "quarterfinals": "Quarter",
    "semifinals": "Semi",
    "finals": "Final",
}

#: ``(SSCB)`` beside a winner's name in a bracket column.
_PARENTHESISED: Final[re.Pattern[str]] = re.compile(r"^\((?P<noc>[A-Z&/ .-]{2,12})\)$")

#: ``(27,28,29)``, ``(29,27,28,22,27-T. 9)``, ``(T. X)``, ``146`` - the set
#: list, if any, and the shoot-off arrow it ends with. ``+`` marks the arrow
#: nearer the centre when the two are of equal value.
#:
#: The arrow is not always a number. A tied compound match at Shillong reads
#: ``144 (T. X)`` against ``144 (T. 9)``: an X, which beats a 10, let alone a
#: 9. Reading digits only left both archers tied with nothing to separate them
#: and three matches across the two compound events with no winner at all.
_SHOOT_OFF_ARROW: Final[re.Pattern[str]] = re.compile(
    r"T\.?\s*(?P<arrow>X|M|\d{1,2})(?P<closest>\+?)", re.IGNORECASE
)

#: What a shoot-off arrow is worth, for deciding who went through. An X counts
#: above a 10 and a miss below a 1, which is this archive's standing rule.
_ARROW_VALUES: Final[dict[str, int]] = {"X": 11, "M": 0}


def _arrow_value(arrow: str) -> int | None:
    """A shoot-off arrow as a number, X highest and a miss lowest."""
    text = arrow.rstrip("+").upper()
    if text in _ARROW_VALUES:
        return _ARROW_VALUES[text]
    return int(text) if text.isdigit() else None

#: The medal column's own labels, which sit over the last bracket column.
_MEDALS: Final[frozenset[str]] = frozenset({"GOLD", "SILVER", "BRONZE"})

#: Where the bracket stops and the final ranking table beneath it begins.
_RANK_TABLE: Final[re.Pattern[str]] = re.compile(r"^Final\s+Rank", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class BracketMatch:
    """One elimination match, as the bracket sheet prints it."""

    round_name: str
    archer1: str
    noc1: str
    score1: str
    shoot_off_1: str
    archer2: str
    noc2: str
    score2: str
    shoot_off_2: str
    winner: str
    page: int

    @property
    def went_to_a_shoot_off(self) -> bool:
        return bool(self.shoot_off_1 or self.shoot_off_2)


@dataclass(frozen=True, slots=True)
class _Slot:
    """An archer in one column of the ladder, with the score he made there."""

    top: float
    name: str
    noc: str
    score: str
    shoot_off: str


def _rows(words: Sequence[Word], tolerance: float = _ROW_TOLERANCE) -> list[list[Word]]:
    """Words gathered into rows by their tops, each row ordered left to right.

    The module's :func:`_lines` is not used here: it groups a whole page, and a
    bracket page holds several columns whose rows do not line up with each
    other. Each column is gathered on its own.
    """
    out: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if out and abs(word.top - out[-1][0].top) <= tolerance:
            out[-1].append(word)
        else:
            out.append([word])
    return [sorted(row, key=lambda w: w.x0) for row in out]


def _column_span(index: int) -> tuple[float, float]:
    """Where one bracket column begins and ends, slack included."""
    start = _BRACKET_COLUMNS[index] - _COLUMN_SLACK
    end = (
        _BRACKET_COLUMNS[index + 1] - _COLUMN_SLACK
        if index + 1 < len(_BRACKET_COLUMNS)
        else start + 83.0 + _COLUMN_SLACK
    )
    return start, end


def _score_and_shoot_off(words: Sequence[Word], column: float) -> tuple[str, str]:
    """The set points at *column*, and the shoot-off arrow in the set list."""
    score = ""
    for word in words:
        if abs(word.x0 - column) <= 6.0 and word.text.strip().isdigit():
            score = word.text.strip()
            break
    found = _SHOOT_OFF_ARROW.search(" ".join(word.text for word in words))
    # The ``+`` is kept: it is the sheet's way of saying whose arrow was nearer
    # the centre, and on a tied compound match it is the only thing that says
    # who went through. Strip it when writing the arrow out, not before.
    return score, (found.group("arrow") + found.group("closest")) if found else ""


def _bracket_body(words: Sequence[Word]) -> list[Word]:
    """The ladder itself: below the headings, above the final ranking table."""
    cut = min(
        (word.top for word in words if _RANK_TABLE.match(word.text)),
        default=None,
    )
    if cut is None:
        # The rank table's heading is two words; find it as a pair instead.
        rows = _rows(words)
        for row in rows:
            if _RANK_TABLE.match(_text(row)):
                cut = row[0].top
                break
    limit = cut if cut is not None else float("inf")
    return [
        word
        for word in words
        if 150.0 < word.top < limit and word.text.strip().upper() not in _MEDALS
    ]


#: Where the first round's archers are printed, left of the ladder itself.
_FIRST_NAME: Final[tuple[float, float]] = (95.0, 199.0)
_FIRST_NOC: Final[tuple[float, float]] = (199.0, 232.0)


def _headings(words: Sequence[Word]) -> dict[int, str]:
    """Which round each bracket column holds, from the column headings."""
    found: dict[int, str] = {}
    for word in words:
        if not 120.0 < word.top < 145.0 or word.x0 < _BRACKET_COLUMNS[0] - 12.0:
            continue
        name = _ROUND_NAMES.get(word.text.strip().lower())
        if name is None:
            continue
        for index, column in enumerate(_BRACKET_COLUMNS):
            if 0 <= word.x0 - column <= _HEADING_REACH:
                found[index] = name
                break
        else:
            raise ValueError(
                f"the heading {word.text!r} sits at x={word.x0:.1f}, which is "
                "not inside any bracket column; the sheet's grid has changed"
            )
    return found


def _first_round_slots(words: Sequence[Word]) -> list[_Slot]:
    """The archers of the leftmost round, read from the table beside the ladder."""
    column = _BRACKET_COLUMNS[0]
    _, edge = _column_span(0)
    slots: list[_Slot] = []
    for row in _rows([word for word in words if word.x0 < edge]):
        name = " ".join(
            word.text for word in row if _FIRST_NAME[0] <= word.x0 < _FIRST_NAME[1]
        ).strip()
        noc = " ".join(
            word.text for word in row if _FIRST_NOC[0] <= word.x0 < _FIRST_NOC[1]
        ).strip()
        if not name or not noc or name[0].isdigit():
            continue
        score, shoot_off = _score_and_shoot_off(
            [word for word in row if word.x0 >= column - _COLUMN_SLACK], column
        )
        slots.append(_Slot(row[0].top, name, noc, score, shoot_off))
    return slots


def _column_slots(words: Sequence[Word], index: int) -> list[_Slot]:
    """The archers printed in one bracket column, each with the score below him.

    A winner's name and unit are on one row and his score on the next, so the
    two are joined by looking a little way down the column - never up, and
    never past the next name.
    """
    column = _BRACKET_COLUMNS[index]
    start, edge = _column_span(index)
    rows = _rows([word for word in words if start <= word.x0 < edge])
    names: list[tuple[int, str, str]] = []
    for position, row in enumerate(rows):
        leading = next((w for w in row if abs(w.x0 - column) <= 6.0), None)
        if leading is None or leading.text.strip().isdigit():
            continue
        noc = ""
        text: list[str] = []
        for word in row:
            found = _PARENTHESISED.match(word.text.strip())
            if found:
                noc = found.group("noc").strip()
            else:
                text.append(word.text)
        name = " ".join(text).strip()
        if name:
            names.append((position, name, noc))

    slots: list[_Slot] = []
    for position, name, noc in names:
        top = rows[position][0].top
        score = shoot_off = ""
        for row in rows[position + 1:]:
            if row[0].top - top > _SCORE_DROP:
                break
            score, shoot_off = _score_and_shoot_off(row, column)
            if score:
                break
        slots.append(_Slot(top, name, noc, score, shoot_off))
    return slots


def _winner(first: _Slot, second: _Slot) -> str:
    """Who won: the higher score, or the arrow marked nearest the centre.

    A recurve shoot-off is awarded as a set point, so those matches already
    read 6-5 and the score settles them. A tied compound match is settled by
    the shoot-off arrow, and where both archers shot the same value, by the
    ``+`` that marks the one nearer the centre.
    """
    if first.score.isdigit() and second.score.isdigit():
        if int(first.score) != int(second.score):
            return first.name if int(first.score) > int(second.score) else second.name
    arrows = [_arrow_value(slot.shoot_off) for slot in (first, second)]
    if arrows[0] is not None and arrows[1] is not None and arrows[0] != arrows[1]:
        return first.name if arrows[0] > arrows[1] else second.name
    marked = [slot.shoot_off.endswith("+") for slot in (first, second)]
    if marked.count(True) == 1:
        return first.name if marked[0] else second.name
    return ""


def parse_brackets(
    path: Path, *, level: str = "Senior"
) -> tuple[Category, list[BracketMatch]]:
    """Every elimination match on a bracket sheet.

    The sheet is printed over several pages: a final-round page carrying the
    quarterfinals, semifinals, final and the match for third, then elimination
    pages carrying the earlier rounds one half of the draw at a time. The
    quarterfinals appear on both - as the last column of the elimination pages
    and the first of the final-round page - so matches are returned once,
    identified by their round and the two archers in them, however many times
    the sheet prints them.
    """
    category = read_category(path, level=level)
    matches: list[BracketMatch] = []
    seen: set[tuple[str, tuple[str, str]]] = set()

    for number, words in _words(path):
        headings = _headings(words)
        if not headings:
            continue
        body = _bracket_body(words)
        for index in sorted(headings):
            played = [
                slot
                for slot in (
                    _first_round_slots(body) if index == 0
                    else _column_slots(body, index)
                )
                if slot.score
            ]
            # An odd slot out would mean a name was read without its opponent,
            # which is a misparse rather than a bracket: better to say so than
            # to invent a match from it.
            if len(played) % 2:
                raise ValueError(
                    f"{path.name} page {number}: the "
                    f"{headings[index]} column holds {len(played)} archers with "
                    "a score, which cannot be paired into matches"
                )
            for first, second in zip(played[::2], played[1::2]):
                # The bronze match is printed under the final, in its column.
                round_name = headings[index]
                if round_name == "Final" and (first, second) != (played[0], played[1]):
                    round_name = "3rd-4th"
                key = (round_name, tuple(sorted((first.name, second.name))))
                if key in seen:
                    continue
                seen.add(key)
                matches.append(
                    BracketMatch(
                        round_name=round_name,
                        archer1=first.name,
                        noc1=first.noc,
                        score1=first.score,
                        shoot_off_1=first.shoot_off,
                        archer2=second.name,
                        noc2=second.noc,
                        score2=second.score,
                        shoot_off_2=second.shoot_off,
                        winner=_winner(first, second),
                        page=number,
                    )
                )
    return category, matches
