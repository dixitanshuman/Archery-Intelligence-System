"""Building one athlete row per workbook.

Each output workbook covers one distance. Within it, an athlete's history is
every score they shot at that distance, newest competition first, and their
metrics are computed from exactly those scores. An athlete who shoots two
distances therefore appears in two workbooks with two independent histories,
which is the only way the numbers stay comparable.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Sequence

from analysis.categories import (
    DISTANCE_GROUPS,
    DistanceGroup,
    age_category,
    benchmark_category,
    benchmark_label,
    compute_age,
    display_gender,
    U18,
)
from analysis.merge import MergeResult, merge_qualifications
from analysis.profiles import PlayerProfile, ProfileIndex
from analysis.records import AthleteScore, Competition
from analysis.scoring import (
    RECENT_YEARS,
    BenchmarkRow,
    PerformanceMetrics,
    compute_metrics,
    score_to_points,
    select_scores,
)
from utils.logger import get_logger

logger = get_logger(__name__)

#: Recurve's two distances: sub-juniors shoot 60 m, juniors and seniors 70 m.
_SUB_JUNIOR_RECURVE: DistanceGroup = next(g for g in DISTANCE_GROUPS if g.event == "Recurve" and U18 in g.supported_categories)
_OLDER_RECURVE: DistanceGroup = next(g for g in DISTANCE_GROUPS if g.event == "Recurve" and U18 not in g.supported_categories)

__all__ = ["AthleteRow", "CountedScore", "PipelineOutput", "PerformancePipeline"]


@dataclass(frozen=True, slots=True)
class CountedScore:
    """One score in an athlete's rating window, and the measures it fed."""

    competition: str
    day: date
    level: str
    score: float
    peak: bool
    consistency: bool
    form: bool


@dataclass(slots=True)
class AthleteRow:
    """One athlete's row in one workbook."""

    aai_id: str
    name: str
    profile: PlayerProfile | None
    dob: date | None
    age: int | None
    category: str | None
    gender: str
    state: str
    event: str
    metrics: PerformanceMetrics
    benchmark_label: str | None
    #: competition key -> the athlete's score there.
    scores_by_competition: dict[Any, float]
    #: How category and profile were arrived at, for the report sheet.
    notes: tuple[str, ...] = ()
    #: Every score the rating was computed over, newest first, with the measures it fed.
    counted: tuple[CountedScore, ...] = ()
    #: The same scores rated as each older age category this distance has, youngest first:
    #: what the athlete's rating would be today against that category's rules and benchmarks.
    #: (level, metrics, benchmark label, distance the scores came from when not this card's own).
    projections: tuple[tuple[str, PerformanceMetrics, str | None, str | None], ...] = ()


@dataclass(slots=True)
class WorkbookData:
    """Everything one output workbook needs."""

    group: DistanceGroup
    competitions: list[Competition]
    athletes: list[AthleteRow]

    @property
    def athlete_count(self) -> int:
        return len(self.athletes)


@dataclass(slots=True)
class PipelineOutput:
    """What one run produced."""

    workbooks: list[WorkbookData] = field(default_factory=list)
    merge: MergeResult | None = None
    unmatched_profiles: list[tuple[str, str]] = field(default_factory=list)
    missing_benchmarks: list[str] = field(default_factory=list)
    name_matched: int = 0
    #: Run-wide notes for the report sheet, as distinct from AthleteRow.notes,
    #: which explain one athlete.
    notes: tuple[str, ...] = ()


