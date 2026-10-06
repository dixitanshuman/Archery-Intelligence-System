"""Home: the latest competition's podiums, the top rated per category, the biggest risers.

"Latest" is the most recently *ingested* national competition: by the source
document's extraction date (Asia/Kolkata), never loaded_at, which a refresh
rewrites for every document. Within one ingest day, the competition with the
later comp_date wins. Top rated and risers read the leaderboards and the
pipeline's own ratings; nothing here recomputes a rating.
"""

from __future__ import annotations

from database.connection import fetch_all, fetch_one
from webapp_publisher.categories import category_key, category_label
from webapp_publisher.documents.leaderboard import LEADERBOARD_CATEGORIES
from webapp_publisher.names import tidy_name

TOP_N = 5
RISERS = 8
_AGE_ORDER = {"Senior": 0, "Junior": 1, "Sub Junior": 2}
_MEDAL_ORDER = {"Gold": 0, "Silver": 1, "Bronze": 2}

LATEST_SQL = """
    select c.competition_id, c.name, c.comp_date, c.competition_type
    from competitions c
    join source_documents sd on sd.source_document_id = c.source_document_id
    where c.scope = 'national'
    order by (sd.extracted_at at time zone 'Asia/Kolkata')::date desc nulls last, c.comp_date desc
    limit 1
"""

PODIUM_SQL = """
    select e.bow_style::text as bow, e.gender::text as gender, e.age_level, e.distance_m,
           f.medal, a.aai_id, a.display_name, f.athlete_name
    from final_ranks f
    join events e using (event_id)
    left join athletes a using (athlete_id)
    where e.competition_id = %s and f.medal is not null
"""


def load_latest() -> tuple[dict | None, list[dict]]:
    latest = fetch_one(LATEST_SQL)
    rows = fetch_all(PODIUM_SQL, (latest["competition_id"],)) if latest else []
    return (dict(latest) if latest else None), rows


def _category_order(key: str) -> int:
    return LEADERBOARD_CATEGORIES.index(key) if key in LEADERBOARD_CATEGORIES else len(LEADERBOARD_CATEGORIES)


def podiums(rows: list[dict], vbf: frozenset[str] = frozenset()) -> list[dict]:
    events: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = category_key(row["bow"], row["gender"], row["distance_m"])
        if key is None:
            continue
        event = events.setdefault((key, row["age_level"]), {
            "category": key, "label": f"{category_label(key)} · {row['age_level']}", "podium": []})
        event["podium"].append({"medal": row["medal"], "id": row["aai_id"],
                                "name": tidy_name(row["display_name"] or row["athlete_name"]),
                                "vbf": row["aai_id"] in vbf})
    for event in events.values():
        event["podium"].sort(key=lambda p: _MEDAL_ORDER.get(p["medal"], 9))
    order = sorted(events, key=lambda k: (_category_order(k[0]), k[0], _AGE_ORDER.get(k[1], 9), k[1]))
    return [events[k] for k in order]


def top_rated(boards: list[tuple[str, str, dict]]) -> list[dict]:
    alls = {key: board for key, value, board in boards if value == "all"}
    return [{"key": key, "label": category_label(key),
             "rows": [{"rank": r["rank"], "id": r["id"], "name": r["name"], "state": r["state"],
                       "rating": r["rating"], "vbf": bool(r.get("vbf"))}
                      for r in alls[key]["ranked"] if r["rank"] <= TOP_N]}
            for key in LEADERBOARD_CATEGORIES if key in alls]


def risers(boards: list[tuple[str, str, dict]], ratings: dict) -> list[dict]:
    out = []
    for key, value, board in boards:
        if value != "all":
            continue
        for row in board["ranked"]:
            rating = ratings.get((row["id"], key))
            if not rating or rating["provisional"]:
                continue
            form, consistency = rating["form"]["points"], rating["consistency"]["points"]
            if form is None or consistency is None:
                continue
            out.append({"id": row["id"], "name": row["name"], "category": key, "label": category_label(key),
                        "rating": rating["final_points"], "form": form, "consistency": consistency,
                        "rise": round(form - consistency, 1), "vbf": bool(row.get("vbf"))})
    out.sort(key=lambda r: (-r["rise"], r["name"]))
    return out[:RISERS]


def build_home(latest: dict | None, podium_rows: list[dict], boards: list[tuple[str, str, dict]],
               ratings: dict, vbf: frozenset[str] = frozenset()) -> dict:
    return {
        "latest": ({"competition": latest["name"], "day": latest["comp_date"].isoformat(),
                    "type": latest["competition_type"], "events": podiums(podium_rows, vbf)}
                   if latest else None),
        "top": top_rated(boards),
        "risers": risers(boards, ratings),
    }
