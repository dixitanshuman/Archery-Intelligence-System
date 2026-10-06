"""What the report measures, and where every judgement line is drawn.

Everything a coach might reasonably want to re-tune lives here as data. Nothing
in this package decides "improving" or "excellent consistency" on a number
buried in a loop, because those words end up in a document sent to a High
Performance Director and the threshold behind each one has to be inspectable.

Three groups of rules, each with the reasoning that set it.

**Comparison windows.** The brief asks for a one-year and a two-year average.
Both are anchored on the *competition date*, not on today: the question is "how
does this result compare with the twelve months leading up to it", and anchoring
on today would silently shift the window every time the report is regenerated,
so the same PDF would produce different numbers next month.

**Trend.** "Improving / stable / declining" is decided by ordinary least squares
on score against date, not by comparing the first and last score - two points
chosen from a noisy series say almost nothing, and an archer with one bad day at
either end would be misclassified. A slope alone is not enough either, so a
correlation floor is required as well: a slope of +20 points a year through a
cloud with no relationship is not a trend, and calling it one in a selection
document would be actively misleading. Below :data:`TREND_MIN_COMPETITIONS`
results no verdict is given at all.

**Consistency.** Measured as the standard deviation of the athlete's scores, and
reported both as an absolute spread and against the squad. Whether consistency is
*changing* compares the spread of the recent half of the record against the
earlier half, which needs :data:`CONSISTENCY_TREND_MIN_COMPETITIONS` results
before either half means anything.
"""

from __future__ import annotations

from typing import Final

__all__ = [
    "SEASON_START_MONTH",
    "ONE_YEAR_DAYS",
    "TWO_YEAR_DAYS",
    "MATERIAL_SCORE_DIFFERENCE",
    "STRONG_SCORE_DIFFERENCE",
    "NEAR_PERSONAL_BEST",
    "TREND_MIN_COMPETITIONS",
    "TREND_SLOPE_POINTS_PER_YEAR",
    "TREND_MIN_CORRELATION",
    "TREND_IMPROVING",
    "TREND_STABLE",
    "TREND_DECLINING",
    "TREND_UNKNOWN",
    "CONSISTENCY_MIN_COMPETITIONS",
    "CONSISTENCY_TREND_MIN_COMPETITIONS",
    "CONSISTENCY_BANDS",
    "CONSISTENCY_CHANGE_RATIO",
    "BENCHMARK_AT_ELITE_POINTS",
    "BENCHMARK_APPROACHING_POINTS",
    "BENCHMARK_NEAR_ELITE_SCORE",
    "FORM_BELOW_PEAK",
    "EMERGING_MAX_COMPETITIONS",
    "EXPOSURE_MAX_COMPETITIONS",
    "MEASURE_FOR_SINGLE_SCORE",
    "RATING_WEIGHTS",
    "RATING_RELATIVE_SPAN",
    "RATING_BANDS",
]

# ---------------------------------------------------------------------------
# Comparison windows
# ---------------------------------------------------------------------------

#: The month an archery season begins. A season runs 1 April to 31 March, so the
#: season containing 23 July 2026 is "2026-27" and the one before it is
#: "2025-26".
#:
#: Season comparison is the one a coach actually reasons in. A rolling twelve
#: months straddles two seasons and mixes a winter's training block into the
#: comparison; season-on-season puts a result beside the campaign it belongs to.
#: Both are reported, because the rolling window answers "how does this compare
#: with the last year" and the season answers "how does this campaign compare
#: with the last one", and those are different questions.
SEASON_START_MONTH: Final[int] = 4

#: The "previous 12 months" window, in days before the competition date.
ONE_YEAR_DAYS: Final[int] = 365

#: The "two year" window. On the current corpus - which starts in August 2024 -
#: this covers essentially every result the project holds, so the two-year
#: average and the career average coincide for most athletes. Both are reported
#: separately anyway, and the report says which competitions went into each,
#: because that will stop being true as the archive grows.
TWO_YEAR_DAYS: Final[int] = 730

