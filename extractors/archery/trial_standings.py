"""Read the combined standing a selection trial finishes on.

A selection trial is three events and one answer. Qualification is Event-1, the
round robin Event-2, the bracket Event-3; each is converted to points and the
last page of each category adds them up::

    AAI No. Name State/Unit SCORE  E-1 RANK  E-1 POINTS  ...  E1+E2+E3  RANK
    AAI-2416 Bommadevara Dhiraj SSCB 2046  2  5.5  ...  17.5  1

That total is what the selectors picked on, and it is not recoverable from the
three phases stored separately - the points curve that turns a rank into 5.5 is
applied by hand and differs between documents.

**The middle of the table is not the same shape twice.** Every document agrees
on the ends - identifier, name, unit on the left; total and rank on the right -
and disagrees in between. Some carry one bonus column, some three, some none.
A row can read ``AB`` where an archer withdrew, or ``8(x+10=80)`` where a rank
was settled on tens and Xs, or ``7 (147)`` where the overall rank needed a
tiebreak. Eleven documents, eight tables between them, no two middles alike.

So this reads the ends, which are unambiguous, and recovers the three phase
scores only where the arithmetic proves them: the row's own numbers must contain
exactly one ordered triple summing to the printed total. Where two triples
could, the phase columns are left empty rather than guessed - the standing and
the order are still right, which is what the table is for.

Every table is checked before it is offered: eight archers, ranks 1 to 8, and
each row's total consistent with its neighbours' ordering.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from collections import Counter
from itertools import combinations
from typing import Iterable, Sequence

from extractors.archery.headings import (
    EventHeading, is_bare_event, looks_like_heading, parse_heading,
)
from extractors.archery.layout import Line, group_lines
from extractors.loaders.base import Word

__all__ = [
    "TrialStanding",
    "TrialStandingsTable",
    "looks_like_trial_standings",
    "read_trial_standings",
]

#: The page announces itself, in one of four ways. Every trial document heads
#: this page with the three phases and the words FINAL RESULT, but they do not
#: agree on what the third phase is called: six of the eleven print
#: ``MATCH - 3`` where the others print ``EVENT - 3``, because in those
#: documents the deciding phase is a single match rather than a bracket. The
#: rest of the spelling varies too - ``EVENT-03`` against ``EVENT - 3`` - and
#: two documents skip the prose and print the sum itself, ``E1 + E2 + E3``.
_MARKERS = (
    re.compile(r"E\s*1\s*\+\s*E\s*2\s*\+\s*E\s*3", re.I),
    re.compile(r"(?:EVENT|MATCH)\s*-?\s*0?3\s+FINAL\s+RESULT", re.I),
)

#: How far a cell may sit from a column's learned position and still be
#: that column. The columns are typeset, so the drift within one table is
#: a point or two; anything further away is a different column.
_COLUMN_TOLERANCE = 6.0

#: A trial ranks the top eight and stops.
EXPECTED_ROWS = 8

_AAI = re.compile(r"^(?:AAI|PROV)-\w+$", re.I)
#: '7 (147)' and '8(x+10=80)' are a rank plus the tiebreak that settled it.
_LEADING_NUMBER = re.compile(r"^(-?\d+(?:\.\d+)?)")


@dataclass(frozen=True, slots=True)
class TrialStanding:
    """One archer's line of the combined standing."""

    aai_id: str
    name: str
    unit: str
    rank: int
    total_points: float
    event_1_points: float | None = None
    event_2_points: float | None = None
    event_3_points: float | None = None
    #: The rank cell exactly as printed, when it carried a tiebreak.
    rank_as_printed: str = ""


