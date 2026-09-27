"""Age curves: how champions' qualification scores rose with age, to set an archer's own against.

For each Olympic-distance event (recurve 70 m, compound 50 m, men and women) the
benchmark is its latest medallists: the Olympic Games for recurve, and - compound not
being Olympic until 2028 - the latest senior World Championships for compound. Each
curve is a medallist's full 720 rounds in the World Archery archive (2016 on), at or
above the 400 floor, averaged per year of age; the page draws a spline through them.
An archer's own curve is built the same way from their counted rounds.

Published once as page "champions"; each archer document carries its own curve.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from statistics import fmean
from typing import Iterable

from database.connection import fetch_all
from webapp_publisher.categories import category_key
from webapp_publisher.facts import FLOOR

#: The events an age curve is drawn for: the Olympic distances.
AGE_CURVE_EVENTS = ("RM70", "RW70", "CM50", "CW50")
_MEDAL_ORDER = {"Gold": 0, "Silver": 1, "Bronze": 2}

MEDALLISTS_SQL = """
    select distinct on (e.bow_style, e.gender, f.medal) c.name as competition, c.start_date, c.level,
           e.bow_style::text as bow, e.gender::text as gender, e.distance_m, f.medal,
           w.wa_athlete_id, w.name, w.noc, w.date_of_birth
    from wa_final_ranks f
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w using (wa_athlete_id)
    where f.medal is not null and e.distance_m in (50, 70) and (e.age_level is null or e.age_level ilike 'senior%%')
      and ((e.bow_style = 'Recurve' and e.distance_m = 70 and c.level = 'Olympic Games')
           or (e.bow_style = 'Compound' and e.distance_m = 50 and c.level = 'World Championships'
               and c.name not ilike '%%youth%%'))
    order by e.bow_style, e.gender, f.medal, c.start_date desc
"""
SCORES_SQL = """
    select q.wa_athlete_id, c.start_date as day, q.total
    from wa_qualification q
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    where q.wa_athlete_id = any(%s) and e.distance_m = %s and q.total >= %s
      and coalesce(q.distances_recorded, 2) >= 2
"""


def age_at(dob: date, day: date) -> float:
    return (day - dob).days / 365.25


def age_bins(points: Iterable[tuple[float, float]]) -> list[dict]:
    """(age, score) pairs averaged per year of age: the mean age and mean score of each year."""
    years: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for age, score in points:
        years[int(age)].append((age, score))
    return [{"age": round(fmean(a for a, _ in pts), 2), "score": round(fmean(s for _, s in pts), 1), "n": len(pts)}
            for _, pts in sorted(years.items())]


def build_champions(medallists: list[dict], scores: list[dict]) -> dict:
    by_athlete: dict[str, list[dict]] = defaultdict(list)
    for s in scores:
        by_athlete[s["wa_athlete_id"]].append(s)
    out: dict[str, dict] = {}
    for m in sorted(medallists, key=lambda m: _MEDAL_ORDER.get(m["medal"], 9)):
        key = category_key(m["bow"], m["gender"], m["distance_m"])
        if key not in AGE_CURVE_EVENTS or m["date_of_birth"] is None:
            continue
        pts = [(age_at(m["date_of_birth"], s["day"]), float(s["total"])) for s in by_athlete[m["wa_athlete_id"]]]
        if not pts:
            continue
        event = out.setdefault(key, {"source": m["competition"], "year": m["start_date"].year,
                                     "olympic": m["level"] == "Olympic Games", "medallists": []})
        event["medallists"].append({"name": m["name"], "noc": m["noc"], "medal": m["medal"],
                                    "born": m["date_of_birth"].isoformat(), "rounds": len(pts), "curve": age_bins(pts)})
    return out


def load_champions() -> dict:
    medallists = fetch_all(MEDALLISTS_SQL)
    scores = []
    for distance in (50, 70):
        ids = [m["wa_athlete_id"] for m in medallists if m["distance_m"] == distance]
        if ids:
            scores += fetch_all(SCORES_SQL, (ids, distance, FLOOR))
    return build_champions(medallists, scores)
