-- Age bands by World Archery's calendar-year rule, not by age on the day.
--
-- An archer may shoot U-18 "up to and in the year of their 17th birthday" and
-- U-21 "up to and in the year of their 20th" (Book 2, article 4.2). The band is
-- therefore fixed for a whole calendar year and changes on 1 January, not on a
-- birthday: an archer born in November 2006 is a senior from 1 January 2027,
-- eleven months before turning 21.
--
-- 0004 said as much - age_band's comment claims it "matches
-- analysis.categories.age_category" - but v_qualification fed it
-- age_at(dob, comp_date), the *completed* age on the day of the competition.
-- The two rules disagree for any archer whose birthday falls after the
-- competition date in their boundary year, which is 1,580 of the 17,130
-- qualification rows that have a usable date of birth - 9.2%. Each of those
-- was rated against the wrong benchmark anchor, and a U-21 measured against a
-- senior anchor reads as a worse archer than they are.
--
-- The fix is the argument, not the thresholds: age_band's "< 18" and "< 21"
-- express the rule exactly once they are given the age *reached* in the
-- competition year rather than the age completed by its date.
--
-- age_at and the age_at_competition column are deliberately left alone. That
-- column is the archer's true completed age, which is the honest thing to show
-- on a card, and a card reading "age 20, Senior" is correct rather than
-- inconsistent.

-- --------------------------------------------------------------- the reckoning

-- The age an archer reaches during the calendar year of *p_on*, which is the
-- only age World Archery's class rules look at. Null in, null out, as with
-- age_at - a missing date of birth is never guessed at.
create or replace function age_reached(p_dob date, p_on date)
returns integer
language sql immutable as $$
    select case
        when p_dob is null or p_on is null then null
        else (extract(year from p_on) - extract(year from p_dob))::integer
    end;
$$;

comment on function age_reached(date, date) is
    'The age reached during the calendar year of the second date, which is what '
    'World Archery age classes are judged on. Not the completed age - use '
    'age_at for that. Mirrors the arithmetic in analysis.categories.';

-- Unchanged thresholds; the comment now says what the input has to be, because
-- handing this completed ages is exactly the mistake 0004 made.
create or replace function age_band(p_age integer)
returns text
language sql immutable as $$
    select case
        when p_age is null then null
        when p_age < 18   then 'U-18'
        when p_age < 21   then 'U-21'
        else '21 or above'
    end;
$$;

comment on function age_band(integer) is
    'The age category - U-18, U-21 or 21 or above - for an age REACHED in the '
    'competition year, as age_reached gives it. Passing a completed age bands '
    'every archer whose birthday falls later in the year one class too young. '
    'Matches analysis.categories.age_category.';

-- ------------------------------------------------------------- qualification

-- Recreated only to swap age_at for age_reached in the two benchmark
-- expressions. The 30 columns, their names, types and order are untouched, so
-- v_archer_qualification and v_athlete_summary continue to read it unchanged.
create or replace view v_qualification as
select
    q.result_id,
    q.event_id,
    v.competition_id,
    v.competition_name,
    v.comp_date,
    v.season,
    v.venue,
    v.competition_type,
    v.scope,
    v.bow_style,
    v.gender,
    v.age_level,
    v.distance_m,
    v.category_label,
    a.athlete_id,
    a.aai_id,
    a.display_name     as athlete_name,
    q.name_as_printed,
    a.state_association,
    a.date_of_birth,
    -- The archer's true completed age on the day. Not what the band is drawn
    -- from - see age_reached below.
    age_at(a.date_of_birth, v.comp_date) as age_at_competition,
    q.round_no,
    q.score_1,
    q.score_2,
    q.total,
    -- The archer's benchmark category for this result, and the 0-100 rating the
    -- score earns against it. The band comes from the year of the competition,
    -- which is the basis the competition itself entered them on; the
    -- performance workbooks use the run date's year instead, so a young
    -- athlete's category can still differ between the two.
    benchmark_category_code(v.bow_style, v.gender, v.distance_m,
                            age_reached(a.date_of_birth, v.comp_date)) as benchmark_category,
    benchmark_points(q.total,
        benchmark_category_code(v.bow_style, v.gender, v.distance_m,
                                age_reached(a.date_of_birth, v.comp_date)), 'A') as benchmark_rating,
    -- Finishing position within this event and round, by score.
    rank() over (partition by q.event_id, q.round_no order by q.total desc) as rank_in_event,
    count(*) over (partition by q.event_id, q.round_no) as entries_in_event,
    q.source_document_id
from qualification_results q
join v_events v on v.event_id = q.event_id
join athletes a on a.athlete_id = q.athlete_id;
