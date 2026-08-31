-- 0016_archer_across_archives.sql
--
-- One archer's record across both archives.
--
-- The two sides have been kept apart on purpose - different sources, different
-- keys, different pipelines - and everything so far has been careful not to mix
-- them. These views are the one place that does, and they exist because the
-- question people actually ask is "how does this archer do", not "how does this
-- archer do domestically".
--
-- **They cover the national roster, not the world.** An international row
-- appears here only where `wa_athletes.aai_id` links it to a roster archer -
-- 212 of the 255 Indians, and none of the other 8,120 athletes, who have no AAI
-- number and are not missing one. Use the `v_wa_*` views for the whole field.
--
-- Three things had to be reconciled rather than assumed:
--
-- **What a match score means.** Recurve is decided on set points out of six or
-- seven, compound on the arrow total out of 150, and both land in one column.
-- Nationally the bow style settles it - every one of 3,585 recurve matches
-- scores 7 or under and every compound match runs to 150. Internationally it
-- does not: 78 recurve matches carry `match_mode = 'Total'` - one a bye, the
-- other 77 scoring 0 to 97. So the national side derives `scoring` from the bow
-- and the international side reads the feed's own field, and a query that
-- averages match scores must group by `scoring` or it is averaging two
-- different units.
--
-- **Byes.** The national extractor drops them; the international one records
-- them, because World Archery publishes the bracket slot. They are excluded
-- here so a win rate counts the same thing on both sides.
--
-- **What kind of competition it was.** `competition_type` is the national
-- vocabulary and has no row meaning "World Cup Stage" or "Asian Grand Prix
-- Circuit". Rather than force one onto the other, `competition_class` carries
-- whichever side's own words apply, and `archive` says which vocabulary it is
-- in.

-- One more reconciliation, small but fatal to a union: the national side
-- stores bow style and gender as enum types and the international side as
-- text, so every one of these views casts the enums. Postgres refuses the
-- union outright rather than coercing, which is the good outcome - it is
-- how the mismatch was found.

-- ------------------------------------------------------------ qualification

create or replace view v_archer_qualification as
select
    'National'::text            as archive,
    q.aai_id,
    q.athlete_id,
    q.athlete_name,
    q.state_association,
    q.competition_name,
    q.comp_date                 as competition_date,
    q.season::text              as season,
    q.venue,
    q.competition_type          as competition_class,
    q.bow_style::text, q.gender::text, q.age_level, q.distance_m,
    q.category_label,
    q.round_no,
    q.rank_in_event             as rank,
    q.entries_in_event          as entries,
    q.total, q.score_1, q.score_2
from v_qualification q
where q.aai_id is not null

union all

select
    'International'::text,
    w.aai_id,
    a.athlete_id,
    coalesce(a.display_name, v.athlete_name),
    a.state_association,
    v.competition_name,
    v.start_date,
    v.season::text,
    v.venue,
    coalesce(nullif(v.sub_level, ''), v.level),
    v.bow_style, v.gender, v.age_level, v.distance_m, v.category_label,
    1,                                  -- international publishes one round
    v.rank,
    null::bigint,                       -- field size is not published per row
    v.total, v.score_1, v.score_2
from v_wa_qualification v
join wa_athletes w on w.wa_athlete_id = v.wa_athlete_id
join athletes a    on a.aai_id = w.aai_id
where w.aai_id is not null;

comment on view v_archer_qualification is
    'Every qualification round a roster archer shot, at home or abroad. Totals '
    'are out of 720 on both sides, so they compare directly.';

-- ------------------------------------------------------------------ matches

create or replace view v_archer_matches as
select
    'National'::text            as archive,
    a.aai_id,
    m.athlete_id,
    m.athlete_name,
    m.competition_name,
    m.comp_date                 as competition_date,
    m.season::text              as season,
    m.competition_type          as competition_class,
    m.bow_style::text, m.gender::text, m.age_level, m.category_label,
    m.round, m.round_order,
    m.is_place_decider,
    -- Nationally the bow style is the only signal, and it is exact: every
    -- recurve match scores 7 or under, every compound match runs to 150.
    case when m.bow_style = 'Recurve' then 'Set' else 'Total' end as scoring,
    m.score_for, m.score_against,
    m.opponent_name,
    null::text                  as opponent_noc,
    m.won,
    m.went_to_shoot_off
from v_match_participants m
join athletes a on a.athlete_id = m.athlete_id
where a.aai_id is not null

union all

select
    'International'::text,
    w.aai_id,
    ath.athlete_id,
    coalesce(ath.display_name, v.athlete_name),
    v.competition_name,
    v.start_date,
    v.season::text,
    coalesce(nullif(v.sub_level, ''), v.level),
    v.bow_style, v.gender, v.age_level, v.category_label,
    v.round,
    r.sort_order,
    r.is_place_decider,
    -- The feed says so itself, and it does not always follow the bow: 77
    -- recurve matches are scored cumulatively.
    v.match_mode,
    v.score, v.opponent_score,
    v.opponent_name,
    v.opponent_noc,
    v.won,
    v.went_to_shoot_off