class PerformancePipeline:
    """Turns merged qualification data into per-distance athlete rows."""

    def __init__(
        self,
        *,
        profiles: ProfileIndex,
        benchmarks: dict[str, BenchmarkRow],
        today: date | None = None,
        min_score: float | None = None,
        recent_years: int | None = RECENT_YEARS,
        split_conflicts: bool = False,
        excluded_names: frozenset[str] = frozenset(),
        confirmed_aliases: frozenset[tuple[str, str]] = frozenset(),
        before: date | None = None,
    ) -> None:
        self._profiles = profiles
        # Leave out every competition from this day on: the ratings as they stood
        # before it, which is what a movement (+/-/=) is measured against.
        self._before = before
        self._benchmarks = benchmarks
        self._today = today or date.today()
        self._min_score = min_score
        self._recent_years = recent_years
        self._split_conflicts = split_conflicts
        self._excluded_names = excluded_names
        self._confirmed_aliases = confirmed_aliases

    def run(self, national: Sequence[dict], international: Sequence[dict]) -> PipelineOutput:
        output = PipelineOutput()
        kwargs: dict[str, Any] = {
            "split_conflicts": self._split_conflicts,
            "excluded_names": self._excluded_names,
            "confirmed_aliases": self._confirmed_aliases,
        }
        if self._min_score is not None:
            kwargs["min_score"] = self._min_score
        output.merge = merge_qualifications(national, international, **kwargs)

        scores = self._recent(output.merge.scores, output)
        # Each athlete's scores at every distance, so a 60 m recurve sub-junior's card can rate
        # their 70 m scores as a junior and a senior.
        self._by_athlete_distance: dict[tuple[str, str], list[AthleteScore]] = defaultdict(list)
        for score in scores:
            self._by_athlete_distance[(score.aai_id, score.distance)].append(score)

        by_distance: dict[str, list[AthleteScore]] = defaultdict(list)
        for score in scores:
            by_distance[score.distance].append(score)

        for group in DISTANCE_GROUPS:
            scores = by_distance.get(group.distance, [])
            output.workbooks.append(self._build_workbook(group, scores, output))

        return output

    def _recent(
        self, scores: Sequence[AthleteScore], output: PipelineOutput
    ) -> Sequence[AthleteScore]:
        """Only the last :data:`RECENT_YEARS` years, national and international.

        Peak, Consistency and Form all answer a question about an archer *now*,
        and an archive that keeps growing answers it less well every year.
        Consistency is the clearest case: it is a mean over every score kept, so a
        season shot four years ago went on dragging a current archer's number
        down for as long as the archive held it. Peak took its best scores
        from all of history, which could be a peak the archer has not been near
        since. Only Form was already time-bounded, and only by count.

        The cut is by competition date against the run date, and it is applied
        once here rather than in each measure, so all three are computed over
        the same scores and cannot disagree about which competitions count.

        With *before* set, every score from that day on is left out too.
        """
        if self._before is not None:
            scores = [s for s in scores if s.competition.day < self._before]
        if not self._recent_years:
            return scores
        year = self._today.year - self._recent_years
        try:
            cutoff = date(year, self._today.month, self._today.day)
        except ValueError:                      # 29 February, two years back
            cutoff = date(year, self._today.month, self._today.day - 1)
        kept = [s for s in scores if s.competition.day >= cutoff]
        dropped = len(scores) - len(kept)
        if dropped:
            logger.info("Analysing the %d score(s) from %s onwards; %d older "
                        "score(s) set aside", len(kept), cutoff, dropped)
            output.notes = (*output.notes,
                            f"Only competitions from {cutoff:%d %B %Y} onwards "
                            f"are analysed ({self._recent_years} years); "
                            f"{dropped} older score(s) set aside.")
        return kept

    # -- one workbook ------------------------------------------------------

    def _build_workbook(
        self, group: DistanceGroup, scores: Sequence[AthleteScore], output: PipelineOutput
    ) -> WorkbookData:
        by_athlete: dict[str, list[AthleteScore]] = defaultdict(list)
        for score in scores:
            by_athlete[score.aai_id].append(score)

        used_keys = {score.competition for score in scores}
        competitions = sorted(
            (c for k, c in (output.merge.competitions.items() if output.merge else ()) if k in used_keys),
            key=lambda c: c.key,
            reverse=True,
        )

        athletes = [
            self._build_athlete(aai_id, athlete_scores, group, output)
            for aai_id, athlete_scores in by_athlete.items()
        ]
        # Strongest first makes the workbook readable without sorting it.
        athletes.sort(
            key=lambda a: (a.metrics.final_points is None, -(a.metrics.final_points or 0), a.name)
        )
        logger.info(
            "%s: %d athletes across %d competitions", group.distance, len(athletes), len(competitions)
        )
        return WorkbookData(group, competitions, athletes)

    def _build_athlete(
        self,
        aai_id: str,
        scores: Sequence[AthleteScore],
        group: DistanceGroup,
        output: PipelineOutput,
    ) -> AthleteRow:
        # Newest competition first; the competition key breaks ties on the same
        # day so the ordering is deterministic across runs.
        ordered = sorted(scores, key=lambda s: s.competition, reverse=True)
        notes: list[str] = []

        display_name = _most_common(s.name for s in ordered if s.name)
        profile = self._profiles.lookup(aai_id, display_name)
        if profile is None:
            output.unmatched_profiles.append((aai_id, display_name))
            notes.append("no profile match; details taken from results only")
        elif profile.matched_by == "name":
            output.name_matched += 1
            notes.append("profile matched by name, not AAI id")

        dob = profile.dob if profile else None
        age = compute_age(dob, self._today)
        level_fallback = _most_common(s.level for s in ordered)
        category = age_category(dob, self._today, level_fallback)
        if dob is None and category is not None:
            notes.append(f"no date of birth; category inferred from {level_fallback} entries")
        elif dob is None:
            notes.append(
                f"no date of birth, and a {level_fallback or 'Senior'} entry places no "
                "ceiling on age; no category and so no rating"
            )

        gender = (profile.gender if profile and profile.gender else "") or _most_common(
            s.gender for s in ordered if s.gender
        )

        bench_category = benchmark_category(category, group)
        label = (
            benchmark_label(group.event, gender, bench_category)
            if bench_category and display_gender(gender)
            else None
        )
        if bench_category and category and bench_category != category:
            notes.append(f"benchmarked as {bench_category} ({group.distance} has no {category} row)")

        row = self._benchmark_rows(label)
        if label and row is None:
            output.missing_benchmarks.append(label)
            notes.append(f"no benchmark row named {label!r}")

        metrics = _metrics_for(ordered, row, category=category, today=self._today)

        return AthleteRow(
            aai_id=aai_id,
            name=(profile.name if profile and profile.name else display_name),
            profile=profile,
            dob=dob,
            age=age,
            category=category,
            gender=gender,
            state=(profile.state if profile else ""),
            event=group.event,
            metrics=metrics,
            benchmark_label=label,
            scores_by_competition={s.competition: s.score for s in ordered},
            notes=tuple(notes),
            counted=self._counted(ordered, category, output),
            projections=self._projections(
                ordered, bench_category, group, gender,
                elsewhere=getattr(self, "_by_athlete_distance", {}).get((aai_id, _OLDER_RECURVE.distance), ())
                if group.distance == _SUB_JUNIOR_RECURVE.distance else (),
            ),
        )

    def _projections(
        self, ordered: Sequence[AthleteScore], bench_category: str | None,
        group: DistanceGroup, gender: str, *, elsewhere: Sequence[AthleteScore] = (),
    ) -> tuple[tuple[str, PerformanceMetrics, str | None, str | None], ...]:
        """The athlete's scores rated as every older category, forward only.

        Each uses that category's own counts (how many scores Peak and Form take) and its own
        benchmark rows, so a junior's "as a senior" rating is exactly what the senior rule would
        give them today. Compound's 50 m runs from U-18 to senior, so its older levels use the same
        scores. Recurve changes distance: a sub-junior shoots 60 m, juniors and seniors 70 m. A 60 m
        score cannot be measured against a 70 m benchmark, so a recurve sub-junior is rated as a
        junior and a senior from their own 70 m scores (*elsewhere*), and the projection names that
        distance. With no 70 m score it is still offered, with no points, so the card can say why.
        """
        if bench_category is None or not display_gender(gender):
            return ()
        supported = group.supported_categories
        if bench_category not in supported:
            return ()
        out = []
        for older in supported[supported.index(bench_category) + 1:]:
            label = benchmark_label(group.event, gender, older)
            rows = self._benchmark_rows(label)
            out.append((older, _metrics_for(ordered, rows, category=older, today=self._today),
                        label if rows else None, None))
        if group.distance == _SUB_JUNIOR_RECURVE.distance and bench_category == U18:
            theirs = sorted(elsewhere, key=lambda s: s.competition, reverse=True)
            for older in _OLDER_RECURVE.supported_categories:
                label = benchmark_label(_OLDER_RECURVE.event, gender, older)
                rows = self._benchmark_rows(label)
                out.append((older, _metrics_for(theirs, rows, category=older, today=self._today),
                            label if rows else None, _OLDER_RECURVE.distance))
        return tuple(out)

    def _counted(
        self, ordered: Sequence[AthleteScore], category: str | None, output: PipelineOutput
    ) -> tuple[CountedScore, ...]:
        """The scores behind the metrics, each marked with the measures that used it."""
        picked = select_scores(
            [s.score for s in ordered],
            days_newest_first=[s.competition.day for s in ordered],
            category=category,
            today=self._today,
        )
        known = output.merge.competitions if output.merge else {}
        return tuple(
            CountedScore(
                competition=(known[s.competition].display_name if s.competition in known
                             else s.competition.name),
                day=s.competition.day,
                level=s.competition.level,
                score=s.score,
                peak=i in picked.peak,
                consistency=i in picked.consistency,
                form=i in picked.form,
            )
            for i, s in enumerate(ordered)
        )

    def _benchmark_rows(self, label: str | None) -> dict[str, BenchmarkRow] | None:
        """The three measure rows for *label*, or ``None`` when unknown."""
        if not label:
            return None
        rows = {
            code: self._benchmarks[key]
            for code in ("P", "A", "F")
            if (key := f"{label}|{code}") in self._benchmarks
        }
        return rows or None


def _metrics_for(
    ordered: Sequence[AthleteScore],
    rows: dict[str, BenchmarkRow] | None,
    *,
    category: str | None,
    today: date,
) -> PerformanceMetrics:
    """Metrics using each measure's own benchmark row.

    Peak, Consistency and Form each have their own anchors in the benchmark
    table, so each is converted against its own row rather than a shared one.
    """
    values = [s.score for s in ordered]
    days = [s.competition.day for s in ordered]
    base = compute_metrics(values, None, days_newest_first=days, category=category, today=today)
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


def _most_common(values) -> str:
    """The most frequent non-empty value, stable across runs."""
    counted = Counter(v for v in values if v)
    return counted.most_common(1)[0][0] if counted else ""
