"""Age curves: champions' scores by year of age, and the archer's own."""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.champions import age_bins, build_champions

MEDALLISTS = [
    {"competition": "Paris 2024 Olympic Games", "start_date": date(2024, 7, 25), "level": "Olympic Games", "bow": "Recurve",
     "gender": "Male", "distance_m": 70, "medal": "Silver", "wa_athlete_id": "2", "name": "Brady Ellison", "noc": "USA",
     "date_of_birth": date(1988, 10, 27)},
    {"competition": "Paris 2024 Olympic Games", "start_date": date(2024, 7, 25), "level": "Olympic Games", "bow": "Recurve",
     "gender": "Male", "distance_m": 70, "medal": "Gold", "wa_athlete_id": "1", "name": "Kim Woojin", "noc": "KOR",
     "date_of_birth": date(1992, 6, 20)},
    {"competition": "Gwangju 2025", "start_date": date(2025, 9, 5), "level": "World Championships", "bow": "Compound",
     "gender": "Female", "distance_m": 50, "medal": "Gold", "wa_athlete_id": "3", "name": "No Birthday", "noc": "MEX",
     "date_of_birth": None},
]
SCORES = [{"wa_athlete_id": "1", "day": date(2017, 7, 1), "total": 680}, {"wa_athlete_id": "1", "day": date(2017, 9, 1), "total": 690},
          {"wa_athlete_id": "1", "day": date(2019, 7, 1), "total": 700}, {"wa_athlete_id": "2", "day": date(2019, 7, 1), "total": 690},
          {"wa_athlete_id": "3", "day": date(2019, 7, 1), "total": 700}]


def bench(kind, comp, medal, name, qual, points, arrows, bow="Recurve", gender="Male", distance=70, year=2024):
    return {"competition": comp, "kind": kind, "start_date": date(year, 7, 25), "bow": bow, "gender": gender,
            "distance_m": distance, "medal": medal, "name": name, "qual": qual, "points": points, "arrows": arrows}


def test_arrow_benchmarks_pool_each_championship_s_medallists_in_order():
    from webapp_publisher.documents.champions import build_arrow_benchmarks
    rows = [bench("World Championships", "Gwangju 2025", "Gold", "T", 691, 682, 72, year=2025),
            bench("Olympics", "Paris 2024", "Silver", "E", 677, 714, 75),
            bench("Olympics", "Paris 2024", "Gold", "K", 686, 719, 75),
            bench("Olympics", "Paris 2024", "Bronze", "L", 681, 666, 69),
            bench("World Cup Final", "Saltillo 2026", "Gold", "F", None, 148, 15, bow="Compound", distance=50, year=2026),
            bench("World Championships", "Gwangju 2025", "Gold", "G", 713, 743, 75, bow="Compound", distance=50, year=2025)]
    b = build_arrow_benchmarks(rows)
    og, wc = b["RM70"]
    assert (og["short"], og["label"], og["qual"], og["elim"]) == ("OG", "Olympics 2024", 9.46, 9.58)
    assert [m["name"] for m in og["medallists"]] == ["K", "E", "L"] and og["medallists"][0]["qual"] == 9.53
    assert (wc["short"], wc["label"], wc["qual"], wc["elim"]) == ("WC", "World Championships 2025", 9.6, 9.47)
    wcs, wcf = b["CM50"]
    assert (wcs["short"], wcf["short"], wcf["label"], wcf["qual"], wcf["elim"]) == (
        "WC", "WCF", "World Cup Final 2026", None, 9.87)


def test_scores_are_averaged_per_year_of_age():
    bins = age_bins([(25.0, 680.0), (25.5, 690.0), (27.0, 700.0)])
    assert bins == [{"age": 25.25, "score": 685.0, "n": 2}, {"age": 27.0, "score": 700.0, "n": 1}]


def test_an_archer_s_curve_uses_counted_rounds_and_needs_a_birthday():
    from webapp_publisher.documents.archer import _age_curve
    from webapp_publisher.facts import Round

    def rnd(day, score, **kw):
        return Round(aai_id="A", archive="national", event_id="n:1", competition_id="n:1", competition="X", day=day,
                     category="RM70", filters=("all",), score=score, rounds=1, rank=None, **kw)
    rounds = [rnd(date(2024, 1, 1), 640.0), rnd(date(2025, 1, 1), 660.0), rnd(date(2025, 3, 1), 380.0, below_floor=True)]
    curve = _age_curve(rounds, date(2008, 1, 1))
    assert [b["n"] for b in curve["curve"]] == [1, 1] and [p["score"] for p in curve["points"]] == [640.0, 660.0]
    assert _age_curve(rounds, None) is None


