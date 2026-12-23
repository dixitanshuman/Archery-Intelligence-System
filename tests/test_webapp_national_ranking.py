"""The national ranking's one job on this side: who finished where, in which group, and when it ended."""
from datetime import date

import pytest

from webapp_publisher.documents.national_ranking import (Entry, build_national_ranking, group_of, last_day, place,
                                                         same_archers, short_name)


def entry(aai, seed=None, final_rank=None, **matches):
    names = {"r64": "R64", "r32": "R32", "r16": "R16", "qf": "Quarter", "sf": "Semi", "final": "Final",
             "bronze": "3rd-4th", "p56": "5th-6th"}
    return Entry(aai, final_rank, seed, {names[k]: v for k, v in matches.items()})


WON, LOST = (True, 6, False), (False, 2, False)


def test_a_full_bracket_gives_everyone_the_position_the_rule_pays():
    places, _ = place([
        entry("gold", r16=WON, qf=WON, sf=WON, final=WON), entry("silver", r16=WON, qf=WON, sf=WON, final=LOST),
        entry("bronze", r16=WON, qf=WON, sf=LOST, bronze=WON), entry("fourth", r16=WON, qf=WON, sf=LOST, bronze=LOST),
        entry("last16", r16=LOST), entry("last32", r32=LOST), entry("last64", r64=LOST), entry("no matchplay", seed=70)])
    assert places == {"gold": 1, "silver": 2, "bronze": 3, "fourth": 4, "last16": 9, "last32": 17, "last64": 33}


def test_quarter_final_losers_go_by_score_then_a_shoot_off_loss_then_the_seed():
    places, ordered = place([
        entry("two points", seed=1, qf=(False, 2, False)), entry("four points", seed=9, qf=(False, 4, False)),
        entry("shoot-off", seed=8, qf=(False, 5, True)), entry("two points, lower seed", seed=5, qf=(False, 2, False))])
    assert places == {"shoot-off": 5, "four points": 6, "two points": 7, "two points, lower seed": 8}
    assert ordered


def test_a_printed_final_position_wins_and_a_printed_tie_is_split():
    places, ordered = place([entry("a", final_rank=5, qf=(False, 140, False)), entry("b", final_rank=5, qf=(False, 143, False)),
                             entry("c", final_rank=5, qf=(False, 141, False)), entry("d", final_rank=8, qf=(False, 147, False))])
    assert places == {"b": 5, "c": 6, "a": 7, "d": 8}
    assert not ordered


def test_a_match_with_no_winner_counts_as_lost_there():
    places, _ = place([entry("a", r32=WON, r16=(None, None, False))])
    assert places == {"a": 9}


def test_a_rank_of_9_to_16_with_no_match_scores_only_in_a_16_bracket():
    small, _ = place([entry("x", r16=WON), entry("walkover", final_rank=12)])
    deep, _ = place([entry("x", r32=LOST), entry("qualified 12th", final_rank=12)])
    unplayed, _ = place([entry("qualified 12th", final_rank=12)])
    assert small["walkover"] == 9
    assert "qualified 12th" not in deep and not unplayed


@pytest.mark.parametrize("ctype, level, name, group", [
    ("National Championship", "Senior", "46th Senior", 1), ("National Games", "Senior", "38th National Games", 1),
    ("NRT", "Senior", "1st NRT", 2), ("National Championship", "Junior", "46th Junior", 3),
    ("Khelo India Games", "Senior", "KHELO INDIA UNIVERSITY GAMES", 3), ("National Championship", "Sub Junior", "42nd", 4),
    ("Khelo India Games", "Sub Junior", "KHELO INDIA YOUTH GAMES - 2025", 4), ("Final Women NRT", "Junior", "Final", 4),
    ("NRT", "Sub Junior", "1st NRT", 5), ("Selection Trial", "Senior", "Trial", None)])
def test_each_competition_falls_in_the_rules_group(ctype, level, name, group):
    assert group_of(ctype, level, name) == group


@pytest.mark.parametrize("start, filename, ended", [
    (date(2025, 2, 19), "2nd NRT - 2025 19th to 26th February, 2025 Dehradun.pdf", date(2025, 2, 26)),
    (date(2025, 10, 27), "1st NRT from 27th October to 03rd November - 2025.pdf", date(2025, 11, 3)),
    (date(2024, 12, 15), "Jamshedpur, Jharkhand 15th to 20th Dece.pdf", date(2024, 12, 20)),
    (date(2026, 9, 12), "Kashmir_from_12th_to_21st_September_2026.pdf", date(2026, 9, 21)),
    (date(2025, 6, 28), "Delhi from 25thto 28th June 2025.pdf", date(2025, 6, 28)),
    (date(2026, 5, 1), "no dates here.pdf", date(2026, 5, 1))])
def test_the_last_day_is_read_from_the_result_files_name(start, filename, ended):
    assert last_day("any", start, None, filename) == ended


def test_short_names():
    assert short_name("NRT", "Senior", "03rd NTPC National Ranking Archery Tournament") == "3rd NRT"
    assert short_name("Final Women NRT", "Senior", "Final NTPC ... for Women Archery Tournament") == "Final Women's NRT"
    assert short_name("National Championship", "Sub Junior", "42nd NTPC Sub - Junior") == "Sub-Junior Nationals"


def test_a_cut_off_name_is_matched_only_to_the_one_archer_it_fits():
    names = {"AAI-1": "Asha Kumari Deshmukh", "AAI-2": "Ravi Kumar Singh", "AAI-3": "Ravi Kumar Singhal",
             "?1": "ASHA KUMARI DESHMUK", "?2": "RAVI KUMAR SING", "?3": "ASHA"}
    shot = {aai: {"RW"} for aai in names}
    assert same_archers(names, shot) == {"?1": "AAI-1"}
    assert same_archers(names, {**shot, "?1": {"CM"}}) == {}


def test_the_document_holds_counted_events_and_names_those_without_a_bracket():
    base = {"bow": "Recurve", "gender": "Female", "level": "Senior", "ctype": "NRT", "date_to": None, "filename": None}
    doc = build_national_ranking(
        [{**base, "event_id": 1, "competition_id": 3, "name": "1st NRT", "comp_date": date(2026, 7, 23)},
         {**base, "event_id": 2, "competition_id": 4, "name": "2nd NRT", "comp_date": date(2026, 8, 18)}],
        [{"event_id": 1, "aai_id": "AAI-1", "final_rank": 1, "seed": 2}, {"event_id": 2, "aai_id": "AAI-1", "final_rank": None, "seed": 1}],
        [{"event_id": 1, "aai_id": "AAI-1", "round": "Final", "score_for": 6, "shoot_off": False, "won": True}],
        [{"aai_id": "AAI-1", "display_name": "ASHA  ONE", "state_association": "Delhi"}], {"AAI-1", "AAI-9"})
    assert [(e["short"], e["category"], e["group"], e["places"]) for e in doc["events"]] == [("1st NRT", "RW", 2, [["AAI-1", 1]])]
    assert [m["short"] for m in doc["missing"]] == ["2nd NRT"]
    assert doc["people"] == {"AAI-1": ["Asha One", "Delhi"]} and doc["vbf"] == ["AAI-1"]
