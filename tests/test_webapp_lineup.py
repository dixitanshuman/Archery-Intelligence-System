"""The squad on the range: each event ranked, with every team-size figure published."""

from __future__ import annotations

from webapp_publisher.documents.lineup import MAX_TEAM, build_lineup


def cat(key, points, day="2026-09-12"):
    rating = None if points is None else {"final_points": points, "provisional": False, "potential": {"points": 90.0},
                                          "average": {"points": 80.0}, "form": {"points": 85.0}}
    return {"key": key, "label": f"{key} label", "rating": rating, "results": [{"day": day}],
            "stats": {"all": {"best_12m": None, "qual_arrow_avg": None, "elimination": None}}}


def doc(aai, cats, vbf=True):
    return {"aai_id": aai, "name": aai, "state": None, "age": 20, "vbf": vbf, "categories": cats}


DOCS = [doc("A", [cat("RM70", 90.0)]), doc("B", [cat("RM70", 80.0)]), doc("C", [cat("RM70", 70.0)]),
        doc("D", [cat("RM70", 60.0)]), doc("E", [cat("CW50", 75.0)]), doc("X", [cat("RM70", 99.0)], vbf=False),
        doc("U", [cat("RW70", None)])]


def test_each_event_is_ranked_with_a_team_rating_for_every_size():
    lineup = build_lineup(DOCS, [])
    rm70 = lineup["lanes"][0]
    assert (rm70["key"], rm70["distance"], [r["id"] for r in rm70["ranked"]]) == ("RM70", 70, ["A", "B", "C", "D"])
    assert rm70["team_ratings"] == [90.0, 85.0, 80.0, 75.0, 75.0, 75.0]      # beyond four, all four
    cw50 = next(l for l in lineup["lanes"] if l["key"] == "CW50")
    assert cw50["team_ratings"][2] == 75.0
    assert next(l for l in lineup["lanes"] if l["key"] == "CM50")["team_ratings"] == [None] * MAX_TEAM
    assert (lineup["team_size"], lineup["max_team"], lineup["members"], lineup["unrated"]) == (3, MAX_TEAM, 6, ["U"])


def test_the_overall_and_the_line_follow_the_team_size():
    lineup = build_lineup(DOCS, [])
    assert lineup["overall"][:4] == [82.5, 81.7, 78.8, 75.0]                # A+E, A+B+E, A+B+C+E, all five
    assert lineup["on_line"][:4] == [2, 3, 4, 5]
    assert [m["id"] for m in lineup["mains"]] == ["A", "B", "E", "C", "D"]


def test_an_archer_in_two_events_holds_a_place_in_both_and_counts_once_on_the_line():
    lineup = build_lineup([doc("J", [cat("RM60", 94.0), cat("RM70", 82.0, day="2026-09-13")])], [])
    ranked = {l["key"]: [r["id"] for r in l["ranked"]] for l in lineup["lanes"]}
    assert ranked["RM60"] == ["J"] and ranked["RM70"] == ["J"] and lineup["on_line"][0] == 1
    assert lineup["overall"][0] == 88.0
