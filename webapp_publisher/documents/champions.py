"""Age curves: how champions' qualification scores rose with age, to set an archer's own against.

For each Olympic-distance event (recurve 70 m, compound 50 m, men and women) the
benchmark is its latest medallists: the Olympic Games for recurve, and - compound not
being Olympic until 2028 - the latest senior World Championships for compound. Each
curve is a medallist's full 720 rounds in the World Archery archive (2016 on), at or
above the 400 floor, averaged per year of age; the page draws a spline through them.
An archer's own curve is built the same way from their counted rounds.

One set of curves is built per age band, so an archer is set against the champions of their own
category. A medallist's event age level maps onto the archer's categories (analysis.categories):
Sub Junior -> U-18, Junior -> U-21, Senior (or none recorded) -> 21 or above. The band's benchmark
championship is the latest World Archery Youth Championships podium for U-18 and U-21, in
place of the Olympic Games / senior World Championships the senior band uses. Sub Junior recurve
is shot at 60 m, which has no age curve, so the U-18 band has no recurve medallists: it is published
empty, with its coverage, and never filled from another band.

Published once as page "champions"; each archer document carries its own curve and the band it
belongs to. Each event's own fields are the senior band's, unchanged; "bands" holds all three.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from statistics import fmean
from typing import Iterable

from analysis.categories import SENIOR_CATEGORY, U18, U21
from database.connection import fetch_all
from webapp_publisher.categories import category_key
from webapp_publisher.facts import FLOOR

#: The events an age curve is drawn for: the Olympic distances.
AGE_CURVE_EVENTS = ("RM70", "RW70", "CM50", "CW50")
_MEDAL_ORDER = {"Gold": 0, "Silver": 1, "Bronze": 2}
#: The age bands, youngest first, and how the page names them.
BANDS = (U18, U21, SENIOR_CATEGORY)
BAND_LABELS = {U18: "Sub Junior", U21: "Junior", SENIOR_CATEGORY: "Senior"}


#: A band with no medallists at an event's distance may borrow another band's set, and only these.
#: Sub Junior recurve is shot at 60 m, so a U-18 archer at 70 m has no champions of their own; the
#: rating does the same, measuring a U-18 archer at 70 m against the U-21 70 m benchmark.
FALLBACK_BAND = {U18: U21}


def curve_band(champions: dict | None, key: str, own: str | None) -> tuple[str | None, str | None]:
    """(band whose champions are shown, band the archer is really in when that differs).

    The archer's own band stands whenever it has medallists. Only an empty own band with an entry in
    FALLBACK_BAND whose target has medallists is substituted - never a chain, never silently: the
    second value names the band the archer is in."""
    bands = ((champions or {}).get(key) or {}).get("bands") or {}
    if own is None or bands.get(own, {}).get("medallists", True):
        return own, None
    target = FALLBACK_BAND.get(own)
    if target is not None and bands.get(target, {}).get("medallists"):
        return target, own
    return own, None


def band_of(age_level: str | None) -> str:
    """The archer category a medallist's event age level belongs to. No level recorded is read as
    senior, as the senior query always has."""
    level = (age_level or "").strip().casefold()
    if level.startswith("sub junior"):
        return U18
    if level.startswith("junior"):
        return U21
    return SENIOR_CATEGORY


MEDALLISTS_SQL = """
    select distinct on (band, e.bow_style, e.gender, f.medal) c.name as competition, c.start_date, c.level,
           e.age_level, e.bow_style::text as bow, e.gender::text as gender, e.distance_m, f.medal,
           w.wa_athlete_id, w.name, w.noc, w.date_of_birth,
           case when e.age_level ilike 'sub junior%%' then 'U-18' when e.age_level ilike 'junior%%' then 'U-21'
                else '21 or above' end as band
    from wa_final_ranks f
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w using (wa_athlete_id)
    where f.medal is not null and e.distance_m in (50, 70)
      and (
        ((e.age_level is null or e.age_level ilike 'senior%%')
         and ((e.bow_style = 'Recurve' and e.distance_m = 70 and c.level = 'Olympic Games')
              or (e.bow_style = 'Compound' and e.distance_m = 50 and c.level = 'World Championships'
                  and c.name not ilike '%%youth%%')))
        or ((e.age_level ilike 'junior%%' or e.age_level ilike 'sub junior%%')
            and c.level = 'World Championships' and c.name ilike '%%youth%%'
            and ((e.bow_style = 'Recurve' and e.distance_m = 70) or (e.bow_style = 'Compound' and e.distance_m = 50))))
    order by band, e.bow_style, e.gender, f.medal, c.start_date desc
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


