"""Geometry-aware line and cell reconstruction.

Plain text extraction is not reliable for these documents. Two problems make
coordinates necessary:

* **Adjacent cells run together.** Source tables render values with no
  separating space (``AAI-010554Riya tewatia``), so splitting on whitespace
  mis-parses them.
* **Column headers are centred while data is left-aligned**, and several files
  render score headers rotated, which the text layer interleaves into noise
  (``M 7 tr 0 s -I``). Header positions therefore cannot define column bounds.

So columns are recovered from the *data* instead, by segmenting each row at
horizontal gaps. Measured across both layouts in this corpus, gaps within a
cell run 1.4-5.0pt while gaps between cells run 11.6pt and up, which makes the
8pt default threshold a comfortable separator rather than a fragile guess.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass
from typing import Iterable, Sequence

from extractors.loaders.base import Word

__all__ = [
    "Cell",
    "Line",
    "group_lines",
    "AAI_PATTERN",
    "KID_PATTERN",
    "find_aai_ids",
    "kid_or_blank",
    "normalise_aai",
]

#: An AAI registration number.
#:
#: The hyphen is required, and that is the whole point. "AAI" is also a
#: State/Unit value in these documents - the Airport Authority of India - so a
#: row reading "… Rampal Choudhary AAI 337 333 670" would otherwise be read as
#: carrying a second athlete id ("AAI 337", actually the unit followed by the
#: first score). The row then looks like a four-across entry list and is
#: discarded, losing the archer entirely.
#:
#: Measured across the corpus: 9,839 identifiers carry the hyphen and 9 do not,
#: and all nine are a unit followed by a score. Spacing around the hyphen varies
#: in the wild (``AAI- 1622``), so that is tolerated.
#: The identifier is closed with ``(?!\d)`` rather than ``\b``. These tables
#: routinely render a cell hard against the next one, so the id and the name run
#: together - ``AAI-012963Harinderpartap Singh``. A word boundary needs a
#: non-word character after the digits and so fails on exactly those rows,
#: leaving the archer with no id and a name of "B".
AAI_PATTERN = re.compile(r"\bAAI\s*-\s*(\d{3,7})(?!\d)", re.IGNORECASE)

#: Khelo India documents identify athletes by a KID code (``ARAA236M07``)
#: instead of an AAI number. Those rows are still extracted - the AAI_ID column
#: is simply left empty for them.
#: Closed with ``(?!\d)`` rather than ``\b`` for the same reason as the AAI
#: pattern: the code is often printed hard against the name that follows it
#: ("ARAA429M05Harshit Kumar"), and a word boundary cannot match there - which
#: left the whole run-together string standing in as the athlete's name.
KID_PATTERN = re.compile(r"\b[A-Z]{3,5}\d{2,4}[MF]\d{2}(?!\d)")

#: Any recognised athlete identifier. Row detection keys on this rather than on
#: AAI numbers alone, so a document using either scheme is readable.
ATHLETE_ID_PATTERN = re.compile(
    f"({AAI_PATTERN.pattern})|({KID_PATTERN.pattern})", re.IGNORECASE
)


def find_athlete_ids(text: str) -> list[str]:
    """Every athlete identifier in *text*, of either scheme, in order."""
    return [match.group(0).strip() for match in ATHLETE_ID_PATTERN.finditer(text)]


def aai_id_or_blank(text: str) -> str:
    """The AAI number in *text*, or ``""`` when the document uses KID codes.

    The operator's instruction is to extract these rows with the AAI column left
    empty, to be filled in later, rather than to skip the documents.
    """
    match = AAI_PATTERN.search(text)
    return f"AAI-{match.group(1)}" if match else ""


def kid_or_blank(text: str) -> str:
    """The Khelo India code in *text*, upper-cased, or ``""``.

    Kept rather than discarded because it is a real identifier and a
    self-checking one: ``ARAA250F07`` carries the archer's gender in the letter
    and their birth year in the last two digits. Measured across the two Khelo
    India documents, the letter agrees with the roster on 119 of 119 archers and
    the year with the printed date of birth on 146 of 150.

    Those documents print no AAI number at all, so without this the only way to
    identify their archers is by name - which is how a roster-narrowed guess put
    one archer's results under another's id.
    """
    match = KID_PATTERN.search(text)
    return match.group(0).strip().upper() if match else ""

#: Vertical tolerance when grouping words into a row. Rows in these tables are
#: ~9pt apart while a single row's words vary by up to ~3pt.
_LINE_TOLERANCE = 4.0

#: Horizontal gap at or above which two words belong to different columns.
DEFAULT_COLUMN_GAP = 8.0

#: A long name can reach so far across its column that only a few points of
#: white space are left before the unit printed beside it - 6.74pt for
#: ``ASHA RANI HORO``/``AIPSCB``, under the column gap - and the two then read
#: as one cell. Where the page starts a column at that exact position the
#: boundary is known independently of the distance, so a narrower gap is
#: enough to cut there. Words inside a name sit ~1.3pt apart in every layout
#: in this corpus, well clear of this, so no name is split by it.
#:
#: Measured over the whole corpus: at 4.0 exactly one name still carries its
#: unit; lowering to 2.5 clears that one but costs 12 matches and 14 scores,
#: so the wider value is kept and the single fused name is left alone.
ANCHOR_COLUMN_GAP = 4.0

#: How near a word must begin to a column's position to be that column's word.
ANCHOR_TOLERANCE = 1.0

#: How many words must begin at one position before it counts as a column.
#: A bracket's narrowest column still holds one word per row of the draw.
_ANCHOR_SUPPORT = 6


def on_anchor(x0: float, anchors: Sequence[float]) -> bool:
    """Whether *x0* begins one of the columns in *anchors*.

    *anchors* must be sorted ascending, which :func:`column_anchors` returns.
    Searched rather than scanned: this is asked once per word per line, and a
    scanned page yields both far more words and far more candidate columns than
    a typed one, so the linear form made one OCR document seven times slower.
    """
    if not anchors:
        return False
    index = bisect_left(anchors, x0)
    for candidate in anchors[max(index - 1, 0):index + 1]:
        if abs(x0 - candidate) <= ANCHOR_TOLERANCE:
            return True
    return False


def normalise_aai(raw: str) -> str:
    """Return a canonical ``AAI-<digits>`` id, preserving leading zeros.

    >>> normalise_aai("AAI- 1622")
    'AAI-1622'
    >>> normalise_aai("aai-011383")
    'AAI-011383'
    """
    match = AAI_PATTERN.search(raw)
    return f"AAI-{match.group(1)}" if match else raw.strip()


def find_aai_ids(text: str) -> list[str]:
    """Every AAI id in *text*, in order of appearance."""
    return [f"AAI-{m.group(1)}" for m in AAI_PATTERN.finditer(text)]


@dataclass(frozen=True, slots=True)
class Cell:
    """A run of words that share a column."""

    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)

    @property
    def x0(self) -> float:
        return self.words[0].x0

    @property
    def x1(self) -> float:
        return self.words[-1].x1

    def __bool__(self) -> bool:
        return bool(self.words)


@dataclass(frozen=True, slots=True)
class Line:
    """One visual row of a page."""

    page: int
    top: float
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)

    def cells(
        self,
        gap: float = DEFAULT_COLUMN_GAP,
        anchors: Sequence[float] = (),
    ) -> tuple[Cell, ...]:
        """Segment the row into columns at horizontal gaps of at least *gap*.

        *anchors* are positions where the page is known to start a column, from
        :func:`column_anchors`. A word beginning at one of them is cut off from
        what precedes it on a gap of :data:`ANCHOR_COLUMN_GAP` rather than the
        full *gap*, which is what separates a wide name from the unit beside it.
        """
        if not self.words:
            return ()

        groups: list[list[Word]] = [[self.words[0]]]
        for previous, word in zip(self.words, self.words[1:]):
            space = word.x0 - previous.x1
            if space >= gap or (
                space >= ANCHOR_COLUMN_GAP and on_anchor(word.x0, anchors)
            ):
                groups.append([word])
            else:
                groups[-1].append(word)
        return tuple(Cell(tuple(group)) for group in groups)


def column_anchors(
    lines: Iterable["Line"], *, support: int = _ANCHOR_SUPPORT
) -> tuple[float, ...]:
    """The x positions at which *lines* repeatedly start a column.

    A bracket is drawn on a fixed grid: every archer's name begins at one x,
    every unit at another. Counting where words begin recovers that grid
    without knowing the layout, and a position only counts once *support*
    words share it, so a coincidence between two names never becomes a column.

    Returned in ascending order. A page whose text is jittery - a scan read by
    OCR - agrees at no position and yields nothing, which leaves cell
    splitting to the gap alone, exactly as before.
    """
    starts: list[float] = sorted(word.x0 for line in lines for word in line.words)
    anchors: list[float] = []
    index = 0
    while index < len(starts):
        end = index
        while end < len(starts) and starts[end] - starts[index] <= ANCHOR_TOLERANCE:
            end += 1
        if end - index >= support:
            anchors.append(sum(starts[index:end]) / (end - index))
        index = end
    return tuple(anchors)


def group_lines(words: Iterable[Word], *, tolerance: float = _LINE_TOLERANCE) -> list[Line]:
    """Cluster *words* into visual rows, each sorted left to right.

    Words are grouped by vertical proximity to the row currently being built.
    A fixed rounding of the ``top`` coordinate is not sufficient: a single row's
    words vary by a few points, and rounding splits such a row in two, silently
    dropping scores from the second half.
    """
    ordered = sorted(words, key=lambda w: (w.top, w.x0))
    if not ordered:
        return []

    lines: list[Line] = []
    current: list[Word] = [ordered[0]]
    anchor = ordered[0].top

    for word in ordered[1:]:
        if abs(word.top - anchor) <= tolerance:
            current.append(word)
        else:
            lines.append(_build(current, anchor))
            current, anchor = [word], word.top

    lines.append(_build(current, anchor))
    return lines


def _build(words: Sequence[Word], top: float) -> Line:
    ordered = tuple(sorted(words, key=lambda w: w.x0))
    return Line(page=ordered[0].page, top=top, words=ordered)
