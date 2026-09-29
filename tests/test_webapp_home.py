"""Home: the latest podiums, the top rated per category, and the biggest risers."""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.home import build_home

LATEST = {"competition_id": 43, "name": "3rd NTPC National Ranking Archery Tournament",
          "comp_date": date(2026, 9, 12), "competition_type": "NRT"}


def pod(bow, gender, level, distance, medal, aai, name):
    return {"bow": bow, "gender": gender, "age_level": level, "distance_m": distance, "medal": medal,
            "aai_id": aai, "display_name": name, "athlete_name": name}


PODIUM_ROWS = [
    pod("Compound", "Female", "Senior", 50, "Silver", "AAI-2", "KUMUD SAINI"),
    pod("Recurve", "Male", "Junior", 70, "Gold", "AAI-3", "Rudra kumar"),
    pod("Recurve", "Male", "Senior", 70, "Bronze", "AAI-5", "Pawan"),
    pod("Recurve", "Male", "Senior", 70, "Gold", "AAI-1", "PARTH SUSHANT SAUNKHE"),
    pod("Compound", "Female", "Senior", 50, "Gold", "AAI-4", "Vaishnavi Kumar Patil"),
]


def board_row(rank, aai, name, rating, state="Delhi"):
    return {"rank": rank, "id": aai, "name": name, "state": state, "rating": rating}


BOARDS = [
    ("RM70", "all", {"ranked": [board_row(i, f"R{i}", f"Archer {i}", 90.0 - i) for i in range(1, 8)], "provisional": []}),
    ("RM70", "nrt", {"ranked": [board_row(1, "X", "Not all", 99.0)], "provisional": []}),
    ("CW50", "all", {"ranked": [board_row(1, "C1", "Cee One", 95.0)], "provisional": [board_row(None, "P1", "Prov", 70.0)]}),
]


def rating(points, form, consistency, provisional=False):
    return {"final_points": points, "form": {"score": None, "points": form},
            "consistency": {"score": None, "points": consistency}, "provisional": provisional}


RATINGS = {("R1", "RM70"): rating(89.0, 95.0, 85.0), ("R2", "RM70"): rating(88.0, 90.0, 89.5),
           ("R3", "RM70"): rating(87.0, None, 80.0), ("C1", "CW50"): rating(95.0, 99.0, 89.0),
           ("P1", "CW50"): rating(70.0, 90.0, 50.0, provisional=True)}


def test_latest_podiums_by_category_then_age_with_medals_in_order():
    home = build_home(LATEST, PODIUM_ROWS, BOARDS, RATINGS)
    latest = home["latest"]
    assert (latest["competition"], latest["day"], latest["type"]) == (
        "3rd NTPC National Ranking Archery Tournament", "2026-09-12", "NRT")
    assert [e["label"] for e in latest["events"]] == [
        "Recurve Men · 70 m · Senior", "Recurve Men · 70 m · Junior", "Compound Women · 50 m · Senior"]
    assert latest["events"][0]["podium"] == [{"medal": "Gold", "id": "AAI-1", "name": "Parth Sushant Saunkhe", "vbf": False},
                                             {"medal": "Bronze", "id": "AAI-5", "name": "Pawan", "vbf": False}]
    assert latest["events"][2]["category"] == "CW50"
    assert [p["medal"] for p in latest["events"][2]["podium"]] == ["Gold", "Silver"]


def test_top_rated_is_the_first_five_ranked_of_each_all_board_in_category_order():
    top = build_home(LATEST, [], BOARDS, RATINGS)["top"]
    assert [(t["key"], t["label"]) for t in top] == [("RM70", "Recurve Men · 70 m"), ("CW50", "Compound Women · 50 m")]
    assert [r["id"] for r in top[0]["rows"]] == ["R1", "R2", "R3", "R4", "R5"]
    assert top[0]["rows"][0] == {"rank": 1, "id": "R1", "name": "Archer 1", "state": "Delhi", "rating": 89.0, "vbf": False}


def test_risers_are_ranked_archers_with_form_over_consistency_largest_first():
    risers = build_home(LATEST, [], BOARDS, RATINGS)["risers"]
    assert [(r["id"], r["rise"]) for r in risers] == [("R1", 10.0), ("C1", 10.0), ("R2", 0.5)]
    assert risers[1] == {"id": "C1", "name": "Cee One", "category": "CW50", "label": "Compound Women · 50 m",
                         "rating": 95.0, "form": 99.0, "consistency": 89.0, "rise": 10.0, "vbf": False}


def test_no_latest_competition_means_no_podiums():
    assert build_home(None, [], BOARDS, RATINGS)["latest"] is None


def test_latest_with_no_medals_still_reports_the_competition_with_empty_events():
    home = build_home(LATEST, [], BOARDS, RATINGS)
    assert home["latest"] is not None
    assert home["latest"]["events"] == []


def test_top_rated_keeps_every_row_tied_at_the_cutoff_rank():
    tied_board = [("RM70", "all", {"ranked": [
        board_row(1, "T1", "Archer 1", 99.0),
        board_row(2, "T2", "Archer 2", 98.0),
        board_row(3, "T3", "Archer 3", 97.0),
        board_row(4, "T4", "Archer 4", 96.0),
        board_row(5, "T5", "Archer 5", 95.0),
        board_row(5, "T6", "Archer 6", 95.0),
        board_row(7, "T7", "Archer 7", 90.0),
    ], "provisional": []})]
    top = build_home(LATEST, [], tied_board, RATINGS)["top"]
    assert [r["id"] for r in top[0]["rows"]] == ["T1", "T2", "T3", "T4", "T5", "T6"]


def test_squad_members_carry_the_vbf_flag_on_home():
    boards = [("RM70", "all", {"ranked": [{**board_row(1, "R1", "Archer 1", 89.0), "vbf": True}], "provisional": []})]
    home = build_home(LATEST, PODIUM_ROWS, boards, RATINGS, vbf=frozenset({"AAI-1"}))
    assert home["top"][0]["rows"][0]["vbf"] is True and home["risers"][0]["vbf"] is True
    assert [p["vbf"] for p in home["latest"]["events"][0]["podium"]] == [True, False]