def _coverage(medallists: list[dict]) -> dict:
    """How much a band's curves rest on: medallists, their rounds, and the ages the curves reach."""
    ages = [b["age"] for m in medallists for b in m["curve"]]
    return {"medallists": len(medallists), "rounds": sum(m["rounds"] for m in medallists),
            "ages": [min(ages), max(ages)] if ages else None}


def _empty_event() -> dict:
    return {"source": None, "year": None, "olympic": False, "medallists": []}


def _band(band: str, event: dict | None) -> dict:
    event = event or _empty_event()
    return {"band": band, "label": BAND_LABELS[band], **event, "coverage": _coverage(event["medallists"])}


def build_champions(medallists: list[dict], scores: list[dict]) -> dict:
    """Per event, the senior band's source, year, olympic flag and medallists, as ever, plus "bands":
    all three age bands in the same shape with their coverage. A band with no medallists is empty."""
    by_athlete: dict[str, list[dict]] = defaultdict(list)
    for s in scores:
        by_athlete[s["wa_athlete_id"]].append(s)
    events: dict[tuple[str, str], dict] = {}
    for m in sorted(medallists, key=lambda m: _MEDAL_ORDER.get(m["medal"], 9)):
        key = category_key(m["bow"], m["gender"], m["distance_m"])
        if key not in AGE_CURVE_EVENTS or m["date_of_birth"] is None:
            continue
        pts = [(age_at(m["date_of_birth"], s["day"]), float(s["total"])) for s in by_athlete[m["wa_athlete_id"]]]
        if not pts:
            continue
        event = events.setdefault((key, band_of(m.get("age_level"))), {
            "source": m["competition"], "year": m["start_date"].year,
            "olympic": m["level"] == "Olympic Games", "medallists": []})
        event["medallists"].append({"name": m["name"], "noc": m["noc"], "medal": m["medal"],
                                    "born": m["date_of_birth"].isoformat(), "rounds": len(pts), "curve": age_bins(pts)})
    out: dict[str, dict] = {}
    for key in AGE_CURVE_EVENTS:
        if not any(k == key for k, _ in events):
            continue
        out[key] = {**(events.get((key, SENIOR_CATEGORY)) or _empty_event()),
                    "bands": {band: _band(band, events.get((key, band))) for band in BANDS}}
    return out


