"""Competition pages: every national competition, how hard its day was, and what happened.

National only (operator, 2026-09-27). One document per competition (kind "competition",
key its id) and an index (page "competitions"). A competition page carries the weather
while it was shot, its tough-day index overall and per event (see `conditions`), each
event's podium and full qualification list, and the squad's results. Weather is Rita
Reporter's Open-Meteo lookup and is context, never a cause; where the venue cannot be
placed, there is none.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from statistics import median
from typing import Iterable

from database.connection import fetch_all
from utils.logger import get_logger
from webapp_publisher.categories import category_key, category_label
from webapp_publisher.conditions import Conditions, _cuts, band, competition_index
from webapp_publisher.facts import Round

logger = get_logger(__name__)

COMPETITIONS_SQL = """
    select competition_id, name, comp_date, date_to, venue, competition_type
    from competitions where scope = 'national'
"""
EVENTS_SQL = """
    select e.event_id, e.competition_id, e.bow_style::text as bow, e.gender::text as gender, e.age_level, e.distance_m
    from events e join competitions c using (competition_id) where c.scope = 'national'
"""
_AGE_ORDER = {"Senior": 0, "Junior": 1, "Sub Junior": 2}
_MEDALS = ("Gold", "Silver", "Bronze")


def load_competitions() -> tuple[list[dict], list[dict]]:
    return fetch_all(COMPETITIONS_SQL), fetch_all(EVENTS_SQL)


def load_weather(competitions: list[dict]) -> dict[int, dict | None]:
    """Conditions over the shooting hours, per competition; None where they cannot be had."""
    from rita_reporter.weather import fetch_weather
    out: dict[int, dict | None] = {}
    for c in competitions:
        try:
            w = fetch_weather(c["venue"] or "", c["comp_date"], c["date_to"] or c["comp_date"])
        except Exception as exc:                    # a network failure costs the weather, not the publish
            logger.warning("No weather for %s: %s", c["name"], exc)
            out[c["competition_id"]] = None
            continue
        out[c["competition_id"]] = ({
            "place": w.place, "temperature": w.mean_temperature, "humidity": w.mean_humidity,
            "wind": w.mean_wind, "gust": w.peak_gust, "rain": w.total_rain, "wind_band": w.wind_band,
            "days": [{"day": d.day.isoformat(), "wind": d.wind_kmh, "gust": d.wind_gust_kmh,
                      "direction": d.wind_direction, "temperature": d.temperature_c, "rain": d.rain_mm} for d in w.days],
        } if w.available else None)
    return out


def _event_label(key: str, age: str | None) -> str:
    return f"{category_label(key)} · {age}" if age else category_label(key)


def _row(r: Round, people: dict[str, dict], conditions: Conditions) -> dict:
    p = people.get(r.aai_id, {})
    return {"id": r.aai_id, "name": p.get("name", r.aai_id), "state": p.get("state"), "vbf": bool(p.get("vbf")),
            "score": r.score, "rounds": r.rounds, "rank": r.rank, "finish": r.finish, "medal": r.medal,
            "vs_usual": conditions.usual.get((r.aai_id, r.event_id))}


def _order(row: dict) -> tuple:
    return (row["rank"] is None, row["rank"] or 0, row["score"] is None, -(row["score"] or 0), row["name"])


def build_competitions(competitions: list[dict], events: list[dict], rounds: Iterable[Round],
                       conditions: Conditions, people: dict[str, dict],
                       weather: dict[int, dict | None]) -> tuple[list[tuple[str, dict]], dict]:
    """(key, document) per competition, and the index."""
    meta = {f"n:{e['event_id']}": e for e in events}
    by_comp: dict[str, dict[str, list[Round]]] = defaultdict(lambda: defaultdict(list))
    for r in rounds:
        if r.archive == "national" and r.event_id in meta:
            by_comp[r.competition_id][r.event_id].append(r)

    indices = {cid: competition_index(conditions, evs) for cid, evs in by_comp.items()}
    comp_cuts = _cuts([v for v in indices.values() if v is not None])
    conditions.competition_cuts = comp_cuts

    docs, listing = [], []
    for c in competitions:
        cid = f"n:{c['competition_id']}"
        evs = by_comp.get(cid)
        if not evs:
            continue
        event_docs = []
        for eid, field in evs.items():
            e = meta[eid]
            key = category_key(e["bow"], e["gender"], e["distance_m"])
            if key is None:
                continue
            rows = sorted((_row(r, people, conditions) for r in field), key=_order)
            scored = sorted((r.score for r in field if r.counts), reverse=True)
            cond = conditions.events.get(eid)
            event_docs.append({
                "event_id": eid, "category": key, "age": e["age_level"], "label": _event_label(key, e["age_level"]),
                "field": len(field), "leader": scored[0] if scored else None,
                "top8": round(sum(scored[:8]) / len(scored[:8]), 1) if len(scored) >= 8 else None,
                "index": cond["index"] if cond else None, "band": cond["band"] if cond else None,
                "measured": cond["measured"] if cond else 0,
                "podium": sorted(({"medal": r["medal"], "id": r["id"], "name": r["name"], "vbf": r["vbf"]}
                                  for r in rows if r["medal"] in _MEDALS), key=lambda p: _MEDALS.index(p["medal"])),
                "rows": rows,
            })
        event_docs.sort(key=lambda ev: (ev["category"][0] != "R", ev["category"][1], -int(ev["category"][2:]),
                                        _AGE_ORDER.get(ev["age"], 9), ev["label"]))
        index = indices.get(cid)
        squad = sorted(({**row, "event": ev["label"], "category": ev["category"], "event_index": ev["index"]}
                        for ev in event_docs for row in ev["rows"] if row["vbf"]),
                       key=lambda s: (s["medal"] not in _MEDALS, _MEDALS.index(s["medal"]) if s["medal"] in _MEDALS else 0,
                                      s["finish"] is None, s["finish"] or 0, s["name"]))
        medals = {m.lower(): sum(1 for s in squad if s["medal"] == m) for m in _MEDALS}
        doc = {
            "id": c["competition_id"], "name": c["name"], "day": c["comp_date"].isoformat(),
            "date_to": c["date_to"].isoformat() if c["date_to"] else None, "type": c["competition_type"],
            "venue": c["venue"], "weather": weather.get(c["competition_id"]),
            "index": index, "band": band(index, comp_cuts), "events": event_docs, "squad": squad, "squad_medals": medals,
        }
        docs.append((str(c["competition_id"]), doc))
        listing.append({
            "id": c["competition_id"], "name": c["name"], "day": doc["day"], "type": c["competition_type"],
            "venue": c["venue"], "index": index, "band": doc["band"], "events": len(event_docs),
            "archers": len({row["id"] for ev in event_docs for row in ev["rows"]}),
            "squad": len({s["id"] for s in squad}), "squad_medals": medals,
            "wind": (doc["weather"] or {}).get("wind"), "wind_band": (doc["weather"] or {}).get("wind_band"),
        })
    listing.sort(key=lambda x: (x["day"], x["id"]), reverse=True)
    points = [{"id": d["id"], "name": d["name"], "day": d["day"], "wind": d["weather"]["wind"], "index": d["index"], "band": d["band"]}
              for _, d in docs if d["weather"] and d["weather"].get("wind") is not None and d["index"] is not None]
    return docs, {"competitions": listing, "cuts": comp_cuts, "event_cuts": conditions.event_cuts,
                  "venues": build_venues([d for _, d in docs], comp_cuts),
                  "wind_points": points, "wind_fit": wind_fit(points)}


#: A wind fit needs this many competitions to say anything.
MIN_FIT = 8


def wind_fit(points: list[dict]) -> dict | None:
    """How the day's index moves with the wind: Pearson's r, and the least-squares line
    (points of index per km/h of mean wind) the chart draws."""
    if len(points) < MIN_FIT:
        return None
    xs = [p["wind"] for p in points]
    ys = [p["index"] for p in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    if sxx == 0 or syy == 0:
        return None
    slope = sxy / sxx
    return {"r": round(sxy / (sxx * syy) ** 0.5, 2), "slope": round(slope, 2), "intercept": round(my - slope * mx, 2),
            "n": len(points), "wind_min": min(xs), "wind_max": max(xs)}


def venue_key(doc: dict) -> str:
    """Where a competition was shot. The weather lookup's resolved place, which has been checked
    against every venue string, merges the spellings of one ground ("DDA YAMUNA SPORTS COMPLEX,
    DELHI", "Yamuna Sports Complex, Surajmal Vihar, Delhi"); without it, the tidied venue text."""
    if doc["weather"] and doc["weather"].get("place"):
        return doc["weather"]["place"]
    text = (doc["venue"] or "Unknown venue").strip()
    text = text[3:] if text.lower().startswith("at ") else text
    return ", ".join(part.strip() for part in text.split(",") if part.strip())


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def build_venues(docs: list[dict], cuts: list[float]) -> list[dict]:
    """Every venue: its competitions, how tough it plays (the median of their day indices), and its weather."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        groups[venue_key(d)].append(d)
    out = []
    for place, ds in groups.items():
        ds.sort(key=lambda d: d["day"])
        indices = [d["index"] for d in ds if d["index"] is not None]
        wx = [d["weather"] for d in ds if d["weather"]]
        typical = round(median(indices), 1) if indices else None
        out.append({
            "place": place, "competitions": len(ds), "first": ds[0]["day"], "last": ds[-1]["day"],
            "index": typical, "band": band(typical, cuts), "measured": len(indices),
            "toughest": min(indices) if indices else None, "kindest": max(indices) if indices else None,
            "wind": _mean([w["wind"] for w in wx if w.get("wind") is not None]),
            "gust": max((w["gust"] for w in wx if w.get("gust") is not None), default=None),
            "temperature": _mean([w["temperature"] for w in wx if w.get("temperature") is not None]),
            "rain": round(sum(w.get("rain") or 0 for w in wx), 1) if wx else None,
            "squad_medals": {m: sum(d["squad_medals"][m] for d in ds) for m in ("gold", "silver", "bronze")},
            "list": [{"id": d["id"], "name": d["name"], "day": d["day"], "index": d["index"], "band": d["band"]}
                     for d in reversed(ds)],
        })
    out.sort(key=lambda v: (v["index"] is None, v["index"] if v["index"] is not None else 0, v["place"]))
    return out
