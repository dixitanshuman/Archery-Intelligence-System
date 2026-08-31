"""The HTTP layer: JSON for the interface, computed from the loaded archive.

Every endpoint answers from memory. The archive is read once at start-up (about
three seconds) and the whole corpus lives in the process, so filtering 2,693
athlete-category profiles is a list comprehension rather than a query. That is
what keeps the talent radar usable when a scout drags a slider.

**Every number that reaches the interface carries what it rests on.** Sample
sizes, date ranges and the reason behind a classification travel with the
figure, because a coach cannot trust what they cannot interrogate. Where the
archive cannot answer, the field is null and the interface says so - there is
no default, no zero standing in for unknown, and no estimate.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from archery_intel.analytics.metrics import CategoryProfile
from archery_intel.analytics.talent import (
    CLASSIFICATIONS, WEIGHTS, score_talent,
)
from archery_intel.data import archive, reload_archive
from database.connection import fetch_all

WEB = Path(__file__).resolve().parent / "web"

app = FastAPI(title="India's Archery Intelligence System",
              docs_url="/api/docs", redoc_url=None)


# -- shaping ---------------------------------------------------------------

def _talent_of(profile: CategoryProfile):
    """The index, from the load-time cache; scored on demand only if missing."""
    store = archive()
    cached = store.talent_for(profile)
    if cached is not None:
        return cached
    return score_talent(profile, store.field_for(profile))


def _age_percentile(stats, standard, age) -> dict:
    """Age percentile against the best available pool, naming the pool."""
    world = stats.age_percentile(standard, age, "international")
    if world is not None:
        return {"age_percentile": world, "age_percentile_pool": "international"}
    home = stats.age_percentile(standard, age, "national")
    if home is not None:
        return {"age_percentile": home, "age_percentile_pool": "national"}
    return {"age_percentile": None, "age_percentile_pool": None}


def _brief(profile: CategoryProfile, talent=None) -> dict:
    """One athlete-category, as a list row."""
    talent = talent or _talent_of(profile)
    stats = archive().field_for(profile)
    level = profile.level
    return {
        "aai_id": profile.aai_id,
        "name": profile.name,
        "state": profile.state,
        "bow_style": profile.bow_style,
        "gender": profile.gender,
        "distance_m": profile.distance_m,
        "category": profile.category,
        "age_level": profile.age_level,
        "age": profile.age,
        "standard": level.headline,
        "best": level.best,
        "recent_four": level.recent_four,
        "best_four": level.best_four,
        "rounds": level.rounds,
        "national_percentile": stats.percentile_of(level.headline, "national"),
        # The international band where one exists, the national band where it
        # does not. Few 14-year-olds shoot internationally, so demanding a
        # world band would blank the age column for exactly the archers talent
        # identification is about. Which pool was used travels with the number.
        **_age_percentile(stats, level.headline, profile.age),
        "development": (profile.development.slope_per_year
                        if profile.development.is_meaningful else None),
        "form_index": profile.form.index,
        "consistency": profile.consistency.index,
        "win_rate": profile.match_play.win_rate,
        "matches": profile.match_play.matches,
        "international_rounds": profile.international_rounds,
        "talent_index": talent.index,
        "classification": talent.classification,
        "confidence": talent.confidence,
        "last_round": (profile.form.last_round.isoformat()
                       if profile.form.last_round else None),
    }


def _profiles(bow_style=None, gender=None, distance=None, age_level=None,
              state=None, search=None, min_age=None, max_age=None,
              min_standard=None, min_development=None, classification=None,
              min_rounds=None, international=None) -> list[CategoryProfile]:
    """The filtered set. All filters are optional and combine with AND."""
    out = []
    needle = (search or "").strip().casefold()
    for profile in archive().all_profiles():
        if bow_style and profile.bow_style != bow_style:
            continue
        if gender and profile.gender != gender:
            continue
        if distance and profile.distance_m != int(distance):
            continue
        if age_level and profile.age_level != age_level:
            continue
        if state and profile.state != state:
            continue
        if needle and needle not in profile.name.casefold() \
                and needle not in profile.aai_id.casefold():
            continue
        if min_age is not None and (profile.age is None or profile.age < min_age):
            continue
        if max_age is not None and (profile.age is None or profile.age > max_age):
            continue
        if min_rounds is not None and profile.level.rounds < min_rounds:
            continue
        if min_standard is not None and (profile.level.headline is None
                                         or profile.level.headline < min_standard):
            continue
        if min_development is not None:
            slope = (profile.development.slope_per_year
                     if profile.development.is_meaningful else None)
            if slope is None or slope < min_development:
                continue
        if international is not None:
            if international and not profile.has_international:
                continue
            if not international and profile.has_international:
                continue
        out.append(profile)

    if classification:
        wanted = {c.strip().upper() for c in classification.split(",")}
        out = [p for p in out if _talent_of(p).classification in wanted]
    return out


# -- endpoints -------------------------------------------------------------

@app.get("/api/overview")
def overview():
    """The national picture, entirely from the database."""
    store = archive()
    profiles = store.all_profiles()
    scored = [(p, _talent_of(p)) for p in profiles]
    classified = Counter(t.classification for _, t in scored if t.index is not None)

    people = {p.aai_id for p in profiles}
    with_dob = {p.aai_id for p in profiles if p.age is not None}
    juniors = {p.aai_id for p in profiles if p.age is not None and p.age < 21}
    active = {p.aai_id for p in profiles
              if p.form.days_since is not None and p.form.days_since <= 550}
    international = {p.aai_id for p in profiles if p.has_international}

    counts = fetch_all("""
        select
          (select count(*) from competitions where scope = 'national') as national,
          (select count(*) from wa_competitions) as international,
          (select count(*) from qualification_results) as qualification,
          (select count(*) from elimination_matches) as matches,
          (select count(*) from wa_qualification) as wa_qualification,
          (select count(*) from wa_elimination_matches) as wa_matches,
          (select max(comp_date) from competitions where scope='national')
            as latest_national
    """)[0]

    return {
        "headline": {
            "archers": len(people),
            "with_date_of_birth": len(with_dob),
            "active": len(active),
            "juniors": len(juniors),
            "seniors": len(people) - len(juniors),
            "international_athletes": len(international),
            "profiles": len(profiles),
        },
        "archive": {
            "national_competitions": counts["national"],
            "international_competitions": counts["international"],
            "qualification_rounds": counts["qualification"],
            "elimination_matches": counts["matches"],
            "international_rounds": counts["wa_qualification"],
            "international_matches": counts["wa_matches"],
            "latest_national": (counts["latest_national"].isoformat()
                                if counts["latest_national"] else None),
        },
        "classifications": [
            {"name": name, "count": classified.get(name, 0),
             "meaning": meaning}
            for name, meaning in CLASSIFICATIONS.items()
            if classified.get(name, 0)
        ],
        "loaded": {
            "seconds": store.load_seconds,
            "categories": len(store.fields),
            "as_of": store.today.isoformat(),
        },
    }


@app.get("/api/leaderboards")
def leaderboards(limit: int = 6):
    """Who is good, who is improving, who is close - by category."""
    store = archive()
    scored = [(p, _talent_of(p)) for p in store.all_profiles()]
    usable = [(p, t) for p, t in scored if t.index is not None]

    def top(rows, key, minimum=None):
        picked = [(p, t) for p, t in rows if key(p, t) is not None]
        if minimum is not None:
            picked = [(p, t) for p, t in picked if key(p, t) >= minimum]
        picked.sort(key=lambda pair: -key(*pair))
        return [_brief(p, t) for p, t in picked[:limit]]

    by_category: dict[str, list[dict]] = {}
    for bow in ("Recurve", "Compound"):
        for sex in ("Male", "Female"):
            rows = [(p, t) for p, t in usable
                    if p.bow_style == bow and p.gender == sex]
            by_category[f"{bow} {sex}"] = top(
                rows, lambda p, t: p.level.headline)

    return {
        "top_performers": by_category,
        "fastest_improvers": top(
            usable,
            lambda p, t: (p.development.slope_per_year
                          if p.development.is_meaningful else None), 3.0),
        "international_ready": top(
            [(p, t) for p, t in usable
             if t.classification == "INTERNATIONAL READY"],
            lambda p, t: t.index),
        "high_potential": top(
            [(p, t) for p, t in usable
             if t.classification in ("HIGH POTENTIAL", "EMERGING")],
            lambda p, t: t.index),
        "best_young": top(
            [(p, t) for p, t in usable if p.age is not None and p.age < 21],
            lambda p, t: t.index),
    }


@app.get("/api/athletes")
def athletes(bow_style: str | None = None, gender: str | None = None,
             distance: int | None = None, age_level: str | None = None,
             state: str | None = None, search: str | None = None,
             min_age: float | None = None, max_age: float | None = None,
             min_standard: float | None = None,
             min_development: float | None = None,
             classification: str | None = None,
             min_rounds: int | None = None,
             international: bool | None = None,
             sort: str = "standard", limit: int = 100, offset: int = 0):
    """The searchable athlete database."""
    found = _profiles(bow_style, gender, distance, age_level, state, search,
                      min_age, max_age, min_standard, min_development,
                      classification, min_rounds, international)
    rows = [_brief(p) for p in found]

    reverse = sort not in ("name", "age", "rank")
    def key(row):
        value = row.get(sort)
        if sort == "name":
            return row["name"].casefold()
        return value if value is not None else (-1e9 if reverse else 1e9)
    rows.sort(key=key, reverse=reverse)

    return {"total": len(rows), "offset": offset,
            "rows": rows[offset:offset + limit]}


@app.get("/api/athlete/{aai_id}")
def athlete(aai_id: str):
    """One archer's full intelligence profile, across every category."""
    store = archive()
    group = store.profiles.get(aai_id)
    if not group:
        raise HTTPException(404, f"No archer with id {aai_id!r}")

    categories = []
    for profile in sorted(group, key=lambda p: -(p.level.headline or 0)):
        talent = _talent_of(profile)
        stats = store.field_for(profile)
        level = profile.level
        categories.append({
            **_brief(profile, talent),
            "level": {
                "career_mean": level.career_mean,
                "season_mean": level.season_mean,
                "prior": level.prior,
                "own_weight": level.own_weight,
            },
            "development": {
                "slope_per_year": profile.development.slope_per_year,
                "r_squared": profile.development.r_squared,
                "rounds": profile.development.rounds,
                "months": profile.development.months,
                "change_12m": profile.development.change_12m,
                "change_24m": profile.development.change_24m,
                "change_observed": profile.development.change_observed,
                "meaningful": profile.development.is_meaningful,
            },
            "consistency": {
                "sd": profile.consistency.sd,
                "cv": profile.consistency.cv,
                "index": profile.consistency.index,
                "rounds": profile.consistency.rounds,
            },
            "match_play": {
                "matches": profile.match_play.matches,
                "wins": profile.match_play.wins,
                "losses": profile.match_play.losses,
                "win_rate": profile.match_play.win_rate,
                "close_matches": profile.match_play.close_matches,
                "close_win_rate": profile.match_play.close_win_rate,
                "shoot_offs": profile.match_play.shoot_offs,
                "shoot_off_rate": profile.match_play.shoot_off_rate,
                "best_finish": profile.match_play.best_finish,
                "medals": profile.match_play.medals,
                "rank_conversion": profile.match_play.rank_conversion,
                "conversions": profile.match_play.conversions,
            },
            "benchmarks": {
                "national_median": stats.quantile(0.50, "national"),
                "national_p90": stats.quantile(0.90, "national"),
                "international_median": stats.quantile(0.50, "international"),
                "international_p75": stats.quantile(0.75, "international"),
                "international_p90": stats.quantile(0.90, "international"),
                "international_p95": stats.quantile(0.95, "international"),
                "gap_to_world_top": (
                    round(level.headline - stats.quantile(0.90, "international"), 1)
                    if level.headline and stats.quantile(0.90, "international")
                    else None),
            },
            "talent": {
                "index": talent.index,
                "classification": talent.classification,
                "confidence": talent.confidence,
                "coverage": talent.coverage,
                "reasons": talent.reasons,
                "components": talent.explain(),
            },
            # `rounds` is already the count, from _brief. The rounds
            # themselves go under their own key, or the count renders as an
            # array and the chart has nothing to draw.
            "rounds_list": [
                {"date": r.day.isoformat(), "total": r.total,
                 "archive": r.archive, "competition": r.competition,
                 "competition_class": r.competition_class,
                 "rank": r.rank, "entries": r.entries}
                for r in sorted(profile.rounds, key=lambda r: r.day)
            ],
        })

    first = group[0]
    return {
        "aai_id": aai_id,
        "name": first.name,
        "state": first.state,
        "gender": first.gender,
        "date_of_birth": (first.date_of_birth.isoformat()
                          if first.date_of_birth else None),
        "age": first.age,
        "categories": categories,
    }