#: Each medallist's qualification total and elimination arrow points at the championship where
#: they won it. Recurve: the latest Olympic Games and senior World Championships. Compound, not
#: Olympic until 2028: the latest senior World Championships and World Cup Final (which has no
#: ranking round, so no qualification average).
ARROW_BENCHMARKS_SQL = """
    with medal_events as (
        select distinct on (e.bow_style, e.gender, kind) e.wa_event_id, c.name as competition, c.start_date,
               e.bow_style::text as bow, e.gender::text as gender, e.distance_m,
               case when c.level = 'Olympic Games' then 'Olympics'
                    when c.level = 'World Championships' then 'World Championships'
                    else 'World Cup Final' end as kind
        from wa_events e join wa_competitions c using (wa_competition_id)
        where (e.age_level is null or e.age_level ilike 'senior%%')
          and ((e.bow_style = 'Recurve' and e.distance_m = 70
                and (c.level = 'Olympic Games' or (c.level = 'World Championships' and c.name not ilike '%%youth%%')))
               or (e.bow_style = 'Compound' and e.distance_m = 50
                   and ((c.level = 'World Championships' and c.name not ilike '%%youth%%')
                        or (c.level = 'World Cup' and c.name ilike '%%final%%'))))
          and exists (select 1 from wa_final_ranks f where f.wa_event_id = e.wa_event_id and f.medal is not null)
        order by e.bow_style, e.gender, kind, c.start_date desc
    )
    select me.competition, me.kind, me.start_date, me.bow, me.gender, me.distance_m, f.medal, w.name,
           (select q.total from wa_qualification q
             where q.wa_event_id = me.wa_event_id and q.wa_athlete_id = f.wa_athlete_id) as qual,
           (select sum(a.arrow_value) from wa_match_arrows a join wa_elimination_matches x using (wa_match_id)
             where x.wa_event_id = me.wa_event_id and a.wa_athlete_id = f.wa_athlete_id and not a.is_shoot_off) as points,
           (select count(*) from wa_match_arrows a join wa_elimination_matches x using (wa_match_id)
             where x.wa_event_id = me.wa_event_id and a.wa_athlete_id = f.wa_athlete_id and not a.is_shoot_off) as arrows
    from medal_events me
    join wa_final_ranks f using (wa_event_id)
    join wa_athletes w using (wa_athlete_id)
    where f.medal is not null
"""
QUAL_ARROWS = 72


def build_arrow_benchmarks(rows: list[dict]) -> dict[str, list[dict]]:
    """Per event: each championship's medallists' qualification arrow average (their totals over
    72 arrows each) and elimination arrow average (all their match arrows, shoot-offs excluded)."""
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        key = category_key(r["bow"], r["gender"], r["distance_m"])
        if key in AGE_CURVE_EVENTS:
            groups[(key, r["kind"])].append(r)
    out: dict[str, list[dict]] = defaultdict(list)
    for (key, kind), rs in groups.items():
        quals = [r["qual"] for r in rs if r["qual"]]
        points = sum(r["points"] or 0 for r in rs)
        arrows = sum(r["arrows"] or 0 for r in rs)
        olympic = kind == "Olympics"
        out[key].append({
            "short": {"Olympics": "OG", "World Championships": "WC", "World Cup Final": "WCF"}[kind], "olympic": olympic,
            "label": f"{kind} {rs[0]['start_date'].year}", "competition": rs[0]["competition"],
            "year": rs[0]["start_date"].year,
            "qual": round(sum(quals) / (QUAL_ARROWS * len(quals)), 2) if quals else None,
            "elim": round(points / arrows, 2) if arrows else None,
            "medallists": [{"name": r["name"], "medal": r["medal"],
                            "qual": round(r["qual"] / QUAL_ARROWS, 2) if r["qual"] else None,
                            "elim": round(r["points"] / r["arrows"], 2) if r["arrows"] else None}
                           for r in sorted(rs, key=lambda r: _MEDAL_ORDER.get(r["medal"], 9))],
        })
    order = {"OG": 0, "WC": 1, "WCF": 2}
    for key in out:
        out[key].sort(key=lambda b: order[b["short"]])      # the Olympics, the Worlds, the World Cup Final
    return dict(out)


def load_arrow_benchmarks() -> dict[str, list[dict]]:
    return build_arrow_benchmarks(fetch_all(ARROW_BENCHMARKS_SQL))


def load_champions() -> dict:
    medallists = fetch_all(MEDALLISTS_SQL)
    scores = []
    for distance in (50, 70):
        ids = [m["wa_athlete_id"] for m in medallists if m["distance_m"] == distance]
        if ids:
            scores += fetch_all(SCORES_SQL, (ids, distance, FLOOR))
    return build_champions(medallists, scores)