# ---------------------------------------------------------------------------
# What counts as a meaningful difference
# ---------------------------------------------------------------------------

#: Points of qualification score below which a difference is noise rather than
#: news. A 720 round has a per-arrow resolution of 10 and a good archer's
#: round-to-round spread is comfortably into double digits, so a 3-point move
#: between two competitions says nothing worth writing down.
MATERIAL_SCORE_DIFFERENCE: Final[float] = 8.0

#: A difference at or above this is described as significant rather than merely
#: material. Set at roughly one standard deviation of a national-level archer's
#: qualification scores in this dataset.
STRONG_SCORE_DIFFERENCE: Final[float] = 20.0

#: Within this many points of the personal best counts as "close to their best".
NEAR_PERSONAL_BEST: Final[float] = 10.0

# ---------------------------------------------------------------------------
# Trend
# ---------------------------------------------------------------------------

#: Fewer results than this and no trend verdict is offered. Three points can be
#: fitted by any line at all; the slope would be an artefact of which three.
TREND_MIN_COMPETITIONS: Final[int] = 4

#: Fitted slope, in points of score per year, beyond which the record is called
#: improving or declining rather than stable.
TREND_SLOPE_POINTS_PER_YEAR: Final[float] = 10.0

#: Pearson correlation the fit must reach before the slope is believed. Without
#: it, a steep line through an unrelated cloud of scores would be reported as a
#: trend. 0.35 is deliberately permissive - archery scores are noisy and holding
#: out for 0.7 would silence every real trend in the data - so the verdict is
#: always published alongside the slope and r that produced it.
TREND_MIN_CORRELATION: Final[float] = 0.35

TREND_IMPROVING: Final[str] = "Improving"
TREND_STABLE: Final[str] = "Stable"
TREND_DECLINING: Final[str] = "Declining"
TREND_UNKNOWN: Final[str] = "Insufficient history"

# ---------------------------------------------------------------------------
# Consistency
# ---------------------------------------------------------------------------

#: A standard deviation needs at least this many scores to mean anything.
CONSISTENCY_MIN_COMPETITIONS: Final[int] = 3

#: Splitting a record in half to see whether the spread is narrowing needs
#: enough in each half to be worth comparing.
CONSISTENCY_TREND_MIN_COMPETITIONS: Final[int] = 6

#: (upper bound on standard deviation, label). Read in order; the first band the
#: value falls under wins. Bounds are in points of qualification score.
CONSISTENCY_BANDS: Final[tuple[tuple[float, str], ...]] = (
    (12.0, "Excellent"),
    (22.0, "Good"),
    (35.0, "Moderate"),
    (float("inf"), "Variable"),
)

#: How much the recent half's spread must differ from the earlier half's before
#: consistency is called improving or worsening. A ratio, so it scales with the
#: athlete rather than assuming everyone shoots to the same spread.
CONSISTENCY_CHANGE_RATIO: Final[float] = 0.75

# ---------------------------------------------------------------------------
# Benchmark proximity
# ---------------------------------------------------------------------------

#: The 50-point anchor *is* the world top-32 qualification cut, so an athlete at
#: or above it has met that standard rather than approached it. The distinction
#: matters on this squad: most VBF seniors shoot above their category's 50
#: anchor, and calling all of them "approaching international standard" would
#: both understate the achievement and fail to separate anyone from anyone.
BENCHMARK_AT_ELITE_POINTS: Final[float] = 50.0

#: The band below the anchor that counts as approaching it.
BENCHMARK_APPROACHING_POINTS: Final[float] = 45.0

#: Points of score within the 50-point benchmark anchor that also counts as
#: approaching it, for an athlete whose points sit just under the threshold.
BENCHMARK_NEAR_ELITE_SCORE: Final[float] = 15.0