@app.get("/api/athlete/{aai_id}/matches")
def athlete_matches(aai_id: str, limit: int = 200):
    """Every match, and the opponent record built from them."""
    rows = fetch_all("""
        select archive, competition_name, competition_date, competition_class,
               category_label, round, scoring, score_for, score_against,
               opponent_name, opponent_noc, won, went_to_shoot_off
        from v_archer_matches
        where aai_id = %s
        order by competition_date desc nulls last, round
    """, (aai_id,))

    opponents: dict[str, dict] = defaultdict(
        lambda: {"meetings": 0, "wins": 0, "losses": 0, "last": None,
                 "last_result": None})
    for row in rows:
        name = row["opponent_name"] or "unknown"
        record = opponents[name]
        record["meetings"] += 1
        if row["won"] is True:
            record["wins"] += 1
        elif row["won"] is False:
            record["losses"] += 1
        if record["last"] is None and row["competition_date"]:
            record["last"] = row["competition_date"].isoformat()
            record["last_result"] = (
                f"{row['score_for']}-{row['score_against']}"
                if row["score_for"] is not None else None)

    ranked = sorted(
        ({"opponent": name, **record,
          "win_rate": (record["wins"] / (record["wins"] + record["losses"])
                       if record["wins"] + record["losses"] else None)}
         for name, record in opponents.items()),
        key=lambda r: (-r["meetings"], r["opponent"]))

    return {
        "matches": [
            {**{k: (v.isoformat() if isinstance(v, date) else v)
                for k, v in row.items()}}
            for row in rows[:limit]
        ],
        "opponents": ranked,
        "most_losses": sorted(
            [r for r in ranked if r["losses"]],
            key=lambda r: (-r["losses"], -r["meetings"]))[:10],
    }


