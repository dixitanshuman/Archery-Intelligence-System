"""Finding the bracket's columns, and deciding which column a cell belongs to.

A bracket is drawn as columns across the page - the first round on the left,
each later round one column to the right - and the reading order of the text
layer runs *across* those columns. A single visual line therefore carries
fragments of two, three or four different rounds::

    99.5  [30]64  [62]Kamlesh Sahu  [182]Chhattisgarh  [257]1     <- 1/32
          [292]Subham  [389]Uttar Pradesh  [465]4                 <- 1/16

so nothing can be read until each fragment has been given back to its column.

Two approaches were tried and rejected before the one used here:

*Splitting on the header's column positions.* The header names its columns
(``T.No. | 1/16 EL | State/Unit | Set``), but the last column of a bracket
routinely has no ``T.No.`` or ``Set`` heading at all - only the round label,
centred over empty space - so the boundaries derived this way put that column's
names in the previous round.

*Clustering the name column x-positions.* The names do cluster cleanly, but a
column's *score* sits closer to the next column's names than to its own, so
scores land one round too far right.

What works is the round label itself. Each label is printed over the column it
names, so an entry belongs to the column whose label falls within the entry's
horizontal extent - and, for the narrow markers that carry match numbers, to
the nearest label. That rule was checked against every bracket layout in this
corpus and places every fragment correctly, including the last column.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final, Sequence

from extractors.archery.elimination.rounds import (
    Round,
    looks_like_round_label,
    parse_round_label,
)
from extractors.archery.elimination.tokens import HEADER_WORDS, is_heading_cell
from extractors.archery.layout import Cell, Line

__all__ = ["Band", "PageSection", "find_sections", "band_for_span", "band_for_point"]


@dataclass(frozen=True, slots=True)
class Band:
    """One bracket column: a round, and where on the page it is drawn."""

    index: int
    round: Round
    x0: float
    x1: float

    @property
    def centre(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass(frozen=True, slots=True)
class PageSection:
    """A bracket and the lines that belong to it.

    Usually a page holds one bracket, but a few documents stack two on a page,
    each with its own header row. A section runs from its header line to the
    next header line, or to the end of the page.
    """

    page: int
    header_index: int
    bands: tuple[Band, ...]
    lines: tuple[Line, ...]
    header_text: str
    #: This layout prints a rank column immediately before the score one, so a
    #: row carrying only one number after the unit is showing a rank and no
    #: score. Read the other way round it invents a score for every archer
    #: whose own is blank - and on one page in this corpus that is every row.
    rank_before_score: bool = False

    @property
    def is_usable(self) -> bool:
        """Whether the section names at least one round it can place matches in."""
        return any(band.round.is_known for band in self.bands)


#: How far down a page a bracket header may appear. Headers sit under the
#: competition title and the category, never further in than this.
_MAX_HEADER_LINE: Final[int] = 18

#: A line naming this many rounds is a header even with no column names beside
#: them, which is how the wider landscape layouts print it.
_ROUNDS_ALONE: Final[int] = 2


#: How many lines below the round labels the column names may sit.
_COLUMN_NAME_LINES: Final[int] = 3

#: The column names of a layout that prints the rank before the score. Both
#: words, in that order, and adjacent: "Rank Score T.No". A header reading
#: "T.No Rank Athlete Name ... Score" does not qualify, because there the rank
#: belongs to the column on the left and the score to this one.
_RANK_THEN_SCORE: Final[re.Pattern[str]] = re.compile(r"rank\s+scor", re.IGNORECASE)


#: A heading that names the column of outcomes rather than a round of the draw.
#: "FINAL RANK" and "FINAL RESULT" both contain the word "final" and would
#: otherwise place a second Final column over the placings, which then read as
#: an extra round of matches. What follows "final" is the giveaway: a round is
#: named by the word alone, and anything after it heads a different column.
_RANKING_HEADING: Final[re.Pattern[str]] = re.compile(
    r"^\s*(final\s*)?(rank(ing)?s?|results?|standings?|positions?)\s*$",
    re.IGNORECASE,
)


def _label_cells(line: Line) -> list[tuple[Cell, Round]]:
    """The cells of *line* that name a bracket round, trimmed to the label.

    A header cell does not always hold the label alone. Where the columns are
    tight the label runs into the next column's heading and they arrive as one
    cell - ``Quarter Final T.no`` - whose left edge is that of the label but
    whose span reaches into the neighbouring column. Placing the column from
    the whole cell shifts it right, onto the target numbers instead of the
    names, and every column after it follows.

    So the cell is trimmed to the words that are part of the label. The words
    that get dropped are ordinary column headings - ``T.no``, ``Rank``,
    ``Score`` - which :func:`is_heading_cell` already knows by name.
    """
    found: list[tuple[Cell, Round]] = []
    for cell in line.cells():
        if _RANKING_HEADING.match(cell.text):
            continue
        trimmed = _without_trailing_headings(cell)
        if not looks_like_round_label(trimmed.text):
            continue
        parsed = parse_round_label(trimmed.text)
        if parsed.is_known:
            found.append((trimmed, parsed))
    return found


def _without_trailing_headings(cell: Cell) -> Cell:
    """*cell* with a trailing column heading removed, if that leaves a label.

    Trimming stops the moment the cell reads as a round label, which is what
    keeps it from eating the label's own words: "final" is a column heading in
    its own right - documents print a "Final Rank" column - so a cell reading
    ``Semi Final`` must be left alone while ``Quarter Final T.no`` gives up its
    last word and no more.

    Returns the cell unchanged when nothing is trimmed, so the common case
    costs nothing and the geometry is untouched.
    """
    words = list(cell.words)
    end = len(words)
    while end > 1 and _is_foreign_heading(words[end - 1].text):
        end -= 1
    return cell if end == len(words) else Cell(words=tuple(words[:end]))


def _is_foreign_heading(word: str) -> bool:
    """Whether *word* heads another column rather than naming this round.

    ``T.no`` and ``Rank`` head their own columns and can be dropped. ``Final``
    is a column heading too - documents print a "Final Rank" column - but it is
    also half of "Semi Final", so a word that could be part of a round label is
    never taken off one.
    """
    return is_heading_cell(word) and not looks_like_round_label(word)


def _column_name_cells(line: Line) -> int:
    """How many cells of *line* are ordinary column headings."""
    return sum(1 for cell in line.cells() if HEADER_WORDS.match(cell.text.strip()))


def _is_header(line: Line) -> tuple[bool, list[tuple[Cell, Round]]]:
    """Whether *line* is a bracket header, and the round labels on it."""
    labels = _label_cells(line)
    if not labels:
        return False, []
    if len(labels) >= _ROUNDS_ALONE:
        return True, labels
    # A single round label is a header only when column names accompany it -
    # otherwise it is a medal-tally heading or a line of schedule text.
    return _column_name_cells(line) >= 1, labels


def _bands_from(labels: Sequence[tuple[Cell, Round]]) -> tuple[Band, ...]:
    """Turn a header's round labels into ordered columns, left to right."""
    ordered = sorted(labels, key=lambda pair: pair[0].x0)
    return tuple(
        Band(index=index, round=parsed, x0=cell.x0, x1=cell.x1)
        for index, (cell, parsed) in enumerate(ordered)
    )


