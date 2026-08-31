-- 0004_views.sql
--
-- The query surface. Everything above this migration is storage; everything in
-- it is what a webapp, a notebook or a coach with psql actually reads.
--
-- Two things live here.
--
-- **The scoring curve as a SQL function.** `benchmark_points` is a faithful
-- translation of `analysis.scoring.score_to_points` - piecewise-linear through
-- the four anchors, capped above the 100 anchor, and a straight line from the 50
-- anchor to the origin below it. It exists so a webapp can rate a score without
-- calling Python, and it is a translation rather than a second model: if the two
-- ever disagree, this is the one that is wrong.
--
-- **Flat views over the normalised tables.** The schema is normalised because
-- that is how the constraints get to do their job; nobody wants to write the
-- five-table join every time. These views put the join back, once.

-- ------------------------------------------------------------ age categories

-- Completed years at a given date. Null date of birth gives null, which every
-- caller must then handle rather than being handed a guess.
create or replace function age_at(p_dob date, p_on date)
returns integer
language sql immutable as $$
    select case
        when p_dob is null or p_on is null then null
        else extract(year from age(p_on, p_dob))::integer
    end;
$$;

-- The athlete's own age category: under 18, under 21, or 21 and above. Matches
-- analysis.categories.age_category.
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

-- The benchmark category for a score, which is the age category constrained by
-- what the distance actually supports. A U-18 archer shooting 70m is measured
-- against the U-21 benchmark, because 70m has no U-18 benchmark - the U-18
-- recurve benchmark is a 60m benchmark and comparing a 70m score to it would be
-- invalid. Mirrors analysis.categories.benchmark_category.
create or replace function benchmark_category_code(
    p_bow bow_style, p_gender gender, p_distance_m smallint, p_age integer
) returns text
language sql stable as $$
    with supported as (
        select category_code, age_band, sort_order
        from benchmark_categories
        where bow_style = p_bow and gender = p_gender and distance_m = p_distance_m
    ),
    ranked as (
        select category_code, age_band,
               case age_band when 'U-18' then 1 when 'U-21' then 2 else 3 end as band_order
        from supported
    ),
    wanted as (select age_band(p_age) as band)
    select coalesce(
        -- The athlete's own band, where this distance supports it.
        (select category_code from ranked, wanted where ranked.age_band = wanted.band),
        -- Younger than anything this distance supports: use the youngest.
        (select category_code from ranked, wanted
          where wanted.band is not null
            and (case wanted.band when 'U-18' then 1 when 'U-21' then 2 else 3 end)
                < (select min(band_order) from ranked)
          order by band_order limit 1),
        -- Otherwise the oldest this distance supports.
        (select category_code from ranked
          where (select band from wanted) is not null
          order by band_order desc limit 1)
    );
$$;

-- ------------------------------------------------------------- scoring curve

create or replace function benchmark_points(
    p_score numeric, p_category text, p_measure benchmark_measure default 'A'
) returns numeric
language plpgsql stable as $$
declare
    bottom_score numeric; bottom_points numeric;
    top_score    numeric; top_points    numeric;
    low_score    numeric; low_points    numeric;
    high_score   numeric; high_points   numeric;
begin
    if p_score is null or p_category is null then
        return null;
    end if;

    select score, anchor into bottom_score, bottom_points
      from benchmark_anchors
     where category_code = p_category and measure = p_measure
     order by score asc limit 1;

    if bottom_score is null then      -- no anchors for this category
        return null;
    end if;

    select score, anchor into top_score, top_points
      from benchmark_anchors
     where category_code = p_category and measure = p_measure
     order by score desc limit 1;

    -- Capped: nothing above the 100 anchor scores more.
    if p_score >= top_score then
        return top_points;
    end if;

    -- Below the lowest anchor: a straight line down to the origin, so the whole
    -- sub-benchmark field stays ranked instead of collapsing onto zero.
    if p_score < bottom_score then
        if p_score <= 0 then
            return 0;
        end if;
        return round(bottom_points * p_score / bottom_score, 2);
    end if;

    -- Between two anchors: linear interpolation on the bracketing pair.
    select score, anchor into low_score, low_points
      from benchmark_anchors
     where category_code = p_category and measure = p_measure and score <= p_score
     order by score desc limit 1;

    select score, anchor into high_score, high_points
      from benchmark_anchors
     where category_code = p_category and measure = p_measure and score >= p_score
     order by score asc limit 1;

    if high_score = low_score then
        return high_points;
    end if;

    return round(
        low_points + (p_score - low_score) * (high_points - low_points)
                     / (high_score - low_score), 2);
