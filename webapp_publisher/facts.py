"""Every result an archer has, read once and tagged for the filter.

Three kinds of fact feed an archer's page: a Round (one event's qualification,
rounds 1-3 averaged), a Match (one elimination match) and a RoundRobinMatch.
Each carries its category key and the filter values it belongs to, so nothing
downstream re-derives either.

The SQL lives here and nowhere else. The builders below it are pure, so the
rules - the 400 floor, single-distance rounds, walkovers, set-point matches -
are tested without a database.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from statistics import fmean
from typing import Iterable, Sequence

from database.connection import fetch_all
from webapp_publisher.categories import category_key
from webapp_publisher.filters import international_tags, national_tags
from webapp_publisher.names import tidy_name

#: Below this a 720 is a retirement, not a performance.
FLOOR = 400
#: Rounds that go into an event's score, matching the rating engine.
AVERAGED_ROUNDS = (1, 2, 3)
#: A national compound match is five ends of three arrows.
COMPOUND_MATCH_ARROWS = 15
#: A match is close within two set points (6-4, 6-5) or three arrow points (147-144):
#: the prototype's calibration in archery_intel/analytics/metrics.py.
CLOSE_SETS = 2
CLOSE_POINTS = 3
#: A field smaller than this gives no gap: leading a handful of archers says little.
MIN_FIELD = 8
#: The steadier reference: the mean of this many leading scores.
TOP_N = 8
_MEDAL_ORDER = {"Gold": 0, "Silver": 1, "Bronze": 2}

#: (event key "n:29" | "w:3", round_no) -> every counting total in that field, best first.
FieldTable = dict[tuple[str, int], list[int]]

#: (finish, medal, page, source)
Placing = tuple[int | None, str | None, int | None, str | None]


@dataclass(frozen=True, slots=True)
class Round:
    aai_id: str
    archive: str                 # "national" | "international"
    event_id: str                # "n:29" | "w:3"
    competition_id: str          # "n:4" | "w:14535"
    competition: str
    day: date
    category: str
    filters: tuple[str, ...]
    score: float | None          # mean of the full rounds counted; None when none was shot in full
    rounds: int                  # full rounds at or above the floor inside the score
    rank: int | None             # the event's rank, only when exactly one round was counted
    age: str | None = None       # the event's own age level: Senior, Junior or Sub Junior
    rank_calculated: bool = False
    finish: int | None = None
    medal: str | None = None
    source: str | None = None
    page: int | None = None
    single_distance: bool = False
    first_distance: int | None = None
    below_floor: bool = False
    gap_leader: float | None = None  # vs the best other score in the field; positive means they led
    gap_top8: float | None = None    # vs the mean of the field's top 8
    best_other: float | None = None  # the best score among the others in the field, averaged like the score
    top8_mean: float | None = None   # the mean of the field's top 8, averaged like the score

    @property
    def counts(self) -> bool:
        """True when this result may enter a statistic."""
        return self.score is not None and not self.below_floor and not self.single_distance


@dataclass(frozen=True, slots=True)
class Match:
    aai_id: str
    archive: str
    competition_id: str
    day: date
    category: str
    filters: tuple[str, ...]
    round: str
    won: bool
    shoot_off: bool
    walkover: bool
    points: float | None         # arrow points toward the arrow average; None when the source has none
    arrows: int | None
    competition: str = ""
    opponent: str | None = None      # tidied name, as the archive holds it
    opponent_id: str | None = None   # their AAI id, which links to their page
    opponent_noc: str | None = None  # their nation, international matches only
    score_for: int | None = None     # set points or an arrow total, as the match was decided
    score_against: int | None = None
    sets: bool = False               # decided on set points (recurve) rather than a total

    @property
    def close(self) -> bool | None:
        """Within CLOSE_SETS set points or CLOSE_POINTS arrow points; None without both scores."""
        if self.score_for is None or self.score_against is None:
            return None
        return abs(self.score_for - self.score_against) <= (CLOSE_SETS if self.sets else CLOSE_POINTS)


@dataclass(frozen=True, slots=True)
class RoundRobinMatch:
    aai_id: str
    competition_id: str
    day: date
    category: str
    filters: tuple[str, ...]
    won: bool | None
    score: int | None
    arrows: int | None


@dataclass(slots=True)
class Facts:
    rounds: list[Round]
    matches: list[Match]
    round_robin: list[RoundRobinMatch]
    medals: dict[str, dict[str, int]]

    def archers(self) -> set[str]:
        return ({r.aai_id for r in self.rounds} | {m.aai_id for m in self.matches}
                | {x.aai_id for x in self.round_robin})


# -- SQL ---------------------------------------------------------------------

NATIONAL_ROUNDS_SQL = """
    select a.aai_id, c.competition_id, c.name as competition, c.comp_date as day,
           c.competition_type as ctype, e.event_id, e.bow_style, e.gender, e.age_level,
           e.distance_m, q.round_no, q.total, q.score_1, q.distances_recorded,
           q.final_rank, q.printed_rank, sd.filename as source
    from qualification_results q
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a using (athlete_id)
    left join source_documents sd on sd.source_document_id = q.source_document_id
    where c.scope = 'national' and a.aai_id is not null
