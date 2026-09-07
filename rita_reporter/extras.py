"""Build the elimination, placings and conditions sections from the archive.

The qualification half of the report is built from the source PDF, because the
rating and history machinery needs the document. These three sections come from
Postgres instead. That is not a shortcut - the elimination master has been
through the correction chain, so an opponent named here is the person the
archive has settled on, whereas a bracket read fresh off the page carries only
a printed name.

Everything is keyed on the competition being reported and on the squad's AAI
ids, so a report can never pick up another competition's matches.
"""

from __future__ import annotations

from datetime import timedelta

from database.connection import fetch_all
from reporting.competition_extras import (
    NearMiss,
    AthleteRun, CompetitionExtras, DayConditions, MatchLine, Placing,
)
from rita_reporter.selection import Competition
from rita_reporter.weather import SHOOTING_END, SHOOTING_START, fetch_weather

__all__ = ["build_extras", "EXPECTED_MATCHES"]

#: How many elimination matches each format gives every archer who reaches the
#: bracket. Only the lower-bracket formats have a fixed number: in those, a
#: loser keeps shooting for placings, so everyone plays the same count. The
#: direct-elimination formats knock archers out, so there is no figure to
#: check against and no entry here.
#:
#: Taken from the project's format table - see HANDOFF.md. Getting this wrong
#: would make a complete bracket look incomplete, so it is deliberately absent
#: rather than guessed where the format does not fix it.
EXPECTED_MATCHES: dict[str, int] = {
    "NRT": 4,                # top 16, R16 -> QF -> SF -> Final
    "Final Women NRT": 4,    # 16 archers, same shape
    "Final NRT": 3,          # 8 archers, starts at QF
    "Selection Trial": 3,    # top 8 elimination, QF -> SF -> Final
}


def build_extras(competition: Competition, aai_ids: set[str], *,
                 use_weather: bool = True) -> CompetitionExtras:
    """Everything the three new sections need for one competition."""
    extras = CompetitionExtras(
        window=f"{SHOOTING_START:02d}:00-{SHOOTING_END:02d}:00",
        competition_type=competition.competition_type,
        expected_matches=EXPECTED_MATCHES.get(competition.competition_type))
    if aai_ids:
        _add_brackets(competition, aai_ids, extras)
    _add_weather(competition, extras, use_weather)
    return extras