@app.get("/api/talent")
def talent(bow_style: str | None = None, gender: str | None = None,
           max_age: float | None = None, min_age: float | None = None,
           min_rounds: int = 4, limit: int = 200):
    """The talent radar: the index, its parts, and the map coordinates."""
    found = _profiles(bow_style=bow_style, gender=gender, min_age=min_age,
                      max_age=max_age, min_rounds=min_rounds)
    rows = []
    for profile in found:
        score = _talent_of(profile)
        if score.index is None:
            continue
        rows.append({
            **_brief(profile, score),
            "components": score.explain(),
            "reasons": score.reasons,
            "coverage": score.coverage,
        })
    rows.sort(key=lambda r: -(r["talent_index"] or 0))
    return {"total": len(rows), "rows": rows[:limit],
            "weights": WEIGHTS,
            "classifications": CLASSIFICATIONS}


@app.get("/api/benchmarks")
def benchmarks():
    """What a score is worth, by category, nationally and internationally."""
    store = archive()
    out = []
    for key, stats in sorted(store.fields.items()):
        bow, sex, distance = key
        if not distance:
            continue
        clears = {}
        for label, q in (("median", 0.50), ("p75", 0.75), ("p90", 0.90),
                         ("p95", 0.95)):
            bar = stats.quantile(q, "international")
            clears[label] = {
                "score": bar,
                "indian_archers": (sum(1 for s in stats.levels if s >= bar)
                                   if bar else None),
            }
        out.append({
            "category": f"{bow} {sex} {distance}m",
            "bow_style": bow, "gender": sex, "distance_m": distance,
            "indian_archers": len(stats.levels),
            "international_rounds": len(stats.international),
            "national": {
                "median": stats.quantile(0.50, "national"),
                "p75": stats.quantile(0.75, "national"),
                "p90": stats.quantile(0.90, "national"),
            },
            "international": {
                "median": stats.quantile(0.50, "international"),
                "p75": stats.quantile(0.75, "international"),
                "p90": stats.quantile(0.90, "international"),
                "p95": stats.quantile(0.95, "international"),
                "p99": stats.quantile(0.99, "international"),
            },
            "clears": clears,
        })
    return {"categories": out}