@dataclass(slots=True)
class TrialStandingsTable:
    page: int
    category: EventHeading | None = None
    #: Whether the page's heading named no age category at all. ``RECURVE MEN``
    #: is bare and parses as Senior by the operator's rule, which is right for a
    #: senior document and wrong for a junior one - and one trial prints exactly
    #: that on its standings pages while every other page of it says Junior.
    #: The caller re-levels a bare heading from the competition title.
    heading_is_bare: bool = False
    rows: list[TrialStanding] = field(default_factory=list)

    @property
    def reconciles(self) -> bool:
        """Eight archers, ranked in order, their totals descending with them.

        The ranks are checked for *order*, not for being exactly one to eight.
        One table ranks its eight archers 1-7 and 9: the archer who would have
        been eighth is not printed, and the document keeps the ranks it gave the
        rest. Demanding a contiguous run there rejects a table that is complete
        and correct as printed.
        """
        if len(self.rows) != EXPECTED_ROWS:
            return False
        ranks = sorted(row.rank for row in self.rows)
        if len(set(ranks)) != EXPECTED_ROWS or ranks[0] != 1:
            return False
        by_rank = sorted(self.rows, key=lambda row: row.rank)
        totals = [row.total_points for row in by_rank]
        return all(one >= two for one, two in zip(totals, totals[1:]))


def looks_like_trial_standings(text: str) -> bool:
    return any(marker.search(text) for marker in _MARKERS)


def _number(text: str) -> float | None:
    found = _LEADING_NUMBER.match(text.replace(",", "").strip())
    return float(found.group(1)) if found else None


def _phase_points(values: Sequence[float], total: float) -> tuple[float | None, ...]:
    """The three phase scores, when exactly one ordered triple sums to *total*.

    Rounded to two places before comparing: the points move in quarters and
    float arithmetic on quarters is exact, but the totals are read from a page
    and a stray thousandth should not cost a row its phases.
    """
    found = [
        triple for triple in combinations(range(len(values)), 3)
        if round(sum(values[i] for i in triple), 2) == round(total, 2)
    ]
    if len(found) != 1:
        return (None, None, None)
    return tuple(values[i] for i in found[0])


#: An identifier that has kept its name in the same cell. Long ids - six digits
#: rather than four - are wide enough to close the gap to the name column, and
#: the scan then reports ``AAI-011254 Mohit Dagar`` as one cell. Three archers
#: on one page were lost to this.
_ID_WITH_NAME = re.compile(r"^((?:AAI|PROV)[-\s]?[\d\s]+?)\s+(\D.*)$", re.I)

#: Spaces the scan inserted *inside* a token. One page prints every cell this
#: way - ``AAI-00 5 1``, ``13.7 5``, ``-0.2 5`` - and the whole row is lost for
#: it. Only digit-to-digit gaps are closed: a space between letters may be a
#: real word break, and the archer is identified by the number anyway.
_DIGIT_GAP = re.compile(r"(?<=\d)\s+(?=\d)")


#: A cell that is nothing but one number. Only these are mended: elsewhere a
#: space between two digits is a separator rather than damage. ``3 5(X)`` is a
#: rank of 3 with the tiebreak that settled it, and closing that gap invents a
#: rank of 35 - which is exactly what it did before this was narrowed.
_PURE_NUMBER = re.compile(r"^[\d\s.,+-]+$")


def _mend(text: str) -> str:
    """Close spaces the scan opened inside a number.

    >>> _mend("13.7 5")
    '13.75'
    >>> _mend("-0.2 5")
    '-0.25'
    >>> _mend("3 5(X)")               # a rank and its tiebreak, not one number
    '3 5(X)'
    >>> _mend("Andhra Pradesh")       # a space between letters may be real
    'Andhra Pradesh'
    """
    if not _PURE_NUMBER.match(text):
        return text
    return _DIGIT_GAP.sub("", text)


def _mend_id(text: str) -> str:
    """An identifier with the scan's spaces taken out of it.

    >>> _mend_id("AAI-00 5 1")
    'AAI-0051'
    >>> _mend_id("AAI-1233")
    'AAI-1233'
    """
    if not re.match(r"^(?:AAI|PROV)[-\s]?[\d\s]+$", text, re.I):
        return text
    return re.sub(r"\s+", "", text)


