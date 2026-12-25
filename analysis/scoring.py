"""Performance metrics, and converting a score into benchmark points.

Metrics
-------
``Peak`` mean of the best scores, ``Consistency`` a trimmed mean of them all,
``Form`` mean of the best scores inside a recent window. How many scores each
takes, and how wide the window is, come from the selected
:class:`RatingModel` rather than from constants here.

The scoring model
-----------------
The benchmark table gives four (score, points) anchors per category: the scores
that earn 100, 90, 75 and 50, shot by the archers who qualified 1st, 3rd, 8th
and 32nd at world events. The brief asks for a continuous model through them
rather than four buckets.

**Piecewise-linear interpolation** is used, and deliberately not a spline.

*It hits every anchor exactly*, which is a stated requirement.

*It is monotone by construction.* Points can never fall as a score rises, which
a cubic through these anchors cannot guarantee to the same degree.

*It does not invent shape.* Three of the four anchors sit within about ten
points of each other while the fourth is thirty or more away. A cubic fitted
through that spacing would bend the long 90-to-50 stretch to satisfy the three
clustered points at the top - so the points awarded to a mid-field archer would
depend on the gap between first and third place at a World Championship, which
is not a real relationship. Straight segments keep each stretch governed only by
the anchors that bracket it.

*It is auditable.* Anyone can verify a number with a ruler, which matters for a
figure that ranks athletes.

Outside the anchors:

*Above the 100 anchor* points are capped at 100, as specified.

*Below the 50 anchor* the brief asks for points to "continue decreasing smoothly
toward 0", which admits several readings. All three are implemented and selectable,
because on this data they give very different answers:

``floor-below`` (default since 2026-09-29)
    points reach zero 50 points of score below the 50 anchor, and rise in a
    straight line from there to the anchor. Chosen by the operator over
    ``to-zero``: a score fifty below a world top-32 round is not a rating of
    about 46, it is nothing. (Under ``to-zero`` that score earns
    50 * (anchor - 50) / anchor points: 46.3 against Recurve Men's 671, and
    a little different in each category because the anchor is.) Measured on
    the current data under v2 (2026-10-01), among archers who have each
    measure: exactly zero on Peak 23.0%, Form 15.0% and Consistency 4.0%, with
    44-49% of each measure's points in the 0-50 band. Consistency is low
    because it is absent for 58% of archers, and the weak, sparse archers who
    would reach zero are among them. (An earlier docstring said 19% at zero and
    50% in the band; that came from probing the old, always-present Average
    score against the floor and is not a figure for any v2 measure.) The
    sub-benchmark field stays ranked where it is meaningful to rank it.
``to-zero``
    a straight line from the 50 anchor down to (0 score, 0 points). Points reach
    zero only at a zero score, so the whole sub-benchmark field stays ranked.
``extend``
    the 50-to-90 gradient continues downward, floored at zero. The literal
    reading of "continue", and it leaves no kink at the 50 anchor.

``extend`` was rejected as the default: its gradient - around three points of
rating per point of score - runs out within twenty or thirty points of the
anchor, which on the current data puts about forty per cent of 70m athletes at
exactly zero and makes the output unable to distinguish between them.
``to-zero`` spreads everyone below world top-32 across the 0-50 band but hands
a score far below the benchmark a rating that reads as a modest achievement; the
``floor-below`` model keeps its ranking while letting such scores fall to zero.
The cost of either alternative to ``extend`` is a change of gradient at the 50
anchor; the benefit is that the bottom of the field remains ranked at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from statistics import fmean
from types import MappingProxyType
from typing import Iterable, Mapping, Sequence

from analysis.categories import SENIOR_CATEGORY, U18, U21
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "BenchmarkRow",
    "PerformanceMetrics",
    "score_to_points",
    "compute_metrics",
    "ScoreSelection",
    "select_scores",
    "RECENT_YEARS",
    "MEASURES",
    "RatingModel",
    "V1",
    "V2",
    "MODELS",
    "current_model",
    "TAIL_FLOOR_BELOW",
    "resolve_tail",
]

#: How far back the performance workbooks look, in years, for national and
#: international results alike. Peak, Consistency and Form all describe an
#: archer now: Consistency is a mean over everything kept, so without a bound a
#: season shot years ago goes on pulling a current number down for as long as
#: the archive holds it, and Peak can report a high the archer has not
#: been near since. Set by the operator, 2026-09-02.
#:
#: This bounds the *archers'* scores only. The benchmark table they are scored
#: against keeps its per-source counts and no time limit - see
#: `benchmarks.rules.SOURCES`. That asymmetry was confirmed, not overlooked:
#: the standard a rank is worth should mean the same thing from year to year.
RECENT_YEARS = 2

#: Measure code -> readable name, in the order the output columns use. The codes
#: are a storage contract - the benchmark workbook's columns and the Postgres
#: enum both use them - so only the names changed when Potential became Peak and
#: Average became Consistency.
MEASURES: tuple[tuple[str, str], ...] = (
    ("P", "Peak"),
    ("A", "Consistency"),
    ("F", "Form"),
)


#: How points behave below the lowest anchor. See the module docstring.
TAIL_TO_ZERO = "to-zero"
TAIL_EXTEND = "extend"
TAIL_FLOOR_BELOW = "floor-below"
TAIL_MODELS = (TAIL_TO_ZERO, TAIL_EXTEND, TAIL_FLOOR_BELOW)


def _frozen(mapping: dict) -> Mapping:
    return MappingProxyType(dict(mapping))


@dataclass(frozen=True, slots=True)
class RatingModel:
    """Every number the rating model can be tuned by, in one place.

    Held as data rather than as module constants so that the whole model can be
    swapped - which is what makes the 2026-09-29 revision revertible without a
    code change, and what lets the two be run side by side.
    """

    key: str
    peak_n: Mapping[str, int]
    form_n: Mapping[str, int]
    #: None means no time window: Form is a count only, as it was before v2.
    form_window_days: int | None
    #: "best" takes the highest scores in the window, "latest" the most recent.
    form_selects: str
    #: Fraction dropped from each end of the sorted scores. 0.0 disables it.
    trim_fraction: float
    consistency_min_kept: Mapping[str, int]
    tail: str
    #: Points of score below the lowest anchor at which points reach zero.
    zero_below_bottom: float | None
    weights: Mapping[str, float]

    def __post_init__(self) -> None:
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"{self.key} weights must sum to 1, got {total}")
        if self.form_selects not in ("best", "latest"):
            raise ValueError(f"{self.key} form_selects must be 'best' or 'latest'")
        if self.tail not in TAIL_MODELS:
            raise ValueError(f"{self.key} tail must be one of {TAIL_MODELS}")

    def peak_for(self, category: str | None) -> int:
        return self.peak_n.get(category or "", self.peak_n[SENIOR_CATEGORY])

    def form_for(self, category: str | None) -> int:
        return self.form_n.get(category or "", self.form_n[SENIOR_CATEGORY])

    def min_kept_for(self, category: str | None) -> int:
        return self.consistency_min_kept.get(
            category or "", self.consistency_min_kept[SENIOR_CATEGORY]
        )


_EQUAL = _frozen({"peak": 1 / 3, "consistency": 1 / 3, "form": 1 / 3})

#: The model in force until 2026-09-29. Kept so the revision can be reverted.
V1 = RatingModel(
    key="v1",
    peak_n=_frozen({U18: 4, U21: 4, SENIOR_CATEGORY: 4}),
    form_n=_frozen({U18: 4, U21: 4, SENIOR_CATEGORY: 4}),
    form_window_days=None,
    form_selects="latest",
    trim_fraction=0.0,
    consistency_min_kept=_frozen({U18: 1, U21: 1, SENIOR_CATEGORY: 1}),
    tail=TAIL_TO_ZERO,
    zero_below_bottom=None,
    weights=_EQUAL,
)

#: The model the operator approved on 2026-09-29. See the design spec.
V2 = RatingModel(
    key="v2",
    peak_n=_frozen({U18: 4, U21: 6, SENIOR_CATEGORY: 8}),
    form_n=_frozen({U18: 3, U21: 4, SENIOR_CATEGORY: 4}),
    form_window_days=365,
    form_selects="best",
    trim_fraction=0.10,
    consistency_min_kept=_frozen({U18: 3, U21: 4, SENIOR_CATEGORY: 4}),
    tail=TAIL_FLOOR_BELOW,
    zero_below_bottom=50,
    weights=_frozen({"peak": 0.35, "consistency": 0.25, "form": 0.40}),
)

MODELS: dict[str, RatingModel] = {V1.key: V1, V2.key: V2}


def current_model() -> RatingModel:
    """The model the configuration selects, ``V2`` unless told otherwise."""
    from config import Settings

    key = Settings.from_env().rating.model_key
    try:
        return MODELS[key]
    except KeyError:
        raise ValueError(f"Unknown rating model {key!r}; expected one of {sorted(MODELS)}") from None


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    """One category's anchors: points -> the score that earns them.

    Held as a sorted sequence rather than four named fields so that changing the
    anchor set in Phase 1 needs no change here.
    """

    label: str
    #: (score, points) ascending by score.
    anchors: tuple[tuple[float, float], ...]
    tail: str = TAIL_TO_ZERO
    #: Points of score below the lowest anchor at which points reach zero. Only
    #: meaningful when *tail* is ``floor-below``.
    zero_below: float | None = None

    @classmethod
    def from_mapping(
        cls,
        label: str,
        points_to_score: dict[float, float],
        tail: str = TAIL_TO_ZERO,
        zero_below: float | None = None,
    ) -> "BenchmarkRow":
        if tail not in TAIL_MODELS:
            raise ValueError(f"Unknown tail model {tail!r}; expected one of {TAIL_MODELS}")
        anchors = tuple(sorted(((s, p) for p, s in points_to_score.items())))
        if len(anchors) < 2:
            raise ValueError(f"{label} needs at least two anchors, got {len(anchors)}")
        scores = [s for s, _ in anchors]
        points = [p for _, p in anchors]
        if scores != sorted(scores) or points != sorted(points):
            raise ValueError(
                f"{label} anchors are not monotone: a higher score must never earn fewer points "
                f"({anchors})"
            )
        return cls(label, anchors, tail, zero_below)

    @property
    def top(self) -> tuple[float, float]:
        return self.anchors[-1]

    @property
    def bottom(self) -> tuple[float, float]:
        return self.anchors[0]


def score_to_points(score: float | None, row: BenchmarkRow) -> float | None:
    """Convert a qualification score into benchmark points.

    See the module docstring for why the model is piecewise-linear.
    """
    if score is None:
        return None

    top_score, top_points = row.top
    if score >= top_score:
        return top_points  # capped: nothing above the 100 anchor scores more

    bottom_score, bottom_points = row.bottom
    if score < bottom_score:
        if score <= 0:
            return 0.0
        if row.tail == TAIL_FLOOR_BELOW and row.zero_below:
            floor = bottom_score - row.zero_below
            # A floor at or below zero cannot describe a span, which only a
            # malformed anchor row produces; the straight line to the origin
            # still ranks the field, so fall back to it rather than raising.
            if floor > 0:
                if score <= floor:
                    return 0.0
                return bottom_points * (score - floor) / (bottom_score - floor)
        if row.tail == TAIL_EXTEND:
            # Continue the lowest segment's gradient downward, floored at zero.
            next_score, next_points = row.anchors[1]
            span = next_score - bottom_score
            if span <= 0:  # pragma: no cover - guarded by from_mapping
                return bottom_points
            gradient = (next_points - bottom_points) / span
            return max(0.0, bottom_points + (score - bottom_score) * gradient)
        # to-zero: a straight line from the lowest anchor down to the origin, so
        # the sub-benchmark field stays ranked instead of collapsing to zero.
        if bottom_score <= 0:  # pragma: no cover - a zero anchor is nonsensical
            return bottom_points
        return bottom_points * score / bottom_score

    for (low_score, low_points), (high_score, high_points) in zip(row.anchors, row.anchors[1:]):
        if low_score <= score <= high_score:
            span = high_score - low_score
            if span <= 0:  # pragma: no cover - guarded by from_mapping
                return high_points
            return low_points + (score - low_score) * (high_points - low_points) / span

    return top_points  # pragma: no cover - unreachable given the checks above


@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    """One athlete's three scores and the points they earn."""

    peak: float | None
    consistency: float | None
    form: float | None
    peak_points: float | None
    consistency_points: float | None
    form_points: float | None
    competition_count: int
    #: The model these were computed under. ``None`` means the selected one.
    model: RatingModel | None = None

    def _present(self) -> list[tuple[str, float]]:
        pairs = (
            ("peak", self.peak_points),
            ("consistency", self.consistency_points),
            ("form", self.form_points),
        )
        return [(name, value) for name, value in pairs if value is not None]

    @property
    def coverage(self) -> float:
        """Share of the model's weight that could actually be computed, 0-1."""
        weights = (self.model or current_model()).weights
        return sum(weights[name] for name, _ in self._present())

    @property
    def final_points(self) -> float | None:
        """The weighted blend of the measures that exist.

        Missing measures are renormalised, never defaulted. Substituting a
        neutral value for an absent Consistency would rate an archer with four
        rounds as averagely reliable, which is an opinion the data does not
        support - and on this corpus it would be an opinion held about three
        archers in five.
        """
        present = self._present()
        if not present:
            return None
        weights = (self.model or current_model()).weights
        total = sum(weights[name] for name, _ in present)
        return sum(value * weights[name] for name, value in present) / total


