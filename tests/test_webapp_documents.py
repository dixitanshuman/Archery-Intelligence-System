"""The archer document: the shape the site reads, built from facts."""

from __future__ import annotations

from datetime import date

from webapp_publisher.context import Person, world_lines
from webapp_publisher.documents.archer import build_archer_document
from webapp_publisher.documents.search import build_search_index
from webapp_publisher.facts import Match, Round
from webapp_publisher.standing import build_standings

TODAY = date(2026, 9, 23)
ANCHORS = [
    {"label": "Recurve Men(21 or above)", "category_code": "RM", "anchor": a, "score": s}
    for a, s in [(100, 689.2), (90, 682.9), (75, 675.6), (50, 661.45)]
] + [{"label": "Compound Men(21 or above)", "category_code": "CM", "anchor": 100, "score": 711.0}]


def rnd(day, score, category="RM70", filters=("all", "national", "nrt"), **kw):
    return Round(aai_id="AAI-2416", archive="national", event_id=f"n:{day}{category}",
                 competition_id=f"n:{day}", competition=f"Comp {day}", day=date.fromisoformat(day),
                 category=category, filters=filters, score=score, rounds=1, rank=1, **kw)


PERSON = Person(aai_id="AAI-2416", name="Bommadevara Dhiraj", state="Delhi", gender="Male",
                date_of_birth=date(2001, 9, 3), provisional=False)
RATING = {"final_points": 87.7, "peak": {"score": 691.0, "points": 88.7},
          "consistency": {"score": 678.3, "points": 80.5}, "form": {"score": 683.2, "points": 93.8},
          "competitions": 23, "provisional": False, "benchmark": "Recurve Men(21 or above)"}


def build(**kw):
    args = dict(rounds=[rnd("2026-05-15", 682.0, medal="Gold"), rnd("2026-01-25", 688.0),
                        rnd("2025-03-01", 700.0, category="CM50")],
                matches=[], rr=[], ratings={("AAI-2416", "RM70"): RATING},
                world_rank={"category": "RM", "rank": 4, "points": 261.75, "issued_on": "2026-09-14"},
                lines=world_lines(ANCHORS), medals={"gold": 8, "silver": 1, "bronze": 0},
                vbf=False, today=TODAY)
    args.update(kw)
    return build_archer_document(PERSON, **args)


def test_header():
    doc = build()
    assert doc["aai_id"] == "AAI-2416" and doc["name"] == "Bommadevara Dhiraj"
    assert doc["age"] == 25 and doc["age_category"] == "Senior"
    assert doc["date_of_birth"] == "2001-09-03" and doc["last_competed"] == "2026-05-15"
    assert doc["medals"] == {"gold": 8, "silver": 1, "bronze": 0}
    assert doc["world_rank"]["rank"] == 4 and doc["vbf"] is False and doc["provisional_id"] is False


def test_the_card_shows_the_true_age_beside_the_calendar_year_category():
    # Born 15 Nov 2005, TODAY is 23 Sep 2026: still 20, yet Senior since 1 January.
    person = Person(aai_id="AAI-1", name="Late Birthday", state="Delhi", gender="Male",
                    date_of_birth=date(2005, 11, 15), provisional=False)
    doc = build_archer_document(
        person, [], [], [], ratings={}, world_rank=None, lines=world_lines([]),
        medals={"gold": 0, "silver": 0, "bronze": 0}, vbf=False, today=TODAY)
    assert doc["age"] == 20 and doc["age_category"] == "Senior"


def test_rated_category_first_with_its_world_lines():
    doc = build()
    assert [c["key"] for c in doc["categories"]] == ["RM70", "CM50"]
    rm = doc["categories"][0]
    assert rm["label"] == "Recurve Men · 70 m" and rm["rating"]["final_points"] == 87.7
    assert rm["world_lines"][0] == {"label": "World #1", "score": 689.2}
    assert [l["label"] for l in rm["world_lines"]] == ["World #1", "#3", "#8", "#32"]
    cm = doc["categories"][1]
    assert cm["rating"] is None and cm["world_lines"] == [{"label": "World #1", "score": 711.0}]


def test_filters_stats_and_results_newest_first():
    rm = build()["categories"][0]
    assert rm["filters"] == ["all", "national", "nrt"]
    assert set(rm["stats"]) == {"all", "national", "nrt"}
    assert rm["stats"]["all"]["best_all"]["score"] == 688.0
    assert [r["day"] for r in rm["results"]] == ["2026-05-15", "2026-01-25"]
    first = rm["results"][0]
    assert first["medal"] == "Gold" and first["filters"] == ["all", "national", "nrt"]
    assert set(first) == {"day", "competition", "competition_id", "archive", "age", "filters", "score",
                          "rounds", "rank", "rank_calculated", "finish", "medal", "source", "page",
                          "single_distance", "first_distance", "below_floor", "gap_leader", "gap_top8",
                          "best_other", "top8_mean", "day_index", "day_band", "vs_usual"}
    assert (first["day_index"], first["day_band"], first["vs_usual"]) == (None, None, None)   # no conditions passed


