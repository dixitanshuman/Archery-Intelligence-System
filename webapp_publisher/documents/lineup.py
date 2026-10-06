"""The squad on the range: a team line-up per event, as a football squad screen lays out a formation.

Each of the six squad events ranks its rated squad members; a team of size k is the first k.
Archery's team events are three archers, so 3 is the default, but the page can change it
from 1 to MAX_TEAM, so every figure that depends on the size is published for every size:
each lane's team rating (the mean of its team), the overall squad rating (the mean of every
place on the line) and how many archers stand on it. Reserves are everyone not on the line,
at their main event. Cards come from `cards`, so a line-up card and a Funlytics card are
the same card. Nothing here recomputes a rating.
"""

from __future__ import annotations

from statistics import fmean

from webapp_publisher.documents.cards import _card, _main, _ranks
from webapp_publisher.documents.squad import SQUAD_EVENTS

TEAM_SIZE = 3
MAX_TEAM = 6


def _mean(values: list[float]) -> float | None:
    return round(fmean(values), 1) if values else None


def build_lineup(archer_docs: list[dict], boards: list[tuple[str, str, dict]]) -> dict:
    squad = [d for d in archer_docs if d["vbf"] and d["categories"]]
    ranks = _ranks(boards)
    lanes = []
    for key in SQUAD_EVENTS:
        rated = [(d, c) for d in squad for c in d["categories"]
                 if c["key"] == key and c["rating"] and c["rating"]["final_points"] is not None]
        rated.sort(key=lambda dc: (-dc[1]["rating"]["final_points"], dc[0]["name"]))
        ranked = [_card(d, c, ranks) for d, c in rated]
        lanes.append({
            "key": key, "label": ranked[0]["label"] if ranked else key, "distance": int(key[2:]), "ranked": ranked,
            # team_ratings[k - 1]: the mean of the first k (of however many there are).
            "team_ratings": [_mean([r["rating"] for r in ranked[:k]]) for k in range(1, MAX_TEAM + 1)],
        })
    overall, on_line = [], []
    for k in range(1, MAX_TEAM + 1):
        places = [r for lane in lanes for r in lane["ranked"][:k]]
        overall.append(_mean([r["rating"] for r in places]))
        on_line.append(len({r["id"] for r in places}))
    mains = sorted((_card(d, main, ranks) for d in squad if (main := _main(d)) is not None),
                   key=lambda c: (-c["rating"], c["name"]))
    unrated = sorted(d["name"] for d in squad if _main(d) is None)
    return {"lanes": lanes, "mains": mains, "unrated": unrated, "team_size": TEAM_SIZE, "max_team": MAX_TEAM,
            "overall": overall, "on_line": on_line, "members": len(squad)}
