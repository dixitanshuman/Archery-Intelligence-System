"""Reading the round-robin stage of a selection trial.

A selection trial shoots two events. Event 1 is the qualification, already read
by the qualification extractor. Event 2 is a **round robin**: the archers who
came through play everybody else once - twelve archers playing eleven matches,
or eight playing seven - and the sheet reports it as one wide table, a row per
archer and a block of four columns per match.

**The opponents are not recoverable.** The sheet gives each archer their own
score in each match and never says who was on the other target, so a match
cannot be written as a pairing the way an elimination match can. That is why
this is a separate table rather than more rows in the elimination one, and it
is why "beat a higher seed" and margin-of-victory are permanently unanswerable
here. What the sheet does give is what the operator asked for: the score and
the arrow count of every match, and whether it was won.

**Score alone means nothing.** A match runs to a variable number of arrows - 9,
12, 15, 16 - so a 148 and a 138 are not comparable until each is divided by the
arrows that produced it. The arrow average is the metric; the raw score is kept
only because it is what the page printed.

The layout, from the two-phase Asian Games trial of May 2026:

    MATCH - 1        MATCH - 2        ...      EVENT - 2
    score arrows bonus point   ...             total score, arrows, average,
                                               average rank, average point,
                                               bonus total, match points,
                                               total points, rank

**The bonus/penalty is derived, not observed.** The operator's account: it is
awarded on the archer's arrow average in that match, against a threshold that
differs by category and has changed over the years, and the threshold is not
printed anywhere. So it is recorded exactly as the sheet gives it and never
recomputed or checked. Storing the arrow average beside it does leave the
thresholds recoverable after the fact - each row is a point on either side of
one - which is the reason to keep both rather than only the bonus.

The four cells of a block sit at fixed offsets from the ``MATCH`` label above
them, and the bonus is blank more often than not - so the cells are placed by
where they are, never by counting them. Counting would slide every later value
one column left the moment a bonus was missing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Final, Iterable, Sequence

from extractors.archery.headings import (
    EventHeading, is_bare_event, looks_like_heading, parse_heading,
)
from extractors.archery.layout import Line, group_lines, normalise_aai
from extractors.loaders.base import LoadedDocument, Word

__all__ = [
    "MatchCell",
    "RoundRobinRow",
    "RoundRobinTable",
    "looks_like_round_robin",
    "read_round_robin",
]

#: The heading that names the stage. Both spellings appear.
_HEADING: Final[re.Pattern[str]] = re.compile(r"round\s*robin", re.IGNORECASE)

#: The rotated sub-header over a score column. The headers on these sheets are
#: printed sideways, so the text layer gives them reversed: SCORE reads EROCS.
#: One appears over every match block and one more over the Event-2 total.
_SCORE_HEADER: Final[re.Pattern[str]] = re.compile(r"^EROCS$", re.IGNORECASE)

#: Where one block's window opens, measured from its own score column.
#:
#: It has to fall between the *previous* block's match point and this block's
#: score. A score sits 8-10pt left of its label and the previous point lands
#: 16pt left of it on a regular pitch - but the pitch is not always regular,
#: and on the one irregular gap in this corpus (41.8pt where the rest are 43.2)
#: the previous point lands only 15.5pt left. Twelve clears both.
_BLOCK_STARTS_AT: Final[float] = -12.0

#: A hair past the extrapolated edge of the final block, so a match point
#: landing exactly on the boundary is still inside it.
_LAST_BLOCK_SLACK: Final[float] = 0.5

#: How far left of a straddled number a boundary is moved. Half a point is
#: enough to clear it and far too little to reach the value before it, which on
#: the tightest layout here still sits ten points away.
_OFF_THE_NUMBER: Final[float] = 0.5

#: How far left of a boundary a number may start and still be treated as the
#: column that boundary opens.
#:
#: This is what separates the two things a straddling number can mean. A score
#: printed a fraction left of where the label puts the edge is the same column,
#: off by rounding: the worst in this corpus starts 0.6pt left. An Event-1
#: value on the identity side of the page is a *different* column that happens
#: to be wide enough to overhang, and the nearest of those starts 13.9pt left.
#: Six points is comfortably outside the first and well clear of the second.
_SNAP_REACH: Final[float] = 6.0

#: An archer's AAI id where the sheet prints one. Two of these documents do
#: not, so it cannot be what identifies a row.
_AAI: Final[re.Pattern[str]] = re.compile(r"AAI[-\s]?0*(\d+)", re.IGNORECASE)

#: The label over a match block, in either spelling this corpus uses:
#: ``MATCH - 1`` on the ranking-trial sheets, ``MATCH-1`` on the team ones.
_MATCH_LABEL: Final[re.Pattern[str]] = re.compile(r"^MATCH\s*-?\s*\d*$", re.IGNORECASE)

#: The header over the unit column, which is where a name ends. Splitting on
#: the column rather than on the words is what keeps "Jammu & Kashmir" whole -
#: taking the last run of letters as the unit would leave the archer called
#: "Hritik Sharma Jammu &".
_UNIT_HEADER: Final[re.Pattern[str]] = re.compile(r"^state\s*/?\s*unit$", re.IGNORECASE)

#: Rows this far apart vertically are different archers.
_ROW_TOLERANCE: Final[float] = 4.0


@dataclass(frozen=True, slots=True)
class MatchCell:
    """One archer's showing in one match of the round robin."""

    number: int
    score: int | None
    arrows: int | None
    bonus: float | None
    point: int | None

    @property
    def arrow_average(self) -> float | None:
        """Score per arrow, which is the only comparable measure here."""
        if self.score is None or not self.arrows:
            return None
        return round(self.score / self.arrows, 4)

    @property
    def was_won(self) -> bool | None:
        return None if self.point is None else self.point == 1