def _row_cells(line: Line) -> list[tuple[float, str]]:
    """The line's non-empty cells as ``(x, text)``, left to right.

    Two kinds of scan damage are undone here, because both cost whole rows
    rather than single values: an identifier that swallowed the name beside it,
    and spaces opened up inside numbers. Neither invents anything - the first
    splits a cell at the boundary the identifier already defines, and the second
    only closes gaps between two digits.
    """
    cells: list[tuple[float, str]] = []
    for cell in line.cells():
        text = cell.text.strip()
        if not text:
            continue
        if not cells:
            glued = _ID_WITH_NAME.match(text)
            if glued:
                cells.append((cell.x0, _mend_id(glued.group(1).strip())))
                cells.append((cell.x0 + 1, glued.group(2).strip()))
                continue
            cells.append((cell.x0, _mend_id(text)))
            continue
        cells.append((cell.x0, _mend(text)))
    return cells


def _is_row(cells: list[tuple[float, str]]) -> bool:
    return len(cells) >= 6 and bool(_AAI.match(cells[0][1]))


def _total_column(rows: list[list[tuple[float, str]]]) -> float | None:
    """The x-position of the TOTAL column, learned from the table itself.

    Counting in from the right does not work here. Where archers tie, the
    document prints the tiebreak counts *between* the total and the rank -
    ``10.75  1  1  3`` is a total of 10.75, two tiebreak columns and a rank of
    3 - so the second-to-last cell is the total on some rows and a tiebreak
    count on others. Three archers tied on 10.75 in one table and all three
    took a total of 1.

    The columns themselves are stable within a document, so the position is
    recovered instead: the rank is always the rightmost cell, and on rows with
    no tiebreak the total sits immediately left of it. Taking the *leftmost* of
    those second-from-right positions finds the total column, because a
    tiebreak cell can only ever push that position further right.
    """
    seconds = [row[-2][0] for row in rows if len(row) >= 2]
    return min(seconds) if seconds else None


def _read_row(line: Line, total_x: float | None = None) -> TrialStanding | None:
    """One archer's line, given where the table keeps its total.

    Without *total_x* the total is taken from the second-to-last cell, which is
    right for a row with no tiebreak columns and is what the doctests exercise.
    """
    cells = _row_cells(line)
    if not _is_row(cells):
        return None

    # The name runs until the first cell that is a number: everything between
    # the identifier and the figures is the archer and the unit they shot for.
    figures_at = next(
        (i for i, (_, text) in enumerate(cells[1:], start=1)
         if _number(text) is not None),
        None,
    )
    if figures_at is None or figures_at < 2:
        return None
    name = cells[1][1]
    unit = " ".join(text for _, text in cells[2:figures_at])

    rank_printed = cells[-1][1]
    rank = _number(rank_printed)
    if rank is None:
        return None

    if total_x is None:
        total_cell = cells[-2] if len(cells) >= 2 else None
    else:
        # The cell sitting in the total column, whatever else the row carries.
        candidates = [c for c in cells[figures_at:-1]]
        total_cell = min(candidates, key=lambda c: abs(c[0] - total_x)) \
            if candidates else None
    total = _number(total_cell[1]) if total_cell else None
    if total is None:
        return None

    middle = [
        value for value in
        (_number(text) for x, text in cells[figures_at:-1]
         if total_cell is None or x < total_cell[0])
        if value is not None
    ]
    one, two, three = _phase_points(middle, total)
    return TrialStanding(
        aai_id=cells[0][1].upper(),
        name=name,
        unit=unit,
        rank=int(rank),
        total_points=total,
        event_1_points=one,
        event_2_points=two,
        event_3_points=three,
        rank_as_printed=rank_printed if rank_printed != str(int(rank)) else "",
    )