"""

INTERNATIONAL_ROUNDS_SQL = """
    select w.aai_id, c.wa_competition_id as competition_id, c.name as competition,
           c.start_date as day, c.level, e.wa_event_id as event_id, e.bow_style, e.gender,
           e.age_level, e.distance_m, q.total, q.score_1, q.distances_recorded, q.rank
    from wa_qualification q
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w using (wa_athlete_id)
    where w.aai_id is not null
"""

NATIONAL_MATCHES_SQL = """
    select a.aai_id, c.competition_id, c.name as competition, c.comp_date as day,
           c.competition_type as ctype, e.bow_style, e.gender, e.distance_m, m.round,
           case when m.athlete1_id = a.athlete_id then m.score_1 else m.score_2 end as score_for,
           case when m.athlete1_id = a.athlete_id then m.score_2 else m.score_1 end as score_against,
           o.aai_id as opponent_id, o.display_name as opponent,
           m.went_to_shoot_off, (m.winner_athlete_id = a.athlete_id) as won
    from elimination_matches m
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a on a.athlete_id in (m.athlete1_id, m.athlete2_id)
    join athletes o on o.athlete_id in (m.athlete1_id, m.athlete2_id) and o.athlete_id <> a.athlete_id
    where m.athlete1_id is not null and m.athlete2_id is not null
      and m.winner_athlete_id is not null and a.aai_id is not null
"""

INTERNATIONAL_MATCHES_SQL = """
    with arrows as (
        select wa_match_id, wa_athlete_id, sum(arrow_value) as points, count(*) as arrows
        from wa_match_arrows
        where not is_shoot_off
        group by 1, 2
    )
    select w.aai_id, m.wa_match_id as match_id, c.wa_competition_id as competition_id,
           c.name as competition, c.start_date as day, c.level, e.bow_style, e.gender,
           e.distance_m, m.round, m.match_mode,
           case when m.athlete_1 = w.wa_athlete_id then m.score_1 else m.score_2 end as score_for,
           case when m.athlete_1 = w.wa_athlete_id then m.score_2 else m.score_1 end as score_against,
           o.name as opponent, o.noc as opponent_noc, o.aai_id as opponent_id,
           (m.winner = w.wa_athlete_id) as won, m.went_to_shoot_off,
           ar.points, ar.arrows
    from wa_elimination_matches m
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w on w.wa_athlete_id in (m.athlete_1, m.athlete_2)
    left join wa_athletes o on o.wa_athlete_id in (m.athlete_1, m.athlete_2)
                            and o.wa_athlete_id <> w.wa_athlete_id
    left join arrows ar on ar.wa_match_id = m.wa_match_id and ar.wa_athlete_id = w.wa_athlete_id
    where w.aai_id is not null and not coalesce(m.is_bye, false)
      and m.irm_1 is null and m.irm_2 is null and m.winner is not null
"""

ROUND_ROBIN_SQL = """
    select a.aai_id, c.competition_id, c.comp_date as day, c.competition_type as ctype,
           e.bow_style, e.gender, e.distance_m, r.score, r.arrows, r.won
    from round_robin_matches r
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a using (athlete_id)
    where a.aai_id is not null
