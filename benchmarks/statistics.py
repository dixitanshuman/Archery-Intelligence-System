"""Peak, Consistency and Form, per category and per rank.

Three numbers are computed from the scores collected at one finishing position
in one category:

``Peak (P)``
    the mean of the best :data:`~benchmarks.rules.BEST_N` scores - what the
    position is worth when the field is at its strongest.
``Consistency (A)``
    the mean of every collected score.
``Form (F)``
    the mean of the most recent :data:`~benchmarks.rules.LATEST_N` scores by
    competition date - what the position is worth now.

**These definitions did not change when the athletes' did on 2026-09-29**, and
that is the operator's decision, not an oversight: a benchmark is the standard a
rank is worth, and it should not move because the other side of the comparison
was redefined. The cost is recorded in the design spec - the athletes' Form is
now the *best* of a window while this is still the *latest* of a sample, so Form
points run about six points of score high.

Where a sample is smaller than the window, the mean is taken over what exists
and :attr:`Benchmark.short_sample` records it. Padding a short sample or
dropping the category outright would both be worse: the first invents data, the
second loses a real category from the output.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import fmean
from typing import Iterable, Sequence

from benchmarks.extraction import ScoreRecord
from benchmarks.rules import BEST_N, LATEST_N, RANK_ANCHORS, RANKS
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["Benchmark", "CategoryBenchmarks", "compute_benchmarks", "MEASURES"]

#: Measure code -> the workbook's column prefix and a readable name.
MEASURES: tuple[tuple[str, str], ...] = (
    ("P", "Peak"),
    ("A", "Consistency"),
    ("F", "Form"),
)


def _rounded(values: Iterable[float]) -> float:
    """Mean of *values*, to two decimals."""
    return round(fmean(values), 2)


@dataclass(frozen=True, slots=True)
class Benchmark:
    """The three measures for one category at one finishing position."""

    category_code: str
    rank: int
    anchor: int
    peak: float | None
    consistency: float | None
    form: float | None
    sample_size: int
    #: Scores behind the numbers, newest competition first.
    scores: tuple[int, ...] = ()
    #: True when fewer scores were available than the Peak/Form window
    #: wants, so those two measures were taken over a smaller sample.
    short_sample: bool = False

    def value(self, measure: str) -> float | None:
        return {"P": self.peak, "A": self.consistency, "F": self.form}[measure]


@dataclass(frozen=True, slots=True)
class CategoryBenchmarks:
    """Every finishing position's benchmarks for one category."""

    category_code: str
    by_rank: dict[int, Benchmark]

    def value(self, measure: str, rank: int) -> float | None:
        benchmark = self.by_rank.get(rank)
        return benchmark.value(measure) if benchmark else None


def _benchmark_for(category_code: str, rank: int, records: Sequence[ScoreRecord]) -> Benchmark:
    """Reduce one rank's collected scores to Peak, Consistency and Form."""
    anchor = RANK_ANCHORS[rank]
    if not records:
        logger.warning("No scores collected for %s rank %d", category_code, rank)
        return Benchmark(category_code, rank, anchor, None, None, None, 0)

    # Newest first. The competition id breaks ties between competitions that
    # start on the same day, so the ordering is deterministic across runs.
    by_date = sorted(records, key=lambda r: (r.competition_date, r.competition_id), reverse=True)
    scores = [r.qualification_score for r in by_date]

    best = sorted(scores, reverse=True)[:BEST_N]
    latest = scores[:LATEST_N]
    short = len(scores) < max(BEST_N, LATEST_N)

    if short:
        logger.info(
            "%s rank %d has only %d score(s); Peak and Form use all of them",
            category_code,
            rank,
            len(scores),
        )

    return Benchmark(
        category_code=category_code,
        rank=rank,
        anchor=anchor,
        peak=_rounded(best),
        consistency=_rounded(scores),
        form=_rounded(latest),
        sample_size=len(scores),
        scores=tuple(scores),
        short_sample=short,
    )


def compute_benchmarks(records: Iterable[ScoreRecord]) -> dict[str, CategoryBenchmarks]:
    """Benchmarks for every category present in *records*.

    Grouping is by category and rank only. Which competitions contributed was
    already decided during collection, so every record reaching here counts.
    """
    grouped: dict[tuple[str, int], list[ScoreRecord]] = {}
    for record in records:
        grouped.setdefault((record.category_code, record.rank), []).append(record)

    categories = sorted({code for code, _ in grouped})
    return {
        code: CategoryBenchmarks(
            code,
            {rank: _benchmark_for(code, rank, grouped.get((code, rank), [])) for rank in RANKS},
        )
        for code in categories
    }