@app.get("/api/age-curve")
def age_curve(bow_style: str = "Recurve", gender: str = "Male",
              distance: int = 70):
    """Age against score, with the reference curves a pathway is read against."""
    store = archive()
    stats = store.fields.get((bow_style, gender, distance))
    if stats is None:
        raise HTTPException(404, "No such category")

    curve = []
    for year in sorted(set(stats.by_age) | set(stats.national_by_age)):
        if not 12 <= year <= 45:
            continue
        world = sorted(stats.by_age.get(year, []))
        home = sorted(stats.national_by_age.get(year, []))

        def q(values, fraction):
            if len(values) < 12:
                return None
            return round(values[min(int(fraction * len(values)),
                                    len(values) - 1)], 1)

        curve.append({
            "age": year,
            "international_median": q(world, 0.50),
            "international_p90": q(world, 0.90),
            "national_median": q(home, 0.50),
            "national_p90": q(home, 0.90),
            "international_n": len(world),
            "national_n": len(home),
        })

    athletes_here = [
        _brief(p) for p in store.all_profiles()
        if p.bow_style == bow_style and p.gender == gender
        and p.distance_m == distance and p.age is not None
        and p.level.rounds >= 4
    ]
    return {"category": f"{bow_style} {gender} {distance}m",
            "curve": curve, "athletes": athletes_here}


def _resolve_archer(text: str) -> tuple[str | None, list[dict]]:
    """An AAI id from an id or a name. Returns (id, candidates).

    An exact id wins outright. Otherwise the name is matched, and an
    unambiguous match is used; where several archers match, none is chosen and
    the candidates come back for the caller to pick from. Guessing between two
    archers of the same name is how the wrong person ends up in a comparison.
    """
    store = archive()
    needle = (text or "").strip()
    if not needle:
        return None, []
    if needle in store.profiles:
        return needle, []

    folded = needle.casefold()
    exact, partial = [], []
    for aai_id, group in store.profiles.items():
        name = group[0].name
        lowered = name.casefold()
        if aai_id.casefold() == folded:
            return aai_id, []
        if lowered == folded:
            exact.append((aai_id, name))
        elif folded in lowered:
            partial.append((aai_id, name))

    found = exact or partial
    if len(found) == 1:
        return found[0][0], []
    return None, [
        {"aai_id": aai_id,
         "name": name,
         "state": store.profiles[aai_id][0].state,
         "categories": [p.category for p in store.profiles[aai_id]]}
        for aai_id, name in sorted(found, key=lambda pair: pair[1])[:12]
    ]


@app.get("/api/search")
def search(q: str = Query(..., min_length=2), limit: int = 12):
    """Archers matching a name or an id, for the comparison pickers."""
    store = archive()
    needle = q.strip().casefold()
    found = []
    for aai_id, group in store.profiles.items():
        name = group[0].name
        if needle in name.casefold() or needle in aai_id.casefold():
            best = max(group, key=lambda p: p.level.headline or 0)
            found.append({
                "aai_id": aai_id,
                "name": name,
                "state": group[0].state,
                "age": group[0].age,
                "category": best.category,
                "standard": best.level.headline,
                "rounds": best.level.rounds,
                # Exact prefix matches should come first.
                "_rank": (0 if name.casefold().startswith(needle) else 1,
                          -(best.level.rounds or 0)),
            })
    found.sort(key=lambda r: r.pop("_rank"))
    return {"total": len(found), "rows": found[:limit]}

@app.get("/api/head-to-head")
def head_to_head(a: str, b: str):
    """Two archers, by name or id, with every meeting between them."""
    store = archive()
    resolved = {}
    for side, text in (("a", a), ("b", b)):
        found, candidates = _resolve_archer(text)
        if found is None:
            return {
                "needs": side,
                "query": text,
                "candidates": candidates,
                "message": (f"{len(candidates)} archers match {text!r} - pick one"
                            if candidates else f"No archer matches {text!r}"),
            }
        resolved[side] = found
    a, b = resolved["a"], resolved["b"]

    meetings = fetch_all("""
        select competition_name, competition_date, competition_class, round,
               scoring, score_for, score_against, won, went_to_shoot_off
        from v_archer_matches m
        where m.aai_id = %s and lower(m.opponent_name) in (
            select lower(display_name) from athletes where aai_id = %s)
        order by competition_date desc nulls last
    """, (a, b))

    wins = sum(1 for m in meetings if m["won"] is True)
    losses = sum(1 for m in meetings if m["won"] is False)
    return {
        "a": {"aai_id": a, "name": store.profiles[a][0].name,
              "categories": [_brief(p) for p in store.profiles[a]]},
        "b": {"aai_id": b, "name": store.profiles[b][0].name,
              "categories": [_brief(p) for p in store.profiles[b]]},
        "record": {"meetings": len(meetings), "wins": wins, "losses": losses},
        "meetings": [
            {**{k: (v.isoformat() if isinstance(v, date) else v)
                for k, v in row.items()}}
            for row in meetings
        ],
    }