@dataclass(slots=True)
class RoundRobinRow:
    """One archer's whole round robin."""

    aai_id: str
    name: str
    unit: str
    matches: list[MatchCell] = field(default_factory=list)
    #: What the sheet itself totalled, kept to check the reading against.
    total_score: int | None = None
    total_arrows: int | None = None
    arrow_average: float | None = None
    average_rank: int | None = None
    average_point: float | None = None
    bonus_total: float | None = None
    match_points: float | None = None
    total_points: float | None = None
    rank: int | None = None

    @property
    def matches_won(self) -> int:
        return sum(1 for m in self.matches if m.was_won)

    @property
    def computed_score(self) -> int:
        return sum(m.score for m in self.matches if m.score is not None)

    @property
    def computed_arrows(self) -> int:
        return sum(m.arrows for m in self.matches if m.arrows is not None)

    @property
    def computed_average(self) -> float | None:
        if not self.computed_arrows:
            return None
        return round(self.computed_score / self.computed_arrows, 4)


@dataclass(slots=True)
class RoundRobinTable:
    """One category's round robin, from one page."""

    page: int
    category: EventHeading | None
    rows: list[RoundRobinRow] = field(default_factory=list)
    #: Whether the page's heading named no age category. ``RECURVE MEN`` is
    #: bare and parses as Senior by the operator's rule; in a junior document
    #: that files the pool under an event the competition never ran. The caller
    #: re-levels a bare heading from the competition title or the file name.
    heading_is_bare: bool = False
    #: How many matches the sheet lays out - eleven for twelve archers, seven
    #: for eight. Never assumed; read from the header.
    match_count: int = 0
    problems: list[str] = field(default_factory=list)


def looks_like_round_robin(text: str) -> bool:
    """Whether a page's text names it as the round-robin stage."""
    return bool(_HEADING.search(text or ""))


