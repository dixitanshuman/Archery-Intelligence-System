"""The elimination brackets, as a report needs to see them.

The reading itself lives in :mod:`extractors.archery.elimination`, which the
extraction pipeline uses to build the elimination master. This module is a view
onto it: the same matches and final placings, indexed by athlete name, which is
the question a report asks ("how did *this* archer's day go") rather than the
question the extractor answers ("what does this page say").

It was originally a second bracket parser written for the report generator.
That parser has been removed. Two readings of the same page cannot both be
right, and the one that fed a squad report was the looser of the two - it paired
archer rows two at a time in reading order, with no notion of which column of
the bracket a row belonged to, so a page whose columns interleaved produced
matches between archers who never met. Everything now comes from one reader,
and a number in a report is the number in the master workbook.

Names here carry no AAI id unless the document's own entry list supplied one:
brackets print a name and a unit and nothing else. Squad members are therefore
matched by name, and only within the competition being reported on.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from config import ExtractionConfig
from extractors.archery.elimination.bracket import Entry, Match
from extractors.archery.elimination.reader import (
    CategoryBracket,
    EliminationData,
    read_eliminations as _read_document_eliminations,
)
from extractors.loaders.reader import read_document
from utils.logger import get_logger
from utils.names import same_person

logger = get_logger(__name__)

__all__ = [
    "CategoryBracket",
    "EliminationData",
    "Entry",
    "Match",
    "AthleteEliminations",
    "read_eliminations",
    "eliminations_for",
]


def read_eliminations(path: Path, config: ExtractionConfig) -> EliminationData:
    """Read every bracket in the document at *path*."""
    document = read_document(path, config)
    try:
        return _read_document_eliminations(document, config)
    finally:
        document.close()


@dataclass(frozen=True, slots=True)
class AthleteEliminations:
    """One archer's match-play at one competition."""

    name: str
    category: str
    matches: tuple[Match, ...]
    position: int | None = None

    @property
    def played(self) -> int:
        """Matches actually contested - a bye was not shot."""
        return sum(1 for match in self.matches if not match.is_bye)

    @property
    def won(self) -> int:
        return sum(
            1
            for match in self.matches
            if match.winner is not None and same_person(match.winner.name, self.name)
        )

    @property
    def lost(self) -> int:
        return sum(
            1
            for match in self.matches
            if match.winner is not None and not same_person(match.winner.name, self.name)
        )

    @property
    def furthest_round(self) -> str:
        """The deepest round this archer reached, by the progression order."""
        if not self.matches:
            return ""
        return max(self.matches, key=lambda m: m.round.order).round.label

    @property
    def shoot_offs(self) -> int:
        return sum(1 for match in self.matches if match.went_to_shoot_off)

    def opponent_in(self, match: Match) -> Entry:
        return match.b if same_person(match.a.name, self.name) else match.a


def eliminations_for(data: EliminationData, name: str) -> list[AthleteEliminations]:
    """Everything *data* holds about one archer, one entry per category.

    An archer can enter more than one age section of the same tournament, so
    the result is a list: collapsing them would average two brackets that
    happened at neither.
    """
    found: list[AthleteEliminations] = []
    for label, bracket in data.categories.items():
        matches = tuple(
            match
            for match in bracket.matches
            if same_person(match.a.name, name) or same_person(match.b.name, name)
        )
        if not matches:
            continue
        position = next(
            (p.position for p in bracket.placings if same_person(p.name, name)), None
        )
        found.append(
            AthleteEliminations(
                name=name, category=label, matches=matches, position=position
            )
        )
    return found
