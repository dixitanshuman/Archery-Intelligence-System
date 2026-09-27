"""National competition pages: events, podiums, the squad, and how hard the day was."""

from __future__ import annotations

from datetime import date, timedelta

from webapp_publisher.conditions import measure
from webapp_publisher.documents.competition import build_competitions
from webapp_publisher.facts import Round

D0 = date(2025, 4, 17)
COMPS = [{"competition_id": 7, "name": "2nd NTPC Khelo India", "comp_date": D0, "date_to": D0 + timedelta(days=4),
          "venue": "Sonipat", "competition_type": "NRT"},
         {"competition_id": 8, "name": "Nothing shot", "comp_date": D0, "date_to": None, "venue": None, "competition_type": "NRT"}]
EVENTS = [{"event_id": 70, "competition_id": 7, "bow": "Recurve", "gender": "Female", "age_level": "Senior", "distance_m": 70},
          {"event_id": 71, "competition_id": 7, "bow": "Recurve", "gender": "Female", "age_level": "Junior", "distance_m": 70},
          {"event_id": 72, "competition_id": 7, "bow": "Compound", "gender": "Female", "age_level": "Senior", "distance_m": 50}]


def rnd(aai, event, day, score, **kw):
    return Round(aai_id=aai, archive="national", event_id=event, competition_id=kw.pop("comp", "n:7"),
                 competition="X", day=day, category=kw.pop("category", "RW70"), filters=("all",), score=score, rounds=1,
                 rank=kw.pop("rank", None), **kw)


def rounds():
    out = []
    for i in range(9):                                        # the senior field: 9 archers, 8 below their usual
        a = f"S{i}"
        out += [rnd(a, "n:1", D0 - timedelta(days=40), 650.0, comp="n:1"), rnd(a, "n:2", D0 + timedelta(days=40), 650.0, comp="n:2"),
                rnd(a, "n:70", D0, 650.0 - 10 * (i < 8), rank=i + 1,
                    medal=("Gold", "Silver", "Bronze")[i] if i < 3 else None, finish=i + 1)]
    out.append(rnd("J0", "n:71", D0, 600.0, rank=1, medal="Gold", finish=1))
    return out


PEOPLE = {"S0": {"name": "Asha", "state": "Delhi", "vbf": True}, "S5": {"name": "Esha", "state": None, "vbf": True}}


def test_a_competition_page_lists_its_events_podiums_rows_and_squad():
    docs, index = build_competitions(COMPS, EVENTS, rounds(), measure(rounds()), PEOPLE, {7: {"wind": 21.0, "wind_band": "strong"}})
    assert [k for k, _ in docs] == ["7"]                     # a competition nobody shot has no page
    doc = docs[0][1]
    assert (doc["name"], doc["day"], doc["date_to"], doc["weather"]["wind"]) == ("2nd NTPC Khelo India", "2025-04-17", "2025-04-21", 21.0)
    assert [e["label"] for e in doc["events"]] == ["Recurve Women · 70 m · Senior", "Recurve Women · 70 m · Junior"]
    senior = doc["events"][0]
    assert (senior["field"], senior["leader"], senior["top8"], senior["index"], senior["measured"]) == (9, 650.0, 641.2, -10.0, 9)
    assert [(p["medal"], p["name"]) for p in senior["podium"]] == [("Gold", "Asha"), ("Silver", "S1"), ("Bronze", "S2")]
    assert [r["rank"] for r in senior["rows"]] == list(range(1, 10)) and senior["rows"][0]["vs_usual"] == -10.0
    assert doc["events"][1]["index"] is None                 # one archer, no usual level: not measured
    assert [(s["name"], s["event"], s["medal"]) for s in doc["squad"]] == [("Asha", "Recurve Women · 70 m · Senior", "Gold"),
                                                                         ("Esha", "Recurve Women · 70 m · Senior", None)]
    assert doc["squad_medals"] == {"gold": 1, "silver": 0, "bronze": 0}
    assert doc["index"] == -10.0


def comp_doc(cid, venue, day, index, wind=None, place=None, medals=(0, 0, 0)):
    weather = {"place": place, "wind": wind, "gust": (wind or 0) + 10, "temperature": 30.0, "rain": 1.0} if place else None
    return {"id": cid, "name": f"C{cid}", "day": day, "venue": venue, "weather": weather, "index": index, "band": None,
            "squad_medals": dict(zip(("gold", "silver", "bronze"), medals))}


def test_venues_merge_spellings_through_the_weather_place_and_summarise():
    from webapp_publisher.documents.competition import build_venues
    docs = [comp_doc(1, "DDA YAMUNA SPORTS COMPLEX, DELHI", "2025-01-10", -4.0, 12.0, "Yamuna Sports Complex, Delhi", (1, 0, 0)),
            comp_doc(2, "Yamuna Sports Complex, Surajmal Vihar, Delhi", "2026-01-10", 2.0, 8.0, "Yamuna Sports Complex, Delhi", (0, 1, 1)),
            comp_doc(3, "at Gopal Maidan , Jamshedpur, Jharkhand", "2025-05-01", None)]
    venues = build_venues(docs, [])
    delhi = venues[0]
    assert (delhi["place"], delhi["competitions"], delhi["index"], delhi["toughest"], delhi["kindest"]) == (
        "Yamuna Sports Complex, Delhi", 2, -1.0, -4.0, 2.0)
    assert (delhi["wind"], delhi["gust"], delhi["rain"], delhi["first"], delhi["last"]) == (10.0, 22.0, 2.0, "2025-01-10", "2026-01-10")
    assert delhi["squad_medals"] == {"gold": 1, "silver": 1, "bronze": 1} and [c["id"] for c in delhi["list"]] == [2, 1]
    assert venues[1]["place"] == "Gopal Maidan, Jamshedpur, Jharkhand" and venues[1]["index"] is None


def test_the_wind_fit_is_pearson_and_least_squares():
    from webapp_publisher.documents.competition import wind_fit
    pts = [{"wind": float(w), "index": 4.0 - w} for w in range(10)]         # a perfect line: -1 point per km/h
    fit = wind_fit(pts)
    assert (fit["r"], fit["slope"], fit["intercept"], fit["n"], fit["wind_min"], fit["wind_max"]) == (-1.0, -1.0, 4.0, 10, 0.0, 9.0)
    assert wind_fit(pts[:7]) is None


def test_the_index_lists_every_competition_newest_first():
    _, index = build_competitions(COMPS, EVENTS, rounds(), measure(rounds()), PEOPLE, {})
    row = index["competitions"][0]
    assert (row["id"], row["events"], row["archers"], row["squad"], row["wind"]) == (7, 2, 10, 2, None)
    assert index["cuts"] == []                                # too few competitions to band
