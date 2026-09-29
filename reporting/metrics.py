"""The per-entry analysis.

The unit of analysis is one **entry**: one athlete, at one age level, over one
distance, at this competition. It is not one athlete per competition, because an
archer can and does enter more than one age section of the same tournament and
shoot different scores in each - 724 such athlete-entries exist in the national
data, and collapsing them would average two real results into one that happened
at neither. Every figure below therefore belongs to an entry, and an athlete who
entered two sections gets two of them.

Which history an entry is compared against
------------------------------------------
Every prior score the athlete shot **over the same distance**, at any age level.
Distance is what makes two scores comparable - a 70m round is a 70m round whether
it was shot in the Senior or the Junior section - and it is the same rule
``analysis.categories`` uses to decide which workbook a score belongs in. Age
level is part of the *entry's identity* but not a filter on its history.

The current competition is excluded from its own history. It has to be: this
competition is frequently already in the master by the time a report is
generated - the one currently waiting has 836 rows there - so leaving it in would
compare the result against a baseline containing itself, flattening every
difference toward zero and getting worse the fewer prior results an athlete has.

What is computed, and why the numbers agree with the workbooks
-------------------------------------------------------------
Peak, Consistency and Form come from :func:`analysis.scoring.compute_metrics`
and their points from :func:`analysis.scoring.score_to_points`, each measure
against its own anchors, exactly as ``analysis.pipeline`` does. That is
deliberate: a coach holding this report and the 70m workbook must not find two
different Form Scores for the same archer. The report adds the windowed averages,
the personal best, the trend fit and the consistency measures, none of which the
workbooks carry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import correlation, fmean, linear_regression, stdev
from typing import Sequence

from analysis.categories import (
    DistanceGroup,
    age_category,
    benchmark_category,
    benchmark_label,
    display_gender,
)
from analysis.records import AthleteScore
from analysis.scoring import BenchmarkRow, PerformanceMetrics, compute_metrics, score_to_points
from reporting import rules
from reporting.ranking import Placing, RankKey, RankTable
from reporting.rating import PerformanceRating, rate_entry
from reporting.squad import SquadMember
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "Comparison",
    "WindowedAverage",
    "Season",
    "SeasonAverage",
    "season_of",
    "TrendFit",
    "Consistency",
    "BenchmarkComparison",
    "RankingComparison",
    "HistoricalResult",
    "EntryAnalysis",
    "analyse_entry",
]


@dataclass(frozen=True, slots=True)
class Comparison:
    """A current score measured against one reference value."""

    label: str
    reference: float | None
    current: float
    #: Competitions behind *reference*, so a thin baseline is visible.
    sample: int = 0

    @property
    def available(self) -> bool:
        return self.reference is not None

    @property
    def difference(self) -> float | None:
        """Current minus reference. Positive means the current score is higher."""
        return None if self.reference is None else self.current - self.reference

    @property
    def percent(self) -> float | None:
        """Difference as a percentage of the reference."""
        if self.reference is None or self.reference == 0:
            return None
        return (self.current - self.reference) / self.reference * 100.0

    @property
    def direction(self) -> str:
        """``up`` or ``down``; ``unknown`` when there is nothing to compare to.

        Two bands, by the operator's rule of 2026-09-07: an entry is above its
        reference or below it, and there is no "in line" middle. A third band
        set at :data:`~reporting.rules.MATERIAL_SCORE_DIFFERENCE` put most of a
        squad in it and made the report's headline count read 0 improved beside
        a table of entries that had all gained a point or two.

        A difference of exactly zero is ``up``: matching the reference is not
        falling below it, and with two bands it has to be one or the other.

        The threshold still governs whether a difference is *worth writing a
        sentence about* - see :func:`reporting.insights._material` - which is
        what it was defined for. It no longer decides who improved.
        """
        difference = self.difference
        if difference is None:
            return "unknown"
        return "up" if difference >= 0 else "down"


@dataclass(frozen=True, slots=True)
class WindowedAverage:
    """A mean over a bounded period before the competition."""

    days: int
    mean: float | None
    count: int
    earliest: date | None
    latest: date | None

    @property
    def covers_full_history(self) -> bool:
        """True when the window caught everything the project holds."""
        return self.count > 0


@dataclass(frozen=True, slots=True)
class Season:
    """One archery season: 1 April to 31 March of the following year."""

    #: The calendar year the season starts in.
    start_year: int

    @property
    def start(self) -> date:
        return date(self.start_year, rules.SEASON_START_MONTH, 1)

    @property
    def end(self) -> date:
        """The day after the season ends, so ranges are half-open."""
        return date(self.start_year + 1, rules.SEASON_START_MONTH, 1)

    @property
    def label(self) -> str:
        return f"{self.start_year}-{(self.start_year + 1) % 100:02d}"

    def previous(self) -> "Season":
        return Season(self.start_year - 1)

    def contains(self, day: date) -> bool:
        return self.start <= day < self.end


def season_of(day: date) -> Season:
    """The season *day* falls in.

    January to March belong to the season that began the previous April, so
    31 March 2026 is in season 2025-26 and 1 April 2026 opens 2026-27.
    """
    year = day.year if day.month >= rules.SEASON_START_MONTH else day.year - 1
    return Season(year)


@dataclass(frozen=True, slots=True)
class SeasonAverage:
    """An athlete's record within one season."""

    season: Season
    mean: float | None
    best: float | None
    count: int

    @property
    def available(self) -> bool:
        return self.mean is not None