@app.get("/api/competitions")
def competitions():
    """Every competition in both archives, with what it holds."""
    national = fetch_all("""
        select c.competition_id, c.name, c.comp_date, c.venue,
               c.competition_type,
               (select count(*) from events e
                 where e.competition_id = c.competition_id) as events,
               (select count(*) from qualification_results q
                 join events e on e.event_id = q.event_id
                where e.competition_id = c.competition_id) as entries,
               (select count(*) from elimination_matches m
                 join events e on e.event_id = m.event_id
                where e.competition_id = c.competition_id) as matches
        from competitions c where c.scope = 'national'
        order by c.comp_date desc
    """)
    international = fetch_all("""
        select c.wa_competition_id, c.name, c.start_date, c.place, c.country,
               c.level,
               (select count(*) from wa_events e
                 where e.wa_competition_id = c.wa_competition_id) as events,
               (select count(*) from wa_qualification q
                 join wa_events e on e.wa_event_id = q.wa_event_id
                where e.wa_competition_id = c.wa_competition_id) as entries
        from wa_competitions c
        order by c.start_date desc limit 120
    """)
    def clean(rows):
        return [{k: (v.isoformat() if isinstance(v, date) else v)
                 for k, v in row.items()} for row in rows]
    return {"national": clean(national), "international": clean(international)}


@app.get("/api/insights")
def insights(limit: int = 25):
    """Notable things the archive says, generated rather than written."""
    store = archive()
    found = []

    for profile in store.all_profiles():
        talent = _talent_of(profile)
        stats = store.field_for(profile)
        dev = profile.development

        if dev.is_meaningful and dev.slope_per_year and dev.slope_per_year >= 10:
            found.append({
                "kind": "development",
                "headline": (f"{profile.name} is improving "
                             f"{dev.slope_per_year:+.1f} points a year"),
                "detail": (f"{profile.category}, over {dev.months:.0f} months "
                           f"and {dev.rounds} rounds (r²={dev.r_squared})."),
                "aai_id": profile.aai_id,
                "weight": abs(dev.slope_per_year),
            })

        world_top = stats.quantile(0.90, "international")
        if (world_top and profile.level.headline
                and profile.level.headline >= world_top
                and talent.confidence == "strong"):
            found.append({
                "kind": "benchmark",
                "headline": (f"{profile.name} is at world top-10% standard "
                             f"in {profile.category}"),
                "detail": (f"{profile.level.headline:.1f} against a world 90th "
                           f"percentile of {world_top:.0f}, over "
                           f"{profile.level.rounds} rounds."),
                "aai_id": profile.aai_id,
                "weight": profile.level.headline - world_top + 20,
            })

        age_pct = stats.age_percentile(profile.level.headline, profile.age,
                                       "international")
        if age_pct and age_pct >= 90 and profile.age and profile.age < 19:
            found.append({
                "kind": "age",
                "headline": (f"{profile.name} is in the top {100 - age_pct:.0f}% "
                             f"for age {profile.age:.0f} internationally"),
                "detail": (f"{profile.category}, standard "
                           f"{profile.level.headline:.1f}."),
                "aai_id": profile.aai_id,
                "weight": age_pct / 5,
            })

        play = profile.match_play
        if (play.matches >= 12 and play.win_rate is not None
                and profile.level.rounds >= 6):
            national_pct = stats.percentile_of(profile.level.headline, "national")
            if national_pct and national_pct >= 75 and play.win_rate < 0.4:
                found.append({
                    "kind": "transfer",
                    "headline": (f"{profile.name} qualifies well but wins "
                                 f"{play.win_rate:.0%} of matches"),
                    "detail": (f"{national_pct:.0f}th percentile in "
                               f"qualification, {play.wins}W-{play.losses}L "
                               f"across {play.matches} matches."),
                    "aai_id": profile.aai_id,
                    "weight": (national_pct / 100) * (1 - play.win_rate) * 20,
                })

    found.sort(key=lambda i: -i["weight"])
    seen, unique = set(), []
    for item in found:
        mark = (item["kind"], item["aai_id"])
        if mark in seen:
            continue
        seen.add(mark)
        unique.append({k: v for k, v in item.items() if k != "weight"})
    return {"insights": unique[:limit]}


@app.get("/api/filters")
def filters():
    """What the interface can filter on, taken from the data itself."""
    store = archive()
    profiles = store.all_profiles()
    return {
        "bow_styles": sorted({p.bow_style for p in profiles if p.bow_style}),
        "genders": sorted({p.gender for p in profiles if p.gender}),
        "distances": sorted({p.distance_m for p in profiles if p.distance_m}),
        "age_levels": sorted({p.age_level for p in profiles if p.age_level}),
        "states": sorted({p.state for p in profiles if p.state}),
        "classifications": list(CLASSIFICATIONS),
    }


@app.post("/api/admin/reload")
def admin_reload():
    """Re-read the archive after an ingestion."""
    store = reload_archive()
    return {"reloaded": True, "seconds": store.load_seconds,
            "counts": store.counts}


@app.get("/api/health")
def health():
    store = archive()
    return {"ok": True, "counts": store.counts,
            "loaded_seconds": store.load_seconds}


# -- the interface ---------------------------------------------------------

if WEB.is_dir():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


@app.get("/")
def index():
    page = WEB / "index.html"
    if not page.is_file():
        return JSONResponse({"error": "interface not built"}, status_code=500)
    return FileResponse(page)