from v_wa_match_participants v
join wa_athletes w  on w.wa_athlete_id = v.wa_athlete_id
join athletes ath   on ath.aai_id = w.aai_id
left join elimination_rounds r on r.round = v.round
where w.aai_id is not null
  and v.is_bye = false;          -- a bye is not a contest on either side

comment on view v_archer_matches is
    'One row per archer per match, both archives, byes excluded so a win rate '
    'counts the same thing on each. Group by `scoring` before averaging a '
    'score: recurve set points and compound totals share the column.';

-- ----------------------------------------------------------------- placings

create or replace view v_archer_placings as
select
    'National'::text            as archive,
    f.aai_id,
    f.athlete_id,
    f.athlete_name,
    f.competition_name,
    f.comp_date                 as competition_date,
    f.season::text              as season,
    f.competition_type          as competition_class,
    f.bow_style::text, f.gender::text, f.age_level, f.category_label,
    f.position,
    f.medal::text               as medal
from v_final_ranks f
where f.aai_id is not null

union all

select
    'International'::text,
    w.aai_id,
    a.athlete_id,
    coalesce(a.display_name, v.athlete_name),
    v.competition_name,
    v.start_date,
    v.season::text,
    coalesce(nullif(v.sub_level, ''), v.level),
    v.bow_style, v.gender, v.age_level, v.category_label,
    v.position,
    v.medal::text
from v_wa_final_ranks v
join wa_athletes w on w.wa_athlete_id = v.wa_athlete_id
join athletes a    on a.aai_id = w.aai_id
where w.aai_id is not null;

comment on view v_archer_placings is
    'Where a roster archer finished, at home or abroad. A national selection '
    'trial''s placings are its bracket''s - the combined standing it was '
    'actually decided on is in `trial_standings`.';

-- ------------------------------------------------------------------- career

create or replace view v_archer_career as
with qual as (
    select aai_id, archive, count(*) rounds, max(total) best, round(avg(total)) mean
    from v_archer_qualification group by 1, 2
),
match as (
    select aai_id, archive, count(*) played,
           count(*) filter (where won) as won
    from v_archer_matches group by 1, 2
),
placed as (
    select aai_id, archive, min(position) best,
           count(*) filter (where medal = 'Gold')   g,
           count(*) filter (where medal = 'Silver') s,
           count(*) filter (where medal = 'Bronze') b
    from v_archer_placings group by 1, 2
)
select
    a.aai_id, a.display_name, a.state_association, a.gender::text as gender,

    coalesce(qn.rounds, 0)  as national_rounds,
    qn.best                 as national_best_score,
    qn.mean                 as national_mean_score,
    coalesce(mn.played, 0)  as national_matches,
    coalesce(mn.won, 0)     as national_wins,
    pn.best                 as national_best_finish,
    coalesce(pn.g, 0) as national_gold,
    coalesce(pn.s, 0) as national_silver,
    coalesce(pn.b, 0) as national_bronze,

    coalesce(qi.rounds, 0)  as international_rounds,
    qi.best                 as international_best_score,
    qi.mean                 as international_mean_score,
    coalesce(mi.played, 0)  as international_matches,
    coalesce(mi.won, 0)     as international_wins,
    pi.best                 as international_best_finish,
    coalesce(pi.g, 0) as international_gold,
    coalesce(pi.s, 0) as international_silver,
    coalesce(pi.b, 0) as international_bronze,

    -- The comparison the whole thing exists for: does an archer hold their
    -- domestic level abroad? Null where they have not shot both.
    case when qn.mean is not null and qi.mean is not null
         then qi.mean - qn.mean end as score_difference_abroad,
    (qi.rounds is not null)         as has_competed_internationally
from athletes a
left join qual   qn on qn.aai_id = a.aai_id and qn.archive = 'National'
left join qual   qi on qi.aai_id = a.aai_id and qi.archive = 'International'
left join match  mn on mn.aai_id = a.aai_id and mn.archive = 'National'
left join match  mi on mi.aai_id = a.aai_id and mi.archive = 'International'
left join placed pn on pn.aai_id = a.aai_id and pn.archive = 'National'
left join placed pi on pi.aai_id = a.aai_id and pi.archive = 'International'
where a.aai_id is not null
  and (qn.rounds is not null or qi.rounds is not null
       or mn.played is not null or mi.played is not null);

comment on view v_archer_career is
    'One row per archer who has a result anywhere, with the two archives side '
    'by side. `score_difference_abroad` is the mean qualification score abroad '
    'less the mean at home, and is null unless they have shot both.';