"""

NATIONAL_PLACINGS_SQL = """
    select a.aai_id, f.event_id, f.position, f.medal, f.page, sd.filename as source
    from final_ranks f
    join athletes a using (athlete_id)
    left join source_documents sd on sd.source_document_id = f.source_document_id
    where a.aai_id is not null
"""

INTERNATIONAL_PLACINGS_SQL = """
    select w.aai_id, f.wa_event_id as event_id, f.position, f.medal
    from wa_final_ranks f
    join wa_athletes w using (wa_athlete_id)
    where w.aai_id is not null
"""

# Every archer in the field counts here, with or without an AAI id: the leader
# at a World Cup is usually not Indian.
NATIONAL_FIELDS_SQL = f"""
    select q.event_id, q.round_no, q.total
    from qualification_results q
    join events e using (event_id)
    join competitions c using (competition_id)
    where c.scope = 'national' and q.total >= {FLOOR}
      and q.distances_recorded is distinct from 1
"""

INTERNATIONAL_FIELDS_SQL = f"""
    select wa_event_id as event_id, total
    from wa_qualification
    where total >= {FLOOR} and distances_recorded is distinct from 1
"""


# -- placings ----------------------------------------------------------------

def _better_medal(current: str | None, new: str | None) -> str | None:
    if not new:
        return current
    if current is None or _MEDAL_ORDER.get(new, 9) < _MEDAL_ORDER.get(current, 9):
        return new
    return current


def national_placings(rows: Iterable[dict]) -> dict[tuple[str, int], Placing]:
    """(aai_id, event_id) -> best position, best medal, and that position's page and source."""
    out: dict[tuple[str, int], Placing] = {}
    for row in rows:
        key = (row["aai_id"], row["event_id"])
        finish, medal, page, source = out.get(key, (None, None, None, None))
        position = row["position"]
        if position is not None and (finish is None or position < finish):
            finish, page, source = position, row.get("page"), row.get("source")
        out[key] = (finish, _better_medal(medal, row.get("medal")), page, source)
    return out


def international_placings(rows: Iterable[dict]) -> dict[tuple[str, int], tuple[int | None, str | None]]:
    out: dict[tuple[str, int], tuple[int | None, str | None]] = {}
    for row in rows:
        key = (row["aai_id"], row["event_id"])
        finish, medal = out.get(key, (None, None))
        position = row["position"]
        if position is not None and (finish is None or position < finish):
            finish = position
        out[key] = (finish, _better_medal(medal, row.get("medal")))
    return out


def medal_counts(rows: Iterable[dict]) -> dict[str, dict[str, int]]:
    """National medals per archer, one per event (the best medal in it)."""
    best: dict[tuple[str, int], str] = {}
    for row in rows:
        if row.get("medal"):
            key = (row["aai_id"], row["event_id"])
            best[key] = _better_medal(best.get(key), row["medal"])
    out: dict[str, dict[str, int]] = defaultdict(lambda: {"gold": 0, "silver": 0, "bronze": 0})
    for (aai_id, _event), medal in best.items():
        out[aai_id][medal.lower()] += 1
    return dict(out)


# -- fields ------------------------------------------------------------------

def build_fields(national: Iterable[dict], international: Iterable[dict]) -> FieldTable:
    """Every counting total in each field, best first."""
    fields: dict[tuple[str, int], list[int]] = defaultdict(list)
    for row in national:
        fields[(f"n:{row['event_id']}", row["round_no"])].append(row["total"])
    for row in international:
        fields[(f"w:{row['event_id']}", 1)].append(row["total"])
    return {key: sorted(totals, reverse=True) for key, totals in fields.items()}


def field_marks(total: int | None, field: Sequence[int] | None) -> tuple[float, float] | None:
    """(best score among the other archers, mean of the field's top 8) for one counted score.

    When the archer led, the best other score is the runner-up's, so a win
    shows as a margin above it and a tie for the top as no margin at all.
    """
    if total is None or not field or len(field) < MIN_FIELD or total not in field:
        return None
    others = list(field)
    others.remove(total)
    return float(others[0]), fmean(field[:TOP_N])