#: Retained for callers that want the measure, but **no report uses it**.
#:
#: Form is the mean of the best few *prior* scores of the last twelve months
#: (the latest four before v2) and Peak the mean of the best *prior* ones
#: (four for everyone before v2, now by age category), so comparing them to each other describes
#: only what an archer did before this competition - it says nothing about the
#: result being reported, and it fired for most of the squad because any archer
#: not currently at their peak satisfies it. The comparisons that do relate these
#: measures to the competition, "vs form" and "vs peak", are reported per
#: entry instead.
FORM_BELOW_PEAK: Final[float] = 15.0

# ---------------------------------------------------------------------------
# Squad-level recommendation bands
# ---------------------------------------------------------------------------

#: At or below this many recorded competitions an athlete is treated as new to
#: the record rather than as an established performer.
EMERGING_MAX_COMPETITIONS: Final[int] = 4

#: At or below this many, the recommendation is that they need more competition
#: exposure before any rating carries weight.
EXPOSURE_MAX_COMPETITIONS: Final[int] = 3

# ---------------------------------------------------------------------------
# Benchmark measure used for a single score
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# The performance rating
# ---------------------------------------------------------------------------
#
# One number out of 100 for a single competition entry, blended from five
# components. It answers "how good was this performance", which is a different
# question from the benchmark points alone: a 660 that beats the athlete's own
# ceiling and finishes 5th is a better *performance* than the same 660 shot by
# someone who routinely shoots 680 and finished 40th.
#
# Two absolute components ask how good the result was in itself:
#
#   benchmark  the score on the world 0-100 scale for that category
#   rank       finishing position as a percentile of the field actually beaten
#
# Three relative components ask how good it was *for this athlete*:
#
#   peak       against the mean of their best rounds - their ceiling
#   form       against the mean of their best recent rounds - their current level
#   season     against last season's mean - their year-on-year progression
#
# Absolute components carry more weight than relative ones, because a report used
# for selection must not rate a modest score highly merely for being a personal
# improvement. Relative components still carry a third of the weight between
# them, because a coach needs to see who is moving.
#
# Where a component cannot be computed - a new athlete has no form, no peak
# and no last season - the remaining weights are renormalised and the report
# states which components were available. Substituting a neutral 50 for a missing
# component would quietly rate an unknown athlete as average.

#: component -> weight. Must sum to 1.0; checked at import.
RATING_WEIGHTS: Final[dict[str, float]] = {
    "benchmark": 0.35,
    "rank": 0.25,
    "peak": 0.15,
    "form": 0.15,
    "season": 0.10,
}

#: Points of qualification score, either side of a reference, that map a relative
#: component to the full 0-100 range. Matching the reference scores 50; beating it
#: by this much scores 100. Set at 30 because that is about the full spread of a
#: national-level archer's results, so the scale uses its range without saturating
#: on ordinary variation.
RATING_RELATIVE_SPAN: Final[float] = 30.0

#: Rating bands, read in order; the first whose upper bound the rating falls under
#: wins. Used for the label beside the number, never instead of it.
RATING_BANDS: Final[tuple[tuple[float, str], ...]] = (
    (35.0, "Below par"),
    (50.0, "Fair"),
    (65.0, "Solid"),
    (80.0, "Strong"),
    (float("inf"), "Outstanding"),
)


def _check_rating_weights() -> None:
    """Fail at import if the weights do not form a distribution."""
    total = sum(RATING_WEIGHTS.values())
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"RATING_WEIGHTS must sum to 1.0, got {total}")


_check_rating_weights()


#: The benchmark table holds three sets of anchors per category - Peak,
#: Consistency and Form. A single competition score is one observation, so it is
#: converted on the ``A`` (Consistency) anchors: those are the mean scores of the
#: chosen ranks, which is the like-for-like comparison for one result. Peak
#: and Form anchors are still used for the athlete's Peak and Form scores,
#: exactly as ``analysis.pipeline`` does, so the report reconciles with the
#: performance workbooks rather than quietly disagreeing with them.
MEASURE_FOR_SINGLE_SCORE: Final[str] = "A"
