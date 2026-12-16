"""Movement: each rating's +/-/= across the latest competition."""

from __future__ import annotations

from datetime import date

import pytest

from analysis.merge import MergeResult
from analysis.pipeline import PipelineOutput
from analysis.records import Competition, CompetitionKey
from webapp_publisher.movement import ReferenceNotFound, attach, change, reference_competition


def comp(name, day, level="Senior", source="National"):
    return Competition(CompetitionKey(name.lower(), day, level), name, source)


def output(*comps):
    out = PipelineOutput()
    out.merge = MergeResult(competitions={c.key: c for c in comps})
    return out


NATS = comp("Senior Nationals", date(2026, 11, 11))
NRT_SR = comp("4th NTPC National Ranking Archery Tournament", date(2026, 11, 22))
NRT_JR = comp("4th NTPC National Ranking Archery Tournament", date(2026, 11, 21), level="Junior")
WORLD = comp("World Cup Final", date(2026, 12, 1), source="International")


def test_the_reference_is_the_latest_national_competition_from_its_first_day():
    ref = reference_competition(output(NATS, NRT_SR, NRT_JR, WORLD))
    assert ref.display_name.startswith("4th NTPC") and ref.day == date(2026, 11, 21)


def test_a_named_reference_wins_and_an_unknown_name_is_refused():
    assert reference_competition(output(NATS, NRT_SR), "senior nat") == NATS
    with pytest.raises(ReferenceNotFound):
        reference_competition(output(NATS), "5th NRT")
    assert reference_competition(output(WORLD)) is None


def rating(fp, peak=(690.0, 88.0), cons=(670.0, 70.0), form=(680.0, 90.0)):
    return {"final_points": fp, "peak": {"score": peak[0], "points": peak[1]},
            "consistency": {"score": cons[0], "points": cons[1]},
            "form": {"score": form[0], "points": form[1]}}


def test_each_number_moves_by_its_own_difference_and_none_where_one_side_is_missing():
    now = rating(84.3, peak=(692.5, 89.1), cons=(None, None))
    c = change(now, rating(83.0))
    assert c["final_points"] == 1.3
    assert c["peak"] == {"score": 2.5, "points": 1.1}
    assert c["consistency"] == {"score": None, "points": None}
    assert c["form"] == {"score": 0.0, "points": 0.0}


def test_a_rating_the_competition_created_is_new_and_attach_counts_movers():
    ratings = {("A", "RM70"): rating(80.0), ("B", "RM70"): rating(81.0), ("C", "RM70"): rating(70.0)}
    previous = {("A", "RM70"): rating(80.0), ("B", "RM70"): rating(79.4)}
    assert attach(ratings, previous) == 2
    assert ratings[("A", "RM70")]["change"]["final_points"] == 0.0
    assert ratings[("B", "RM70")]["change"]["final_points"] == 1.6
    assert ratings[("C", "RM70")]["change"] is None
    assert change(rating(80.0), {"final_points": None}) is None
