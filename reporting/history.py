"""Assembling each athlete's prior record from the project's datasets.

Both qualification masters go in - national and international - through
:func:`analysis.merge.merge_qualifications`, so the history carries every
correction the rest of the project already applies: marker rows for competitions
with no Indian entrants are dropped, non-person names from ``excluded_names.csv``
are removed, exactly-repeated rows are collapsed, multi-round entries are
averaged, and implausibly low scores are excluded as retirements.

Two filters then define what an entry is compared against.

**The current competition is removed.** It is matched on
:class:`analysis.records.CompetitionKey` - name, day *and* age level - so a
tournament that ran a Senior and a Junior section has both removed when both were
extracted from the PDF, and only the sections actually being reported on. This
matters on real data: the competition waiting in ``Generate Report`` is already
in the master with 836 rows, so without this every athlete would be compared
against a baseline that includes the very result being assessed.

**History is restricted to the entry's distance.** A 70m score and a 60m score
are different rounds and averaging them describes neither, which is the same rule
``analysis.categories`` applies when splitting the performance workbooks. Age
level is deliberately *not* a filter: a 70m round is a 70m round whether it was
shot in the Senior or the Junior section, so a Junior's 70m history informs their
Senior entry and vice versa.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Sequence

from analysis.categories import DISTANCE_GROUPS, DistanceGroup
from analysis.merge import MergeResult, merge_qualifications
from analysis.records import AthleteScore, CompetitionKey
from analysis.scoring import BenchmarkRow
from reporting.metrics import EntryAnalysis, analyse_entry
from reporting.ranking import RankTable, rank_competitions
from reporting.squad import SquadMatch
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["HistoryIndex", "build_history", "analyse_squad"]


@dataclass(slots=True)
class HistoryIndex:
    """Every athlete's prior scores, keyed by athlete and distance."""

    merge: MergeResult
    ranks: RankTable = field(default_factory=dict)
    _by_athlete: dict[tuple[str, str], list[AthleteScore]] = field(default_factory=dict)
    #: Competition keys removed because they are the one being reported on.
    excluded_keys: tuple[CompetitionKey, ...] = ()

    def for_athlete(self, aai_id: str, distance: str) -> list[AthleteScore]:
        """Prior scores for one athlete over one distance, newest first."""
        return self._by_athlete.get((aai_id, distance), [])

    @property
    def competition_count(self) -> int:
        return len(self.merge.competitions)


def build_history(
    national: Sequence[dict],
    international: Sequence[dict],
    *,
    exclude: Sequence[CompetitionKey] = (),
    min_score: float | None = None,
    excluded_names: frozenset[str] = frozenset(),
    confirmed_aliases: frozenset[tuple[str, str]] = frozenset(),
) -> HistoryIndex:
    """Merge both datasets into a per-athlete, per-distance history.

    *exclude* holds the competition keys of the document being reported on, which
    are removed from the baseline so no result is compared against itself.
    """
    kwargs: dict = {
        "excluded_names": excluded_names,
        "confirmed_aliases": confirmed_aliases,
    }
    if min_score is not None:
        kwargs["min_score"] = min_score

    merge = merge_qualifications(national, international, **kwargs)

    excluded = set(exclude)
    kept = [s for s in merge.scores if s.competition not in excluded]
    removed = len(merge.scores) - len(kept)
    if removed:
        logger.info(
            "Excluded %d historical score(s) belonging to the competition being "
            "reported on, so no result is compared against itself",
            removed,
            extra={"event": "report.history_excluded", "rows": removed},
        )

    index = HistoryIndex(merge=merge, excluded_keys=tuple(excluded))

    grouped: dict[tuple[str, str], list[AthleteScore]] = defaultdict(list)
    for score in kept:
        grouped[(score.aai_id, score.distance)].append(score)
    index._by_athlete = {
        key: sorted(scores, key=lambda s: s.competition, reverse=True)
        for key, scores in grouped.items()
    }

    # Ranks are derived over the *full* merged field, not the filtered history:
    # a finishing position is a position among everyone who shot that event.
    index.ranks = rank_competitions(merge.scores)

    logger.info(
        "History: %d athlete-distance record(s) across %d competition(s)",
        len(index._by_athlete),
        index.competition_count,
    )
    return index


def _group_for(distance: str, event: str) -> DistanceGroup | None:
    """The distance group an entry belongs to, or ``None`` if out of scope."""
    for group in DISTANCE_GROUPS:
        if group.distance == distance and group.event == event:
            return group
    return None


def analyse_squad(
    matches: Sequence[SquadMatch],
    history: HistoryIndex,
    *,
    benchmarks: dict[str, BenchmarkRow],
    current_ranks: RankTable,
    today: date,
) -> list[EntryAnalysis]:
    """Analyse every level-wise entry every squad member shot.

    One analysis per entry, so an archer who entered both the Senior and the
    Junior section of this competition gets two - each with its own score, its
    own finishing position and its own comparisons, against the same
    distance-matched history.
    """
    analyses: list[EntryAnalysis] = []

    for match in matches:
        if not match.competed:
            continue
        # Newest-first ordering is by competition key; within one competition
        # the level breaks the tie, so the order is stable across runs.
        for entry in sorted(match.scores, key=lambda s: (s.distance, s.level)):
            prior = history.for_athlete(entry.aai_id, entry.distance)
            analyses.append(
                analyse_entry(
                    match.member,
                    entry,
                    prior,
                    group=_group_for(entry.distance, entry.event),
                    benchmarks=benchmarks,
                    ranks={**history.ranks, **current_ranks},
                    today=today,
                )
            )

    logger.info("Analysed %d squad entry/entries", len(analyses))
    return analyses