def _add_brackets(competition: Competition, aai_ids: set[str],
                  extras: CompetitionExtras) -> None:
    """One run per squad entry, with its matches, placing and medal.

    **Entries come from the brackets as well as the qualification.** Starting
    from `qualification_results` alone assumes every squad member at a
    competition has a qualification score, which held until Bokaro 2026: its
    Senior Recurve Men event was shot over a single 70 m distance rather than a
    720, so the extractor declined those scores - correctly - and three squad
    members who reached the bracket had no qualification row to be found by.
    One of them finished fifth, the squad's best result of the competition, and
    the report did not mention him at all.

    So the two are unioned. An archer with a bracket run and no qualification
    score is a real thing that happens, and it is exactly the archer whose
    result matters most.
    """
    entries = fetch_all("""
        with participants as (
            select distinct q.athlete_id, e.event_id
              from qualification_results q
              join events e on e.event_id = q.event_id
             where e.competition_id = %(comp)s
            union
            select distinct m.athlete1_id, e.event_id
              from elimination_matches m
              join events e on e.event_id = m.event_id
             where e.competition_id = %(comp)s and m.athlete1_id is not null
            union
            select distinct m.athlete2_id, e.event_id
              from elimination_matches m
              join events e on e.event_id = m.event_id
             where e.competition_id = %(comp)s and m.athlete2_id is not null
        )
        select distinct a.athlete_id, a.aai_id, a.display_name,
               e.event_id, e.bow_style, e.gender, e.age_level,
               (select count(distinct q2.athlete_id)
                  from qualification_results q2
                 where q2.event_id = e.event_id) as entries,
               -- The qualification rank itself, not a re-derivation of it.
               -- final_rank is the printed rank where the document gave one
               -- and the computed rank where it did not, so this is the
               -- number the archer actually carried into the draw.
               (select q3.final_rank from qualification_results q3
                 where q3.event_id = e.event_id
                   and q3.athlete_id = a.athlete_id
                 order by q3.round_no limit 1) as seed,
               exists (select 1 from qualification_results q5
                        where q5.event_id = e.event_id
                          and q5.athlete_id = a.athlete_id
                          and q5.total is not null) as has_qualification,
               exists (select 1 from qualification_results q6
                        where q6.event_id = e.event_id
                          and q6.athlete_id = a.athlete_id
                          and q6.distances_recorded = 1) as single_distance,
               (select q7.score_1 from qualification_results q7
                 where q7.event_id = e.event_id
                   and q7.athlete_id = a.athlete_id
                   and q7.distances_recorded = 1 limit 1) as single_score
        from participants p
        join events e on e.event_id = p.event_id
        join athletes a on a.athlete_id = p.athlete_id
        where a.aai_id = any(%(ids)s)
        order by a.display_name
    """, {"comp": competition.competition_id, "ids": list(aai_ids)})

    for row in entries:
        run = AthleteRun(
            name=str(row["display_name"]),
            aai_id=str(row["aai_id"] or ""),
            event=f"{row['bow_style']} {row['gender']} {row['age_level']}",
            # The rank stands even where the score cannot be compared:
            # a single-distance round has no total, but the document
            # still ranked those archers against the field that shot
            # it. Paras Hooda is 27th on a round with no 720.
            seed=row["seed"],
            entries=row["entries"],
            expected_matches=extras.expected_matches,
        )
        _attach_matches(run, int(row["event_id"]), int(row["athlete_id"]))
        _attach_placing(run, extras, int(row["event_id"]),
                        int(row["athlete_id"]))
        extras.runs.append(run)
        # A near miss only means something for someone who shot the
        # qualification and fell short of the cut. An archer with no
        # qualification score did not miss the bracket - they reached it.
        if not run.matches and row["has_qualification"]:
            _attach_near_miss(extras, row)
        if not row["has_qualification"] or row["single_distance"]:
            extras.single_distance.append((
                str(row["display_name"]), str(row["aai_id"] or ""),
                f"{row['bow_style']} {row['gender']} {row['age_level']}",
                row["single_score"], row["seed"],
            ))


def _attach_matches(run: AthleteRun, event_id: int, athlete_id: int) -> None:
    for row in fetch_all("""
        select m.round, coalesce(r.sort_order, 99) as sort_order,
               case when m.athlete1_id = %(a)s then m.athlete2_name
                    else m.athlete1_name end as opponent,
               case when m.athlete1_id = %(a)s then m.score_1 else m.score_2 end as sf,
               case when m.athlete1_id = %(a)s then m.score_2 else m.score_1 end as sa,
               m.winner_athlete_id, m.went_to_shoot_off
        from elimination_matches m
        left join elimination_rounds r on r.round = m.round
        where m.event_id = %(e)s and %(a)s in (m.athlete1_id, m.athlete2_id)
        order by sort_order
    """, {"a": athlete_id, "e": event_id}):
        won = (None if row["winner_athlete_id"] is None
               else row["winner_athlete_id"] == athlete_id)
        run.matches.append(MatchLine(
            round=str(row["round"]), opponent=str(row["opponent"] or "-"),
            score_for=row["sf"], score_against=row["sa"], won=won,
            shoot_off=bool(row["went_to_shoot_off"]),
        ))


def _attach_placing(run: AthleteRun, extras: CompetitionExtras,
                    event_id: int, athlete_id: int) -> None:
    rows = fetch_all("""
        select position, medal from final_ranks
        where event_id = %s and athlete_id = %s
    """, (event_id, athlete_id))
    if rows:
        run.final_position = rows[0]["position"]
        run.medal = rows[0]["medal"]

    # Every entry is listed, not only those who reached the bracket. An archer
    # who qualified and went no further is part of the squad's competition and
    # reads as an omission when the table skips them. Their final place is left
    # empty rather than filled with a dash that could be mistaken for a result.
    extras.placings.append(Placing(
        name=run.name, event=run.event, seed=run.seed,
        final_position=run.final_position, medal=run.medal))

    if not rows:
        return

    # Did the recorded matches actually produce the recorded placing? Some
    # documents print the medal table and the early rounds but not the
    # semi-finals and final, which leaves an athlete showing one won match and
    # a silver medal. Saying so is better than letting it read as an error.
    if run.final_position is not None and run.final_position <= 4:
        decisive = fetch_all("""
            select 1 from elimination_matches m
            join elimination_rounds r on r.round = m.round
            where m.event_id = %s and %s in (m.athlete1_id, m.athlete2_id)
              and coalesce(r.decides_position_to, 99) <= 4
            limit 1
        """, (event_id, athlete_id))
        run.bracket_on_record = bool(decisive)