# -- Archery AI ------------------------------------------------------------
#
# A question is turned into a *structured query over the loaded archive*, run,
# and then described. It is deliberately not a language model asked to recall
# facts: the numbers come from the same code paths that fill every other page,
# so an answer here and a figure on the athlete page cannot disagree.
#
# What the parser understood is returned with the answer, so a question read
# the wrong way is visible rather than silently answered.

import re as _re

_BOW = {"recurve": "Recurve", "compound": "Compound"}
_SEX = {"men": "Male", "male": "Male", "boys": "Male", "man": "Male",
        "women": "Female", "female": "Female", "girls": "Female",
        "woman": "Female"}
#: Age words the sport uses, mapped to the ages they mean here.
_AGE_WORDS = {"junior": (None, 21.0), "juniors": (None, 21.0),
              "cadet": (None, 18.0), "youth": (None, 18.0),
              "young": (None, 21.0), "senior": (21.0, None),
              "seniors": (21.0, None)}


def _read_question(q: str) -> dict:
    """Pull the filters and the intent out of a plain-language question."""
    text = q.casefold()
    want: dict = {}

    for word, value in _BOW.items():
        if word in text:
            want["bow_style"] = value
    for word, value in _SEX.items():
        if _re.search(rf"\b{word}\b", text):
            want["gender"] = value
    if "sub junior" in text or "sub-junior" in text:
        want["max_age"] = 18.0
    else:
        for word, (lo, hi) in _AGE_WORDS.items():
            if _re.search(rf"\b{word}\b", text):
                if lo is not None:
                    want["min_age"] = lo
                if hi is not None:
                    want["max_age"] = hi

    span = _re.search(r"aged?\s+(\d{2})\s*(?:to|-|and)\s*(\d{2})", text)
    if span:
        want["min_age"] = float(span.group(1))
        want["max_age"] = float(span.group(2))
    under = _re.search(r"under\s+(\d{2})", text)
    if under:
        want["max_age"] = float(under.group(1))

    score = _re.search(r"(?:above|over|more than)\s+(\d{3})", text)
    if score:
        want["min_standard"] = float(score.group(1))
    gain = _re.search(r"improv\w*\s+(?:by\s+)?(?:more than\s+)?(\d+)\s*point",
                      text)
    if gain:
        want["min_development"] = float(gain.group(1))

    if any(w in text for w in ("improving", "improver", "improved",
                               "trajectory", "developing", "development")):
        want["intent"] = "improving"
    if any(w in text for w in ("international standard", "world level",
                               "world top", "closest to", "world class",
                               "international level", "world championship")):
        want["intent"] = "proximity"
    if "elimination" in text and any(w in text for w in ("weak", "poor", "but")):
        want["intent"] = "transfer"
    if any(w in text for w in ("promising", "talent", "potential", "invest",
                               "best young")):
        want["intent"] = "talent"
    if any(w in text for w in ("consistent", "consistency", "reliable")):
        want["intent"] = "consistency"
    return want


def _find_archer(text: str):
    """The archer a question names, or None.

    Matched on **whole words**, with an initial allowed to stand for a word, so
    "B. Dhiraj" reaches "BOMMADEVARA DHIRAJ". Substring matching cannot be used
    here: "dhiraj" sits inside "Adhiraj Singh" as well, and a rule that cannot
    tell them apart will answer a question about one archer with another
    archer's losses.

    Every word of the name must be accounted for - present in full, or present
    as its initial - and at least one must be a full word of four letters or
    more, so a question mentioning two initials cannot claim an archer.
    Where several archers qualify, the longest name wins.
    """
    words = set(_re.findall(r"[a-z]+", text.casefold()))
    if not words:
        return None

    best = None
    for aai_id, group in archive().profiles.items():
        name = group[0].name
        parts = [p for p in _re.findall(r"[a-z]+", name.casefold()) if p]
        if not parts:
            continue

        full = 0
        for part in parts:
            if part in words:
                if len(part) >= 4:
                    full += 1
            elif not (len(part) == 1 or part[0] in words):
                break
        else:
            if full and (best is None or len(name) > len(best[1])):
                best = (aai_id, name)
    return best


