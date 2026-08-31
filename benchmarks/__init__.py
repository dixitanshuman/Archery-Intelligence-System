"""Benchmark generation from World Archery qualification results.

Phase 1 of the athlete rating work: collect qualification scores from the
world's highest-level competitions and reduce them to a small table of
benchmark scores that Phase 2 grades Indian archers against.

The module is deliberately split by responsibility::

    rules.py        what to collect - tags, counts, categories, anchors
    rounds.py       is this qualification a standard 720 round?
    discovery.py    which competitions satisfy the rules
    extraction.py   qualification standings -> the four wanted ranks
    statistics.py   Potential / Average / Form
    workbook.py     the two output workbooks
    pipeline.py     wires the above together

Nothing here hard-codes a benchmark value. Every number in the output workbook
is derived from the collected scores, so adding a competition and re-running
regenerates the file.
"""

from __future__ import annotations

from benchmarks.pipeline import BenchmarkPipeline, PipelineResult

__all__ = ["BenchmarkPipeline", "PipelineResult"]
