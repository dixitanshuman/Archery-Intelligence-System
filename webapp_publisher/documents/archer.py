"""The archer document: everything the archer page shows, for every filter value."""

from __future__ import annotations

from datetime import date
from typing import Sequence

from analysis.categories import age_category, compute_age
from webapp_publisher.categories import bow_of, category_label
from webapp_publisher.conditions import Conditions
from webapp_publisher.documents.champions import AGE_CURVE_EVENTS, BAND_LABELS, age_at, age_bins, curve_band
from webapp_publisher.context import Person, WorldLines
from webapp_publisher.facts import Match, Round, RoundRobinMatch
from webapp_publisher.filters import present
from webapp_publisher.standing import NATIONAL_FILTERS, Standings, standing
from webapp_publisher.stats import by_filter

AGE_LABELS = BAND_LABELS


def result_row(r: Round, conditions: Conditions | None = None) -> dict:
    day = conditions.events.get(r.event_id) if conditions else None
    return {
        "day": r.day.isoformat(), "competition": r.competition, "competition_id": r.competition_id,
        "archive": r.archive, "age": r.age, "filters": list(r.filters), "score": r.score, "rounds": r.rounds,
        "rank": r.rank, "rank_calculated": r.rank_calculated, "finish": r.finish, "medal": r.medal,
        "source": r.source, "page": r.page, "single_distance": r.single_distance,
        "first_distance": r.first_distance, "below_floor": r.below_floor,
        "gap_leader": r.gap_leader, "gap_top8": r.gap_top8,
        "best_other": r.best_other, "top8_mean": r.top8_mean,
        # National only: how hard the day was for the field, and this score against the archer's usual.
        "day_index": day["index"] if day else None, "day_band": day["band"] if day else None,
        "vs_usual": conditions.usual.get((r.aai_id, r.event_id)) if conditions else None,
    }


#: Where a round sits in a draw, so a competition's matches list its latest round first.
ROUND_POSITION = {"Lower bracket": 0, "R128": 1, "R64": 2, "R32": 3, "R16": 4, "Quarter": 5,
                  "Semi": 7, "3rd-4th": 8, "Final": 9}


def match_row(m: Match) -> dict:
    return {
        "day": m.day.isoformat(), "competition": m.competition, "competition_id": m.competition_id,
        "archive": m.archive, "filters": list(m.filters), "round": m.round,
        "opponent": m.opponent, "opponent_id": m.opponent_id, "opponent_noc": m.opponent_noc,
        "score_for": m.score_for, "score_against": m.score_against, "sets": m.sets,
        "won": m.won, "shoot_off": m.shoot_off, "walkover": m.walkover,
    }


def _match_order(m: Match) -> tuple:
    return (m.day, m.competition_id, ROUND_POSITION.get(m.round, 6))


def head_to_head(matches: Sequence[Match]) -> dict:
    """Won and lost against every opponent with an AAI id, national and international; walkovers never count."""
    out: dict[str, dict[str, list[int]]] = {}
    for m in matches:
        if m.walkover or not m.opponent_id:
            continue
        cell = out.setdefault(m.opponent_id, {"national": [0, 0], "international": [0, 0], "total": [0, 0]})
        cell[m.archive][0 if m.won else 1] += 1
        cell["total"][0 if m.won else 1] += 1
    return out


def _age_curve(rounds: Sequence[Round], dob: date | None, band: str | None = None,
               fallback_from: str | None = None, distance_m: int | None = None) -> dict | None:
    """Their counted scores by age, and per year of age, to set against the champions' curves.
    `band` names the champions' set the page draws beside it: their own age category (U-18, U-21 or
    21 or above) unless that has no medallists at this distance. Then `band` is the borrowed set and
    the curve says so: `fallback_from` is their own band, the labels and the distance let the page
    write the sentence. These keys are present only when the set is borrowed."""
    if dob is None:
        return None
    points = [(age_at(dob, r.day), r.score) for r in rounds if r.counts]
    if not points:
        return None
    out = {"band": band, "curve": age_bins(points),
           "points": [{"age": round(a, 2), "score": s} for a, s in sorted(points)]}
    if fallback_from is not None:
        out.update(band_label=BAND_LABELS[band], fallback_from=fallback_from,
                   fallback_from_label=BAND_LABELS[fallback_from], fallback_distance_m=distance_m)
    return out


def _category_order(category: dict) -> tuple:
    points = (category["rating"] or {}).get("final_points")
    return (points is None, -(points or 0), -len(category["results"]), category["key"])


def build_archer_document(person: Person, rounds: Sequence[Round], matches: Sequence[Match],
                          rr: Sequence[RoundRobinMatch], *, ratings: dict, world_rank: dict | None,
                          lines: WorldLines, medals: dict, vbf: bool, today: date,
                          standings: Standings | None = None, conditions: Conditions | None = None,
                          champions: dict | None = None,
                          histories: dict[tuple[str, str], list[dict]] | None = None) -> dict:
    categories = []
    own_band = age_category(person.date_of_birth, today)      # the category the rating itself uses
    for key in sorted({x.category for x in (*rounds, *matches, *rr)}):
        own_rounds = [r for r in rounds if r.category == key]
        own_matches = [m for m in matches if m.category == key]
        own_rr = [x for x in rr if x.category == key]
        filters = present([*(r.filters for r in own_rounds), *(m.filters for m in own_matches),
                           *(x.filters for x in own_rr)])
        rating = ratings.get((person.aai_id, key))
        stats = by_filter(own_rounds, own_matches, own_rr, today=today, filters=filters, bow=bow_of(key))
        for value, block in stats.items():
            block["standing"] = (standing(standings, person.aai_id, key, value)
                                 if standings is not None and value in NATIONAL_FILTERS else None)
        shown, fallback_from = curve_band(champions, key, own_band)
        categories.append({
            "key": key,
            "label": category_label(key),
            "rating": rating,
            # Peak, Consistency and Form points at each quarter end, oldest first, today's rating last.
            # Each point carries the age level (Sub Junior, Junior, Senior) the archer was on that day.
            "rating_history": [{**h, "level": AGE_LABELS.get(age_category(person.date_of_birth,
                                                                          date.fromisoformat(h["day"])) or "")}
                               for h in (histories or {}).get((person.aai_id, key), [])],
            "filters": filters,
            "stats": stats,
            "world_lines": lines.for_category(key, rating["benchmark"] if rating else None),
            "results": [result_row(r, conditions) for r in
                        sorted(own_rounds, key=lambda r: (r.day, r.event_id), reverse=True)],
            "matches": [match_row(m) for m in sorted(own_matches, key=_match_order, reverse=True)],
            "h2h": head_to_head(own_matches),
            "age_curve": (_age_curve(own_rounds, person.date_of_birth, shown, fallback_from, int(key[2:]))
                          if key in AGE_CURVE_EVENTS else None),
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
        "age_category": AGE_LABELS.get(age_category(person.date_of_birth, today) or ""),
        "provisional_id": person.provisional,
        "vbf": vbf,
        "world_rank": world_rank,
        "medals": medals,
        "last_competed": max(days).isoformat() if days else None,
        "categories": categories,
    }