def _phase_columns(
    rows: list[tuple[list[tuple[float, str]], float, float]]
) -> tuple[float, float, float] | None:
    """Where this table keeps its three phase-point columns.

    Searching each row for a triple that sums to its total is what the first
    version did, and it fails on most rows for a simple reason: a row carries a
    dozen numbers, and with quarter-point values several triples add up. Given
    no way to choose, it gave up and left the split empty - 357 of 400 rows.

    The columns are the same three in every row of a table, so they only have
    to be identified once. The rows where exactly one triple works say where
    they are; the most common answer among those rows is taken as the table's
    layout and applied to every row, including the ones that were ambiguous on
    their own.

    Returns the three x-positions, or ``None`` where no row was decisive.
    """
    votes: Counter[tuple[float, float, float]] = Counter()
    for cells, total, total_x in rows:
        figures = [(x, _number(text)) for x, text in cells if x < total_x]
        figures = [(x, value) for x, value in figures if value is not None]
        found = [
            triple for triple in combinations(figures, 3)
            if round(sum(value for _, value in triple), 2) == round(total, 2)
        ]
        if len(found) == 1:
            votes[tuple(x for x, _ in found[0])] += 1
    if not votes:
        return None
    return votes.most_common(1)[0][0]


def _phase_points_at(
    cells: list[tuple[float, str]], columns: tuple[float, float, float], total: float
) -> tuple[float | None, ...]:
    """The three phase scores read from *columns*, if they add up.

    The sum is still checked. A row whose three columns do not make its total
    has not been read correctly, and an unchecked split that happens to be
    wrong is worse than no split at all.
    """
    values: list[float | None] = []
    for column in columns:
        near = [(abs(x - column), _number(text)) for x, text in cells]
        near = [(gap, value) for gap, value in near if value is not None]
        if not near:
            return (None, None, None)
        gap, value = min(near, key=lambda pair: pair[0])
        # A column that is not in this row at all - some rows carry a bonus
        # column their neighbours do not - is left empty rather than filled
        # from whatever number happened to be nearest.
        values.append(value if gap <= _COLUMN_TOLERANCE else None)
    if any(value is None for value in values):
        return (None, None, None)
    if round(sum(values), 2) != round(total, 2):
        return (None, None, None)
    return tuple(values)


def _category(lines: Iterable[Line]) -> tuple[EventHeading | None, bool]:
    """The category from the page's heading, and whether that heading was bare.

    Bareness matters because ``RECURVE MEN`` carries no age category, and the
    corpus rule is that a bare heading means Senior. That rule is right in a
    senior document and wrong in a junior one, so the caller is told and can
    re-level it from the competition title.
    """
    for line in lines:
        text = line.text.strip()
        if not looks_like_heading(text):
            continue
        parsed = parse_heading(text)
        if isinstance(parsed, EventHeading):
            return parsed, is_bare_event(text)
    return None, False


def read_trial_standings(
    words: Sequence[Word], page_number: int
) -> TrialStandingsTable | None:
    """The combined standing on one page, or ``None`` if there is not one."""
    lines = group_lines(words)
    if not lines:
        return None
    candidates = [line for line in lines if _is_row(_row_cells(line))]
    total_x = _total_column([_row_cells(line) for line in candidates])

    category, bare = _category(lines)
    table = TrialStandingsTable(page=page_number, category=category,
                                heading_is_bare=bare)
    parsed: list[tuple[TrialStanding, list[tuple[float, str]]]] = []
    for line in candidates:
        row = _read_row(line, total_x)
        if row is not None:
            parsed.append((row, _row_cells(line)))
    if not parsed:
        return None

    columns = _phase_columns([
        (cells, row.total_points, total_x if total_x is not None else cells[-1][0])
        for row, cells in parsed
    ])
    for row, cells in parsed:
        if columns is not None:
            one, two, three = _phase_points_at(cells, columns, row.total_points)
            row = replace(row, event_1_points=one, event_2_points=two,
                          event_3_points=three)
        table.rows.append(row)
    return table

