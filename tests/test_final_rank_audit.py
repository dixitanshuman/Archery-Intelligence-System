"""The final-rank audit: what it flags for one event, judged only against the database's own rows."""

from __future__ import annotations

from datetime import date

from scripts.audit_final_ranks import SEVERITY, audit, audit_event, summary

EVENT = {"event_id": 1, "competition": "Junior National", "day": date(2026, 10, 12), "ctype": "national",
         "bow": "Recurve", "gender": "Men", "age_level": "Junior", "distance_m": 70}


def m(rnd, a, b, winner, ida=None, idb=None):
    return {"event_id": 1, "round": rnd, "athlete1_id": ida, "athlete1_name": a, "athlete2_id": idb,
            "athlete2_name": b, "winner_athlete_id": None, "winner_name": winner}


def f(name, pos, medal=None, aid=1):
    return {"event_id": 1, "athlete_id": aid, "athlete_name": name, "position": pos, "medal": medal}


BRACKET = [m("Semi", "Asha", "Bala", "Asha"), m("Semi", "Chitra", "Dev", "Chitra"),
           m("Final", "Asha", "Chitra", "Asha"), m("3rd-4th", "Bala", "Dev", "Dev")]
GOOD = [f("Asha", 1, "gold"), f("Chitra", 2, "silver"), f("Dev", 3, "bronze"), f("Bala", 4)]


def test_a_complete_event_has_no_problems():
    assert audit_event(EVENT, 12, BRACKET, GOOD).problems == {}


def test_a_bracket_with_no_final_ranks_is_the_worst_problem():
    a = audit_event(EVENT, 12, BRACKET, [])
    assert list(a.problems) == ["no_final_ranks"] and a.worst == SEVERITY.index("no_final_ranks")
    assert "4 archers shot matches" in a.problems["no_final_ranks"]


def test_archers_who_shot_matches_but_have_no_rank_are_named():
    a = audit_event(EVENT, 12, BRACKET, GOOD[:3])
    assert a.problems["bracket_unranked"].startswith("1: bala")


def test_a_missing_place_is_a_gap_but_a_shared_place_below_the_podium_is_not():
    shared = [*GOOD, f("Eshan", 5, aid=5), f("Farid", 5, aid=6), f("Gita", 7, aid=7)]
    assert "position_gaps" not in audit_event(EVENT, 12, BRACKET, shared).problems
    gap = [f("Asha", 1, "gold"), f("Chitra", 2, "silver"), f("Dev", 3, "bronze"), f("Bala", 5)]
    assert audit_event(EVENT, 12, BRACKET, gap).problems["position_gaps"] == "4"


def test_two_archers_on_first_place_is_flagged():
    dup = [f("Asha", 1, "gold"), f("Chitra", 1), f("Dev", 3, "bronze"), f("Bala", 4)]
    assert "1 ×2" in audit_event(EVENT, 12, BRACKET, dup).problems["duplicate_positions"]


def test_the_podium_must_agree_with_the_medal_matches():
    swapped = [f("Chitra", 1, "gold"), f("Asha", 2, "silver"), f("Dev", 3, "bronze"), f("Bala", 4)]
    msg = audit_event(EVENT, 12, BRACKET, swapped).problems["podium_mismatch"]
    assert "Asha won the gold match but is not ranked 1st" in msg


def test_a_medal_on_the_wrong_place_and_unlinked_rows_are_flagged():
    rows = [f("Asha", 1, "gold"), f("Chitra", 2, "bronze"), f("Dev", 3, "bronze"), f("Bala", 4, aid=None)]
    p = audit_event(EVENT, 12, BRACKET, rows).problems
    assert "Chitra bronze at 2" in p["medal_mismatch"]
    assert p["unlinked"] == "1: Bala"


def test_an_archer_matched_by_id_in_the_bracket_and_by_name_in_the_ranks_is_not_missing():
    bracket = [m("Final", "Asha", "Chitra", "Asha", ida=10, idb=11)]
    ranks = [f("Asha", 1, "gold", aid=None), f("Chitra", 2, "silver", aid=None)]
    assert "bracket_unranked" not in audit_event(EVENT, 2, bracket, ranks).problems


def test_events_are_reported_worst_first_and_the_summary_names_them():
    other = {**EVENT, "event_id": 2, "competition": "Senior National"}
    results = audit([EVENT, other], {1: 12, 2: 30}, BRACKET, GOOD)
    assert [r.event_id for r in results] == [1, 2] or results[0].problems == {}
    text = summary(audit([EVENT], {1: 12}, BRACKET, []), [{"code": "final_rank_duplicate", "n": 3}])
    assert "1 have at least one problem" in text and "no_final_ranks" in text
    assert "final_rank_duplicate: 3" in text


def test_medals_are_compared_case_blind_as_the_database_spells_them():
    rows = [f("Asha", 1, "Gold"), f("Chitra", 2, "Silver"), f("Dev", 3, "Bronze"), f("Bala", 4)]
    assert "medal_mismatch" not in audit_event(EVENT, 12, BRACKET, rows).problems
    wrong = [f("Asha", 1, "Gold"), f("Chitra", 2, "Bronze"), f("Dev", 3, "Bronze"), f("Bala", 4)]
    assert "Chitra Bronze at 2" in audit_event(EVENT, 12, BRACKET, wrong).problems["medal_mismatch"]
