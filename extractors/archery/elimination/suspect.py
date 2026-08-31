"""Scores a bracket cannot plausibly have printed.

A compound match is fifteen arrows out of 150 and the shortened formats in this
corpus run to 120, so a total of 248 or 24 is not a bad day - it is a misread
cell, or a mistake by whoever prepared the document. A recurve match is scored
in set points, where seven is the most anybody can take.

Neither can be repaired by reading harder. The number that was actually shot is
not on the page in any form, so a match carrying one is a data point nobody can
recover: keeping it puts a false total into every average built on the score
columns, and correcting it would be inventing a result.

So it is put to the operator, one match at a time, and their answer is durable:
``delete`` drops the match, anything else keeps it as printed. That is the same
standing rule the rest of this package follows - never guess at an ambiguous
value - applied to a value that is not ambiguous but impossible.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from extractors.archery.elimination.bracket import Entry, Match
from extractors.archery.elimination.reader import CategoryBracket, EliminationData
from extractors.archery.elimination.tokens import (
    MAX_CUMULATIVE_SCORE,
    MAX_SET_POINTS,
    MIN_CUMULATIVE_SCORE,
)
from extractors.archery.headings import COMPOUND

__all__ = ["ABSENTEE_SCORE", "SuspectScore", "find_suspect_scores", "is_compound"]

#: What a compound match records for an archer who did not shoot.
ABSENTEE_SCORE: int = 0


@dataclass(frozen=True, slots=True)
class SuspectScore:
    """One match whose printed score cannot be right."""

    category: str
    match: Match
    entry: Entry
    value: int
    #: What the range should have been, for the question.
    expected: str

    @property
    def page(self) -> int:
        return self.match.page

    def describe(self) -> str:
        other = self.match.b if self.entry is self.match.a else self.match.a
        return (
            f"{self.entry.name} scored {self.value} against {other.name} "
            f"({_shown(other)}) in the {self.match.round.name}, and {self.expected}"
        )


def _shown(entry: Entry) -> str:
    return entry.score.describe() if entry.score else "no score"


def find_suspect_scores(data: EliminationData) -> Iterator[SuspectScore]:
    """Every match in *data* carrying a score outside its scoring system.

    Byes and walkovers are skipped: neither was shot, so neither has a score to
    be wrong about.

    A compound **zero** is skipped too. By the operator's rule a compound match
    against an absent archer is kept, with the absentee scored 0 - so a 0 is not
    a total below the range but the mark of somebody who did not shoot. The
    chart writes it either way: page 54 of the February 2025 ranking tournament
    prints ``AB`` for Samiksha Manaktala in two of her matches and ``0`` in the
    third.
    """
    for label, bracket in data.categories.items():
        compound = is_compound(bracket)
        for match in bracket.matches:
            if match.is_bye or match.is_walkover:
                continue
            for entry in (match.a, match.b):
                value = entry.score.value if entry.score else None
                if value is None:
                    continue
                if compound and value == ABSENTEE_SCORE:
                    continue
                if compound and not MIN_CUMULATIVE_SCORE <= value <= MAX_CUMULATIVE_SCORE:
                    yield SuspectScore(
                        label, match, entry, value,
                        f"a compound match is scored between {MIN_CUMULATIVE_SCORE} "
                        f"and {MAX_CUMULATIVE_SCORE}",
                    )
                elif not compound and value > MAX_SET_POINTS:
                    yield SuspectScore(
                        label, match, entry, value,
                        f"a recurve match is scored in set points, at most {MAX_SET_POINTS}",
                    )


def is_compound(bracket: CategoryBracket) -> bool:
    """Whether *bracket* is shot with a compound bow, so scored on totals."""
    return str(bracket.heading.event_name or "").strip().casefold() == COMPOUND.casefold()
