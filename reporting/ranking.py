"""Finishing positions: the printed one where there is one, derived where not.

**The rank the document printed wins.** It used to be unavailable - the
extractor read only the score columns - so this module derived a standing from
the totals and that was the only rank the reports had. The rank column is read
now, and a derived rank is not the same number: the page breaks a tie on the X
and 10 counts, and those are not in the data, so five archers level on 706 come
out of a derivation as five equal 15ths where the page ranked them 15 to 19.
Deriving over a printed rank therefore *moves archers*, which is why the printed
one is preferred wherever it exists. This is the same rule the database applies
in ``qualification_results.final_rank``.

The derivation remains for the rows no page ranked - most tables print a rank
only down to the bracket cut - and for the international archive, which carries
no rank column at all.

That derivation is exactly what a qualification standing is: within one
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

Where a rank is derived, ties take the same rank and consume the positions below
them (1, 2, 2, 4), which is how a shared placing is reported. Real qualification
standings break ties on the count of 10s and Xs, and those counts are not
extracted - so a derived tie is reported as a tie rather than guessed at. A
printed rank has already had the tie broken for it, and is reported as it
stands.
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
    #: True when at least one other athlete in the field holds this same rank.
    shared: bool
    #: True when the document printed this rank, rather than it being derived.
    printed: bool = False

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
    """One event's standing: printed ranks kept, the rest derived from score."""
    ordered = sorted(entries, key=lambda s: s.score, reverse=True)
    # The field is everyone here, but a printed rank is evidence of a field at
    # least that large: rows without an AAI id or below the plausibility floor
    # never reach the merge, so a page that ranked someone 103rd rules out
    # reporting them as "103 of 101".
    printed = [s.printed_rank for s in ordered if s.printed_rank is not None]
    field_size = max(len(ordered), max(printed, default=0))
    counts: dict[float, int] = defaultdict(int)
    for entry in ordered:
        counts[entry.score] += 1

    places: list[int] = [0] * len(ordered)
    position = 1
    index = 0
    while index < len(ordered):
        score = ordered[index].score
        tied = counts[score]
        for offset in range(index, index + tied):
            printed = ordered[offset].printed_rank
            places[offset] = position if printed is None else printed
        # Ties consume the positions beneath them: two archers on rank 2 are
        # followed by rank 4, not rank 3. The derived position advances by the
        # size of the tie whether or not those archers used it, so an unranked
        # archer below a printed tie still lands where the field puts them.
        position += tied
        index += tied

    # "Shared" is now about the rank rather than the score: five archers level
    # on 706 whose page ranked them 15 to 19 are not sharing anything, and
    # marking them "=15" would contradict the number beside it.
    occupied: dict[int, int] = defaultdict(int)
    for place in places:
        occupied[place] += 1

    table: RankTable = {}
    for offset, entry in enumerate(ordered):
        table[RankKey(entry.aai_id, entry.competition, entry.distance)] = Placing(
            rank=places[offset],
            field_size=field_size,
            shared=occupied[places[offset]] > 1,
            printed=entry.printed_rank is not None,
        )
    return table
