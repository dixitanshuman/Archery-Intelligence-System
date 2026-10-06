"""The performance rating: one number out of 100 for one competition entry.

This answers a different question from the benchmark points. Benchmark points ask
*how good is this score* against the world. The rating asks *how good was this
performance* - which blends the quality of the score, the finishing position it
earned, and how it compares with what this athlete has shown they can do.

The distinction matters in practice. A 660 shot by an archer whose ceiling is 662
and who finished 5th is an excellent performance; the same 660 from an archer who
routinely shoots 685 and finished 40th is a poor one. A single absolute number
cannot separate those, and a purely relative one would rate a modest score highly
just for being a personal improvement - which would be actively dangerous in a
document used for selection.

So the rating is a weighted blend of five components, defined in
:data:`reporting.rules.RATING_WEIGHTS`: two absolute, three relative, with the
absolute pair carrying the larger share. Every component is reported alongside
the total, so the number is never a black box - a reader who disagrees with the
weighting can see exactly what produced it and change the weights in one place.

**Missing components are renormalised, never defaulted.** A first-time competitor
has no form, no peak and no last season. Substituting a neutral 50 for each
would rate them as average on three of five components - an opinion the data does
not support. Instead the available weights are rescaled to sum to one, and the
report states how much of the model was actually used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from reporting import rules

if TYPE_CHECKING:  # Avoids a cycle: metrics builds the object this rates.
    from reporting.metrics import EntryAnalysis

__all__ = ["RatingComponent", "PerformanceRating", "rate_entry"]


@dataclass(frozen=True, slots=True)
class RatingComponent:
    """One contribution to the rating."""

    key: str
    label: str
    #: 0-100, or ``None`` when it could not be computed.
    value: float | None
    weight: float
    explanation: str

    @property
    def available(self) -> bool:
        return self.value is not None

    @property
    def contribution(self) -> float | None:
        """Points this component adds to the final rating, after renormalising."""
        return None if self.value is None else self.value * self.weight


@dataclass(slots=True)
class PerformanceRating:
    """A rating out of 100, with everything that produced it."""

    value: float | None
    components: list[RatingComponent] = field(default_factory=list)
    #: Share of the model's weight that could actually be computed, 0-1.
    coverage: float = 0.0

    @property
    def available(self) -> bool:
        return self.value is not None

    @property
    def band(self) -> str:
        if self.value is None:
            return "Not rated"
        return next(label for bound, label in rules.RATING_BANDS if self.value < bound)

    @property
    def partial(self) -> bool:
        """True when some component was unavailable and weights were rescaled."""
        return 0.0 < self.coverage < 1.0

    def describe(self) -> str:
        if self.value is None:
            return "not rated"
        suffix = f", {self.coverage:.0%} of the model" if self.partial else ""
        return f"{self.value:.1f}/100 ({self.band}{suffix})"


def _relative(current: float, reference: float | None) -> float | None:
    """Map a difference against *reference* onto 0-100, 50 being a match.

    Bounded and clamped: beating the reference by
    :data:`rules.RATING_RELATIVE_SPAN` scores 100, falling short by the same
    scores 0. Linear between, so the component is as auditable as the rest of the
    model.
    """
    if reference is None:
        return None
    span = rules.RATING_RELATIVE_SPAN
    raw = 50.0 + (current - reference) / span * 50.0
    return max(0.0, min(100.0, raw))


def _rank_percentile(rank: int, field_size: int) -> float | None:
    """Finishing position as a percentile of the field.

    First of *n* scores 100, last scores 0. A field of one carries no
    information about the athlete, so it is reported as unavailable rather than
    awarding a free 100.
    """
    if field_size < 2:
        return None
    return (field_size - rank) / (field_size - 1) * 100.0


def rate_entry(entry: "EntryAnalysis") -> PerformanceRating:
    """Rate one competition entry out of 100."""
    from reporting import charts  # local: charts imports metrics, which imports this

    weights = rules.RATING_WEIGHTS
    current = entry.current_score
    metrics = entry.metrics
    benchmark = entry.benchmark
    placing = entry.ranking.current if entry.ranking else None

    components = [
        RatingComponent(
            key="benchmark",
            label="Score against world benchmark",
            value=benchmark.current_points if benchmark and benchmark.available else None,
            weight=weights["benchmark"],
            explanation=(
                f"{current:.0f} on the 0-100 scale for "
                f"{benchmark.label if benchmark and benchmark.label else 'this category'}, "
                "where 50 is the world top-32 qualification standard"
                if benchmark and benchmark.available
                else "no benchmark row for this athlete's category"
            ),
        ),
        RatingComponent(
            key="rank",
            label="Finishing position in the field",
            value=_rank_percentile(placing.rank, placing.field_size) if placing else None,
            weight=weights["rank"],
            explanation=(
                f"{placing.describe()} on total score in this event, age section "
                "and gender"
                if placing
                else "no finishing position could be derived"
            ),
        ),
        RatingComponent(
            key="peak",
            label="Against own peak",
            value=_relative(current, metrics.peak if metrics else None),
            weight=weights["peak"],
            explanation=(
                f"{current:.0f} against a peak of {metrics.peak:.0f}, "
                f"the mean of the athlete's {charts.rules_best(entry.category)} best rounds"
                if metrics and metrics.peak is not None
                else "no prior results, so no peak to compare against"
            ),
        ),
        RatingComponent(
            key="form",
            label="Against recent form",
            value=_relative(current, metrics.form if metrics else None),
            weight=weights["form"],
            explanation=(
                f"{current:.0f} against a form score of {metrics.form:.0f}, "
                f"the mean of the athlete's rounds ({charts.form_rule(entry.category)})"
                if metrics and metrics.form is not None
                else "no prior results, so no form to compare against"
            ),
        ),
        RatingComponent(
            key="season",
            label="Against last season",
            value=_relative(
                current, entry.last_season.mean if entry.last_season else None
            ),
            weight=weights["season"],
            explanation=(
                f"{current:.0f} against a {entry.last_season.season.label} average of "
                f"{entry.last_season.mean:.0f} over {entry.last_season.count} "
                "competition(s)"
                if entry.last_season and entry.last_season.available
                else "no results in the previous season"
            ),
        ),
    ]

    available = [c for c in components if c.available]
    coverage = sum(c.weight for c in available)
    if not available or coverage <= 0:
        return PerformanceRating(None, components, 0.0)

    # Renormalise over what could be computed, rather than defaulting the rest.
    total = sum((c.value or 0.0) * c.weight for c in available) / coverage
    return PerformanceRating(round(total, 1), components, coverage)