end;
$$;

comment on function benchmark_points is
    'Translation of analysis.scoring.score_to_points with the default to-zero '
    'tail. Where this and the Python disagree, the Python is authoritative.';

-- -------------------------------------------------------------------- events

create or replace view v_events as
select
    e.event_id,
    e.competition_id,
    c.name             as competition_name,
    c.comp_date,
    c.season,
    c.venue,
    c.competition_type,
    c.scope,
    e.bow_style,
    e.gender,
    e.age_level,
    e.distance_m,
    -- Cast explicitly: relying on the implicit enum-to-text operator here
    -- would make the view depend on operator resolution rather than saying
    -- what it means.
    e.bow_style::text || ' ' || e.gender::text || ' ' || e.age_level
        as category_label,
    al.sort_order      as age_level_order
from events e
join competitions c using (competition_id)
join age_levels al using (age_level);

comment on view v_events is
    'One row per category shot at one competition, with its tournament context '
    'flattened in. The starting point for almost every other query.';

-- ------------------------------------------------------------- qualification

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
    age_at(a.date_of_birth, v.comp_date) as age_at_competition,
    q.round_no,
    q.score_1,
    q.score_2,
    q.total,
    -- The archer's benchmark category for this result, and the 0-100 rating the
    -- score earns against it. Age is taken at the competition rather than at
    -- today, which is the right basis for a historical result - note that the
    -- performance workbooks use the run date instead, so a young athlete's
    -- category can differ between the two.
    benchmark_category_code(v.bow_style, v.gender, v.distance_m,
                            age_at(a.date_of_birth, v.comp_date)) as benchmark_category,
    benchmark_points(q.total,
        benchmark_category_code(v.bow_style, v.gender, v.distance_m,
                                age_at(a.date_of_birth, v.comp_date)), 'A') as benchmark_rating,
    -- Finishing position within this event and round, by score.
    rank() over (partition by q.event_id, q.round_no order by q.total desc) as rank_in_event,
    count(*) over (partition by q.event_id, q.round_no) as entries_in_event,
    q.source_document_id
from qualification_results q
join v_events v on v.event_id = q.event_id
join athletes a on a.athlete_id = q.athlete_id;

-- --------------------------------------------------------------- match play

create or replace view v_matches as
select
    m.match_id,
    m.event_id,
    v.competition_id,
    v.competition_name,
    v.comp_date,
    v.season,
    v.competition_type,
    v.bow_style,
    v.gender,
    v.age_level,
    v.distance_m,
    v.category_label,
    m.round,
    r.sort_order       as round_order,
    r.is_place_decider,
    m.athlete1_id, m.athlete1_name, m.score_1,
    m.athlete2_id, m.athlete2_name, m.score_2,
    m.went_to_shoot_off, m.shoot_off_1, m.shoot_off_2,
    m.winner_athlete_id, m.winner_name,
    m.source_document_id
from elimination_matches m
join v_events v on v.event_id = m.event_id
join elimination_rounds r on r.round = m.round;

-- The same matches melted to one row per archer per match. This is what makes a
-- win rate a `group by` rather than two queries unioned together, and it is why
-- the matches themselves are stored once rather than twice.
create or replace view v_match_participants as
select
    m.match_id, m.event_id, m.competition_id, m.competition_name, m.comp_date,
    m.season, m.competition_type, m.bow_style, m.gender, m.age_level,
    m.distance_m, m.category_label, m.round, m.round_order, m.is_place_decider,
    m.athlete1_id       as athlete_id,
    m.athlete1_name     as athlete_name,
    m.score_1           as score_for,
    m.athlete2_id       as opponent_id,
    m.athlete2_name     as opponent_name,
    m.score_2           as score_against,
    m.went_to_shoot_off,
    case when m.winner_athlete_id is null and m.winner_name is null then null
         when m.winner_athlete_id is not null then (m.winner_athlete_id = m.athlete1_id)
         else lower(m.winner_name) = lower(m.athlete1_name) end as won
from v_matches m
union all
select
    m.match_id, m.event_id, m.competition_id, m.competition_name, m.comp_date,
    m.season, m.competition_type, m.bow_style, m.gender, m.age_level,
    m.distance_m, m.category_label, m.round, m.round_order, m.is_place_decider,
    m.athlete2_id, m.athlete2_name, m.score_2,
    m.athlete1_id, m.athlete1_name, m.score_1,
    m.went_to_shoot_off,
    case when m.winner_athlete_id is null and m.winner_name is null then null
         when m.winner_athlete_id is not null then (m.winner_athlete_id = m.athlete2_id)
         else lower(m.winner_name) = lower(m.athlete2_name) end