def test_a_matches_only_category_still_gets_a_tab():
    m = Match("AAI-2416", "national", "n:1", TODAY, "RW70", ("all", "national", "final_nrt"),
              "QF", True, False, False, None, None)
    doc = build(rounds=[], matches=[m], ratings={})
    assert [c["key"] for c in doc["categories"]] == ["RW70"]
    assert doc["categories"][0]["stats"]["final_nrt"]["elimination"]["wins"] == 1


def test_the_bow_style_reaches_the_arrow_average_so_only_compound_counts_elimination():
    def shootout(category):
        return Match("AAI-2416", "national", "n:1", date(2026, 6, 1), category, ("all", "national", "nrt"),
                     "R16", True, False, False, 147.0, 15)
    doc = build(rounds=[rnd("2026-05-15", 648.0), rnd("2026-05-15", 648.0, category="CM50")],
                matches=[shootout("RM70"), shootout("CM50")], ratings={})
    by_key = {c["key"]: c["stats"]["all"]["arrow_avg_12m"] for c in doc["categories"]}
    assert (by_key["RM70"]["arrows"], by_key["RM70"]["elimination_included"]) == (72, False)
    assert (by_key["CM50"]["arrows"], by_key["CM50"]["elimination_included"]) == (87, True)


def test_no_birth_date_means_no_age():
    doc = build_archer_document(
        Person("PROV-0001", "Chirag", None, "Male", None, True),
        [], [], [], ratings={}, world_rank=None, lines=world_lines([]),
        medals={"gold": 0, "silver": 0, "bronze": 0}, vbf=False, today=TODAY)
    assert doc["age"] is None and doc["age_category"] is None and doc["provisional_id"] is True


def test_search_index():
    doc = build(vbf=True)
    index = build_search_index([doc])
    assert index == {"archers": [{"id": "AAI-2416", "name": "Bommadevara Dhiraj", "state": "Delhi",
                                  "cats": ["RM70", "CM50"], "vbf": True, "prov": False}]}


def test_every_category_lists_its_matches_newest_first_and_a_standing_per_filter():
    early = Match("AAI-2416", "national", "n:1", date(2026, 1, 25), "RM70", ("all", "national", "nrt"),
                  "R16", True, False, False, None, None, competition="NRT 2", opponent="Arjun",
                  opponent_id="AAI-9", score_for=6, score_against=4, sets=True)
    late = Match("AAI-2416", "national", "n:2", date(2026, 5, 15), "RM70", ("all", "national", "nrt"),
                 "Final", True, False, False, None, None, competition="Trial", opponent="Tarun",
                 opponent_id="AAI-7", score_for=6, score_against=5, sets=True)
    rounds = [rnd("2026-05-15", 682.0), rnd("2026-01-25", 688.0)]
    doc = build(rounds=rounds, matches=[early, late], standings=build_standings(rounds))
    rm = doc["categories"][0]
    assert [m["competition"] for m in rm["matches"]] == ["Trial", "NRT 2"]
    assert set(rm["matches"][0]) == {"day", "competition", "competition_id", "archive", "filters", "round",
                                     "opponent", "opponent_id", "opponent_noc", "score_for", "score_against",
                                     "sets", "won", "shoot_off", "walkover"}
    assert rm["stats"]["nrt"]["standing"]["seasons"][0]["rank"] == 1
    assert build()["categories"][0]["stats"]["all"]["standing"] is None


def test_head_to_head_counts_each_opponent_by_archive_without_walkovers():
    def bout(opp, won, archive="national", walkover=False):
        return Match("AAI-2416", archive, "n:1", date(2026, 1, 25), "RM70", ("all", archive),
                     "R16", won, False, walkover, None, None, competition="C",
                     opponent=opp or "Unknown", opponent_id=opp, score_for=6, score_against=4, sets=True)
    matches = [bout("AAI-9", True), bout("AAI-9", False), bout("AAI-9", True, "international"),
               bout("AAI-9", True, walkover=True), bout("AAI-7", False), bout(None, True)]
    doc = build(rounds=[rnd("2026-05-15", 682.0)], matches=matches)
    rm = doc["categories"][0]
    assert rm["h2h"] == {"AAI-9": {"national": [1, 1], "international": [1, 0], "total": [2, 1]},
                         "AAI-7": {"national": [0, 1], "international": [0, 0], "total": [0, 1]}}