#: A shoot-off note printed onto the end of a value: ``6(SO-10)``, ``1(SO-X*)``.
#: It records how a tie was broken and is not part of the number.
_SHOOT_OFF_NOTE: Final[re.Pattern[str]] = re.compile(
    r"\(\s*S\.?O\.?[^)]*\)\s*$", re.IGNORECASE
)


def _number(text: str) -> float | None:
    """A cell's value, with any shoot-off note stripped off it.

    Dropping the whole cell instead is not a safe failure. The summary is read
    positionally, so a value that does not parse does not leave a gap - it
    shifts everything after it one place left. On page 26 of the senior World
    Cup trial, Tarundeep Rai's rank is printed ``6(SO-10)``, and dropping it
    moved his arrow-average point into the rank field: rank 3.5, which is not
    a rank at all.

    Only an ``SO`` note is stripped, not any parenthesis, so a bracketed arrow
    value is still left to fail as it should.
    """
    cleaned = _SHOOT_OFF_NOTE.sub("", text).strip()
    try:
        return float(cleaned.replace(",", ""))
    except (TypeError, ValueError):
        return None


def _match_columns(lines: Sequence[Line]) -> tuple[list[float], float | None]:
    """Where each match block's score column sits, and where the totals begin.

    Two signals, each doing what the other cannot.

    *How many blocks there are* comes from the ``MATCH`` labels, which are one
    per block in every layout here - eleven, eleven and seven.

    *Where each block is* comes from the rotated ``SCORE`` sub-header sitting
    directly over the column. Deriving the position from the label instead
    means assuming a regular pitch, and one of these layouts is not regular:
    its blocks are 53, 55, 58, 54, 57, 59, 55, 55, 54 and 57 points apart, so
    an offset cut for the average lands inside the score on some blocks and
    outside it on others. The sub-header cannot drift, because it is printed
    over the column it names.

    Returns the score columns and, where the page prints one, the x of the
    Event-2 total that bounds the final block.
    """
    labels: list[float] = []
    scores: list[float] = []
    for line in lines:
        found = sorted(w.x0 for w in line.words if _MATCH_LABEL.match(w.text))
        if len(found) > len(labels):
            labels = found
        heads = sorted(w.x0 for w in line.words if _SCORE_HEADER.match(w.text))
        if len(heads) > len(scores):
            scores = heads

    if not labels:
        return [], None
    # NOTE: anchoring the blocks on *scores* rather than *labels* is the fix
    # layout C needs, and it is not finished - the two anchors do not share an
    # offset, so switching without re-deriving _BLOCK_STARTS_AT breaks the
    # layouts that already read. Labels are used until that is done properly.
    return labels, None


def _snap(boundary: float, numbers: Sequence[Word], floor: float) -> float:
    """Move a block boundary out of the middle of a number.

    The offset from a ``MATCH`` label to its score column is not quite constant
    - it runs -10.1 to -12.6 across one page here - because the pitch itself is
    irregular. Any single offset is therefore wrong somewhere, and where it is
    wrong by enough the boundary opens *inside* the score: on page 23 of the
    junior Asia Cup trial, block six's window opened at 480.1 and its score
    ``148`` starts at 479.5. The score fell to the previous block, which
    already had its four values and discarded it, and block six then read its
    arrows as a score and its point as arrows - 16 and 1 for 148 and 16.

    What no layout ever does is print a number across a column boundary, so
    that is the rule enforced here rather than a better-tuned offset. A
    boundary landing inside a number is moved to just left of it, which is
    where the whitespace is.

    ``floor`` is the previous boundary: a boundary is never moved back past it,
    because a block that swallowed its neighbour would be a worse reading than
    one shifted by a column, and the reconciliation check would catch neither
    as reliably.
    """
    straddled = [
        w for w in numbers
        if w.x0 < boundary < w.x1 and boundary - w.x0 <= _SNAP_REACH
    ]
    if not straddled:
        return boundary
    moved = min(w.x0 for w in straddled) - _OFF_THE_NUMBER
    return moved if moved > floor else boundary