def _trimmed(
    scores: Sequence[float], model: RatingModel, category: str | None
) -> float | None:
    """The mean of *scores* with the extremes removed, or ``None`` if too few remain.

    The trim is a fraction of the sample taken from each end of the *sorted*
    scores, so it removes an archer's best and worst rounds rather than their
    newest and oldest. Below the category's minimum the measure is reported
    absent rather than computed from a handful of rounds: a "consistency" drawn
    from three results describes nothing, and a number that describes nothing is
    worse than a blank in a document used for selection.
    """
    n = len(scores)
    cut = int(n * model.trim_fraction)
    kept = sorted(scores)[cut : n - cut]
    if len(kept) < model.min_kept_for(category):
        return None
    return fmean(kept)


def _form_scores(
    scores_newest_first: Sequence[float],
    days_newest_first: Sequence[date] | None,
    model: RatingModel,
    today: date | None,
) -> list[float]:
    """The scores Form is allowed to see.

    v2 caps Form at a rolling window, so the measure answers "how good are they
    now" without a coach having to ask how old the numbers are. The window needs
    both the competition days and a run date; given neither, the measure falls
    back to a count, which is what it was before v2 and what v1 still asks for.
    """
    if model.form_window_days is None or days_newest_first is None or today is None:
        return list(scores_newest_first)
    if len(days_newest_first) != len(scores_newest_first):
        # zip would quietly drop the tail and compute Form from a truncated list.
        raise ValueError(
            f"{len(scores_newest_first)} scores but {len(days_newest_first)} "
            "competition days: Form's window needs one day per score"
        )
    cutoff = today - timedelta(days=model.form_window_days)
    return [s for s, day in zip(scores_newest_first, days_newest_first) if day >= cutoff]


