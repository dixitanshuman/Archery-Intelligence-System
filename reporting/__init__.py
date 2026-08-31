"""Phase 3 - the competition report generator.

Drop a competition PDF into ``Results/Generate Report`` and this package turns it
into a presentation-quality PDF report on the VBF squad's performance at that
competition, then archives the source document.

The package is self-contained in the same way ``benchmarks`` and ``analysis``
are: one editable rules file, a thin CLI on top, and no reach into either of the
other phases beyond their public functions. It **reuses** rather than
reimplements - the extraction engine reads the PDF, ``analysis.merge`` averages
the rounds, ``analysis.scoring`` converts scores to benchmark points and
``analysis.identity`` decides whether two spellings name the same archer - so a
number in a report is the same number the performance workbooks would give.

Module map::

    rules.py       ** EDIT HERE ** - windows, thresholds, bands, insight rules
    extraction.py  the competition PDF -> master-shaped rows
    ranking.py     finishing positions, derived from qualification scores
    squad.py       who is a VBF athlete, and asking when that is unclear
    history.py     each athlete's prior record, current competition excluded
    metrics.py     the per-athlete analysis
    insights.py    observations and coach recommendations, each with its evidence
    charts.py      inline SVG figures
    render.py      the HTML document
    document.py    HTML -> PDF via headless Chrome
    pipeline.py    wiring, and the archive step
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "1.0"