def _windows(
    columns: Sequence[float], total_at: float | None = None,
    words: Sequence[Word] = (),
) -> list[tuple[float, float]]:
    """The x span each match block owns, one per ``MATCH`` label.

    A block runs from just left of its own label to just left of the next
    one's, so no block can reach into its neighbour. Spans rather than fixed
    offsets because the pitch is not quite regular - the tenth block of the May
    2026 senior men's page sits 41.8pt after the ninth where every other gap is
    43.2 - and a fixed offset slides far enough on that block to read the
    previous match's point as this match's score.

    Each boundary is then snapped clear of any number it lands inside; see
    :func:`_snap`. Passing no ``words`` skips that, which is what the geometry
    tests want when they are checking the nominal spans alone.
    """
    gaps = sorted(b - a for a, b in zip(columns, columns[1:]))
    pitch = gaps[len(gaps) // 2] if gaps else 0.0

    numbers = [w for w in words if _number(w.text) is not None]

    edges: list[float] = [c + _BLOCK_STARTS_AT for c in columns]
    if total_at is not None:
        # The Event-2 total column bounds the last block exactly.
        edges.append(total_at + _BLOCK_STARTS_AT)
    else:
        # The totals are on the facing page, so there is nothing to the right
        # to bound the last block and the pitch is extrapolated.
        edges.append(columns[-1] + pitch + _BLOCK_STARTS_AT + _LAST_BLOCK_SLACK)

    # The first edge is snapped like the rest. It has no boundary to its left
    # to act as a floor, and it does not need one: _SNAP_REACH already stops
    # it reaching back to the Event-1 figures printed on the identity side.
    # Without this, page 29 of the senior World Cup trial loses the score of
    # every archer's opening match - 159 starts 0.04pt left of the edge - and
    # reads their arrow count as a score.
    edges[0] = _snap(edges[0], numbers, float("-inf"))
    for index in range(1, len(edges)):
        edges[index] = _snap(edges[index], numbers, edges[index - 1] + 1.0)

    return list(zip(edges, edges[1:]))


def _cells(words: Sequence[Word], span: tuple[float, float]) -> list[str]:
    """Everything printed inside one block, left to right."""
    left, right = span
    return [w.text for w in words if left <= w.x0 < right]


def _match_from(number: int, cells: Sequence[str]) -> MatchCell:
    """One match block's cells, read by their order within the block.

    Order is safe here in a way it is not across the page: a block holds score,
    arrows, an optional bonus, and the match point, in that order, and the
    window it was cut from cannot contain anything else. The bonus is the only
    optional one, so four values mean it is present and three mean it is not.
    """
    values = [_number(cell) for cell in cells]
    values = [v for v in values if v is not None]
    score = arrows = bonus = point = None
    if len(values) >= 4:
        score, arrows, bonus, point = values[0], values[1], values[2], values[3]
    elif len(values) == 3:
        score, arrows, point = values
    elif len(values) == 2:
        score, arrows = values
    elif len(values) == 1:
        score = values[0]
    return MatchCell(
        number=number,
        score=int(score) if score is not None else None,
        arrows=int(arrows) if arrows is not None else None,
        bonus=bonus,
        point=int(point) if point is not None else None,
    )


#: A gap this wide between two words is a column boundary rather than a space.
#: Word spaces on these sheets run about a point; the gap between a name and
#: its unit runs tens of points.
_COLUMN_GAP: Final[float] = 6.0


def _split_name_and_unit(
    head: Sequence[Word], unit_at: float | None
) -> tuple[list[Word], list[Word]]:
    """Divide the identity words into the archer and the unit they shoot for.

    The ``State/Unit`` header is a hint, not the boundary. It is found on these
    pages but does not sit over its own values: on page 27 of the 2026 open
    trial it reads at x=130.8 while ``PSPB`` starts at 123.9, so testing
    position against the header alone files every unit as part of the name -
    ``Atanu Das PSPB`` with nothing in the unit column.

    What is reliable is the gap. A space between two words of a name is about
    a point wide; the gap between the name column and the unit column is tens
    of points. So the split goes at a wide gap, and the header chooses between
    them when a row has more than one - which is what keeps a two-word unit
    whole, since ``West Bengal`` and ``Jammu & Kashmir`` are separated by
    ordinary spaces and only the gap before them is a column.
    """
    letters = [w for w in head if w.text[:1].isalpha()]
    if len(letters) < 2:
        return list(letters), []

    wide = [
        index + 1
        for index, (left, right) in enumerate(zip(letters, letters[1:]))
        if right.x0 - left.x1 >= _COLUMN_GAP
    ]
    if wide:
        if unit_at is not None:
            at = min(wide, key=lambda i: abs(letters[i].x0 - unit_at))
        else:
            at = wide[-1]
        return letters[:at], letters[at:]

    # No column gap at all, so the words run together. Fall back to the header
    # where it separates them, and to the last word otherwise.
    if unit_at is not None:
        name = [w for w in letters if w.x0 < unit_at - 2]
        unit = [w for w in letters if w.x0 >= unit_at - 2]
        if name and unit:
            return name, unit
    return letters[:-1], letters[-1:]


def _aai_id(words: Sequence[Word]) -> str:
    """The archer's AAI id, or empty where the sheet prints none.

    Matched against each word on its own rather than against the joined line.
    One archer in this corpus competes for ``AAI`` itself rather than a state,
    and searching the joined text reads her unit and her first match's score
    together as the id ``AAI 149`` - which then fails to join to the summary
    page, where the same trick makes it ``AAI 6``. An id is one word.
    """
    for word in words:
        if _AAI.fullmatch(word.text):
            return normalise_aai(word.text)
    return ""


def _unit_column(lines: Sequence[Line]) -> float | None:
    """Where the unit column starts, from the ``State/Unit`` header."""
    for line in lines:
        for word in line.words:
            if _UNIT_HEADER.match(word.text):
                return word.x0
    return None


def _read_row(
    words: Sequence[Word], columns: Sequence[float], unit_at: float | None,
    total_at: float | None = None,
) -> RoundRobinRow | None:
    """One archer's row, placed by column rather than by counting values.

    A row is recognised by carrying at least two numbers per match block - a
    score and an arrow count for every match - because the AAI id cannot do it:
    the two team-selection documents print no ids at all. Header rows fail the
    test easily, holding rotated words rather than numbers.
    """
    ordered = sorted(words, key=lambda w: w.x0)
    if not ordered or not columns:
        return None

    first_block = columns[0] + _BLOCK_STARTS_AT
    numeric = sum(1 for w in ordered if _number(w.text) is not None)
    if numeric < 2 * len(columns):
        return None
    if not any(w.text[:1].isalpha() for w in ordered if w.x0 < first_block):
        return None

    aai_id = _aai_id(ordered)

    # Everything left of the first match block is identity: an optional id,
    # the name, the unit, and on some sheets the Event-1 figures.
    head = [w for w in ordered if w.x0 < first_block and not _AAI.fullmatch(w.text)]
    name_words, unit_words = _split_name_and_unit(head, unit_at)
    name = " ".join(w.text for w in name_words)
    unit = " ".join(w.text for w in unit_words)

    row = RoundRobinRow(aai_id=aai_id, name=name.strip(), unit=unit.strip())
    # Snapped against this row's own numbers rather than the page's. The
    # columns are shared but which of them a boundary lands inside is not: a
    # three-digit score reaches further left than a two-digit one, so the row
    # that needs the boundary moved is not always the row above it.
    spans = _windows(columns, total_at, ordered)
    for number, span in enumerate(spans, start=1):
        row.matches.append(_match_from(number, _cells(ordered, span)))

    # Everything past the last block is the sheet's own summary, in a fixed
    # order. Read positionally: these are always present and always numbers.
    tail_from = spans[-1][1] if spans else 0.0
    tail = [_number(w.text) for w in ordered if w.x0 >= tail_from]
    tail = [t for t in tail if t is not None]
    _set_summary(row, tail)
    return row


#: The sheet's own Event-2 summary, in the order every layout here prints it.
#: Verified arithmetically on all three: the arrow-average point, the
#: bonus/penalty total and the match points sum to the total point.
_SUMMARY_FIELDS: Final[tuple[str, ...]] = (
    "total_score", "total_arrows", "arrow_average", "average_rank",
    "average_point", "bonus_total", "match_points", "total_points", "rank",
)

#: Of those, the ones that are counts rather than points.
_WHOLE_FIELDS: Final[tuple[str, ...]] = (
    "total_score", "total_arrows", "average_rank", "rank",
)


def _set_summary(row: RoundRobinRow, values: Sequence[float]) -> None:
    """Fill an archer's summary fields from the numbers the sheet printed."""
    for field_name, value in zip(_SUMMARY_FIELDS, values):
        setattr(row, field_name, value)
    for whole in _WHOLE_FIELDS:
        value = getattr(row, whole)
        if value is not None:
            setattr(row, whole, int(value))


def _who(aai_id: str, name: str, unit: str) -> str:
    """What identifies an archer across a spread.

    The AAI id where there is one. The senior World Cup trial prints none on
    either page of the spread, so the fallback is the archer's name and unit
    together - the two pages of one spread are generated from one source and
    spell them identically, which is what makes a name safe here and not safe
    against a roster.
    """
    if aai_id:
        return aai_id
    # Spaces are dropped, not normalised. One summary row in this corpus comes
    # out of the text layer as "BasantiMahato WestBengal" where the match page
    # has "Basanti Mahato West Bengal", and the words are the only thing the
    # two spellings disagree about.
    return "".join(f"{name}{unit}".casefold().split())


def _rejoin_decimals(texts: Sequence[str]) -> list[str]:
    """Put back a decimal point the text layer emitted as its own word.

    One summary page in this corpus renders ``4.5`` as ``45`` followed by a
    lone ``.``, and does it to every fractional value on the row: ``9.3``,
    ``2.5``, ``9.5``, ``8.5``. Left alone the digits parse as whole numbers,
    which is far worse than failing - an arrow average of 93 would be written
    without anything noticing, because the score and arrow count either side of
    it are undamaged and still reconcile.

    The point always belongs before the last digit of the word ahead of it,
    which is what the surviving arithmetic confirms: 2.5 + 0 + 7 = 9.5 for that
    row, where 25 + 0 + 7 is nothing.
    """
    out: list[str] = []
    skip = False
    for index, text in enumerate(texts):
        if skip:
            skip = False
            continue
        ahead = texts[index + 1] if index + 1 < len(texts) else ""
        if ahead == "." and len(text) > 1 and text.isdigit():
            out.append(f"{text[:-1]}.{text[-1]}")
            skip = True
        else:
            out.append(text)
    return out


def _summary_numbers(words: Sequence[Word]) -> dict[str, list[float]]:
    """Every number on the facing summary page, by the archer it belongs to."""
    out: dict[str, list[float]] = {}
    for line in group_lines(words, tolerance=_ROW_TOLERANCE):
        ordered = sorted(line.words, key=lambda w: w.x0)
        found = _aai_id(ordered)
        words_left = [w for w in ordered if not _AAI.fullmatch(w.text)]
        numbers = [_number(t) for t in _rejoin_decimals(
            [w.text for w in words_left]
        )]
        numbers = [n for n in numbers if n is not None]
        if len(numbers) < len(_SUMMARY_FIELDS):
            continue  # a heading, not an archer
        letters = " ".join(
            w.text for w in words_left if w.text[:1].isalpha()
        )
        if not found and not letters:
            continue
        out[_who(found, letters, "")] = numbers
    return out


def _event_two_at(
    numbers: Sequence[float], score: int, arrows: int
) -> int | None:
    """Where the Event-2 block starts in a summary row, or ``None``.

    Counting in from the left does not work: the summary carries Event-1
    figures first and an archer who earned no bonus has that cell left blank,
    so the third archer on page 24 of the junior Asia Cup trial has one value
    fewer than the two above her.

    So the block is found by what it must contain - this archer's round-robin
    score followed immediately by their arrow count, both computed from the
    matches on the facing page. Finding them *is* the reconciliation that a
    single-page layout gets from its own totals column: two independently
    printed numbers agreeing. Not finding them leaves the row without totals,
    which is what stops it being written.
    """
    for index in range(len(numbers) - 1):
        if numbers[index] == score and numbers[index + 1] == arrows:
            return index
    return None


def _attach_summary(table: RoundRobinTable, words: Sequence[Word]) -> None:
    """Join a match page to the Event-2 summary printed on the facing page.

    Two of these documents split the round robin across a spread: the matches
    on the odd page, the totals on the even one. The join is by AAI id, which
    both pages print.
    """
    summaries = _summary_numbers(words)
    for row in table.rows:
        numbers = summaries.get(_who(row.aai_id, row.name, row.unit))
        if not numbers:
            table.problems.append(
                f"{row.name or row.aai_id!r} has no row on the summary page"
            )
            continue
        start = _event_two_at(numbers, row.computed_score, row.computed_arrows)
        if start is None:
            table.problems.append(
                f"{row.name or row.aai_id!r} totals {row.computed_score} in "
                f"{row.computed_arrows} arrows, which the summary page does "
                "not print"
            )
            continue
        _set_summary(row, numbers[start:])


def read_round_robin(
    document: LoadedDocument, page_number: int
) -> RoundRobinTable | None:
    """Read one round-robin page, or ``None`` if it is not one."""
    words: Sequence[Word] = document.words(page_number)
    if not words:
        return None
    lines = group_lines(words, tolerance=_ROW_TOLERANCE)
    text = " ".join(line.text for line in lines)
    if not looks_like_round_robin(text):
        return None

    columns, total_at = _match_columns(lines)
    unit_at = _unit_column(lines)
    category, bare = _category(lines)
    table = RoundRobinTable(
        page=page_number, category=category, match_count=len(columns),
        heading_is_bare=bare,
    )
    if not columns:
        table.problems.append(
            "the page names a round robin but no MATCH column headings were read"
        )
        return table

    for line in lines:
        row = _read_row(line.words, columns, unit_at, total_at)
        if row is not None:
            table.rows.append(row)

    if not table.rows:
        table.problems.append("no archer rows carried an AAI id")
        return table

    # A page with no totals column has them on the facing page. Only look
    # there when this page printed none of its own, so the layouts that are
    # self-contained never read a neighbour they have nothing to do with.
    needs_summary = all(row.total_score is None for row in table.rows)
    if needs_summary and page_number < len(document.pages):
        _attach_summary(table, document.words(page_number + 1))
    return table


def _category(lines: Iterable[Line]) -> tuple[EventHeading | None, bool]:
    """The category this page is for, and whether its heading named an age.

    The same parser the qualification and elimination phases use, so a round
    robin is filed under exactly the category name the rest of the corpus uses
    for that event.

    Bareness is reported because ``RECURVE MEN`` carries no age category and
    parses as Senior by the corpus rule. That is right in a senior document and
    wrong in a junior one, and the caller has the competition title to settle it.
    """
    for line in lines:
        text = line.text.strip()
        if not looks_like_heading(text):
            continue
        parsed = parse_heading(text)
        if isinstance(parsed, EventHeading):
            return parsed, is_bare_event(text)
    return None, False