def find_sections(page: int, lines: Sequence[Line]) -> list[PageSection]:
    """Split one page into the brackets drawn on it.

    Returns an empty list when the page carries no bracket header at all, which
    is how a page is recognised as *not* being part of the elimination section
    without depending on page numbers.
    """
    headers: list[tuple[int, list[tuple[Cell, Round]], Line]] = []
    for index, line in enumerate(lines):
        if index > _MAX_HEADER_LINE and not headers:
            break
        is_header, labels = _is_header(line)
        if is_header:
            headers.append((index, labels, line))

    if not headers:
        return []

    sections: list[PageSection] = []
    for position, (index, labels, line) in enumerate(headers):
        end = headers[position + 1][0] if position + 1 < len(headers) else len(lines)
        body = tuple(lines[index + 1 : end])
        # The column names sit on the header line in some layouts, on the line
        # under it in others, and one page down again where a stray fragment of
        # a heading lands between the two - Sundernagar prints "Scor FINAL
        # RANK" on its own line before the real column row. So a few lines are
        # read, which is still far above the data.
        named = " ".join(
            [line.text] + [row.text for row in body[:_COLUMN_NAME_LINES]]
        )
        sections.append(
            PageSection(
                page=page,
                header_index=index,
                bands=_bands_from(labels),
                lines=body,
                header_text=line.text,
                rank_before_score=bool(_RANK_THEN_SCORE.search(named)),
            )
        )
    return sections


def band_for_span(x0: float, x1: float, bands: Sequence[Band]) -> Band | None:
    """The column an entry spanning ``x0``-``x1`` belongs to.

    An entry - a seed, a name, a unit and a score - is wide enough to contain
    the label of its own column, so containment decides it. Where nothing is
    contained (the last column's label is centred beyond its data), the nearest
    label wins.

    An entry drawn entirely to the left of the first label belongs to no column
    at all. A continuation sheet reprints the round that fed it without heading
    that reprint, so those names sit left of every label on the page; swept into
    the first column they double its entries and it stops pairing. They are
    already recorded from the sheet that did head them, so nothing is lost by
    leaving them out.
    """
    if not bands:
        return None
    if x1 < bands[0].x0:
        return None
    contained = [band for band in bands if x0 <= band.centre <= x1]
    if len(contained) == 1:
        return contained[0]
    if contained:
        # Two labels inside one span means the span crossed a column boundary,
        # which happens when a long name overruns. The leftmost label is the
        # column the entry starts in, and that is where its seed and name are.
        return min(contained, key=lambda band: band.centre)

    # Nothing contained: the label does not sit over its own column on this
    # sheet. A label is drawn over its column or to the right of it, never to
    # the left - the last column's label is centred beyond its data, and a
    # continuation sheet shifts its labels right while the archers stay put -
    # so the column this entry belongs to is the first one whose label begins
    # at or after the entry does.
    ahead = [band for band in bands if band.centre >= x0]
    if ahead:
        return min(ahead, key=lambda band: band.centre)
    return band_for_point(x0, bands)


def band_for_point(x: float, bands: Sequence[Band]) -> Band | None:
    """The column nearest to a single position, used for match markers.

    A tie goes to the column on the right. Labels are drawn over the names they
    head, so a value equidistant between two of them belongs to the later
    column - it is at the start of that column rather than past the end of the
    previous one. One layout in this corpus puts an entry exactly halfway, and
    reading it as the earlier column separates the archer from their unit.
    """
    if not bands:
        return None
    return min(bands, key=lambda band: (abs(band.centre - x), -band.centre))
