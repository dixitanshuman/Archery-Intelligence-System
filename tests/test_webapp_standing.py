"""Where an archer stands in a season's national field."""

from __future__ import annotations

from datetime import date

from webapp_publisher.facts import Round
from webapp_publisher.standing import build_standings, season_of, standing

NRT = ("all", "national", "nrt")


def nat(aai, day, score, *, filters=NRT, archive="national", **kw):
    kind = "n" if archive == "national" else "w"
    return Round(aai_id=aai, archive=archive, event_id=f"{kind}:{aai}{day}", competition_id=f"{kind}:{day}",
                 competition="C", day=date.fromisoformat(day), category="RM70", filters=filters,
                 score=score, rounds=1, rank=None, **kw)


def test_the_season_runs_april_to_march():
    assert season_of(date(2025, 7, 23)) == "2025-26"
    assert season_of(date(2026, 3, 31)) == "2025-26"
    assert season_of(date(2026, 4, 1)) == "2026-27"


ROUNDS = [nat("A", "2025-06-01", 680.0), nat("A", "2025-09-01", 690.0), nat("B", "2025-07-01", 685.0),
          nat("C", "2025-08-01", 700.0), nat("D", "2025-10-01", 640.0),
          nat("A", "2024-06-01", 670.0), nat("B", "2024-07-01", 675.0),
          nat("A", "2025-11-01", 710.0, archive="international", filters=("all", "international")),
          nat("E", "2025-11-01", 350.0, below_floor=True)]


def test_a_season_best_is_ranked_in_its_field_newest_season_first():
    block = standing(build_standings(ROUNDS), "A", "RM70", "nrt")
    assert block["seasons"] == [{"season": "2025-26", "best": 690.0, "rank": 2, "of": 4},
                                {"season": "2024-25", "best": 670.0, "rank": 2, "of": 2}]
    assert block["bins"] == [{"lo": 640, "n": 1}, {"lo": 650, "n": 0}, {"lo": 660, "n": 0},
                             {"lo": 670, "n": 0}, {"lo": 680, "n": 1}, {"lo": 690, "n": 1},
                             {"lo": 700, "n": 1}]
    assert block["bin"] == 10 and block["mine"] == 690


def test_international_and_below_floor_results_are_not_in_the_field():
    s = build_standings(ROUNDS)
    assert standing(s, "A", "RM70", "all")["seasons"][0] == {"season": "2025-26", "best": 690.0, "rank": 2, "of": 4}
    assert standing(s, "E", "RM70", "nrt") is None
    assert standing(s, "A", "RM70", "trial") is None
