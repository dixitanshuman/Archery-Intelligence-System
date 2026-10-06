"""Where an archer stands in a season's national field, for every national filter value.

The field for a category, season and filter value is every archer with a counted
national score there, each placed by their season's best. The archery season runs
1 April to 31 March. Archers without an AAI id (43 in the 2026-09 archive) have no
facts, so they are not in the field.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Iterable

from webapp_publisher.facts import Round

#: The filter values a national field exists for.
NATIONAL_FILTERS = ("all", "national", "nrt", "trial", "nationals", "final_nrt", "khelo", "national_games")
#: Histogram band, in points.
BIN = 10

Key = tuple[str, str, str]     # (category, season, filter value)


def season_of(day: date) -> str:
    """The archery season: 23 July 2025 is in 2025-26, and so is 31 March 2026."""
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


@dataclass(slots=True)
class Standings:
    bests: dict[Key, dict[str, float]]            # each archer's season best
    ordered: dict[Key, list[float]]               # every season best, ascending
    bins: dict[Key, list[dict]]                   # the field as a histogram
    seasons: dict[tuple[str, str, str], list[str]]  # (aai id, category, value) -> seasons, newest first


def _bins(ascending: list[float]) -> list[dict]:
    lo = int(ascending[0] // BIN * BIN)
    hi = int(ascending[-1] // BIN * BIN)
    return [{"lo": b, "n": bisect_left(ascending, b + BIN) - bisect_left(ascending, b)}
            for b in range(lo, hi + BIN, BIN)]


def build_standings(rounds: Iterable[Round]) -> Standings:
    bests: dict[Key, dict[str, float]] = defaultdict(dict)
    for r in rounds:
        if r.archive != "national" or not r.counts:
            continue
        season = season_of(r.day)
        for value in r.filters:
            cell = bests[(r.category, season, value)]
            if r.score > cell.get(r.aai_id, float("-inf")):
                cell[r.aai_id] = r.score
    seasons: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for (category, season, value), cell in bests.items():
        for aai_id in cell:
            seasons[(aai_id, category, value)].add(season)
    ordered = {key: sorted(cell.values()) for key, cell in bests.items()}
    return Standings(bests=dict(bests), ordered=ordered,
                     bins={key: _bins(values) for key, values in ordered.items()},
                     seasons={key: sorted(s, reverse=True) for key, s in seasons.items()})


def standing(s: Standings, aai_id: str, category: str, value: str) -> dict | None:
    """Their season best, rank and field size for every season, newest first, plus the
    latest season's histogram and the band their best falls in. Tied archers share a rank."""
    seasons = s.seasons.get((aai_id, category, value))
    if not seasons:
        return None
    rows = []
    for season in seasons:
        key = (category, season, value)
        mine = s.bests[key][aai_id]
        ordered = s.ordered[key]
        rows.append({"season": season, "best": round(mine, 1),
                     "rank": 1 + len(ordered) - bisect_right(ordered, mine), "of": len(ordered)})
    latest = (category, seasons[0], value)
    return {"seasons": rows, "bins": s.bins[latest], "bin": BIN,
            "mine": int(s.bests[latest][aai_id] // BIN * BIN)}