@dataclass(frozen=True, slots=True)
class TrendFit:
    """An ordinary least squares fit of score against date.

    *slope_per_year* is the fitted change in qualification score over 365 days.
    *correlation* is Pearson's r for the same fit. Both are reported alongside
    the verdict so the reader can see how much the verdict is worth.
    """

    verdict: str
    slope_per_year: float | None
    correlation: float | None
    sample: int

    @property
    def decided(self) -> bool:
        return self.verdict in {
            rules.TREND_IMPROVING,
            rules.TREND_STABLE,
            rules.TREND_DECLINING,
        }

    def describe(self) -> str:
        if not self.decided or self.slope_per_year is None:
            return f"{self.verdict} ({self.sample} competition(s))"
        return (
            f"{self.verdict}: {self.slope_per_year:+.1f} points/year "
            f"(r={self.correlation:+.2f}, n={self.sample})"
        )


@dataclass(frozen=True, slots=True)
class Consistency:
    """Spread of an athlete's scores, and whether it is narrowing."""

    deviation: float | None
    band: str
    sample: int
    #: Standard deviation of the earlier and the more recent half.
    earlier_deviation: float | None = None
    recent_deviation: float | None = None
    change: str = "not assessed"

    @property
    def available(self) -> bool:
        return self.deviation is not None


@dataclass(frozen=True, slots=True)
class BenchmarkComparison:
    """The entry's score against its category's benchmark anchors."""

    label: str | None
    #: (points, benchmark score) ascending by points, e.g. 50 -> 671.0.
    anchors: tuple[tuple[float, float], ...]
    current_points: float | None
    #: The world top-32 anchor, the meaningful elite threshold.
    elite_threshold: float | None
    #: The top anchor - the score a world number one typically shoots.
    elite_ceiling: float | None

    @property
    def available(self) -> bool:
        return self.current_points is not None

    def gap_to(self, anchor_score: float | None, current: float) -> float | None:
        return None if anchor_score is None else current - anchor_score


@dataclass(frozen=True, slots=True)
class RankingComparison:
    """Finishing positions, all derived from total score out of 720."""

    current: Placing | None
    previous: Placing | None
    previous_competition: str = ""
    best: Placing | None = None
    best_competition: str = ""


@dataclass(frozen=True, slots=True)
class HistoricalResult:
    """One prior competition, as the history table shows it."""

    name: str
    day: date
    level: str
    score: float
    rounds: int
    placing: Placing | None
    #: Change from the competition immediately before it, oldest-first.
    change: float | None


@dataclass(slots=True)
class EntryAnalysis:
    """Everything the report knows about one athlete's one entry."""

    member: SquadMember
    #: The competition score being reported on.
    entry: AthleteScore
    group: DistanceGroup | None
    age: int | None
    category: str | None
    benchmark_row_label: str | None

    current_score: float = 0.0
    rounds: int = 1

    one_year: WindowedAverage | None = None
    two_year: WindowedAverage | None = None
    one_year_comparison: Comparison | None = None
    two_year_comparison: Comparison | None = None

    #: Season-on-season, the comparison a coach reasons in. "This season" counts
    #: the athlete's earlier results in the current campaign, not this result.
    this_season: SeasonAverage | None = None
    last_season: SeasonAverage | None = None
    last_season_comparison: Comparison | None = None
    season_on_season: Comparison | None = None

    metrics: PerformanceMetrics | None = None
    peak_comparison: Comparison | None = None
    form_comparison: Comparison | None = None
    consistency_comparison: Comparison | None = None

    personal_best: float | None = None
    personal_best_competition: str = ""
    personal_best_comparison: Comparison | None = None
    is_personal_best: bool = False

    competition_count: int = 0
    trend: TrendFit | None = None
    consistency: Consistency | None = None
    benchmark: BenchmarkComparison | None = None
    ranking: RankingComparison | None = None
    #: The blended performance rating out of 100. Computed last, because it
    #: reads every other measure on this object.
    rating: "PerformanceRating | None" = None

    history: list[HistoricalResult] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def has_history(self) -> bool:
        return self.competition_count > 0

    @property
    def level(self) -> str:
        return self.entry.level

    @property
    def distance(self) -> str:
        return self.entry.distance

    @property
    def event(self) -> str:
        return self.entry.event

    @property
    def entry_title(self) -> str:
        """How this entry is named wherever it appears, level always stated."""
        return f"{self.event} {self.level} {self.distance}"