def compute_metrics(
    scores_newest_first: Sequence[float],
    row: BenchmarkRow | None = None,
    *,
    days_newest_first: Sequence[date] | None = None,
    category: str | None = None,
    today: date | None = None,
    model: RatingModel | None = None,
) -> PerformanceMetrics:
    """Metrics for one athlete, given their scores ordered newest competition first.

    *row* may be ``None`` when no benchmark category could be determined; the
    scores are still reported and only the points are left blank.

    *days_newest_first* carries each score's competition day, in the same order,
    and is what Form's window is measured against. Without it Form falls back to
    a count, as it did before v2.

    *category* is the athlete's own age category, which decides how many scores
    each measure takes. An athlete without one is treated as a senior.
    """
    model = model or current_model()
    if not scores_newest_first:
        return PerformanceMetrics(None, None, None, None, None, None, 0, model=model)

    best = sorted(scores_newest_first, reverse=True)[: model.peak_for(category)]

    peak = fmean(best)
    consistency = _trimmed(scores_newest_first, model, category)

    window = _form_scores(scores_newest_first, days_newest_first, model, today)
    form_n = model.form_for(category)
    if not window:
        form = None
    elif model.form_selects == "best":
        form = fmean(sorted(window, reverse=True)[:form_n])
    else:
        form = fmean(window[:form_n])

    return PerformanceMetrics(
        peak=peak,
        consistency=consistency,
        form=form,
        peak_points=score_to_points(peak, row) if row else None,
        consistency_points=score_to_points(consistency, row) if row else None,
        form_points=score_to_points(form, row) if row else None,
        competition_count=len(scores_newest_first),
        model=model,
    )


