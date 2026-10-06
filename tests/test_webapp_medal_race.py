"""The medal race: running tallies, one frame per medal-awarding competition."""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.medal_race import TOP, build_race, build_races, medals_from_rows


def row(aai, event, comp, day, medal, bow="Recurve", gender="Male", distance=70, name=None):
    return {"aai_id": aai, "event_id": event, "competition_id": comp, "competition": name or comp,
            "day": date.fromisoformat(day), "bow": bow, "gender": gender, "distance_m": distance, "medal": medal}


NATIONAL = medals_from_rows([
    row("A", "n:1", "n:10", "2025-01-10", "Gold", name="1st NRT"),
    row("B", "n:1", "n:10", "2025-01-10", "Silver", name="1st NRT"),
    row("C", "n:2", "n:10", "2025-01-10", "Gold", gender="Female", name="1st NRT"),
    row("B", "n:3", "n:11", "2025-03-02", "Gold", name="2nd NRT"),
    row("B", "n:4", "n:11", "2025-03-02", "Bronze", distance=60, name="2nd NRT"),
    row("A", "n:3", "n:11", "2025-03-02", None, name="2nd NRT"),
], "national")
WORLD = medals_from_rows([row("A", "w:9", "w:90", "2024-06-01", "Bronze", name="Shanghai WC")], "international")
NAMES = {"A": "Asha", "B": "Bala", "C": "Chitra"}


def test_frames_run_competition_by_competition_with_running_tallies():
    race = build_race(NATIONAL + WORLD, "all", "all", NAMES)
    assert [f["competition"] for f in race["frames"]] == ["Shanghai WC", "1st NRT", "2nd NRT"]
    assert [f["scope"] for f in race["frames"]] == ["international", "national", "national"]
    last = race["frames"][-1]
    assert [(r["id"], r["gold"], r["silver"], r["bronze"], r["total"]) for r in last["rows"]] == [
        ("B", 1, 1, 1, 3), ("A", 1, 0, 1, 2), ("C", 1, 0, 0, 1)]
    assert last["winners"] == ["B"] and last["medals"] == 2
    assert race["champion"]["id"] == "B" and (race["medals"], race["archers"]) == (6, 3)


def test_ties_go_to_golds_then_silvers_then_name():
    race = build_race(NATIONAL, "national", "all", NAMES)
    first = race["frames"][0]["rows"]
    assert [r["id"] for r in first] == ["A", "C", "B"]     # A and C one gold each: by name; B a silver


def test_scope_and_event_filters_choose_the_medals():
    assert [f["competition"] for f in build_race(NATIONAL + WORLD, "international", "all", NAMES)["frames"]] == ["Shanghai WC"]
    rm60 = build_race(NATIONAL + WORLD, "all", "RM60", NAMES)
    assert [(f["competition"], f["rows"][0]["id"]) for f in rm60["frames"]] == [("2nd NRT", "B")]
    assert build_race(NATIONAL, "national", "CM50", NAMES) == {
        "scope": "national", "event": "CM50", "label": "Compound Men · 50 m", "frames": [], "medals": 0,
        "archers": 0, "champion": None}


def test_one_medal_per_archer_per_event_the_best():
    twice = medals_from_rows([row("A", "n:1", "n:10", "2025-01-10", "Bronze"),
                              row("A", "n:1", "n:10", "2025-01-10", "Gold")], "national")
    assert [m.medal for m in twice] == ["Gold"]


def test_a_frame_carries_the_top_twelve():
    many = medals_from_rows([row(f"X{i:02d}", f"n:{i}", "n:10", "2025-01-10", "Gold") for i in range(20)], "national")
    assert len(build_race(many, "national", "all", {})["frames"][0]["rows"]) == TOP == 12


def test_every_scope_and_event_is_published_with_the_archers_it_shows():
    people = {"A": {"name": "Asha", "state": "Delhi", "vbf": True}, "B": {"name": "Bala", "state": None, "vbf": False}}
    races = dict(build_races(NATIONAL + WORLD, people))
    assert len(races) == 21 and "race-international-CW50" in races
    shown = races["race-all-all"]["archers_shown"]
    assert shown["A"] == {"name": "Asha", "state": "Delhi", "vbf": True}
    assert shown["C"] == {"name": "C", "state": None, "vbf": False}
