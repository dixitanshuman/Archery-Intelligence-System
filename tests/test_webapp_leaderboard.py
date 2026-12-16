"""The leaderboards: who is on a board, in what order, and what each column shows."""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.leaderboard import (active_filters, build_leaderboards,
                                                     leaderboard_index)
from webapp_publisher.facts import Round

TODAY = date(2026, 9, 23)
NRT = ("all", "national", "nrt")


def block(best=None, recent=None, win=None, arrow=None, gap=None, qual=9.99, h2h=None):
    # The elimination block carries a win_pct of its own, which the leaderboard must not read.
    # best_12m, recent_avg and arrow_avg_12m are still published for other pages; the board stopped
    # reading them when its columns became the rating's own scores and the two split arrow averages.
    return {"best_12m": {"score": best, "day": "2026-05-15", "competition": "C"} if best else None,
            "recent_avg": {"value": recent, "n": 4} if recent else None,
            "elimination": {"win_pct": 99.9},
            "match_record": {"matches": 12, "wins": 7, "losses": 5, "win_pct": win} if win is not None else None,
            "qual_arrow_avg": {"value": qual, "rounds": 4} if qual is not None else None,
            "h2h_arrow_avg": {"value": h2h, "arrows": 60} if h2h is not None else None,
            "arrow_avg_12m": {"value": arrow, "arrows": 300} if arrow else None,
            "gap": {"leader": gap, "top8": 1.0, "led": 1, "n": 3} if gap is not None else None}


def doc(aai, name, points, comps, *, key="RM70", filters=NRT, state="Delhi", age=25, parts=None, **blk):
    return {"aai_id": aai, "name": name, "state": state, "age": age, "vbf": aai == "A",
            "provisional_id": False, "medals": {"gold": 1, "silver": 0, "bronze": 2},
            "categories": [{"key": key, "filters": list(filters),
                            "rating": ({"final_points": points, "competitions": comps, "provisional": comps < 3,
                                        **(parts or {})}
                                       if points is not None else None),
                            "stats": {v: block(**blk) for v in filters}}]}


PARTS = {"peak": {"score": 691.0, "points": 88.7}, "consistency": {"score": 678.3, "points": 80.5},
         "form": {"score": 683.2, "points": 93.8}}
DOCS = [doc("A", "Asha", 80.0, 5, best=680.0, recent=675.5, win=60.0, arrow=9.38, gap=-4.0, h2h=9.62, parts=PARTS),
        doc("B", "Bala", 85.0, 4), doc("C", "Chitra", 80.0, 3, state="Goa", age=17),
        doc("D", "Dev", 90.0, 2, age=None)]
ACTIVE = {(x, "RM70", v) for x in "ABCD" for v in NRT}


def boards(docs=DOCS, active=ACTIVE):
    return {(k, v): d for k, v, d in build_leaderboards(docs, active)}


def test_ranked_by_rating_ties_share_a_rank_and_provisional_sits_apart():
    b = boards()[("RM70", "all")]
    assert [(r["id"], r["rank"]) for r in b["ranked"]] == [("B", 1), ("A", 2), ("C", 2)]
    assert [(r["id"], r["rank"], r["provisional"]) for r in b["provisional"]] == [("D", None, True)]
    assert b["label"] == "Recurve Men · 70 m" and b["filter"] == "all" and b["states"] == ["Delhi", "Goa"]


def test_a_row_carries_the_archers_numbers_for_that_filter():
    [asha] = [r for r in boards()[("RM70", "nrt")]["ranked"] if r["id"] == "A"]
    assert asha == {"id": "A", "name": "Asha", "state": "Delhi", "age": 25, "vbf": True, "prov_id": False,
                    "rating": 80.0, "competitions": 5, "provisional": False, "rank": 2,
                    "peak": 88.7, "consistency": 80.5, "form": 93.8,
                    "peak_score": 691.0, "consistency_score": 678.3, "form_score": 683.2,
                    "change": None,
                    "medals": {"gold": 1, "silver": 0, "bronze": 2},
                    "win_pct": 60.0, "h2h_arrow_avg": 9.62, "qual_arrow_avg": 9.99, "gap": -4.0}