@dataclass(frozen=True, slots=True)
class ScoreSelection:
    """Which of an athlete's scores each measure was computed from.

    Each set holds positions in the newest-first list that was given to
    :func:`select_scores`, so a page can show the scores behind a rating and mark
    the ones that fed Peak, Consistency and Form. An empty set means the measure
    could not be computed (too few scores for Consistency, none in Form's window).
    """

    peak: frozenset[int]
    consistency: frozenset[int]
    form: frozenset[int]


def select_scores(
    scores_newest_first: Sequence[float],
    *,
    days_newest_first: Sequence[date] | None = None,
    category: str | None = None,
    today: date | None = None,
    model: RatingModel | None = None,
) -> ScoreSelection:
    """The scores :func:`compute_metrics` averages for each measure, by position.

    Follows the same rules, with the same inputs: Peak the best N, Consistency what
    survives the trim, Form the best (or latest) N inside its window. Where two
    scores are level, the newer one is taken first, which leaves every mean exactly
    as compute_metrics has it.
    """
    model = model or current_model()
    n = len(scores_newest_first)
    if not n:
        return ScoreSelection(frozenset(), frozenset(), frozenset())
    if days_newest_first is not None and len(days_newest_first) != n:
        raise ValueError(f"{n} scores but {len(days_newest_first)} competition days")
    best_first = sorted(range(n), key=lambda i: (-scores_newest_first[i], i))
    peak = frozenset(best_first[: model.peak_for(category)])

    cut = int(n * model.trim_fraction)
    kept = sorted(range(n), key=lambda i: (scores_newest_first[i], i))[cut : n - cut]
    consistency = frozenset(kept) if len(kept) >= model.min_kept_for(category) else frozenset()

    if model.form_window_days is None or days_newest_first is None or today is None:
        window = list(range(n))
    else:
        cutoff = today - timedelta(days=model.form_window_days)
        window = [i for i in range(n) if days_newest_first[i] >= cutoff]
    form_n = model.form_for(category)
    if model.form_selects == "best":
        window = sorted(window, key=lambda i: (-scores_newest_first[i], i))
    form = frozenset(window[:form_n])
    return ScoreSelection(peak, consistency, form)


