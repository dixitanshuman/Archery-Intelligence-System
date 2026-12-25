"""The leaderboards: one document per category and filter value, plus an index.

Every archer the rating pipeline rated in a category, placed by Final Points,
which ignores the filter (spec). A filter value's board holds only the archers
with a counted result of that type in the rating's 2-year window, and each
column comes from that archer's own block for the filter, so nothing is
computed twice. Ranked from 3 competitions; below that an archer is listed as
provisional, without a rank. Ties share a rank.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Iterable

from webapp_publisher.categories import category_label
from webapp_publisher.facts import Round
from webapp_publisher.filters import FILTERS
from webapp_publisher.stats import window_start

#: The six categories the spec ranks.
LEADERBOARD_CATEGORIES = ("RM70", "RW70", "RM60", "RW60", "CM50", "CW50")


def active_filters(rounds: Iterable[Round], *, today: date) -> set[tuple[str, str, str]]:
    """(AAI id, category, filter value) for every counted result in the rating window."""
    start = window_start(today)
    return {(r.aai_id, r.category, value)
            for r in rounds if r.counts and r.day >= start for value in r.filters}


def _value(block: dict | None, field: str):
    return block[field] if block else None


def _points(rating: dict, part: str):
    """A rating part's points, or None when the rating has no such part or could not compute it."""
    return (rating.get(part) or {}).get("points")


def _score(rating: dict, part: str):
    """The score a rating part's points were drawn from: the mean of the best rounds for Peak, and
    the equivalent for Consistency and Form. The board shows both, so a reader can see that 674.1
    is what earned 98.6 points against the world benchmark."""
    return (rating.get(part) or {}).get("score")


def leaderboard_row(doc: dict, category: dict, value: str) -> dict:
    stats = category["stats"][value]
    rating = category["rating"]
    return {
        "id": doc["aai_id"], "name": doc["name"], "state": doc["state"], "age": doc["age"],
        "vbf": doc["vbf"], "prov_id": doc["provisional_id"],
        "rating": rating["final_points"], "provisional": rating["provisional"], "rank": None,
        # Counted ROUNDS in the rating's 2-year window, not tournaments: an event with two ranking
        # rounds contributes two. The board labels it "Rated rounds" for that reason.
        "competitions": rating["competitions"],
        "peak": _points(rating, "peak"), "consistency": _points(rating, "consistency"),
        "form": _points(rating, "form"),
        "peak_score": _score(rating, "peak"), "consistency_score": _score(rating, "consistency"),
        "form_score": _score(rating, "form"),
        # How each of those numbers moved with the latest competition; None when it made this rating new.
        "change": rating.get("change"),
        "medals": doc["medals"],
        # Head to head: the win percentage already counts elimination and round robin together, and
        # the arrow average beside it now counts the same two and never qualification.
        "win_pct": _value(stats["match_record"], "win_pct"),
        "h2h_arrow_avg": _value(stats["h2h_arrow_avg"], "value"),
        # Qualification: its own arrow average, and the gap to the field's leader.
        "qual_arrow_avg": _value(stats["qual_arrow_avg"], "value"),
        "gap": _value(stats["gap"], "leader"),
    }


def _ranked(rows: list[dict]) -> list[dict]:
    ordered = sorted(rows, key=lambda r: (-r["rating"], r["name"]))
    rank, previous = 0, None
    for position, row in enumerate(ordered, 1):
        if row["rating"] != previous:
            rank, previous = position, row["rating"]
        row["rank"] = rank
    return ordered


def build_leaderboards(archer_docs: Iterable[dict], active: set[tuple[str, str, str]],
                       categories: tuple[str, ...] = LEADERBOARD_CATEGORIES) -> list[tuple[str, str, dict]]:
    """(category, filter value, document) for every board with at least one archer."""
    rows: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for doc in archer_docs:
        for category in doc["categories"]:
            key, rating = category["key"], category["rating"]
            if key not in categories or not rating or rating["final_points"] is None:
                continue
            for value in category["filters"]:
                if (doc["aai_id"], key, value) in active:
                    rows[(key, value)].append(leaderboard_row(doc, category, value))
    out = []
    for (key, value), board in sorted(rows.items()):
        out.append((key, value, {
            "category": key, "label": category_label(key), "filter": value,
            "ranked": _ranked([r for r in board if not r["provisional"]]),
            "provisional": sorted((r for r in board if r["provisional"]), key=lambda r: (-r["rating"], r["name"])),
            "states": sorted({r["state"] for r in board if r["state"]}),
        }))
    return out


def leaderboard_index(boards: list[tuple[str, str, dict]],
                      categories: tuple[str, ...] = LEADERBOARD_CATEGORIES) -> dict:
    """Each category that has an "all" board, its filter values in FILTERS order, and its counts."""
    by_key: dict[str, dict[str, dict]] = defaultdict(dict)
    for key, value, board in boards:
        by_key[key][value] = board
    return {"categories": [
        {"key": key, "label": category_label(key),
         "filters": [v for v in FILTERS if v in by_key[key]],
         "ranked": len(by_key[key]["all"]["ranked"]), "provisional": len(by_key[key]["all"]["provisional"])}
        for key in categories if "all" in by_key.get(key, {})
    ]}


def workings_key(category: str) -> str:
    """The key of a category's workings document, beside its boards under the same kind."""
    return f"workings-{category}"


def build_workings(boards: list[tuple[str, str, dict]],
                   workings: dict[tuple[str, str], list[dict]]) -> list[tuple[str, dict]]:
    """(key, document) per category: the scores behind each rating on its whole-field board.

    Kept out of the boards themselves, which are read on every visit, so the scores are
    fetched only when someone opens the workings view."""
    out = []
    for key, value, board in boards:
        if value != "all":
            continue
        archers = {r["id"]: workings[(r["id"], key)]
                   for r in (*board["ranked"], *board["provisional"]) if (r["id"], key) in workings}
        out.append((workings_key(key), {"category": key, "label": board["label"], "archers": archers}))
    return out
