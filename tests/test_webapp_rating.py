"""The rating is read from the pipeline's own output, never recomputed."""

from __future__ import annotations

from analysis.categories import DISTANCE_GROUPS
from analysis.pipeline import AthleteRow, PipelineOutput, WorkbookData
from analysis.scoring import PerformanceMetrics
from webapp_publisher.rating import MIN_COMPETITIONS_RANKED, ratings_from_pipeline


def athlete(aai_id, gender, count, points=(88.714, 80.49, 93.81)):
    metrics = PerformanceMetrics(potential=691.0, average=678.26, form=683.25,
                                 potential_points=points[0], average_points=points[1],
                                 form_points=points[2], competition_count=count)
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
    assert dhiraj["final_points"] == 87.7
    assert dhiraj["potential"] == {"score": 691.0, "points": 88.7}
    assert dhiraj["form"] == {"score": 683.2, "points": 93.8}
    assert dhiraj["competitions"] == 23 and dhiraj["provisional"] is False
    assert dhiraj["benchmark"] == "Recurve Men(21 or above)"
    assert ratings[("AAI-9", "RW70")]["provisional"] is True
    assert MIN_COMPETITIONS_RANKED == 3