def analyse_entry(
    member: SquadMember,
    entry: AthleteScore,
    history: Sequence[AthleteScore],
    *,
    group: DistanceGroup | None,
    benchmarks: dict[str, BenchmarkRow],
    ranks: RankTable,
    today: date,
) -> EntryAnalysis:
    """Analyse one competition entry against *history*.

    *history* must already exclude the current competition and be restricted to
    the entry's distance; :mod:`reporting.history` does both.
    """
    day = entry.competition.day
    ordered = sorted(history, key=lambda s: s.competition, reverse=True)
    scores_newest_first = [s.score for s in ordered]

    age = member.age_on(today)
    category = age_category(member.profile.dob, today, entry.level)
    bench_category = benchmark_category(category, group) if group and category else None
    gender = member.profile.gender or entry.gender
    label = (
        benchmark_label(entry.event, gender, bench_category)
        if bench_category and display_gender(gender)
        else None
    )

    analysis = EntryAnalysis(
        member=member,
        entry=entry,
        group=group,
        age=age,
        category=category,
        benchmark_row_label=label,
        current_score=entry.score,
        rounds=entry.rounds,
        competition_count=len(ordered),
    )

    if age is None:
        analysis.notes.append(
            "no date of birth on the squad profile; age category inferred from "
            f"the {entry.level} section entered"
        )
    if group and category and bench_category and bench_category != category:
        analysis.notes.append(
            f"benchmarked as {bench_category}: the {entry.distance} benchmark has "
            f"no {category} row"
        )

    rows = _benchmark_rows(benchmarks, label)
    analysis.metrics = _metrics(
        scores_newest_first,
        rows,
        days_newest_first=[s.competition.day for s in ordered],
        category=category,
        today=today,
    )
    analysis.benchmark = _benchmark(entry.score, label, rows)

    _fill_windows(analysis, ordered, day)
    _fill_measures(analysis)
    _fill_personal_best(analysis, ordered)
    analysis.trend = _trend(ordered)
    analysis.consistency = _consistency(scores_newest_first)
    analysis.ranking = _ranking(entry, ordered, ranks)
    analysis.history = _history_table(ordered, ranks)

    # Last: the rating blends the benchmark, the ranking and the measures above,
    # so every one of them has to be in place before it is computed.
    analysis.rating = rate_entry(analysis)
    if analysis.rating.partial:
        missing = [c.label for c in analysis.rating.components if not c.available]
        analysis.notes.append(
            f"rating uses {analysis.rating.coverage:.0%} of the model; no data for: "
            + ", ".join(missing)
        )

    return analysis


# -- benchmark ------------------------------------------------------------


def _benchmark_rows(
    benchmarks: dict[str, BenchmarkRow], label: str | None
) -> dict[str, BenchmarkRow]:
    """The Peak/Consistency/Form anchor rows for *label*."""
    if not label:
        return {}
    return {
        code: benchmarks[key]
        for code in ("P", "A", "F")
        if (key := f"{label}|{code}") in benchmarks
    }


def _metrics(
    scores_newest_first: Sequence[float],
    rows: dict[str, BenchmarkRow],
    *,
    days_newest_first: Sequence[date],
    category: str | None,
    today: date,
) -> PerformanceMetrics:
    """Peak/Consistency/Form, each converted on its own anchors.

    Identical in construction to ``analysis.pipeline._metrics_for`` so the report
    and the performance workbooks cannot disagree.
    """
    base = compute_metrics(
        scores_newest_first,
        None,
        days_newest_first=days_newest_first,
        category=category,
        today=today,
    )
    if not rows:
        return base
    return PerformanceMetrics(
        peak=base.peak,
        consistency=base.consistency,
        form=base.form,
        peak_points=score_to_points(base.peak, rows["P"]) if "P" in rows else None,
        consistency_points=score_to_points(base.consistency, rows["A"]) if "A" in rows else None,
        form_points=score_to_points(base.form, rows["F"]) if "F" in rows else None,
        competition_count=base.competition_count,
        model=base.model,
    )


