-- 0006_round_robin.sql
--
-- The third way a national event is decided. Eleven competitions in this corpus
-- - all of them selection trials - run an "Event-2" round robin after the
-- qualification round: every archer in a pool shoots every other archer once,
-- and the pool is ranked on match points with arrow average as the separator.
--
-- It is not elimination. Nobody is knocked out, there is no bracket, and a
-- result is a *pool placing* rather than a run to a final. Putting these rows in
-- `elimination_matches` would have made "matches played" mean two different
-- things and turned every win rate into a number nobody could interpret. They
-- get their own tables, attached to the same `events` rows the qualification
-- scores hang off, because a round robin is another thing that happened in the
-- same category at the same competition.
--
-- Two tables, because the documents print two things: the per-match line for one
-- archer, and the standings table the pool finished on. The counting half of the
-- standings does reproduce from the matches - all 592 rows agree on matches
-- played, matches won, total score and total arrows - but the ranking half does
-- not: arrow-average rank, arrow-average point, the bonus/penalty total and the
-- Event-2 points that decide the pool are the selectors' own arithmetic, applied
-- by hand and not recoverable from the match lines. That is what the second
-- table is for. The loader still checks the reproducible half on every load, so
-- a future document that does not add up is reported rather than absorbed.

-- ------------------------------------------------------- round robin matches

create table round_robin_matches (
    round_robin_match_id bigserial primary key,
    event_id           bigint    not null references events on delete cascade,

    -- Nullable for the same reason it is nullable on `elimination_matches`:
    -- these sheets print no AAI numbers of their own, so an archer the roster
    -- cannot settle still shot the match and still has a score. The printed
    -- name is never null - it is the only value every row is guaranteed.
    athlete_id         bigint    references athletes on delete set null,
    athlete_name       text      not null,
    -- The state or department the archer shot for, as the pool table printed
    -- it: 'Rajasthan', 'RSPB', 'SSCB'. Kept on the row rather than looked up on
    -- the athlete, because it is what this document said on this day.
    unit               text,

    -- Which of the pool's matches this was, 1..n. Not an opponent: the sheets
    -- are printed one line per archer per match and never name who was on the
    -- other target, so the pairing cannot be reconstructed and is not invented.
    match_no           smallint  not null check (match_no between 1 and 30),

    -- A round robin match is shot over a variable number of arrows - 12 and 15
    -- both occur, and a short match is a real thing rather than a misread - so
    -- the score is bounded by the largest plausible match rather than by 150.
    score              smallint  not null check (score between 0 and 200),
    arrows             smallint  check (arrows between 0 and 30),
    -- As printed. The loader records an issue where it does not reproduce from
    -- score / arrows, rather than overwriting the document.
    arrow_average      numeric(8,4),

    -- Quarter-point adjustments the pool tables apply for shoot-offs and
    -- infringements. Null on the majority of rows: no adjustment is not zero.
    bonus_penalty      numeric(5,2),
    match_point        numeric(4,2),
    won                boolean,

    page               integer,
    source_document_id bigint    references source_documents on delete set null,
    load_run_id        bigint    references load_runs on delete set null,
    created_at         timestamptz not null default now()
);

-- One archer shoots one match of one pool once. Built on the printed name and
-- case-folded, matching `elimination_matches_unique_pairing_idx`, because the
-- name is present on every row and the id is not.
create unique index round_robin_matches_unique_idx
    on round_robin_matches (event_id, lower(athlete_name), match_no);

create index round_robin_matches_event_idx   on round_robin_matches (event_id);
create index round_robin_matches_athlete_idx on round_robin_matches (athlete_id);

comment on table round_robin_matches is
    'One archer''s score in one match of an Event-2 round robin. There is no '
    'opponent column: the source prints one line per archer per match and never '
    'names who was on the other target.';

-- ------------------------------------------------------ round robin standings

