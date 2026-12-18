"""The squad page: who is in it, their numbers, and their latest competition together."""

from __future__ import annotations

from webapp_publisher.documents.squad import build_squad


def result(day, comp, cid, score=680.0, rank=3, finish=2, medal="Silver"):
    return {"day": day, "competition": comp, "competition_id": cid, "archive": "national",
            "filters": ["all", "national"], "score": score, "rounds": 1, "rank": rank,
            "rank_calculated": False, "finish": finish, "medal": medal, "source": None, "page": None,
            "single_distance": False, "first_distance": None, "below_floor": False}


def cat(key, label, points, results, provisional=False, form=93.8, consistency=84.0):
    rating = None if points is None else {"final_points": points, "provisional": provisional,
                                          "peak": {"score": 690.1, "points": 91.0},
                                          "consistency": {"score": 671.4, "points": consistency},
                                          "form": {"score": 683.2, "points": form}}
    return {"key": key, "label": label, "rating": rating, "results": results}


def doc(aai, name, categories, vbf=True):
    return {"aai_id": aai, "name": name, "state": "Delhi", "age": 25, "vbf": vbf,
            "last_competed": categories[0]["results"][0]["day"] if categories and categories[0]["results"] else None,
            "categories": categories}


DOCS = [
    doc("A", "Asha", [cat("RW70", "Recurve Women · 70 m", 80.0, [result("2026-09-12", "3rd NTPC", "n:43")]),
                      cat("RW60", "Recurve Women · 60 m", None, [result("2025-01-10", "Old", "n:1")])]),
    doc("B", "Bala", [cat("RM70", "Recurve Men · 70 m", 86.2, [result("2026-07-07", "Madrid WC", "w:9", medal=None, finish=5)])]),
    doc("C", "Chitra", [cat("CW50", "Compound Women · 50 m", None, [result("2026-09-12", "3rd NTPC", "n:43", finish=1, medal="Gold")])]),
    doc("D", "Dev", [cat("RM70", "Recurve Men · 70 m", 99.0, [result("2026-09-12", "3rd NTPC", "n:43")])], vbf=False),
]
BOARDS = [("RM70", "all", {"ranked": [{"id": "B", "rank": 5}], "provisional": []}),
          ("RW70", "all", {"ranked": [{"id": "A", "rank": 12}], "provisional": []})]


def test_members_are_the_vbf_archers_ordered_by_rating():
    squad = build_squad(DOCS, BOARDS)
    assert [m["id"] for m in squad["members"]] == ["B", "A", "C"]
    b = squad["members"][0]
    assert (b["category"], b["rating"], b["rank"], b["provisional"]) == ("RM70", 86.2, 5, False)
    assert b["form"] == {"score": 683.2, "points": 93.8}
    assert b["latest"]["competition"] == "Madrid WC" and b["last_competed"] == "2026-07-07"


def test_other_categories_are_named_and_unrated_members_have_no_rank():
    squad = build_squad(DOCS, BOARDS)
    a = next(m for m in squad["members"] if m["id"] == "A")
    assert a["others"] == ["Recurve Women · 60 m"] and a["rank"] == 12
    c = next(m for m in squad["members"] if m["id"] == "C")
    assert (c["rating"], c["rank"], c["form"], c["provisional"]) == (None, None, None, False)


def test_the_latest_squad_competition_lists_every_member_who_shot_it():
    latest = build_squad(DOCS, BOARDS)["latest"]
    assert (latest["competition"], latest["competition_id"], latest["day"]) == ("3rd NTPC", "n:43", "2026-09-12")
    assert [(r["id"], r["category"], r["medal"]) for r in latest["rows"]] == [("C", "CW50", "Gold"), ("A", "RW70", "Silver")]


def test_an_empty_squad_is_empty():
    squad = build_squad([DOCS[3]], BOARDS)
    assert [e["rows"] for e in squad.pop("events")] == [[]] * 6
    assert squad == {"members": [], "latest": None, "no_results": [], "roster": 0}


def test_roster_members_without_results_are_listed_by_name():
    squad = build_squad(DOCS, BOARDS, no_results=[{"id": "AAI-1387", "name": "Sahil"}])
    assert squad["no_results"] == [{"id": "AAI-1387", "name": "Sahil"}] and squad["roster"] == 4