def test_champions_are_listed_per_event_gold_first_with_their_curves():
    champions = build_champions(MEDALLISTS, SCORES)
    assert set(champions) == {"RM70"}                                  # no birthday, no curve
    rm70 = champions["RM70"]
    assert (rm70["source"], rm70["year"], rm70["olympic"]) == ("Paris 2024 Olympic Games", 2024, True)
    assert [m["name"] for m in rm70["medallists"]] == ["Kim Woojin", "Brady Ellison"]
    kim = rm70["medallists"][0]
    assert (kim["rounds"], [b["n"] for b in kim["curve"]], kim["born"]) == (3, [2, 1], "1992-06-20")
    assert kim["curve"][0]["score"] == 685.0


YOUTH_SCORES = [{"wa_athlete_id": "4", "day": date(2025, 7, 1), "total": 650}, {"wa_athlete_id": "4", "day": date(2025, 9, 1), "total": 660},
                {"wa_athlete_id": "5", "day": date(2025, 7, 1), "total": 640}]


def youth(level, athlete, name, born, *, bow="Compound", gender="Male", distance=50, medal="Gold"):
    return {"competition": "Winnipeg 2025 World Archery Youth Championships", "start_date": date(2025, 8, 17),
            "level": "World Championships", "age_level": level, "bow": bow, "gender": gender, "distance_m": distance,
            "medal": medal, "wa_athlete_id": athlete, "name": name, "noc": "IND", "date_of_birth": born}


def test_an_event_age_level_maps_onto_the_archers_own_category():
    from analysis.categories import SENIOR_CATEGORY, U18, U21
    from webapp_publisher.documents.champions import band_of
    assert (band_of("Sub Junior"), band_of("Junior"), band_of("Senior")) == (U18, U21, SENIOR_CATEGORY)
    assert band_of(None) == SENIOR_CATEGORY and band_of("Senior Masters") == SENIOR_CATEGORY    # unrecorded reads as senior


def test_each_age_band_has_its_own_champions_and_the_senior_fields_stay_as_they_were():
    cm_senior = {"competition": "Gwangju 2025", "start_date": date(2025, 9, 5), "level": "World Championships",
                 "age_level": "Senior", "bow": "Compound", "gender": "Male", "distance_m": 50, "medal": "Gold",
                 "wa_athlete_id": "6", "name": "Senior Gold", "noc": "USA", "date_of_birth": date(1995, 1, 1)}
    medallists = [cm_senior, youth("Junior", "4", "Junior Gold", date(2006, 3, 1)),
                  youth("Sub Junior", "5", "Cadet Gold", date(2009, 3, 1))]
    scores = SCORES + YOUTH_SCORES + [{"wa_athlete_id": "6", "day": date(2025, 7, 1), "total": 700}]
    cm = build_champions(medallists, scores)["CM50"]
    senior_only = build_champions([cm_senior], scores)["CM50"]
    assert {k: v for k, v in cm.items() if k != "bands"} == {k: v for k, v in senior_only.items() if k != "bands"}
    assert cm["source"] == "Gwangju 2025" and [m["name"] for m in cm["medallists"]] == ["Senior Gold"]
    bands = cm["bands"]
    assert list(bands) == ["U-18", "U-21", "21 or above"]
    assert [m["name"] for m in bands["U-18"]["medallists"]] == ["Cadet Gold"]
    assert [m["name"] for m in bands["U-21"]["medallists"]] == ["Junior Gold"]
    assert [m["name"] for m in bands["21 or above"]["medallists"]] == ["Senior Gold"]
    assert bands["U-21"]["source"] == "Winnipeg 2025 World Archery Youth Championships" and bands["U-21"]["label"] == "Junior"
    assert bands["21 or above"]["medallists"] == cm["medallists"]


def test_a_band_without_medallists_is_empty_and_never_filled_from_another_band():
    # Sub Junior recurve is shot at 60 m, which has no age curve: only a senior and a junior reach RM70.
    medallists = MEDALLISTS[:2] + [youth("Junior", "4", "Junior Gold", date(2006, 3, 1), bow="Recurve", distance=70)]
    rm = build_champions(medallists, SCORES + YOUTH_SCORES)["RM70"]
    cadets = rm["bands"]["U-18"]
    assert cadets["medallists"] == [] and cadets["source"] is None and cadets["year"] is None
    assert cadets["coverage"] == {"medallists": 0, "rounds": 0, "ages": None}
    juniors = rm["bands"]["U-21"]
    assert juniors["coverage"] == {"medallists": 1, "rounds": 2, "ages": [19.42, 19.42]}
    assert [m["name"] for m in rm["bands"]["21 or above"]["medallists"]] == ["Kim Woojin", "Brady Ellison"]


def test_an_event_with_only_youth_medallists_keeps_its_page_and_an_empty_senior_set():
    only = build_champions([youth("Junior", "4", "Junior Gold", date(2006, 3, 1))], YOUTH_SCORES)["CM50"]
    assert only["medallists"] == [] and only["source"] is None
    assert [m["name"] for m in only["bands"]["U-21"]["medallists"]] == ["Junior Gold"]