from v_matches m;

-- ------------------------------------------------------------- final placings

create or replace view v_final_ranks as
select
    f.final_rank_id, f.event_id,
    v.competition_id, v.competition_name, v.comp_date, v.season,
    v.competition_type, v.bow_style, v.gender, v.age_level, v.distance_m,
    v.category_label,
    f.athlete_id, f.athlete_name, a.aai_id, a.state_association,
    f.position, f.medal
from final_ranks f
join v_events v on v.event_id = f.event_id
left join athletes a on a.athlete_id = f.athlete_id;

-- --------------------------------------------------------- athlete summaries

create or replace view v_athlete_summary as
with qual as (
    select athlete_id,
           count(*)                        as qualification_rounds,
           count(distinct competition_id)  as competitions,
           max(total)                      as best_score,
           round(avg(total), 1)            as average_score,
           max(comp_date)                  as last_competed,
           min(comp_date)                  as first_competed,
           round(max(benchmark_rating), 1) as best_rating
    from v_qualification
    group by athlete_id
),
matches as (
    select athlete_id,
           count(*)                                   as matches_played,
           count(*) filter (where won)                as matches_won,
           count(*) filter (where won is false)       as matches_lost,
           count(*) filter (where went_to_shoot_off)  as shoot_offs
    from v_match_participants
    where athlete_id is not null
    group by athlete_id
),
medals as (
    select athlete_id,
           count(*) filter (where medal = 'Gold')   as gold,
           count(*) filter (where medal = 'Silver') as silver,
           count(*) filter (where medal = 'Bronze') as bronze
    from v_final_ranks
    where athlete_id is not null
    group by athlete_id
)
select
    a.athlete_id, a.aai_id, a.display_name, a.gender, a.date_of_birth,
    a.state_association, a.in_profile_master,
    coalesce(q.qualification_rounds, 0) as qualification_rounds,
    coalesce(q.competitions, 0)         as competitions,
    q.best_score, q.average_score, q.best_rating,
    q.first_competed, q.last_competed,
    coalesce(m.matches_played, 0)       as matches_played,
    coalesce(m.matches_won, 0)          as matches_won,
    coalesce(m.matches_lost, 0)         as matches_lost,
    case when coalesce(m.matches_won, 0) + coalesce(m.matches_lost, 0) > 0
         then round(100.0 * m.matches_won / (m.matches_won + m.matches_lost), 1)
    end                                 as win_rate_pct,
    coalesce(m.shoot_offs, 0)           as shoot_offs,
    coalesce(d.gold, 0)                 as gold,
    coalesce(d.silver, 0)               as silver,
    coalesce(d.bronze, 0)               as bronze
from athletes a
left join qual    q on q.athlete_id = a.athlete_id
left join matches m on m.athlete_id = a.athlete_id
left join medals  d on d.athlete_id = a.athlete_id;

comment on view v_athlete_summary is
    'One row per archer: how much they have competed, how well, and their match '
    'record. Includes archers with no results, so a roster page can show them '
    'as such rather than dropping them.';

-- ---------------------------------------------------------------- leaderboards

create or replace view v_medal_table as
select
    a.athlete_id, a.aai_id, a.display_name, a.state_association,
    count(*) filter (where f.medal = 'Gold')   as gold,
    count(*) filter (where f.medal = 'Silver') as silver,
    count(*) filter (where f.medal = 'Bronze') as bronze,
    count(*) filter (where f.medal is not null) as total_medals
from v_final_ranks f
join athletes a on a.athlete_id = f.athlete_id
where f.medal is not null
group by a.athlete_id, a.aai_id, a.display_name, a.state_association
order by gold desc, silver desc, bronze desc;

create or replace view v_competition_summary as
select
    c.competition_id, c.name, c.comp_date, c.season, c.venue,
    c.competition_type, c.scope,
    count(distinct e.event_id)                as events,
    count(distinct q.athlete_id)              as athletes,
    count(q.result_id)                        as qualification_rows,
    (select count(*) from elimination_matches m
      join events e2 using (event_id) where e2.competition_id = c.competition_id)
                                              as elimination_matches
from competitions c
left join events e on e.competition_id = c.competition_id
left join qualification_results q on q.event_id = e.event_id
group by c.competition_id, c.name, c.comp_date, c.season, c.venue,
         c.competition_type, c.scope
order by c.comp_date desc nulls last;
