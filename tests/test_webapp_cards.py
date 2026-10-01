"""Player cards: one per rated archer, in their main event, its metal the world level reached."""

from __future__ import annotations

from webapp_publisher.documents.cards import build_cards, tier


def cat(key, points, day, best=681.0, arrow=9.46, win=62.5):
    rating = None if points is None else {"final_points": points, "provisional": False, "peak": {"points": 91.0},
                                          "consistency": {"points": 84.0}, "form": {"points": 88.0}}
    return {"key": key, "label": key, "rating": rating, "results": [{"day": day}],
            "stats": {"all": {"best_12m": {"score": best}, "qual_arrow_avg": {"value": arrow},
                              "elimination": {"win_pct": win}}}}


def doc(aai, cats, vbf=False):
    return {"aai_id": aai, "name": aai, "state": "Delhi", "age": 19, "vbf": vbf, "categories": cats}


BOARDS = [("RM70", "all", {"ranked": [{"id": "U", "rank": 17}], "provisional": []})]


def test_a_card_is_the_main_event_most_recently_shot_among_the_rated():
    ujwal = doc("U", [cat("RM60", 89.3, "2025-05-04"), cat("RM70", 78.7, "2026-09-12"), cat("RM30", None, "2026-09-20")], vbf=True)
    card = build_cards([ujwal], BOARDS)["cards"][0]
    assert (card["category"], card["rating"], card["overall"], card["tier"], card["rank"], card["vbf"]) == (
        "RM70", 78.7, 78, "silver", 17, True)
    assert (card["peak"], card["consistency"], card["form"], card["best"], card["arrow"], card["win"]) == (
        91.0, 84.0, 88.0, 681.0, 9.46, 62.5)


def test_unrated_archers_get_no_card_and_cards_run_best_first():
    cards = build_cards([doc("A", [cat("CW50", 60.0, "2026-01-01")]), doc("B", [cat("CW50", 95.0, "2026-01-01")]),
                         doc("C", [cat("CW50", None, "2026-01-01")])], BOARDS)["cards"]
    assert [c["id"] for c in cards] == ["B", "A"]


def test_the_metal_follows_the_world_levels():
    assert [tier(p) for p in (95.0, 90.0, 89.9, 75.0, 50.0, 49.9)] == ["gold", "gold", "silver", "silver", "bronze", "iron"]


def test_a_missing_measure_is_a_missing_stat_on_the_card_not_a_zero():
    c = cat("RM70", 78.7, "2026-09-12")
    c["rating"]["consistency"] = {"score": None, "points": None}
    card = build_cards([doc("U", [c])], BOARDS)["cards"][0]
    assert card["consistency"] is None
    assert (card["peak"], card["form"]) == (91.0, 88.0)