def _benchmark(
    current: float, label: str | None, rows: dict[str, BenchmarkRow]
) -> BenchmarkComparison:
    """The current score placed on its category's benchmark scale."""
    measure = rules.MEASURE_FOR_SINGLE_SCORE
    row = rows.get(measure)
    if row is None:
        return BenchmarkComparison(label, (), None, None, None)

    anchors = tuple(sorted(((points, score) for score, points in row.anchors)))
    return BenchmarkComparison(
        label=label,
        anchors=anchors,
        current_points=score_to_points(current, row),
        elite_threshold=row.bottom[0],
        elite_ceiling=row.top[0],
    )


# -- windows and measures -------------------------------------------------


def _window(
    ordered: Sequence[AthleteScore], day: date, days: int
) -> WindowedAverage:
    """Mean of the scores shot in the *days* before *day*."""
    cutoff = day - timedelta(days=days)
    inside = [s for s in ordered if cutoff <= s.competition.day < day]
    if not inside:
        return WindowedAverage(days, None, 0, None, None)
    dates = [s.competition.day for s in inside]
    return WindowedAverage(
        days=days,
        mean=fmean(s.score for s in inside),
        count=len(inside),
        earliest=min(dates),
        latest=max(dates),
    )


def _season_average(ordered: Sequence[AthleteScore], season: Season) -> SeasonAverage:
    """The athlete's record inside one season."""
    inside = [s.score for s in ordered if season.contains(s.competition.day)]
    if not inside:
        return SeasonAverage(season, None, None, 0)
    return SeasonAverage(season, fmean(inside), max(inside), len(inside))


def _fill_windows(
    analysis: EntryAnalysis, ordered: Sequence[AthleteScore], day: date
) -> None:
    current = analysis.current_score
    analysis.one_year = _window(ordered, day, rules.ONE_YEAR_DAYS)
    analysis.two_year = _window(ordered, day, rules.TWO_YEAR_DAYS)
    analysis.one_year_comparison = Comparison(
        "One-year average", analysis.one_year.mean, current, analysis.one_year.count
    )
    analysis.two_year_comparison = Comparison(
        "Two-year average", analysis.two_year.mean, current, analysis.two_year.count
    )

    # Seasons. *ordered* already excludes the current competition, so the
    # current season's figure is the campaign so far, up to but not including
    # this result - which is what it has to be for the comparison to mean
    # anything.
    current_season = season_of(day)
    analysis.this_season = _season_average(ordered, current_season)
    analysis.last_season = _season_average(ordered, current_season.previous())

    analysis.last_season_comparison = Comparison(
        f"Season {current_season.previous().label} average",
        analysis.last_season.mean,
        current,
        analysis.last_season.count,
    )
    if analysis.this_season.available and analysis.last_season.available:
        analysis.season_on_season = Comparison(
            f"{current_season.previous().label} to {current_season.label}",
            analysis.last_season.mean,
            analysis.this_season.mean or 0.0,
            analysis.last_season.count,
        )


def _fill_measures(analysis: EntryAnalysis) -> None:
    metrics = analysis.metrics
    current, count = analysis.current_score, analysis.competition_count
    if metrics is None:
        return
    analysis.peak_comparison = Comparison(
        "Peak score", metrics.peak, current, count
    )
    analysis.form_comparison = Comparison("Form score", metrics.form, current, count)
    analysis.consistency_comparison = Comparison(
        "Consistency score", metrics.consistency, current, count
    )


def _fill_personal_best(analysis: EntryAnalysis, ordered: Sequence[AthleteScore]) -> None:
    """The best prior score, and whether the current one beat it."""
    if not ordered:
        analysis.is_personal_best = True
        analysis.personal_best_comparison = Comparison("Best in last 2 years", None, analysis.current_score)
        analysis.notes.append(
            "no prior results at this distance; the current score is the only one on record"
        )
        return

    best = max(ordered, key=lambda s: s.score)
    analysis.personal_best = best.score
    analysis.personal_best_competition = (
        f"{best.competition.name.title()} ({best.competition.day:%b %Y})"
    )
    analysis.personal_best_comparison = Comparison(
        "Best in last 2 years", best.score, analysis.current_score, len(ordered)
    )
    analysis.is_personal_best = analysis.current_score > best.score


# -- trend and consistency ------------------------------------------------