def test_a_tie_on_the_newest_day_goes_to_the_competition_more_members_shot():
    docs = [doc("A", "Asha", [cat("RW70", "Recurve Women · 70 m", 80.0, [result("2026-09-12", "World Cup", "w:1")])]),
            doc("B", "Bala", [cat("RM70", "Recurve Men · 70 m", 86.2, [result("2026-09-12", "NRT", "n:43")])]),
            doc("C", "Chitra", [cat("CW50", "Compound Women · 50 m", 70.0, [result("2026-09-12", "NRT", "n:43")])])]
    assert build_squad(docs, BOARDS)["latest"]["competition_id"] == "n:43"
    tied = build_squad(docs[:2], BOARDS)["latest"]
    assert tied["competition_id"] == "n:43"          # one member each: national before international


def test_a_member_with_a_document_but_nothing_counted_is_unrecorded():
    empty = {"aai_id": "E", "name": "Esha", "state": None, "age": None, "vbf": True, "last_competed": None, "categories": []}
    squad = build_squad([*DOCS, empty], BOARDS)
    assert squad["no_results"] == [{"id": "E", "name": "Esha"}] and squad["roster"] == 4

def test_the_main_category_is_the_one_shot_most_recently_not_the_best_rated():
    # A junior moving up from 60 m keeps a higher 60 m rating for a while; the page shows 70 m.
    moved = doc("U", "Ujwal", [cat("RM60", "Recurve Men · 60 m", 89.3, [result("2025-05-04", "Old", "n:1")]),
                               cat("RM70", "Recurve Men · 70 m", 78.7, [result("2026-09-12", "3rd NTPC", "n:43")])])
    member = build_squad([moved], BOARDS)["members"][0]
    assert (member["category"], member["rating"], member["others"]) == ("RM70", 78.7, ["Recurve Men · 60 m"])


def test_two_categories_shot_on_the_same_newest_day_keep_the_rating_order():
    both = doc("T", "Tie", [cat("RM60", "Recurve Men · 60 m", 90.0, [result("2026-09-12", "3rd NTPC", "n:43")]),
                            cat("RM70", "Recurve Men · 70 m", 80.0, [result("2026-09-12", "3rd NTPC", "n:43")])])
    assert build_squad([both], BOARDS)["members"][0]["category"] == "RM60"


def test_the_event_boards_list_every_member_rated_in_each_event_best_first():
    ujwal = doc("U", "Ujwal", [cat("RM70", "Recurve Men · 70 m", 78.7, [result("2026-09-12", "3rd NTPC", "n:43")], form=80.0, consistency=76.0),
                               cat("RM60", "Recurve Men · 60 m", 89.3, [result("2025-05-04", "Old", "n:1")])])
    events = build_squad([*DOCS, ujwal], BOARDS)["events"]
    assert [e["key"] for e in events] == ["RM70", "RM60", "RW70", "RW60", "CM50", "CW50"]
    rm70 = events[0]
    assert rm70["label"] == "Recurve Men · 70 m"
    assert [(r["id"], r["rating"], r["band"], r["rank"]) for r in rm70["rows"]] == [("B", 86.2, "world8", 5), ("U", 78.7, "world8", None)]
    assert rm70["rows"][1]["rise"] == 4.0
    assert [r["id"] for r in events[1]["rows"]] == ["U"]
    assert [r["id"] for r in events[2]["rows"]] == ["A"]
    assert events[3]["rows"] == [] and events[4]["rows"] == []   # Asha has 60 m results but no 60 m rating
    assert events[5]["rows"] == []   # Chitra has a compound result but no rating: left off


def test_the_band_is_the_world_level_the_rating_reaches():
    from webapp_publisher.documents.squad import band
    assert [band(p) for p in (95.0, 90.0, 89.9, 75.0, 50.0, 49.9, None)] == [
        "world3", "world3", "world8", "world8", "world32", "below", "unrated"]


def test_each_member_carries_their_level_and_bow_for_grouping():
    docs = [{**DOCS[0], "age_category": "Junior"}, DOCS[1], DOCS[2]]
    members = {m["id"]: m for m in build_squad(docs, BOARDS)["members"]}
    assert members["A"]["level"] == "Junior" and members["A"]["bow"] == "Recurve"
    assert members["B"]["level"] is None
    assert members["C"]["bow"] == "Compound"