def _opponent_answer(aai_id: str, name: str, losses_first: bool) -> dict:
    """The archer's opponent record, worst or most frequent first."""
    rows = fetch_all("""
        select opponent_name, competition_name, competition_date,
               score_for, score_against, won
        from v_archer_matches where aai_id = %s
    """, (aai_id,))

    tally: dict[str, dict] = {}
    for row in rows:
        who = row["opponent_name"] or "unknown"
        record = tally.setdefault(who, {"opponent": who, "meetings": 0,
                                        "wins": 0, "losses": 0,
                                        "last": None, "last_score": None})
        record["meetings"] += 1
        if row["won"] is True:
            record["wins"] += 1
        elif row["won"] is False:
            record["losses"] += 1
        day = row["competition_date"]
        if day and (record["last"] is None or day.isoformat() > record["last"]):
            record["last"] = day.isoformat()
            record["last_score"] = (f"{row['score_for']}-{row['score_against']}"
                                    if row["score_for"] is not None else None)

    # The name is the final tie-break, so the same question always returns the
    # same answer. Two opponents with two losses in three meetings are equally
    # true answers to "who did they lose to most", and an interface that gives
    # a different one each time is not one a coach can quote.
    ranked = sorted(tally.values(),
                    key=lambda r: ((-r["losses"], -r["meetings"], r["opponent"])
                                   if losses_first
                                   else (-r["meetings"], -r["losses"],
                                         r["opponent"])))
    if not ranked:
        return {"answer": f"{name} has no matches in the archive.",
                "method": "Searched every elimination match in both archives.",
                "opponents": []}

    top = ranked[0]
    if losses_first and top["losses"]:
        tied = [r for r in ranked if r["losses"] == top["losses"]]
        answer = (f"{name} has lost most often to {top['opponent']} - "
                  f"{top['losses']} of {top['meetings']} meetings.")
        if len(tied) > 1:
            others = ", ".join(r["opponent"] for r in tied[1:4])
            answer += (f" {len(tied) - 1} other opponent(s) have beaten them "
                       f"as often: {others}.")
    else:
        answer = (f"{name} has met {top['opponent']} most often - "
                  f"{top['meetings']} times, {top['wins']} won and "
                  f"{top['losses']} lost.")
    return {
        "answer": answer,
        "method": ("Every elimination match on record in both archives, "
                   f"{len(rows)} in total, grouped by opponent. Matches with "
                   "no recorded winner are counted as meetings but not as "
                   "wins or losses."),
        "opponents": ranked[:12],
    }


@app.get("/api/ask")
def archery_ai(q: str = Query(..., min_length=3)):
    """Answer a plain-language question from the archive, and show the working."""
    want = _read_question(q)
    store = archive()
    intent = want.get("intent", "level")

    # A question that names an archer is about that archer, not about a field
    # to be filtered. Checked first, because "who did X lose to most" also
    # contains words the field intents would otherwise claim.
    lowered = q.casefold()
    if any(w in lowered for w in ("lose to", "lost to", "beaten by",
                                  "opponent", "met most", "play most",
                                  "faced most", "record against")):
        who = _find_archer(q)
        if who is not None:
            aai_id, name = who
            losses = any(w in lowered for w in ("lose", "lost", "beaten"))
            found = _opponent_answer(aai_id, name, losses)
            return {
                "question": q,
                "answer": found["answer"],
                "method": found["method"],
                "understood": {"archer": name, "aai_id": aai_id,
                               "intent": "opponents"},
                "matched": len(found["opponents"]),
                "rows": [],
                "opponents": found["opponents"],
            }

    found = _profiles(
        bow_style=want.get("bow_style"), gender=want.get("gender"),
        min_age=want.get("min_age"), max_age=want.get("max_age"),
        min_standard=want.get("min_standard"),
        min_development=want.get("min_development"), min_rounds=4)

    scored = [(p, _talent_of(p)) for p in found]
    scored = [(p, t) for p, t in scored if t.index is not None]

    described = []
    if want.get("bow_style"):
        described.append(want["bow_style"])
    if want.get("gender"):
        described.append(want["gender"])
    low, high = want.get("min_age"), want.get("max_age")
    if low and high:
        described.append("aged %.0f to %.0f" % (low, high))
    elif high:
        described.append("under %.0f" % high)
    elif low:
        described.append("over %.0f" % low)
    if want.get("min_standard"):
        described.append("scoring %.0f or better" % want["min_standard"])
    who = " ".join(described) if described else "archers"

    if intent == "improving":
        rows = [(p, t) for p, t in scored if p.development.is_meaningful]
        rows.sort(key=lambda pair: -(pair[0].development.slope_per_year or 0))
        answer = "Fastest improving %s, by fitted trend." % who
        method = ("Ordinary least squares over every qualification round, "
                  "reported only where there are at least 6 rounds spanning 6 "
                  "months. The figure is points per year.")
    elif intent == "proximity":
        def gap(pair):
            top = store.field_for(pair[0]).quantile(0.90, "international")
            standard = pair[0].level.headline
            return (standard - top) if (top and standard) else -9e9
        rows = sorted(scored, key=lambda pair: -gap(pair))
        answer = "%s closest to the world top 10%%." % who.capitalize()
        method = ("Each archer current standard against the 90th percentile of "
                  "the whole World Archery field in their own category - bow "
                  "style, gender and distance.")
    elif intent == "transfer":
        rows = []
        for p, t in scored:
            national = store.field_for(p).percentile_of(p.level.headline,
                                                        "national")
            rate = p.match_play.win_rate
            if national and rate is not None and national >= 65 and rate < 0.5:
                rows.append((p, t))
        rows.sort(key=lambda pair: pair[0].match_play.win_rate or 1)
        answer = "%s who qualify well but do not convert it." % who.capitalize()
        method = ("At or above the 65th national percentile in qualification, "
                  "with a match win rate under 50% over at least 6 decided "
                  "matches.")
    elif intent == "consistency":
        rows = [(p, t) for p, t in scored if p.consistency.index is not None]
        rows.sort(key=lambda pair: -(pair[0].consistency.index or 0))
        answer = "Most consistent %s." % who
        method = ("Coefficient of variation over the last 12 rounds, scaled so "
                  "1% variation is exceptional and 5% erratic.")
    elif intent == "talent":
        rows = sorted(scored, key=lambda pair: -(pair[1].index or 0))
        answer = "Highest talent index among %s." % who
        method = ("A weighted composite of age-adjusted standard, development "
                  "rate, current standard, international proximity, "
                  "consistency, match play and international exposure. Open an "
                  "archer to see every component and its weight.")
    else:
        rows = sorted(scored, key=lambda pair: -(pair[0].level.headline or 0))
        answer = "Highest current standard among %s." % who
        method = ("Recent-four average, shrunk toward the category mean in "
                  "proportion to how many rounds the archer has shot.")

    shaped = [_brief(p, t) for p, t in rows[:20]]
    if not shaped:
        answer = "Nothing in the archive matches that."
        method = ("Read as: "
                  + (", ".join("%s=%s" % (k, v) for k, v in want.items())
                     or "no filters recognised")
                  + ". Try widening it.")
    return {
        "question": q,
        "answer": answer,
        "method": method,
        "understood": want,
        "matched": len(rows),
        "rows": shaped,
    }


