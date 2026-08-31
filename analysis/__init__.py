"""Athlete performance analysis (Phase 2 of the rating work).

Takes the qualification datasets produced by the earlier phases and the
benchmark table produced by :mod:`benchmarks`, and writes one performance
workbook per shooting distance - 70m, 60m and 50m - with a row per athlete.

Split by responsibility::

    sources.py      finding and loading the input workbooks
    records.py      the merged competition record and its identity
    merge.py        national + international -> one history per athlete
    profiles.py     player profile lookup, by AAI id then by name
    categories.py   age category, distance split, benchmark row selection
    scoring.py      Potential / Average / Form, and score -> points
    workbook.py     the output workbooks
    pipeline.py     wires the above together

The pipeline is fully automated: re-running it after the qualification data or
the benchmark file changes regenerates all three workbooks with no code change.
"""

from __future__ import annotations

from analysis.pipeline import PerformancePipeline, PipelineOutput

__all__ = ["PerformancePipeline", "PipelineOutput"]
