"""Rating an athlete as an older age level: forward only, with that level's rules and benchmarks."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from analysis.categories import DISTANCE_GROUPS, SENIOR_CATEGORY, U18, U21, benchmark_label
from analysis.pipeline import PerformancePipeline
from analysis.profiles import ProfileIndex
from analysis.records import AthleteScore, CompetitionKey
from analysis.scoring import V2, BenchmarkRow, compute_metrics, score_to_points
from webapp_publisher.rating import _projection

TODAY = date(2026, 12, 30)
GROUP = {g.distance: g for g in DISTANCE_GROUPS}


def _rows(event, gender, category, shift):
    label = benchmark_label(event, gender, category)
    anchors = {50.0: 640.0 + shift, 75.0: 665.0 + shift, 90.0: 680.0 + shift}
    return {f"{label}|{code}": BenchmarkRow.from_mapping(f"{label}|{code}", anchors) for code in "PAF"}


def _pipeline(benchmarks):
    return PerformancePipeline(profiles=ProfileIndex([]), benchmarks=benchmarks, today=TODAY)


def _scores(values, distance="70m", event="Recurve"):
    return [AthleteScore(aai_id="A", name="Asha", gender="Male", distance=distance, event=event, level="Junior",
                         competition=CompetitionKey(f"c{i}", TODAY - timedelta(days=20 * i + 1), "Junior"),
                         score=v, rounds=1)
            for i, v in enumerate(values)]


SCORES = [668.0, 660.0, 671.0, 655.0, 664.0, 659.0, 670.0, 650.0, 666.0, 662.0]


def test_a_recurve_junior_at_70m_is_projected_as_a_senior_only():
    bench = {**_rows("Recurve", "Male", U21, 0), **_rows("Recurve", "Male", SENIOR_CATEGORY, 8)}
    [(level, metrics, label, _)] = _pipeline(bench)._projections(_scores(SCORES), U21, GROUP["70m"], "Male")
    assert level == SENIOR_CATEGORY and label == "Recurve Men(21 or above)"
    # The senior rule and the senior benchmark, not the junior's.
    days = [TODAY - timedelta(days=20 * i + 1) for i in range(len(SCORES))]
    expected = compute_metrics(SCORES, days_newest_first=days, category=SENIOR_CATEGORY, today=TODAY, model=metrics.model)
    assert metrics.peak == pytest.approx(expected.peak)
    senior_peak = bench["Recurve Men(21 or above)|P"]
    assert metrics.peak_points == pytest.approx(score_to_points(expected.peak, senior_peak))


def test_a_senior_has_nothing_forward():
    bench = _rows("Recurve", "Male", SENIOR_CATEGORY, 8)
    assert _pipeline(bench)._projections(_scores(SCORES), SENIOR_CATEGORY, GROUP["70m"], "Male") == ()


def test_a_recurve_sub_junior_is_rated_as_junior_and_senior_from_their_70m_scores():
    bench = {**_rows("Recurve", "Male", U21, 0), **_rows("Recurve", "Male", SENIOR_CATEGORY, 8)}
    out = _pipeline(bench)._projections(_scores(SCORES, "60m"), U18, GROUP["60m"], "Male",
                                        elsewhere=_scores(SCORES[:5], "70m"))
    assert [(level, dist) for level, _, _, dist in out] == [(U21, "70m"), (SENIOR_CATEGORY, "70m")]
    junior, senior = out[0][1], out[1][1]
    assert junior.final_points is not None and senior.final_points is not None
    assert senior.final_points < junior.final_points   # the senior benchmark is higher
    assert junior.competition_count == 5               # 70 m scores only, never the 60 m ones


def test_a_recurve_sub_junior_with_no_70m_score_is_offered_but_has_no_points():
    bench = {**_rows("Recurve", "Male", U21, 0), **_rows("Recurve", "Male", SENIOR_CATEGORY, 8)}
    out = _pipeline(bench)._projections(_scores(SCORES, "60m"), U18, GROUP["60m"], "Male")
    assert [level for level, *_ in out] == [U21, SENIOR_CATEGORY]
    assert all(m.final_points is None and m.competition_count == 0 for _, m, *_ in out)


def test_the_published_cross_distance_projection_names_its_distance():
    bench = {**_rows("Recurve", "Male", U21, 0)}
    [(level, metrics, label, dist), _] = _pipeline(bench)._projections(
        _scores(SCORES, "60m"), U18, GROUP["60m"], "Male", elsewhere=_scores(SCORES, "70m"))
    doc = _projection(level, metrics, label, dist)
    assert doc["level"] == "Junior" and doc["distance"] == "70m" and doc["competitions"] == len(SCORES)


def test_a_compound_sub_junior_is_projected_as_junior_then_senior():
    bench = {**_rows("Compound", "Female", U21, 0), **_rows("Compound", "Female", SENIOR_CATEGORY, 5)}
    out = _pipeline(bench)._projections(_scores(SCORES, "50m", "Compound"), U18, GROUP["50m"], "Female")
    assert [level for level, *_ in out] == [U21, SENIOR_CATEGORY]
    assert all(m.final_points is not None for _, m, *_ in out)


def test_a_level_without_a_benchmark_row_still_has_scores_but_no_points():
    out = _pipeline({})._projections(_scores(SCORES), U21, GROUP["70m"], "Male")
    [(level, metrics, label, _)] = out
    assert label is None and metrics.peak is not None and metrics.final_points is None


def test_no_category_or_no_gender_projects_nothing():
    assert _pipeline({})._projections(_scores(SCORES), None, GROUP["70m"], "Male") == ()
    assert _pipeline({})._projections(_scores(SCORES), U21, GROUP["70m"], "") == ()


def test_the_published_projection_names_the_level_as_the_site_does():
    bench = {**_rows("Recurve", "Male", SENIOR_CATEGORY, 8)}
    [(level, metrics, label, _)] = _pipeline(bench)._projections(_scores(SCORES), U21, GROUP["70m"], "Male")
    doc = _projection(level, metrics, label)
    assert doc["level"] == "Senior" and doc["benchmark"] == label
    assert set(doc) == {"level", "final_points", "peak", "consistency", "form", "coverage", "benchmark", "competitions"}
    assert doc["peak"]["score"] == round(metrics.peak, 1)