def field_gaps(total: int | None, field: Sequence[int] | None) -> tuple[float, float] | None:
    """(gap to the leader, gap to the top-8 mean): the score minus each of its field marks."""
    marks = field_marks(total, field)
    return None if marks is None else (total - marks[0], total - marks[1])


def _gap(fields: FieldTable, key: tuple[str, int], total: int | None,
         single: bool) -> tuple[float, float, float, float] | None:
    """(gap to the leader, gap to the top-8 mean, best other score, top-8 mean) for one round."""
    marks = None if single else field_marks(total, fields.get(key))
    if marks is None:
        return None
    best, top8 = marks
    return total - best, total - top8, best, top8


# -- rounds ------------------------------------------------------------------

def _merge(*, totals, single, first_distances, ranks, round_nos=None, gaps=None, **fields) -> Round:
    """One event's rounds -> one Round, by the performance-analysis rules."""
    # Filter to only averaged rounds (1-3 for national, all for international)
    if round_nos is None:
        round_nos = [1] * len(totals)  # international rounds: treat as round 1
    filtered_indices = [i for i, rn in enumerate(round_nos) if rn in AVERAGED_ROUNDS]
    full = [(totals[i], ranks[i]) for i in filtered_indices if totals[i] is not None]
    counted = [(t, rk) for t, rk in full if t >= FLOOR]
    if counted:
        final_rank, printed_rank = counted[0][1] if len(counted) == 1 else (None, None)
        counted_indices = [i for i in filtered_indices if totals[i] is not None and totals[i] >= FLOOR]
        measured = [gaps[i] for i in counted_indices if gaps and gaps[i] is not None]
        if len(measured) < len(counted_indices):
            measured = []  # R14: a gap only when every counted round has one

        def mean_of(k: int) -> float | None:
            return round(fmean(g[k] for g in measured), 2) if measured else None
        return Round(**fields, score=round(fmean(t for t, _ in counted), 2),
                     rounds=len(counted), rank=final_rank,
                     rank_calculated=final_rank is not None and printed_rank is None,
                     gap_leader=mean_of(0), gap_top8=mean_of(1),
                     best_other=mean_of(2), top8_mean=mean_of(3))
    if full:
        return Round(**fields, score=round(fmean(t for t, _ in full), 2), rounds=0,
                     rank=None, below_floor=True)
    distance = next((d for i, (d, s) in enumerate(zip(first_distances, single))
                     if i in filtered_indices and s and d is not None), None)
    return Round(**fields, score=None, rounds=0, rank=None,
                 single_distance=any(single[i] for i in filtered_indices), first_distance=distance)


def build_national_rounds(rows: Iterable[dict], placings: dict, fields: FieldTable | None = None) -> list[Round]:
    fields = fields or {}
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["aai_id"], row["event_id"])].append(row)
    out: list[Round] = []
    for (aai_id, event_id), group in grouped.items():
        first = group[0]
        key = category_key(first["bow_style"], first["gender"], first["distance_m"])
        if key is None:
            continue
        finish, medal, page, placing_source = placings.get((aai_id, event_id), (None, None, None, None))
        out.append(_merge(
            aai_id=aai_id, archive="national", event_id=f"n:{event_id}",
            competition_id=f"n:{first['competition_id']}", competition=first["competition"],
            day=first["day"], category=key, age=first["age_level"], filters=national_tags(first["ctype"]),
            finish=finish, medal=medal, page=page, source=first["source"] or placing_source,
            totals=[r["total"] for r in group],
            single=[r["distances_recorded"] == 1 for r in group],
            first_distances=[r["score_1"] for r in group],
            ranks=[(r["final_rank"], r["printed_rank"]) for r in group],
            round_nos=[r["round_no"] for r in group],
            gaps=[_gap(fields, (f"n:{event_id}", r["round_no"]), r["total"], r["distances_recorded"] == 1)
                  for r in group]))
    return out


