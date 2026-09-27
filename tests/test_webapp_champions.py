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