# -- the elite pathway -----------------------------------------------------

#: The three Games themselves. Anchored, because a dozen qualification
#: tournaments carry "Olympic Games" further along in their names and their
#: medalists are not Olympic medalists.
OLYMPIC_GAMES = r"^(Rio 2016|Tokyo 2020|Paris 2024) Olympic Games"


@app.get("/api/pathway/olympic")
def olympic_pathway(bow_style: str = "Recurve", gender: str = "Male",
                    distance: int = 70, archer: str | None = None,
                    medalists_only: bool = True):
    """Age against score for Olympic medalists, and one Indian archer beside them.

    Every point is one qualification round: the archer's age on the day, and
    what they shot. Only rounds in the same category are drawn, because a 70m
    recurve total and a 50m compound total are not the same measurement.
    """
    # The parameter is `medalists_only` itself, not its negation: the clause
    # has to reduce to `position <= 3` when it is true, and
    # `(false = false or ...)` is true for everybody.
    who = fetch_all("""
        select distinct on (w.wa_athlete_id)
               w.wa_athlete_id, w.name, w.noc, w.date_of_birth,
               min(f.position) over (partition by w.wa_athlete_id) as best,
               c.name as games
        from wa_final_ranks f
        join wa_events e on e.wa_event_id = f.wa_event_id
        join wa_competitions c on c.wa_competition_id = e.wa_competition_id
        join wa_athletes w on w.wa_athlete_id = f.wa_athlete_id
        where c.name ~ %s
          and w.date_of_birth is not null
          and (%s = false or f.position <= 3)
        order by w.wa_athlete_id, f.position
    """, (OLYMPIC_GAMES, medalists_only))

    lines = []
    for person in who:
        rounds = fetch_all("""
            select c.start_date, q.total
            from wa_qualification q
            join wa_events e on e.wa_event_id = q.wa_event_id
            join wa_competitions c on c.wa_competition_id = e.wa_competition_id
            where q.wa_athlete_id = %s and e.bow_style = %s
              and e.gender = %s and e.distance_m = %s
              and q.total is not null and q.total > 0
              and c.start_date is not null
            order by c.start_date
        """, (person["wa_athlete_id"], bow_style, gender, distance))
        if len(rounds) < 3:
            continue
        born = person["date_of_birth"]
        points = [
            {"age": round((r["start_date"] - born).days / 365.25, 2),
             "score": int(r["total"]),
             "date": r["start_date"].isoformat()}
            for r in rounds
        ]
        lines.append({
            "name": person["name"],
            "noc": person["noc"],
            "best_position": person["best"],
            "medal": {1: "Gold", 2: "Silver", 3: "Bronze"}.get(person["best"]),
            "points": points,
            "rounds": len(points),
        })

    lines.sort(key=lambda line: (line["best_position"], line["name"]))

    # The band the medalists occupied at each age, which is what an archer is
    # actually read against - a single rival's line is one career, not a
    # standard.
    from collections import defaultdict
    by_age = defaultdict(list)
    for line in lines:
        for point in line["points"]:
            by_age[int(point["age"])].append(point["score"])

    band = []
    for age in sorted(by_age):
        scores = sorted(by_age[age])
        if len(scores) < 3:
            continue
        band.append({
            "age": age,
            "low": scores[len(scores) // 10],
            "median": scores[len(scores) // 2],
            "high": scores[min(len(scores) - 1, (len(scores) * 9) // 10)],
            "n": len(scores),
        })

    chosen = None
    if archer:
        found, _ = _resolve_archer(archer)
        if found:
            store = archive()
            group = [p for p in store.profiles.get(found, [])
                     if p.bow_style == bow_style and p.gender == gender
                     and p.distance_m == distance]
            if group and group[0].date_of_birth:
                profile = max(group, key=lambda p: p.level.rounds)
                born = profile.date_of_birth
                chosen = {
                    "aai_id": found,
                    "name": profile.name,
                    "category": profile.category,
                    "points": [
                        {"age": round((r.day - born).days / 365.25, 2),
                         "score": r.total,
                         "date": r.day.isoformat(),
                         "competition": r.competition}
                        for r in sorted(profile.rounds, key=lambda r: r.day)
                    ],
                }
            elif group:
                chosen = {"aai_id": found, "name": group[0].name,
                          "error": "no date of birth on record for this archer"}
            else:
                chosen = {"aai_id": found,
                          "error": f"no {bow_style} {gender} {distance}m rounds "
                                   f"for this archer"}

    return {
        "category": f"{bow_style} {gender} {distance}m",
        "bow_style": bow_style, "gender": gender, "distance_m": distance,
        "medalists_only": medalists_only,
        "lines": lines,
        "band": band,
        "archer": chosen,
        "note": ("A developmental comparison, not a prediction. The band shows "
                 "what these archers were scoring at each age; it says nothing "
                 "about what follows from matching it."),
    }
