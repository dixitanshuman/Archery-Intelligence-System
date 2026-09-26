"""The medal race: each archer's running medal tally, competition by competition.

One document per scope (all, national, international) and event (all, or one of the six
the squad board shows), published as page `race-<scope>-<event>`. Each frame is one
competition that awarded a medal in that scope and event, in date order, carrying the
top of the table after it. The browser only animates between frames.

A medal is an archer's best medal in an event (one per event, as the national tally is
counted), individual events only, archers with an AAI id only. International medals are
Indian archers' at World Archery events. Places: most medals, then most golds, then most
silvers, then name.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Iterable

from database.connection import fetch_all
from webapp_publisher.categories import category_key, category_label
from webapp_publisher.documents.squad import SQUAD_EVENTS

SCOPES = ("all", "national", "international")
#: Bars carried per frame: ten on screen, two more so an archer climbing into the ten slides in.
TOP = 12
_RANK = {"Gold": 0, "Silver": 1, "Bronze": 2}

NATIONAL_MEDALS_SQL = """
    select a.aai_id, 'n:' || e.event_id as event_id, 'n:' || c.competition_id as competition_id,
           c.name as competition, c.comp_date as day, e.bow_style::text as bow, e.gender::text as gender,
           e.distance_m, f.medal
    from final_ranks f
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a using (athlete_id)
    where f.medal is not null and c.scope = 'national' and a.aai_id is not null
"""
INTERNATIONAL_MEDALS_SQL = """
    select w.aai_id, 'w:' || e.wa_event_id as event_id, 'w:' || c.wa_competition_id as competition_id,
           c.name as competition, c.start_date as day, e.bow_style::text as bow, e.gender::text as gender,
           e.distance_m, f.medal
    from wa_final_ranks f
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w using (wa_athlete_id)
    where f.medal is not null and w.aai_id is not null
"""


@dataclass(frozen=True, slots=True)
class Medal:
    aai_id: str
    scope: str            # "national" | "international"
    event_id: str
    competition_id: str
    competition: str
    day: date
    category: str | None  # "RM70" ..., None when the event is outside the category keys
    medal: str            # "Gold" | "Silver" | "Bronze"


def medals_from_rows(rows: Iterable[dict], scope: str) -> list[Medal]:
    """One medal per archer per event: the best, should a source list two."""
    best: dict[tuple[str, str], Medal] = {}
    for r in rows:
        if r["medal"] not in _RANK:
            continue
        m = Medal(aai_id=r["aai_id"], scope=scope, event_id=r["event_id"], competition_id=r["competition_id"],
                  competition=r["competition"], day=r["day"],
                  category=category_key(r["bow"], r["gender"], r["distance_m"]), medal=r["medal"])
        key = (m.aai_id, m.event_id)
        if key not in best or _RANK[m.medal] < _RANK[best[key].medal]:
            best[key] = m
    return list(best.values())


def load_medals() -> list[Medal]:
    return (medals_from_rows(fetch_all(NATIONAL_MEDALS_SQL), "national")
            + medals_from_rows(fetch_all(INTERNATIONAL_MEDALS_SQL), "international"))


def _order(tally: dict[str, dict[str, int]], names: dict[str, str]) -> list[str]:
    return sorted(tally, key=lambda a: (-tally[a]["total"], -tally[a]["gold"], -tally[a]["silver"], names.get(a, a)))


def build_race(medals: list[Medal], scope: str, event: str, names: dict[str, str]) -> dict:
    """The frames of one race: every competition that awarded a medal here, oldest first."""
    chosen = [m for m in medals if (scope == "all" or m.scope == scope) and (event == "all" or m.category == event)]
    by_comp: dict[str, list[Medal]] = defaultdict(list)
    for m in chosen:
        by_comp[m.competition_id].append(m)
    comps = sorted(by_comp, key=lambda c: (by_comp[c][0].day, c))
    tally: dict[str, dict[str, int]] = defaultdict(lambda: {"gold": 0, "silver": 0, "bronze": 0, "total": 0})
    frames = []
    for cid in comps:
        won = by_comp[cid]
        for m in won:
            tally[m.aai_id][m.medal.lower()] += 1
            tally[m.aai_id]["total"] += 1
        top = _order(tally, names)[:TOP]
        first = won[0]
        frames.append({
            "day": first.day.isoformat(), "competition": first.competition, "scope": first.scope,
            "medals": len(won), "winners": sorted({m.aai_id for m in won}),
            "rows": [{"id": a, **tally[a]} for a in top],
        })
    return {"scope": scope, "event": event,
            "label": "All events" if event == "all" else category_label(event),
            "frames": frames, "medals": len(chosen), "archers": len(tally),
            "champion": frames[-1]["rows"][0] if frames else None}


def build_races(medals: list[Medal], people: dict[str, dict]) -> list[tuple[str, dict]]:
    """Every scope and event: (page key, document). Each document names the archers it shows."""
    names = {a: p["name"] for a, p in people.items()}
    out = []
    for scope in SCOPES:
        for event in ("all", *SQUAD_EVENTS):
            race = build_race(medals, scope, event, names)
            shown = sorted({row["id"] for f in race["frames"] for row in f["rows"]})
            race["archers_shown"] = {a: people.get(a, {"name": a, "state": None, "vbf": False}) for a in shown}
            out.append((f"race-{scope}-{event}", race))
    return out
