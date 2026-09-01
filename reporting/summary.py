"""The squad-level picture that opens the report.

Everything here aggregates the per-entry analyses; nothing is recomputed from the
raw data, so the executive summary cannot disagree with the athlete pages behind
it.

Counting is done over **entries, not athletes**, and the two numbers are reported
separately. An archer who entered three age sections of this competition shot
three qualification rounds and produced three results, so counting them once
would understate the squad's output; counting the archer three times would
overstate the squad's size. Both figures appear, labelled.

"Improved" and "declined" are judged against each entry's own one-year average
and only when the difference clears the materiality threshold - so an athlete who
shot within a few points of their year's standard is counted as neither, rather
than being pushed into whichever bucket a strict inequality happened to favour.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from statistics import fmean
from typing import Sequence

from reporting import rules
from reporting.metrics import EntryAnalysis
from reporting.squad import SquadMatch
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["LevelSummary", "SquadSummary", "summarise"]


@dataclass(frozen=True, slots=True)
class LevelSummary:
    """One comparable group: bow style, gender, age level and distance.

    All four are needed before two scores may be put beside each other. Bow style
    because a compound 720 round scores structurally higher than a recurve one -
    the world benchmark for compound men is 712 against 689 for recurve, so the
    highest score in a mixed squad is simply whichever compound archer shot.
    Gender, age level and distance because each is a different round or a
    different field.
    """

    event: str
    gender: str
    level: str
    distance: str
    entries: int
    lowest: float
    mean: float
    highest: float
    best_athlete: str
    improved: int
    declined: int

    @property
    def label(self) -> str:
        return f"{self.event} {self.gender} {self.level} {self.distance}"


@dataclass(slots=True)
class SquadSummary:
    """Everything the overview and executive summary need."""

    competition_name: str
    competition_date: date | None
    venue: str

    athletes: int = 0
    entries: int = 0
    absent: int = 0
    #: Entries that competed but carry no comparable score - a single-distance
    #: round has no 720 total, so it can be reported and not rated. They count
    #: as having competed and must not count as absent; every rating below is
    #: computed from `rated_entries` instead.
    uncomparable: list[str] = field(default_factory=list)
    ambiguous: int = 0

    highest: float | None = None
    highest_athlete: str = ""
    lowest: float | None = None
    lowest_athlete: str = ""
    mean: float | None = None

    personal_bests: int = 0
    improved: int = 0
    declined: int = 0
    in_line: int = 0
    no_baseline: int = 0

    #: Entries at or above their category's world top-32 anchor, and the band
    #: just below it. Kept apart because on this squad most seniors clear the
    #: anchor, and one combined count would separate nobody from anybody.
    at_elite_standard: int = 0
    approaching_benchmark: int = 0

    #: Blended performance rating across the squad. Unlike a raw score this *is*
    #: comparable across bow styles, genders and age levels - each component is
    #: already normalised against the athlete's own category - which is what
    #: makes it the right headline figure for a mixed squad.
    mean_rating: float | None = None
    best_rating: float | None = None
    best_rating_athlete: str = ""
    #: Earliest and latest competition behind the historical comparisons, so the
    #: report can state the window rather than implying a career record.
    record_from: date | None = None
    record_to: date | None = None

    best_rank: str = ""
    best_rank_athlete: str = ""

    levels: list[LevelSummary] = field(default_factory=list)
    #: Squad members expected but not found in this competition.
    absentees: list[str] = field(default_factory=list)

    @property
    def rated_entries(self) -> int:
        """Entries a rating could be computed for. The denominator for every
        proportion in the report - "5 of 6 met the standard" is about the six
        that could be measured, not the ten that turned up."""
        return max(0, self.entries - len(self.uncomparable))
    #: Squad members whose identity could not be resolved.
    unresolved: list[tuple[str, str]] = field(default_factory=list)

    @property
    def multi_entry_athletes(self) -> int:
        return self.entries - self.athletes


def _direction(entry: EntryAnalysis) -> str:
    """``up`` / ``down`` / ``level`` / ``none`` against the one-year average."""
    comparison = entry.one_year_comparison
    if comparison is None or not comparison.available:
        return "none"
    return comparison.direction


def summarise(
    entries: Sequence[EntryAnalysis],
    matches: Sequence[SquadMatch],
    *,
    competition_name: str,
    competition_date: date | None,
    venue: str,
    uncomparable: Sequence[tuple[str, str]] = (),
) -> SquadSummary:
    """Aggregate the per-entry analyses into the squad picture."""
    from reporting.squad import MatchOutcome

    summary = SquadSummary(
        competition_name=competition_name,
        competition_date=competition_date,
        venue=venue,
        athletes=len({e.member.aai_id for e in entries})
        + len({aai_id for _, aai_id in uncomparable}),
        entries=len(entries) + len(uncomparable),
    )
    summary.uncomparable = [name for name, _ in uncomparable]

    # Someone who competed is not absent. They reach this point classified as
    # ABSENT because the matcher works from rated entries, and theirs cannot
    # be rated - which is a fact about the round, not about whether they shot.
    competed = {aai_id for _, aai_id in uncomparable}
    summary.absentees = [
        m.member.name for m in matches
        if m.outcome == MatchOutcome.ABSENT
        and getattr(m.member, "aai_id", None) not in competed
    ]
    summary.unresolved = [
        (m.member.name, m.detail) for m in matches if m.outcome == MatchOutcome.AMBIGUOUS
    ]
    summary.absent = len(summary.absentees)
    summary.ambiguous = len(summary.unresolved)

    if not entries:
        logger.warning("No squad entries to summarise")
        return summary

    # NOTE: highest/lowest/mean are computed across every entry and are therefore
    # NOT comparable measures - a compound 720 round scores structurally higher
    # than a recurve one, so the squad "highest" is only ever whichever compound
    # archer shot best. They are retained for the appendix and for callers that
    # want a crude total, and deliberately kept off the report's headline tiles,
    # where the per-category table carries these figures instead.
    scores = [e.current_score for e in entries]
    best = max(entries, key=lambda e: e.current_score)
    worst = min(entries, key=lambda e: e.current_score)

    summary.highest = best.current_score
    summary.highest_athlete = f"{best.member.name} ({best.entry_title})"
    summary.lowest = worst.current_score
    summary.lowest_athlete = f"{worst.member.name} ({worst.entry_title})"
    summary.mean = fmean(scores)

    summary.personal_bests = sum(1 for e in entries if e.is_personal_best and e.has_history)

    for entry in entries:
        direction = _direction(entry)
        if direction == "up":
            summary.improved += 1
        elif direction == "down":
            summary.declined += 1
        elif direction == "level":
            summary.in_line += 1
        else:
            summary.no_baseline += 1

    rated = [
        e.benchmark.current_points or 0.0
        for e in entries
        if e.benchmark and e.benchmark.available
    ]
    summary.at_elite_standard = sum(
        1 for p in rated if p >= rules.BENCHMARK_AT_ELITE_POINTS
    )
    summary.approaching_benchmark = sum(
        1
        for p in rated
        if rules.BENCHMARK_APPROACHING_POINTS <= p < rules.BENCHMARK_AT_ELITE_POINTS
    )

    # The span of the historical record, so "best on record" can say what record.
    days = [r.day for e in entries for r in e.history]
    if days:
        summary.record_from = min(days)
        summary.record_to = max(days)

    rated_entries = [e for e in entries if e.rating and e.rating.value is not None]
    if rated_entries:
        summary.mean_rating = fmean(e.rating.value for e in rated_entries)
        top_rated = max(rated_entries, key=lambda e: e.rating.value)
        summary.best_rating = top_rated.rating.value
        summary.best_rating_athlete = (
            f"{top_rated.member.name} ({top_rated.entry_title})"
        )

    ranked = [e for e in entries if e.ranking and e.ranking.current]
    if ranked:
        top = min(ranked, key=lambda e: e.ranking.current.rank)
        summary.best_rank = top.ranking.current.describe()
        summary.best_rank_athlete = f"{top.member.name} ({top.entry_title})"

    summary.levels = _level_summaries(entries)
    logger.info(
        "Squad summary: %d athlete(s), %d entry/entries, %d category group(s)",
        summary.athletes,
        summary.entries,
        len(summary.levels),
    )
    return summary


def _level_summaries(entries: Sequence[EntryAnalysis]) -> list[LevelSummary]:
    """One row per comparable group actually shot."""
    from analysis.categories import display_gender

    grouped: dict[tuple[str, str, str, str], list[EntryAnalysis]] = {}
    for entry in entries:
        gender = display_gender(entry.member.profile.gender or entry.entry.gender) or "Mixed"
        grouped.setdefault(
            (entry.event, gender, entry.level, entry.distance), []
        ).append(entry)

    summaries: list[LevelSummary] = []
    for (event, gender, level, distance), group in grouped.items():
        scores = [e.current_score for e in group]
        best = max(group, key=lambda e: e.current_score)
        summaries.append(
            LevelSummary(
                event=event,
                gender=gender,
                level=level,
                distance=distance,
                entries=len(group),
                lowest=min(scores),
                mean=fmean(scores),
                highest=max(scores),
                best_athlete=best.member.name,
                improved=sum(1 for e in group if _direction(e) == "up"),
                declined=sum(1 for e in group if _direction(e) == "down"),
            )
        )

    # Grouped by bow style, then gender, then age - a stable reading order that
    # keeps like beside like. Sorting by mean would interleave compound and
    # recurve, which is exactly the comparison this split exists to prevent.
    order = {"Senior": 0, "Junior": 1, "Sub Junior": 2}
    summaries.sort(key=lambda s: (s.event, s.gender, order.get(s.level, 9), s.distance))
    return summaries