def test_the_board_reads_the_two_split_arrow_averages_and_not_the_combined_one():
    """arrow_avg_12m mixes qualification into the head-to-head figure, which is why the board now
    reads h2h_arrow_avg and qual_arrow_avg instead. 9.38 must appear nowhere."""
    [asha] = [r for r in boards()[("RM70", "nrt")]["ranked"] if r["id"] == "A"]
    assert (asha["h2h_arrow_avg"], asha["qual_arrow_avg"]) == (9.62, 9.99)
    assert 9.38 not in asha.values()


def test_a_recurve_archer_with_no_match_arrows_has_no_h2h_figure():
    """Recurve elimination is set play, so most recurve archers have nothing here. The row carries
    None rather than a zero, and the board hides the column on recurve boards."""
    b = boards([doc("A", "Asha", 80.0, 5, qual=9.5, h2h=None, parts=PARTS), doc("B", "Bala", 85.0, 4)],
               {(x, "RM70", v) for x in "AB" for v in NRT})[("RM70", "all")]
    [asha] = [r for r in b["ranked"] if r["id"] == "A"]
    assert asha["h2h_arrow_avg"] is None and asha["qual_arrow_avg"] == 9.5


def test_a_part_the_rating_could_not_compute_is_none_never_zero():
    parts = {"peak": {"score": 691.0, "points": 88.7}, "consistency": {"score": None, "points": None},
             "form": {"score": 0.0, "points": 0.0}}
    b = boards([doc("A", "Asha", 80.0, 5, parts=parts), doc("B", "Bala", 85.0, 4)],
               {(x, "RM70", v) for x in "AB" for v in NRT})[("RM70", "all")]
    [asha] = [r for r in b["ranked"] if r["id"] == "A"]
    [bala] = [r for r in b["ranked"] if r["id"] == "B"]
    assert (asha["peak"], asha["consistency"], asha["form"]) == (88.7, None, 0.0)     # a computed 0 stays 0
    assert (bala["peak"], bala["consistency"], bala["form"]) == (None, None, None)    # a rating without the parts


def test_a_filter_board_holds_only_archers_active_in_it():
    active = ACTIVE - {("A", "RM70", "nrt")}
    b = boards(active=active)
    assert "A" not in {r["id"] for r in b[("RM70", "nrt")]["ranked"]}
    assert "A" in {r["id"] for r in b[("RM70", "all")]["ranked"]}


def test_unrated_archers_and_other_categories_have_no_board():
    b = boards([doc("E", "Esha", None, 0), doc("F", "Farah", 70.0, 4, key="RM30")],
               {("E", "RM70", "all"), ("F", "RM30", "all")})
    assert b == {}


def test_the_index_lists_each_category_with_its_filters_and_counts():
    assert leaderboard_index(build_leaderboards(DOCS, ACTIVE)) == {"categories": [
        {"key": "RM70", "label": "Recurve Men · 70 m", "filters": ["all", "national", "nrt"],
         "ranked": 3, "provisional": 1}]}


def test_active_means_a_counted_result_in_the_rating_window():
    def r(day, score=680.0, **kw):
        return Round(aai_id="A", archive="national", event_id=f"n:{day}", competition_id=f"n:{day}",
                     competition="C", day=date.fromisoformat(day), category="RM70", filters=NRT,
                     score=score, rounds=1, rank=None, **kw)
    assert active_filters([r("2026-01-10")], today=TODAY) == {("A", "RM70", v) for v in NRT}
    assert active_filters([r("2024-01-10")], today=TODAY) == set()
    assert active_filters([r("2026-01-10", 350.0, below_floor=True)], today=TODAY) == set()
