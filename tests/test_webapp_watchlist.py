"""The squad watch-list: dips, absences, personal bests, levels within reach, runs of form."""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.watchlist import build_watchlist

TODAY = date(2026, 9, 27)


def cat(key, points, form, consistency, best=None, comps=5):
    rating = None if points is None else {"final_points": points, "form": {"points": form}, "consistency": {"points": consistency}}
    return {"key": key, "label": key, "rating": rating, "stats": {"all": {"best_all": best, "competitions": comps}}}


def doc(aai, cats, last="2026-09-12", vbf=True):
    return {"aai_id": aai, "name": aai, "vbf": vbf, "last_competed": last, "categories": cats}


def test_dips_and_absences_need_attention():
    w = build_watchlist([doc("DIP", [cat("RM70", 70.0, 60.0, 68.0)]),
                         doc("AWAY", [cat("RW70", 60.0, 60.0, 60.0)], last="2026-05-01")], TODAY)
    assert [(a["kind"], a["id"]) for a in w["attention"]] == [("dipping", "DIP"), ("inactive", "AWAY")]
    assert w["attention"][0]["rise"] == -8.0 and w["attention"][1]["days"] == 149


def test_personal_bests_levels_within_reach_and_form_are_good_news():
    w = build_watchlist([
        doc("PB", [cat("CW50", 60.0, 60.0, 60.0, best={"score": 699.0, "day": "2026-09-12", "competition": "3rd NTPC"})]),
        doc("NEAR", [cat("RM70", 73.4, 70.0, 70.0)]),
        doc("HOT", [cat("RW60", 40.0, 50.0, 42.0)]),
    ], TODAY)
    assert [(g["kind"], g["id"]) for g in w["good"]] == [("pb", "PB"), ("near_level", "NEAR"), ("in_form", "HOT")]
    near = w["good"][1]
    assert (near["level"], near["level_label"], near["short"]) == (75.0, "world #8", 1.6)


def test_what_is_not_news():
    w = build_watchlist([
        doc("OLDPB", [cat("CW50", 60.0, 60.0, 60.0, best={"score": 699.0, "day": "2026-05-01", "competition": "X"})]),
        doc("FIRST", [cat("CW50", 60.0, 60.0, 60.0, best={"score": 650.0, "day": "2026-09-12", "competition": "X"}, comps=1)]),
        doc("NOTSQUAD", [cat("RM70", 70.0, 50.0, 68.0)], vbf=False),
        doc("OTHEREVENT", [cat("RM30", 70.0, 50.0, 68.0)]),
    ], TODAY)
    assert w["attention"] == [] and w["good"] == []