def _trend(ordered: Sequence[AthleteScore]) -> TrendFit:
    """Least-squares fit of score against date, with a correlation gate.

    Both the slope and the correlation must clear their thresholds before a
    direction is claimed. A steep slope through scattered scores is not a trend,
    and describing one as improving in a selection document would be misleading.
    """
    sample = len(ordered)
    if sample < rules.TREND_MIN_COMPETITIONS:
        return TrendFit(rules.TREND_UNKNOWN, None, None, sample)

    oldest_first = sorted(ordered, key=lambda s: s.competition.day)
    origin = oldest_first[0].competition.day
    days = [float((s.competition.day - origin).days) for s in oldest_first]
    values = [s.score for s in oldest_first]

    # Every competition on one day gives a vertical fit with no slope to read.
    if len(set(days)) < 2 or len(set(values)) < 2:
        return TrendFit(rules.TREND_STABLE, 0.0, None, sample)

    slope, _ = linear_regression(days, values)
    slope_per_year = slope * 365.0
    r = correlation(days, values)

    if abs(slope_per_year) < rules.TREND_SLOPE_POINTS_PER_YEAR:
        verdict = rules.TREND_STABLE
    elif abs(r) < rules.TREND_MIN_CORRELATION:
        # A real gradient, but the scores do not actually follow it.
        verdict = rules.TREND_STABLE
    else:
        verdict = rules.TREND_IMPROVING if slope_per_year > 0 else rules.TREND_DECLINING

    return TrendFit(verdict, slope_per_year, r, sample)


def _consistency(scores_newest_first: Sequence[float]) -> Consistency:
    """Spread of the scores, banded, and whether it is narrowing."""
    sample = len(scores_newest_first)
    if sample < rules.CONSISTENCY_MIN_COMPETITIONS:
        return Consistency(None, "Not assessed", sample)

    deviation = stdev(scores_newest_first)
    band = next(label for bound, label in rules.CONSISTENCY_BANDS if deviation < bound)

    if sample < rules.CONSISTENCY_TREND_MIN_COMPETITIONS:
        return Consistency(deviation, band, sample)

    half = sample // 2
    recent = list(scores_newest_first)[:half]
    earlier = list(scores_newest_first)[half:]
    recent_deviation, earlier_deviation = stdev(recent), stdev(earlier)

    change = "steady"
    if earlier_deviation > 0:
        ratio = recent_deviation / earlier_deviation
        if ratio <= rules.CONSISTENCY_CHANGE_RATIO:
            change = "becoming more consistent"
        elif ratio >= 1.0 / rules.CONSISTENCY_CHANGE_RATIO:
            change = "becoming less consistent"

    return Consistency(deviation, band, sample, earlier_deviation, recent_deviation, change)


# -- ranking and history --------------------------------------------------


def _ranking(
    entry: AthleteScore, ordered: Sequence[AthleteScore], ranks: RankTable
) -> RankingComparison:
    """Current, previous and best derived finishing positions."""
    current = ranks.get(RankKey(entry.aai_id, entry.competition, entry.distance))

    previous_placing = None
    previous_name = ""
    for score in ordered:  # newest first
        placing = ranks.get(RankKey(score.aai_id, score.competition, score.distance))
        if placing is not None:
            previous_placing = placing
            previous_name = (
                f"{score.competition.name.title()} ({score.competition.day:%b %Y})"
            )
            break

    best_placing = None
    best_name = ""
    candidates = [(s, ranks.get(RankKey(s.aai_id, s.competition, s.distance))) for s in ordered]
    rated = [(s, p) for s, p in candidates if p is not None]
    if current is not None:
        rated.append((entry, current))
    if rated:
        score, best_placing = min(rated, key=lambda pair: pair[1].rank)
        best_name = f"{score.competition.name.title()} ({score.competition.day:%b %Y})"

    return RankingComparison(
        current=current,
        previous=previous_placing,
        previous_competition=previous_name,
        best=best_placing,
        best_competition=best_name,
    )


def _history_table(ordered: Sequence[AthleteScore], ranks: RankTable) -> list[HistoricalResult]:
    """The competition history, newest first, with change from the one before."""
    oldest_first = list(reversed(ordered))
    rows: list[HistoricalResult] = []

    for index, score in enumerate(oldest_first):
        change = None if index == 0 else score.score - oldest_first[index - 1].score
        rows.append(
            HistoricalResult(
                name=score.competition.name.title(),
                day=score.competition.day,
                level=score.level,
                score=score.score,
                rounds=score.rounds,
                placing=ranks.get(RankKey(score.aai_id, score.competition, score.distance)),
                change=change,
            )
        )

    rows.reverse()
    return rows