create table round_robin_standings (
    round_robin_standing_id bigserial primary key,
    event_id           bigint    not null references events on delete cascade,
    athlete_id         bigint    references athletes on delete set null,
    athlete_name       text      not null,
    unit               text,

    matches_played     smallint  check (matches_played between 0 and 30),
    matches_won        smallint  check (matches_won between 0 and 30),
    total_score        integer   check (total_score >= 0),
    total_arrows       smallint  check (total_arrows >= 0),

    -- Not constrained to a plausible arrow average. Four rows in the corpus
    -- print one with the decimal point lost (9868.3 for 9.8683) and rejecting
    -- them would lose the whole pool rather than the one damaged cell. The
    -- loader records `implausible_arrow_average` against each instead.
    arrow_average      numeric(8,4),
    arrow_average_rank smallint  check (arrow_average_rank > 0),
    arrow_average_point numeric(6,2),

    bonus_penalty_total numeric(6,2),
    match_points        numeric(6,2),
    -- What the pool was ranked on, and where each archer came. Named for the
    -- documents' own term: qualification is Event-1, the round robin Event-2.
    event_2_total_points numeric(7,2),
    event_2_rank         smallint check (event_2_rank > 0),

    page               integer,
    source_document_id bigint    references source_documents on delete set null,
    load_run_id        bigint    references load_runs on delete set null,
    created_at         timestamptz not null default now(),

    constraint round_robin_standings_won_within_played
        check (matches_won is null or matches_played is null
               or matches_won <= matches_played)
);

create unique index round_robin_standings_unique_idx
    on round_robin_standings (event_id, lower(athlete_name));

create index round_robin_standings_event_idx   on round_robin_standings (event_id);
create index round_robin_standings_athlete_idx on round_robin_standings (athlete_id);

comment on table round_robin_standings is
    'The pool table as the document printed it. Stored rather than derived '
    'because the columns that decide the pool - arrow-average rank and point, '
    'bonus/penalty total, Event-2 points - are applied by hand and do not '
    'reproduce from the match lines.';

-- -------------------------------------------------------------------- views

create or replace view v_round_robin as
select
    r.round_robin_match_id,
    r.event_id,
    v.competition_id, v.competition_name, v.comp_date, v.season, v.venue,
    v.competition_type, v.bow_style, v.gender, v.age_level, v.distance_m,
    v.category_label,
    r.athlete_id,
    a.aai_id,
    coalesce(a.display_name, r.athlete_name) as athlete_name,
    r.athlete_name as name_as_printed,
    r.unit,
    r.match_no, r.score, r.arrows, r.arrow_average,
    r.bonus_penalty, r.match_point, r.won,
    r.page
from round_robin_matches r
join v_events v on v.event_id = r.event_id
left join athletes a on a.athlete_id = r.athlete_id;

comment on view v_round_robin is
    'Every round robin match line with its tournament context flattened in. '
    'Sits alongside v_qualification and v_match_participants: one row per '
    'archer per contest, so a win rate across all three is a union of three '
    'views rather than three shapes.';

create or replace view v_round_robin_standings as
select
    s.round_robin_standing_id,
    s.event_id,
    v.competition_id, v.competition_name, v.comp_date, v.season, v.venue,
    v.competition_type, v.bow_style, v.gender, v.age_level, v.distance_m,
    v.category_label,
    s.athlete_id,
    a.aai_id,
    coalesce(a.display_name, s.athlete_name) as athlete_name,
    s.athlete_name as name_as_printed,
    s.unit,
    s.matches_played, s.matches_won, s.total_score, s.total_arrows,
    s.arrow_average, s.arrow_average_rank, s.arrow_average_point,
    s.bonus_penalty_total, s.match_points,
    s.event_2_total_points, s.event_2_rank,
    s.page
from round_robin_standings s
join v_events v on v.event_id = s.event_id
left join athletes a on a.athlete_id = s.athlete_id;

comment on view v_round_robin_standings is
    'The finishing order of each round robin pool, with tournament context.';