def resolve_tail(
    tail: str | None = None,
    zero_below: float | None = None,
    model: RatingModel | None = None,
) -> tuple[str, float | None]:
    """The tail and span to build a :class:`BenchmarkRow` with.

    Anything not given comes from the selected model. Every place that builds
    rows must go through this, or it silently keeps a curve the model has left.
    """
    model = model or current_model()
    tail = tail if tail is not None else model.tail
    zero_below = zero_below if zero_below is not None else model.zero_below_bottom
    if tail == TAIL_FLOOR_BELOW and zero_below is None:
        # ``--tail-model floor-below`` under a model with no span of its own
        # (v1): without one the tail would silently behave as to-zero.
        zero_below = V2.zero_below_bottom
    return tail, zero_below


def load_benchmark_rows(
    rows: Iterable[dict],
    *,
    tail: str | None = None,
    zero_below: float | None = None,
    model: RatingModel | None = None,
) -> dict[str, BenchmarkRow]:
    """Read the benchmark workbook into one :class:`BenchmarkRow` per category.

    *tail* and *zero_below* default to the selected model's, so a caller that
    does not care about the shape of the curve below the lowest anchor gets the
    configured one rather than a hard-coded default that silently outlives the
    model it belonged to.

    Column names encode the anchor, e.g. ``P(75)`` is the Peak score worth
    75 points. Parsing them rather than hard-coding the four positions means a
    change to the anchor set flows through without an edit here - which is what
    happened in 2026 when 95 was retired for 75 and the rank behind it moved
    from second place to eighth.
    """
    tail, zero_below = resolve_tail(tail, zero_below, model)
    measures = {code for code, _ in MEASURES}
    out: dict[str, BenchmarkRow] = {}

    for raw in rows:
        label = str(raw.get("Benchmark") or "").strip()
        if not label:
            continue
        per_measure: dict[str, dict[float, float]] = {code: {} for code in measures}

        for column, value in raw.items():
            name = str(column or "").strip()
            if len(name) < 4 or name[1] != "(" or not name.endswith(")"):
                continue
            code = name[0]
            if code not in measures or value is None:
                continue
            try:
                per_measure[code][float(name[2:-1])] = float(value)
            except ValueError:
                logger.warning("Unreadable benchmark column %r for %s", name, label)

        for code, anchors in per_measure.items():
            if not anchors:
                continue
            try:
                out[f"{label}|{code}"] = BenchmarkRow.from_mapping(
                    f"{label} {code}", anchors, tail, zero_below
                )
            except ValueError as exc:
                # One unusable row must not take the whole run down. The athletes
                # it would have scored are reported as having no benchmark.
                logger.warning("Ignoring benchmark %s %s: %s", label, code, exc)

    logger.info("Loaded benchmark anchors for %d category/measure pairs", len(out))
    return out
