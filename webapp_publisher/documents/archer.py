"""The archer document: everything the archer page shows, for every filter value."""

from __future__ import annotations

from datetime import date
from typing import Sequence

from analysis.categories import SENIOR_CATEGORY, U18, U21, age_category, compute_age
from webapp_publisher.categories import category_label
from webapp_publisher.context import Person, WorldLines
from webapp_publisher.facts import Match, Round, RoundRobinMatch
from webapp_publisher.filters import present
from webapp_publisher.stats import by_filter

AGE_LABELS = {U18: "Sub Junior", U21: "Junior", SENIOR_CATEGORY: "Senior"}


def result_row(r: Round) -> dict:
    return {
        "day": r.day.isoformat(), "competition": r.competition, "competition_id": r.competition_id,
        "archive": r.archive, "filters": list(r.filters), "score": r.score, "rounds": r.rounds,
        "rank": r.rank, "rank_calculated": r.rank_calculated, "finish": r.finish, "medal": r.medal,
        "source": r.source, "page": r.page, "single_distance": r.single_distance,
        "first_distance": r.first_distance, "below_floor": r.below_floor,
        "gap_leader": r.gap_leader, "gap_top8": r.gap_top8,
        "best_other": r.best_other, "top8_mean": r.top8_mean,
    }


def _category_order(category: dict) -> tuple:
    points = (category["rating"] or {}).get("final_points")
    return (points is None, -(points or 0), -len(category["results"]), category["key"])


def build_archer_document(person: Person, rounds: Sequence[Round], matches: Sequence[Match],
                          rr: Sequence[RoundRobinMatch], *, ratings: dict, world_rank: dict | None,
                          lines: WorldLines, medals: dict, vbf: bool, today: date) -> dict:
    categories = []
    for key in sorted({x.category for x in (*rounds, *matches, *rr)}):
        own_rounds = [r for r in rounds if r.category == key]
        own_matches = [m for m in matches if m.category == key]
        own_rr = [x for x in rr if x.category == key]
        filters = present([*(r.filters for r in own_rounds), *(m.filters for m in own_matches),
                           *(x.filters for x in own_rr)])
        rating = ratings.get((person.aai_id, key))
        categories.append({
            "key": key,
            "label": category_label(key),
            "rating": rating,
            "filters": filters,
            "stats": by_filter(own_rounds, own_matches, own_rr, today=today, filters=filters),
            "world_lines": lines.for_category(key, rating["benchmark"] if rating else None),
            "results": [result_row(r) for r in
                        sorted(own_rounds, key=lambda r: (r.day, r.event_id), reverse=True)],
        })
    categories.sort(key=_category_order)

    age = compute_age(person.date_of_birth, today)
    days = [x.day for x in (*rounds, *matches, *rr)]
    return {
        "aai_id": person.aai_id,
        "name": person.name,
        "state": person.state,
        "gender": person.gender,
        "date_of_birth": person.date_of_birth.isoformat() if person.date_of_birth else None,
        "age": age,
        "age_category": AGE_LABELS.get(age_category(age)) if age is not None else None,
        "provisional_id": person.provisional,
        "vbf": vbf,
        "world_rank": world_rank,
        "medals": medals,
        "last_competed": max(days).isoformat() if days else None,
        "categories": categories,
    }
