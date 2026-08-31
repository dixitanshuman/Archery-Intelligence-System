"""Finishing positions, derived from the qualification scores.

Rank is **not extracted**. ``extractors/archery/extractor.py`` deliberately reads
only the score columns, and the printed rank column is one of the things
``rows.py`` has to actively avoid mistaking for a score. So the brief's "Rank (if
available)" is answered by deriving it instead.

The derivation is exactly what a qualification standing is: within one
competition, athletes shooting the same round are ordered by total score, highest
first. The round is defined by the four things that make two scores comparable -
the competition, the bow style, the age level and the gender - which is the same
grouping the rest of this project uses to decide what may be averaged together.

Two consequences worth stating.

*It is computed over every athlete in the competition, not just the squad.* A
rank among 25 VBF athletes would be meaningless; a rank among the 180 archers who
actually shot that event is the real finishing position.

*It applies to history as well.* The national master holds every athlete of every
competition it covers, so the same function run over the merged history yields
each athlete's rank at each past competition - which is what makes "previous
rank" and "best historical rank" answerable at all.

Ties take the same rank and consume the positions below them (1, 2, 2, 4), which
is how a shared placing is reported. Real qualification standings break ties on
the count of 10s and Xs, and those counts are not extracted either - so a tie
here is reported as a tie rather than guessed at.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable, Sequence

from analysis.records import AthleteScore, CompetitionKey

__all__ = ["RankKey", "rank_competitions", "RankTable"]


@dataclass(frozen=True, slots=True)
class RankKey:
    """One athlete's placing at one competition, in one event."""

    aai_id: str
    competition: CompetitionKey
    distance: str


@dataclass(frozen=True, slots=True)
class Placing:
    """A finishing position and the size of the field it was earned in."""

    rank: int
    field_size: int
    #: True when at least one other athlete finished on the same score.
    shared: bool

    def describe(self) -> str:
        prefix = "=" if self.shared else ""
        return f"{prefix}{self.rank} of {self.field_size}"


#: The lookup the rest of the package uses.
RankTable = dict[RankKey, Placing]


def _event_group(score: AthleteScore) -> tuple:
    """What makes two scores part of the same standing.

    Gender is included because men and women shoot separate qualifications, and
    the competition key already carries the age level.
    """
    return (score.competition, score.event, score.distance, score.gender)


def rank_competitions(scores: Iterable[AthleteScore]) -> RankTable:
    """Derive every athlete's finishing position in every competition.

    Scores must already be merged - one value per athlete per competition, with
    multi-round entries averaged - or an athlete shooting three rounds would be
    ranked three times against themselves.
    """
    grouped: dict[tuple, list[AthleteScore]] = defaultdict(list)
    for score in scores:
        grouped[_event_group(score)].append(score)

    table: RankTable = {}
    for entries in grouped.values():
        table.update(_rank_one_event(entries))
    return table


def _rank_one_event(entries: Sequence[AthleteScore]) -> RankTable:
    """Standard competition ranking over one event's scores."""
    ordered = sorted(entries, key=lambda s: s.score, reverse=True)
    field_size = len(ordered)
    counts: dict[float, int] = defaultdict(int)
    for entry in ordered:
        counts[entry.score] += 1

    table: RankTable = {}
    position = 1
    index = 0
    while index < len(ordered):
        score = ordered[index].score
        tied = counts[score]
        for entry in ordered[index : index + tied]:
            table[RankKey(entry.aai_id, entry.competition, entry.distance)] = Placing(
                rank=position, field_size=field_size, shared=tied > 1
            )
        # Ties consume the positions beneath them: two archers on rank 2 are
        # followed by rank 4, not rank 3.
        position += tied
        index += tied
    return table
