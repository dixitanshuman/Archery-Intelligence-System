"""The rating is Final Points, taken from the performance pipeline itself.

`run_pipeline` gives `PerformancePipeline` exactly what
`build_performance_analysis.py` gives it, so the number on the site and the
number in the workbook are one computation, not two that agree. That includes
the pipeline's own choice of benchmark row by age category: an under-21 archer
at 70 m is scored against the world U21 anchors.
"""

from __future__ import annotations

from datetime import date

from analysis.categories import SENIOR_CATEGORY, U18, U21
from analysis.pipeline import PerformancePipeline, PipelineOutput
from analysis.profiles import ProfileIndex
from analysis.scoring import load_benchmark_rows
from analysis.sources import (CONFIRMED_ALIASES_FILE, EXCLUDED_NAMES_FILE, SOURCE_SPECS,
                              load_confirmed_aliases, load_excluded_names, read_sheet,
                              resolve_sources)
from config import Settings
from rita_reporter.history import international_rows
from webapp_publisher.categories import category_key

#: The age levels as the site names them (the same names as the champions bands).
LEVEL_LABELS = {U18: "Sub Junior", U21: "Junior", SENIOR_CATEGORY: "Senior"}

#: Ranked on a leaderboard from this many competitions in the window.
MIN_COMPETITIONS_RANKED = 3


def run_pipeline(today: date, *, before: date | None = None) -> PipelineOutput:
    """The performance workbooks' computation, without writing a workbook.

    `before` leaves out every competition from that day on, as of the same `today`:
    the ratings as they stood before it, for the movement the site shows."""
    settings = Settings.from_env()
    results_dir = settings.paths.master_excel_path.parent
    wanted = tuple(s for s in SOURCE_SPECS if s.key in ("national", "profiles", "benchmarks"))
    sources = resolve_sources((results_dir, settings.paths.project_root), wanted)
    root = settings.paths.project_root
    pipeline = PerformancePipeline(
        profiles=ProfileIndex(read_sheet(sources["profiles"])),
        benchmarks=load_benchmark_rows(read_sheet(sources["benchmarks"])),
        today=today,
        excluded_names=load_excluded_names(root / EXCLUDED_NAMES_FILE),
        confirmed_aliases=load_confirmed_aliases(root / CONFIRMED_ALIASES_FILE),
        before=before,
    )
    return pipeline.run(read_sheet(sources["national"]), international_rows())


def _r(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def ratings_from_pipeline(output: PipelineOutput) -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    for book in output.workbooks:
        distance = int(book.group.distance.rstrip("m"))
        for row in book.athletes:
            key = category_key(book.group.event, row.gender, distance)
            if key is None:
                continue
            m = row.metrics
            out[(row.aai_id, key)] = {
                "final_points": _r(m.final_points),
                "peak": {"score": _r(m.peak), "points": _r(m.peak_points)},
                "consistency": {"score": _r(m.consistency), "points": _r(m.consistency_points)},
                "form": {"score": _r(m.form), "points": _r(m.form_points)},
                # Below 1 when a measure could not be computed, so the page can
                # say how much of the model the number actually rests on.
                "coverage": round(m.coverage, 2),
                "competitions": m.competition_count,
                "provisional": m.competition_count < MIN_COMPETITIONS_RANKED,
                "benchmark": row.benchmark_label,
                # Forward only: the same scores rated as each older age level this distance has.
                "projections": [_projection(older, pm, label, dist) for older, pm, label, dist in row.projections],
            }
    return out


def _projection(category: str, m, label: str | None, distance: str | None = None) -> dict:
    """One "what if they were rated as an older level today" rating, shaped like the rating itself.

    *distance* is set when the scores are from another distance than the card's own - a 60 m
    recurve sub-junior rated as a junior from their 70 m scores - so the page can say so."""
    doc = {
        "level": LEVEL_LABELS.get(category, category),
        "final_points": _r(m.final_points),
        "peak": {"score": _r(m.peak), "points": _r(m.peak_points)},
        "consistency": {"score": _r(m.consistency), "points": _r(m.consistency_points)},
        "form": {"score": _r(m.form), "points": _r(m.form_points)},
        "coverage": round(m.coverage, 2),
        "benchmark": label,
        "competitions": m.competition_count,
    }
    if distance:
        doc["distance"] = distance
    return doc


def workings_from_pipeline(output: PipelineOutput) -> dict[tuple[str, str], list[dict]]:
    """(AAI id, category) -> every score its rating was computed over, newest first.

    Each score says which of Peak, Consistency and Form it fed, so the leaderboard can
    show the competitions behind a rating rather than only the numbers they made."""
    out: dict[tuple[str, str], list[dict]] = {}
    for book in output.workbooks:
        distance = int(book.group.distance.rstrip("m"))
        for row in book.athletes:
            key = category_key(book.group.event, row.gender, distance)
            if key is None or not row.counted:
                continue
            out[(row.aai_id, key)] = [
                {"competition": c.competition, "day": c.day.isoformat(), "level": c.level,
                 "score": _r(c.score), "peak": c.peak, "consistency": c.consistency, "form": c.form}
                for c in row.counted
            ]
    return out