def _add_weather(competition: Competition, extras: CompetitionExtras,
                 use_weather: bool) -> None:
    if not use_weather:
        extras.weather_note = "Weather lookup was switched off for this run."
        return
    if competition.comp_date is None:
        extras.weather_note = (
            "The competition has no date recorded, so conditions could not be "
            "looked up.")
        return

    # These run over several days and the archive stores only the first. Three
    # days covers the ordinary case without claiming to know the schedule.
    conditions = fetch_weather(competition.venue, competition.comp_date,
                               competition.comp_date + timedelta(days=2))
    if not conditions.available:
        extras.weather_note = conditions.summary
        return

    extras.place = conditions.place
    extras.days = [
        DayConditions(
            day=day.day.strftime("%d %b %Y"),
            temperature_c=day.temperature_c, humidity_pct=day.humidity_pct,
            wind_kmh=day.wind_kmh, wind_gust_kmh=day.wind_gust_kmh,
            wind_direction=day.wind_direction, rain_mm=day.rain_mm,
        )
        for day in conditions.days
    ]


def _attach_near_miss(extras: CompetitionExtras, row: dict) -> None:
    """Record how far a squad entry fell short of the bracket.

    **The cut is read, not inferred.** It used to be the lowest qualification
    score among the archers appearing in the bracket, which is wrong whenever
    the bracket is short of a row - and it was. Bokaro's Recurve Women Senior
    lost its sixteenth qualifier to a spaced registration number, so the cut
    computed as 642 and the report told Tamnna Deshwal she was three points
    short. The printed ranks say otherwise: Pooja is sixteenth on 639 and
    Tamnna seventeenth on the same 639, separated by a shoot-off she lost 9-8.

    So the cut is the score at the last qualifying rank, and the archer's own
    printed rank and shoot-off arrow say how they missed it.
    """
    event_id = int(row["event_id"])
    athlete_id = int(row["athlete_id"])

    own = fetch_all("""
        select q.total, q.score_1, q.printed_rank, q.shoot_off_arrow
        from qualification_results q
        where q.event_id = %(event)s and q.athlete_id = %(athlete)s
    """, {"event": event_id, "athlete": athlete_id})
    if not own:
        return
    mine = own[0]
    score = mine["total"] if mine["total"] is not None else mine["score_1"]
    if score is None:
        return

    # How many archers the draw took. Counted from the bracket, which is
    # reliable for its size even when a qualification row is missing.
    size = fetch_all("""
        select count(distinct athlete_id) as n from (
            select athlete1_id as athlete_id from elimination_matches
             where event_id = %(event)s and athlete1_id is not null
            union
            select athlete2_id from elimination_matches
             where event_id = %(event)s and athlete2_id is not null
        ) both_sides
    """, {"event": event_id})
    bracket_size = int(size[0]["n"]) if size else 0
    if not bracket_size:
        return

    # The score at the last qualifying rank, read off the page, so a bracket
    # missing a row cannot move it.
    cut_rows = fetch_all("""
        select coalesce(q.total, q.score_1) as score
        from qualification_results q
        where q.event_id = %(event)s and q.printed_rank = %(rank)s
    """, {"event": event_id, "rank": bracket_size})
    if not cut_rows or cut_rows[0]["score"] is None:
        return

    extras.near_misses.append(NearMiss(
        name=str(row["display_name"]),
        aai_id=str(row["aai_id"] or ""),
        event=f"{row['bow_style']} {row['gender']} {row['age_level']}",
        total=int(score),
        listed=int(mine["printed_rank"] or row["seed"]),
        cut_score=int(cut_rows[0]["score"]),
        field=int(row["entries"]),
        bracket_size=bracket_size,
        shoot_off_arrow=mine["shoot_off_arrow"],
    ))
