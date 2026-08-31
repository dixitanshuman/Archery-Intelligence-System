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
    """One run per squad entry, with its matches, placing and medal."""
    entries = fetch_all("""
        select distinct a.athlete_id, a.aai_id, a.display_name,
               e.event_id, e.bow_style, e.gender, e.age_level,
               (select count(distinct q2.athlete_id)
                  from qualification_results q2
                 where q2.event_id = e.event_id) as entries,
               (select count(*) + 1 from qualification_results q3
                 where q3.event_id = e.event_id and q3.total > q.total) as seed
        from qualification_results q
        join events e on e.event_id = q.event_id
        join athletes a on a.athlete_id = q.athlete_id
        where e.competition_id = %s and a.aai_id = any(%s)
        order by a.display_name
    """, (competition.competition_id, list(aai_ids)))

    for row in entries:
        run = AthleteRun(
            name=str(row["display_name"]),
            aai_id=str(row["aai_id"] or ""),
            event=f"{row['bow_style']} {row['gender']} {row['age_level']}",
            seed=row["seed"], entries=row["entries"],
            expected_matches=extras.expected_matches,
        )
        _attach_matches(run, int(row["event_id"]), int(row["athlete_id"]))
        _attach_placing(run, extras, int(row["event_id"]),
                        int(row["athlete_id"]))
        extras.runs.append(run)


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
    if not rows:
        return
    run.final_position = rows[0]["position"]
    run.medal = rows[0]["medal"]
    extras.placings.append(Placing(
        name=run.name, event=run.event, seed=run.seed,
        final_position=run.final_position, medal=run.medal))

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
