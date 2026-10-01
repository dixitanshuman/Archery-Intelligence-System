"""The rating is read from the pipeline's own output, never recomputed."""

from __future__ import annotations

from analysis.categories import DISTANCE_GROUPS
from analysis.pipeline import AthleteRow, PipelineOutput, WorkbookData
from analysis.scoring import V2, PerformanceMetrics
from webapp_publisher.rating import MIN_COMPETITIONS_RANKED, ratings_from_pipeline


def athlete(aai_id, gender, count, points=(88.714, 70.0, 93.81)):
    metrics = PerformanceMetrics(peak=691.0, consistency=678.26, form=683.25,
                                 peak_points=points[0], consistency_points=points[1],
                                 form_points=points[2], competition_count=count, model=V2)
    return AthleteRow(aai_id=aai_id, name="X", profile=None, dob=None, age=25,
                      category="21 or above", gender=gender, state="", event="Recurve",
                      metrics=metrics, benchmark_label="Recurve Men(21 or above)",
                      scores_by_competition={})


def test_ratings_are_keyed_by_archer_and_category():
    seventy = next(g for g in DISTANCE_GROUPS if g.distance == "70m")
    output = PipelineOutput()
    output.workbooks.append(WorkbookData(seventy, [], [athlete("AAI-2416", "Male", 23),
                                                       athlete("AAI-9", "Female", 2)]))
    ratings = ratings_from_pipeline(output)
    dhiraj = ratings[("AAI-2416", "RM70")]
    # 0.35 * 88.714 + 0.25 * 70.0 + 0.40 * 93.81 = 86.07. The equal-weight mean
    # would be 84.2 and Peak alone 88.7, so this pins the v2 blend.
    assert dhiraj["final_points"] == 86.1
    assert dhiraj["peak"] == {"score": 691.0, "points": 88.7}
    assert dhiraj["form"] == {"score": 683.2, "points": 93.8}
    assert dhiraj["competitions"] == 23 and dhiraj["provisional"] is False
    assert dhiraj["benchmark"] == "Recurve Men(21 or above)"
    assert ratings[("AAI-9", "RW70")]["provisional"] is True
    assert MIN_COMPETITIONS_RANKED == 3


def _rated(*, consistency, form):
    """An archer whose consistency or form points may be absent."""
    metrics = PerformanceMetrics(peak=691.0, consistency=consistency, form=form,
                                 peak_points=88.7,
                                 consistency_points=None if consistency is None else 70.0,
                                 form_points=None if form is None else 93.8,
                                 competition_count=2, model=V2)
    return AthleteRow(aai_id="AAI-1", name="X", profile=None, dob=None, age=25,
                      category="21 or above", gender="Male", state="", event="Recurve",
                      metrics=metrics, benchmark_label="Recurve Men(21 or above)",
                      scores_by_competition={})


def _published(row):
    seventy = next(g for g in DISTANCE_GROUPS if g.distance == "70m")
    output = PipelineOutput()
    output.workbooks.append(WorkbookData(seventy, [], [row]))
    return ratings_from_pipeline(output)[("AAI-1", "RM70")]


def test_the_published_coverage_is_the_weight_of_the_measures_present():
    # Each case leaves out a different measure, so a constant, or a count of
    # measures divided by three, cannot satisfy all four: 0.75, 0.60, 0.65, 1.0.
    assert _published(_rated(consistency=None, form=683.2))["coverage"] == 0.75
    assert _published(_rated(consistency=678.3, form=None))["coverage"] == 0.6
    assert _published(_rated(consistency=None, form=None))["coverage"] == 0.35
    assert _published(_rated(consistency=678.3, form=683.2))["coverage"] == 1.0


def test_an_absent_measure_is_published_as_null_not_zero():
    published = _published(_rated(consistency=None, form=683.2))
    assert published["consistency"] == {"score": None, "points": None}
    # and the blend is renormalised over what is present, not dragged down by a zero
    assert published["final_points"] == round((0.35 * 88.7 + 0.40 * 93.8) / 0.75, 1)
