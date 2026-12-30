"""The final ranking a document prints on its own pages, after the brackets.

Some National Championships print, after each event's elimination chart, the
whole field's finishing order as a plain list::

    Rank   Name                               State/Unit
    1      Goldi Mishra                       Jharkhand
    ...
    17     Leishangthem Yuhenba Meetei        Manipur
    17     Aditya Wadhwa                      RSPB

The 46th NTPC Junior National (Jaipur, October 2026) does this for every
event, two pages each: places 1 to 32 on the first, the shared 33rd on the
second. These pages carry no bracket header, so :func:`columns.find_sections`
returns nothing for them and the reader used to skip them without a word. The
event then kept only the three places its medal matches decide, though the
document prints all 64.

**What makes a page a rank list.** A header row that names a Rank, a Name and a
State (or State/Unit) column *and nothing else*. A qualification result list
also starts "Rank Name State", but goes on to distances and a total, so it is
refused on the header; and a row whose state side holds a number is refused on
its own, so a score table can never be read as a ranking.

**Columns come from the header, not from gaps.** The name column starts where
the "Name" heading starts and the state column where "State" starts; a word is
filed by where it *starts*. That is what reads ``Bhanushali Dhruptiben
Shivanand Gujarat`` right, where the name runs past the state column's edge
and the default gap rule glues the two into one cell. Where the PDF has fused
the last name and the state into a single word - ``SharmaManipur`` - the word
crosses the column edge and is split at its own capital letter.

**A shared place is a place.** Everyone eliminated in a round shares its place
(17th, 33rd), so a repeated rank is expected and every archer is kept.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from extractors.archery.layout import Line, aai_id_or_blank, AAI_PATTERN

from .bracket import Placing

__all__ = ["RankListHeader", "find_rank_list_header", "read_rank_list"]


#: Header words a rank list may carry. Anything else on the header row - a
#: distance, "Total", "10s" - means it is some other kind of table.
_HEADER_WORDS: Final[frozenset[str]] = frozenset(
    {"rank", "name", "state", "unit", "state/unit", "/", "state/", "/unit"}
)

#: How far left of the "Name" heading a name may start, and of "State" a state.
#: The headings and the data are set on the same grid to within a point here;
#: three leaves room for a different font without reaching the next column.
_COLUMN_SLACK: Final[float] = 3.0

#: How far left of the "Rank" heading the rank number may sit. The heading is
#: wider than a one- or two-digit number and the number is centred under it.
_RANK_SLACK: Final[float] = 15.0

#: The largest place a 64-archer draw hands out is 33rd, a 128-archer draw
#: 65th. Anything above this is not a rank.
_MAX_RANK: Final[int] = 128

#: A lower-case letter followed by a capital: where two words were run together.
_RUN_TOGETHER: Final[re.Pattern[str]] = re.compile(r"(?<=[a-z])(?=[A-Z])")


@dataclass(frozen=True, slots=True)
class RankListHeader:
    """Where a rank list's header row is, and its columns."""

    index: int
    rank_x0: float
    name_x0: float
    state_x0: float


def find_rank_list_header(lines: Sequence[Line]) -> RankListHeader | None:
    """The header row of a printed final ranking on this page, if it has one."""
    for index, line in enumerate(lines):
        words = line.words
        texts = [word.text.casefold() for word in words]
        if "rank" not in texts or "name" not in texts:
            continue
        if not any(text.startswith("state") for text in texts):
            continue
        if any(text not in _HEADER_WORDS for text in texts):
            continue
        rank = words[texts.index("rank")]
        name = words[texts.index("name")]
        state = next(w for w, t in zip(words, texts) if t.startswith("state"))
        if not rank.x0 < name.x0 < state.x0:
            continue
        return RankListHeader(index, rank.x0, name.x0, state.x0)
    return None


def _split_fused(text: str, x0: float, x1: float, edge: float) -> tuple[str, str]:
    """Split a word that runs from the name column into the state column.

    The split is made at a capital letter that follows a lower-case one, taking
    the one whose estimated position is nearest the column edge. A word with no
    such boundary is left whole in the name.
    """
    cuts = [m.start() for m in _RUN_TOGETHER.finditer(text)]
    if not cuts:
        return text, ""
    width = (x1 - x0) / max(len(text), 1)
    cut = min(cuts, key=lambda c: abs(x0 + c * width - edge))
    return text[:cut], text[cut:]


def _row(line: Line, header: RankListHeader) -> tuple[int, str, str] | None:
    """One ranked archer - (place, name, state) - or None if this is no row."""
    words = list(line.words)
    if not words:
        return None
    first = words[0]
    if not first.text.isdigit():
        return None
    if not header.rank_x0 - _RANK_SLACK <= first.x0 < header.name_x0 - _COLUMN_SLACK:
        return None
    position = int(first.text)
    if not 1 <= position <= _MAX_RANK:
        return None

    name_edge = header.name_x0 - _COLUMN_SLACK
    state_edge = header.state_x0 - _COLUMN_SLACK
    name: list[str] = []
    state: list[str] = []
    for word in words[1:]:
        if word.x0 < name_edge:
            # A second thing in the rank column: not a ranking row.
            return None
        if word.x0 >= state_edge:
            state.append(word.text)
        elif word.x1 > header.state_x0 + _COLUMN_SLACK and not state:
            head, tail = _split_fused(word.text, word.x0, word.x1, header.state_x0)
            name.append(head)
            if tail:
                state.append(tail)
        else:
            name.append(word.text)

    # A number on the state side is a score table, not a ranking.
    if any(any(ch.isdigit() for ch in text) for text in state):
        return None
    full_name = " ".join(name).strip()
    if not full_name or not any(ch.isalpha() for ch in full_name):
        return None
    return position, full_name, " ".join(state).strip()


def read_rank_list(lines: Sequence[Line], header: RankListHeader) -> list[Placing]:
    """Every archer the rank list below *header* places.

    Rows are read until the first line that is not one, which is where the
    signature block or the page footer starts.
    """
    found: list[Placing] = []
    for line in lines[header.index + 1 :]:
        row = _row(line, header)
        if row is None:
            if found:
                break
            continue
        position, name, _state = row
        aai_id = aai_id_or_blank(name)
        if aai_id:
            name = AAI_PATTERN.sub("", name, count=1).strip()
        found.append(
            Placing(position=position, name=" ".join(name.split()), aai_id=aai_id,
                    page=line.page)
        )
    return found