def test_an_archer_s_curve_names_their_own_age_category_not_the_benchmark_row():
    from webapp_publisher.context import Person, world_lines
    from webapp_publisher.documents.archer import build_archer_document
    from webapp_publisher.facts import Round
    today = date(2026, 9, 23)

    def band_for(born):
        rounds = [Round(aai_id="A", archive="national", event_id="n:1", competition_id="n:1", competition="X",
                        day=date(2026, 5, 1), category="RM70", filters=("all",), score=640.0, rounds=1, rank=None)]
        doc = build_archer_document(Person("A", "Archer", "Delhi", "Male", born, False), rounds, [], [], ratings={},
                                    world_rank=None, lines=world_lines([]), medals={"gold": 0, "silver": 0, "bronze": 0},
                                    vbf=False, today=today)
        return doc["categories"][0]["age_curve"]["band"]
    # A 16-year-old shooting 70 m is U-18 here, though the rating measures them against the U-21 70 m benchmark.
    assert band_for(date(2010, 6, 1)) == "U-18"
    assert band_for(date(2007, 6, 1)) == "U-21"          # 19
    assert band_for(date(2005, 11, 15)) == "21 or above"  # 20 until November, a senior since 1 January
    assert band_for(date(1998, 1, 1)) == "21 or above"


def _curve(born, key, champions):
    from webapp_publisher.context import Person, world_lines
    from webapp_publisher.documents.archer import build_archer_document
    from webapp_publisher.facts import Round
    rounds = [Round(aai_id="A", archive="national", event_id="n:1", competition_id="n:1", competition="X",
                    day=date(2026, 5, 1), category=key, filters=("all",), score=640.0, rounds=1, rank=None)]
    doc = build_archer_document(Person("A", "Archer", "Delhi", "Male", born, False), rounds, [], [], ratings={},
                                world_rank=None, lines=world_lines([]), medals={"gold": 0, "silver": 0, "bronze": 0},
                                vbf=False, today=date(2026, 9, 23), champions=champions)
    return doc["categories"][0]["age_curve"]


U18_BORN, U21_BORN, SENIOR_BORN = date(2010, 6, 1), date(2007, 6, 1), date(1998, 1, 1)
BORROWED = {"band_label", "fallback_from", "fallback_from_label", "fallback_distance_m"}


def _both_youth_events():
    medallists = (MEDALLISTS[:2]
                  + [youth("Junior", "4", "Junior Gold", date(2006, 3, 1), bow="Recurve", distance=70),
                     youth("Junior", "4", "Junior Gold", date(2006, 3, 1)),
                     youth("Sub Junior", "5", "Cadet Gold", date(2009, 3, 1))])
    return build_champions(medallists, SCORES + YOUTH_SCORES)


def test_a_u18_archer_at_70m_borrows_the_u21_champions_and_the_curve_says_so():
    champions = _both_youth_events()
    assert champions["RM70"]["bands"]["U-18"]["medallists"] == []            # no Sub Junior recurve at 70 m
    curve = _curve(U18_BORN, "RM70", champions)
    assert curve["band"] == "U-21" and curve["band_label"] == "Junior"
    assert (curve["fallback_from"], curve["fallback_from_label"], curve["fallback_distance_m"]) == ("U-18", "Sub Junior", 70)
    assert champions["RM70"]["bands"][curve["band"]]["medallists"]           # the band it names holds the set shown


def test_a_band_with_its_own_champions_keeps_them_and_carries_no_fallback_fields():
    champions = _both_youth_events()
    own = _curve(U18_BORN, "CM50", champions)                                # Sub Junior compound has a podium
    assert own["band"] == "U-18" and not BORROWED & own.keys()
    for born, key, band in [(U21_BORN, "RM70", "U-21"), (SENIOR_BORN, "RM70", "21 or above"), (SENIOR_BORN, "CM50", "21 or above")]:
        curve = _curve(born, key, champions)
        assert curve["band"] == band and not BORROWED & curve.keys()
    assert set(own) == {"band", "curve", "points"}


def test_the_fallback_is_one_step_only_and_never_reaches_the_senior_set_or_happens_unasked():
    only_senior = build_champions(MEDALLISTS[:2], SCORES)                    # RM70: senior set alone
    stuck = _curve(U18_BORN, "RM70", only_senior)
    assert stuck["band"] == "U-18" and not BORROWED & stuck.keys()           # U-21 is empty too: no chain to senior
    junior = _curve(U21_BORN, "RM70", only_senior)                           # a U-21 archer with an empty set borrows nothing
    assert junior["band"] == "U-21" and not BORROWED & junior.keys()
    assert _curve(U18_BORN, "RM70", None)["band"] == "U-18"                  # no champions given: nothing substituted
