"""Talent ID: rated archers under 21, how good for their age, and how fast they rise."""

from __future__ import annotations

from webapp_publisher.documents.talent import build_talent


def cat(key, points, best, trend=None, form=80.0, consistency=70.0):
    rating = None if points is None else {"final_points": points, "provisional": False, "benchmark": "Recurve Women(U-21)",
                                          "form": {"points": form}, "consistency": {"points": consistency}}
    return {"key": key, "label": key, "rating": rating,
            "stats": {"all": {"best_12m": {"score": best} if best is not None else None, "trend": {"per_year": trend}}}}


def doc(aai, age, cats, vbf=False):
    return {"aai_id": aai, "name": aai, "state": "Delhi", "age": age, "vbf": vbf, "categories": cats}


PEERS = [doc(f"P{i}", 16, [cat("RW70", 40.0, 600.0 + i)]) for i in range(5)]      # best 600..604 at 16


def test_a_junior_is_placed_among_archers_of_the_same_age_and_category():
    star = doc("S", 16, [cat("RW70", 82.0, 650.0, trend=14.0)], vbf=True)
    rows = build_talent([*PEERS, star])["rows"]
    s = rows[0]
    assert (s["id"], s["age_pct"], s["peers"], s["trend"], s["rise"]) == ("S", 100.0, 6, 14.0, 10.0)
    assert s["flags"] == ["world", "top_for_age", "rising"] and s["vbf"] is True
    assert [(r["age_pct"], r["age_rank"]) for r in rows if r["id"] == "P0"] == [(0.0, 6)]
    assert s["age_rank"] == 1


def test_seniors_the_unrated_and_the_ageless_are_left_out():
    rows = build_talent([doc("OLD", 21, [cat("RW70", 90.0, 690.0)]), doc("NONE", None, [cat("RW70", 90.0, 690.0)]),
                         doc("UNR", 17, [cat("RW70", None, 640.0)])])["rows"]
    assert rows == []


def test_an_impossible_age_is_named_as_a_suspect_date_of_birth_and_left_off():
    baby = {**doc("B", 4, [cat("RM70", 60.0, 640.0)]), "date_of_birth": "2022-01-29"}
    talent = build_talent([baby, doc("K", 10, [cat("CW50", 60.0, 683.0)])])
    assert [r["id"] for r in talent["rows"]] == ["K"]
    assert talent["suspect_dob"] == [{"id": "B", "name": "B", "age": 4, "dob": "2022-01-29"}]


def test_too_few_peers_gives_no_age_percentile():
    rows = build_talent([doc("A", 14, [cat("CM50", 60.0, 680.0)]), doc("B", 14, [cat("CM50", 55.0, 670.0)])])["rows"]
    assert [r["age_pct"] for r in rows] == [None, None]


def test_best_first_by_rating():
    rows = build_talent([doc("A", 15, [cat("RM60", 60.0, 640.0)]), doc("B", 19, [cat("RM70", 70.0, 650.0)])])["rows"]
    assert [r["id"] for r in rows] == ["B", "A"]
