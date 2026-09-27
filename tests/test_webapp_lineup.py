"""The squad on the range: top three per event on the line, the rest in reserve."""

from __future__ import annotations

from webapp_publisher.documents.lineup import build_lineup


def cat(key, points, day="2026-09-12"):
    rating = None if points is None else {"final_points": points, "provisional": False, "potential": {"points": 90.0},
                                          "average": {"points": 80.0}, "form": {"points": 85.0}}
    return {"key": key, "label": f"{key} label", "rating": rating, "results": [{"day": day}],
            "stats": {"all": {"best_12m": None, "qual_arrow_avg": None, "elimination": None}}}


def doc(aai, cats, vbf=True):
    return {"aai_id": aai, "name": aai, "state": None, "age": 20, "vbf": vbf, "categories": cats}


def test_each_event_fields_its_top_three_and_the_rest_are_reserves():
    docs = [doc("A", [cat("RM70", 90.0)]), doc("B", [cat("RM70", 80.0)]), doc("C", [cat("RM70", 70.0)]),
            doc("D", [cat("RM70", 60.0)]), doc("E", [cat("CW50", 75.0)]), doc("X", [cat("RM70", 99.0)], vbf=False),
            doc("U", [cat("RW70", None)])]
    lineup = build_lineup(docs, [])
    rm70 = lineup["lanes"][0]
    assert (rm70["key"], rm70["distance"], [t["id"] for t in rm70["team"]], rm70["team_rating"], rm70["open"], rm70["depth"]) == (
        "RM70", 70, ["A", "B", "C"], 80.0, 0, 4)
    cw50 = next(l for l in lineup["lanes"] if l["key"] == "CW50")
    assert ([t["id"] for t in cw50["team"]], cw50["open"]) == (["E"], 2)
    assert next(l for l in lineup["lanes"] if l["key"] == "CM50")["team_rating"] is None
    assert [r["id"] for r in lineup["reserves"]] == ["D"] and lineup["unrated"] == ["U"]
    assert (lineup["overall"], lineup["on_line"], lineup["members"]) == (78.8, 4, 6)


def test_an_archer_in_two_events_can_be_on_both_lines():
    lineup = build_lineup([doc("J", [cat("RM60", 94.0), cat("RM70", 82.0, day="2026-09-13")])], [])
    teams = {l["key"]: [t["id"] for t in l["team"]] for l in lineup["lanes"]}
    assert teams["RM60"] == ["J"] and teams["RM70"] == ["J"] and lineup["reserves"] == [] and lineup["on_line"] == 1