def build_international_rounds(rows: Iterable[dict], placings: dict, fields: FieldTable | None = None) -> list[Round]:
    fields = fields or {}
    out: list[Round] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        finish, medal = placings.get((row["aai_id"], row["event_id"]), (None, None))
        out.append(_merge(
            aai_id=row["aai_id"], archive="international", event_id=f"w:{row['event_id']}",
            competition_id=f"w:{row['competition_id']}", competition=row["competition"],
            day=row["day"], category=key, age=row["age_level"], filters=international_tags(row["level"]),
            finish=finish, medal=medal, page=None, source="World Archery",
            totals=[row["total"]], single=[row["distances_recorded"] == 1],
            first_distances=[row["score_1"]], ranks=[(row["rank"], row["rank"])],
            gaps=[_gap(fields, (f"w:{row['event_id']}", 1), row["total"], row["distances_recorded"] == 1)]))
    return out


# -- matches -----------------------------------------------------------------

def build_national_matches(rows: Iterable[dict]) -> list[Match]:
    out: list[Match] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        compound = (row["bow_style"] or "").casefold() == "compound"
        walkover = compound and 0 in (row["score_for"], row["score_against"])
        scored = compound and not walkover and row["score_for"] is not None
        out.append(Match(
            aai_id=row["aai_id"], archive="national", competition_id=f"n:{row['competition_id']}",
            day=row["day"], category=key, filters=national_tags(row["ctype"]),
            round=str(row["round"] or ""), won=bool(row["won"]),
            shoot_off=bool(row["went_to_shoot_off"]), walkover=walkover,
            points=float(row["score_for"]) if scored else None,
            arrows=COMPOUND_MATCH_ARROWS if scored else None,
            competition=row["competition"], opponent=tidy_name(row["opponent"]) or None,
            opponent_id=row["opponent_id"], score_for=row["score_for"],
            score_against=row["score_against"], sets=not compound))
    return out


def build_international_matches(rows: Iterable[dict]) -> list[Match]:
    out: list[Match] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        has_arrows = row["points"] is not None and bool(row["arrows"])
        out.append(Match(
            aai_id=row["aai_id"], archive="international",
            competition_id=f"w:{row['competition_id']}", day=row["day"], category=key,
            filters=international_tags(row["level"]), round=str(row["round"] or ""),
            won=bool(row["won"]), shoot_off=bool(row["went_to_shoot_off"]), walkover=False,
            points=float(row["points"]) if has_arrows else None,
            arrows=int(row["arrows"]) if has_arrows else None,
            competition=row["competition"], opponent=tidy_name(row["opponent"]) or None,
            opponent_id=row["opponent_id"], opponent_noc=row["opponent_noc"],
            score_for=row["score_for"], score_against=row["score_against"],
            sets=row["match_mode"] == "Set"))
    return out


def build_round_robin(rows: Iterable[dict]) -> list[RoundRobinMatch]:
    out: list[RoundRobinMatch] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        out.append(RoundRobinMatch(
            aai_id=row["aai_id"], competition_id=f"n:{row['competition_id']}", day=row["day"],
            category=key, filters=national_tags(row["ctype"]), won=row["won"],
            score=row["score"], arrows=row["arrows"]))
    return out


def load_facts() -> Facts:
    """Read the archive once. About two seconds on the 2026-09 archive."""
    national_rows = fetch_all(NATIONAL_PLACINGS_SQL)
    fields = build_fields(fetch_all(NATIONAL_FIELDS_SQL), fetch_all(INTERNATIONAL_FIELDS_SQL))
    return Facts(
        rounds=build_national_rounds(fetch_all(NATIONAL_ROUNDS_SQL), national_placings(national_rows), fields)
        + build_international_rounds(fetch_all(INTERNATIONAL_ROUNDS_SQL),
                                     international_placings(fetch_all(INTERNATIONAL_PLACINGS_SQL)), fields),
        matches=build_national_matches(fetch_all(NATIONAL_MATCHES_SQL))
        + build_international_matches(fetch_all(INTERNATIONAL_MATCHES_SQL)),
        round_robin=build_round_robin(fetch_all(ROUND_ROBIN_SQL)),
        medals=medal_counts(national_rows),
    )
