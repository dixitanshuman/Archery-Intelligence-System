"""The squad on the range: a team line-up per event, as a football squad screen lays out a formation.

Archery's team events are three archers, so each of the six squad events fields its three
best-rated squad members, the "team"; its team rating is their mean. Everyone not in any
team is a reserve, shown at their main event. The overall squad rating is the mean of every
archer on the line. Cards come from `cards`, so a line-up card and a Fun analytics card are
the same card. Nothing here recomputes a rating.
"""

from __future__ import annotations

from statistics import fmean

from webapp_publisher.documents.cards import _card, _main, _ranks
from webapp_publisher.documents.squad import SQUAD_EVENTS

TEAM_SIZE = 3


def _distance(key: str) -> int:
    return int(key[2:])


def build_lineup(archer_docs: list[dict], boards: list[tuple[str, str, dict]]) -> dict:
    squad = [d for d in archer_docs if d["vbf"] and d["categories"]]
    ranks = _ranks(boards)
    lanes, on_line = [], set()
    for key in SQUAD_EVENTS:
        rated = [(d, c) for d in squad for c in d["categories"]
                 if c["key"] == key and c["rating"] and c["rating"]["final_points"] is not None]
        rated.sort(key=lambda dc: (-dc[1]["rating"]["final_points"], dc[0]["name"]))
        team = [_card(d, c, ranks) for d, c in rated[:TEAM_SIZE]]
        on_line |= {t["id"] for t in team}
        lanes.append({
            "key": key, "label": team[0]["label"] if team else key, "distance": _distance(key),
            "team": team, "open": TEAM_SIZE - len(team), "depth": len(rated),
            "team_rating": round(fmean(t["rating"] for t in team), 1) if team else None,
        })
    starters = [t for lane in lanes for t in lane["team"]]
    reserves = sorted((_card(d, main, ranks) for d in squad if d["aai_id"] not in on_line and (main := _main(d)) is not None),
                      key=lambda k: (-k["rating"], k["name"]))
    unrated = sorted(d["name"] for d in squad if d["aai_id"] not in on_line and _main(d) is None)
    return {
        "lanes": lanes, "reserves": reserves, "unrated": unrated, "team_size": TEAM_SIZE,
        "overall": round(fmean(t["rating"] for t in starters), 1) if starters else None,
        "on_line": len({t["id"] for t in starters}), "members": len(squad),
    }
