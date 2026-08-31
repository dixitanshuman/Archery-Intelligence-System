-- 0013_trial_standings.sql
--
-- The combined standing a selection trial finishes on.
--
-- A trial is three events and one answer. Qualification is Event-1, the round
-- robin Event-2, the bracket Event-3; the last page of each category converts
-- each phase to points, adds them and ranks the top eight. That total exists
-- nowhere else in this data and is not derivable from the three phases stored
-- separately - the curve turning a rank into 5.5 points is applied by hand and
-- is not the same curve in every document.
--
-- **This is not `final_ranks`.** A trial already has an elimination podium
-- there, and the combined standing is a different ordering of the same event;
-- writing it into the same table would collide on positions 1-3 and leave two
-- contradictory answers to "who won". It gets its own table, hanging off the
-- same `events` rows, exactly as the round robin does.
--
-- **The medal tally reads trials from here instead.** A selection trial does
-- not award medals - it selects a team, and the team is the top four. The view
-- at the foot of this file counts a trial's top four rather than its bracket
-- podium, and every other competition type is untouched. `final_ranks` keeps
-- its bracket placings for trials as well: nothing is destroyed, the tally just
-- stops treating a trial podium as if it were a championship podium.

create table trial_standings (
    trial_standing_id  bigserial primary key,
    event_id           bigint    not null references events on delete cascade,

    -- Nullable for the same reason as everywhere else in this schema: the page
    -- prints an identifier, but one it prints wrongly still describes a real
    -- archer with a real total. The printed name is never null.
    athlete_id         bigint    references athletes on delete set null,
    athlete_name       text      not null,
    unit               text,

    rank               smallint  not null check (rank > 0),
    -- The rank cell as printed, kept only when it carried more than a number:
    -- '7 (147)' where a tiebreak settled it, '8(x+10=80)' where tens and Xs
    -- did. The tiebreak is the document's reasoning and is not recoverable
    -- from the rank alone.
    rank_as_printed    text,
    -- The line the selectors drew. A trial ranks eight and picks four.
    selected           boolean   not null default false,

    -- Each phase's contribution, where the columns could be read. Null is
    -- honest here: the split is recovered from the table's own column
    -- positions and checked against the total, and a row whose three columns
    -- do not add up is left empty rather than filled with a guess. The rank
    -- and the total are never null, and they are what the table is for.
    event_1_points     numeric(6,2),
    event_2_points     numeric(6,2),
    event_3_points     numeric(6,2),
    total_points       numeric(7,2) not null,

    page               integer,
    source_document_id bigint    references source_documents on delete set null,
    load_run_id        bigint    references load_runs on delete set null,
    created_at         timestamptz not null default now(),

    constraint trial_standings_split_adds_up check (
        event_1_points is null or event_2_points is null or event_3_points is null
        or round(event_1_points + event_2_points + event_3_points, 2)
           = round(total_points, 2)
    )
);

-- One archer appears once in one category's standing. On the printed name,
-- matching `round_robin_standings`, because the name is on every row and a
-- correct identifier is not.
create unique index trial_standings_unique_idx
    on trial_standings (event_id, lower(athlete_name));

create index trial_standings_event_idx    on trial_standings (event_id);
create index trial_standings_athlete_idx  on trial_standings (athlete_id);
create index trial_standings_selected_idx on trial_standings (event_id)
    where selected;

comment on table trial_standings is
    'The Event-1 + Event-2 + Event-3 total a selection trial is decided on, and '
    'the order it produced. Separate from final_ranks, which holds the same '
    'events'' elimination podium.';

-- -------------------------------------------------------------------- views

create or replace view v_trial_standings as
select
    t.trial_standing_id,
    t.event_id,
    v.competition_id, v.competition_name, v.comp_date, v.season, v.venue,
    v.competition_type, v.bow_style, v.gender, v.age_level, v.distance_m,
    v.category_label,
    t.athlete_id,
    a.aai_id,
    coalesce(a.display_name, t.athlete_name) as athlete_name,
    t.athlete_name as name_as_printed,
    t.unit,
    t.rank, t.rank_as_printed, t.selected,
    t.event_1_points, t.event_2_points, t.event_3_points, t.total_points,
    t.page
from trial_standings t
join v_events v on v.event_id = t.event_id
left join athletes a on a.athlete_id = t.athlete_id;

comment on view v_trial_standings is
    'Every selection trial''s combined standing with its tournament context '
    'flattened in.';

-- The medal tally, with trials counted on selection rather than on a podium.
--
-- Dropped and recreated rather than replaced: the view gains a `selected`
-- column before `total_medals`, and `create or replace view` refuses to
-- reorder or rename an existing view's columns.
drop view if exists v_medal_table;

create view v_medal_table as
with podium as (
    -- Everything that is not a selection trial, exactly as before.
    select f.athlete_id, f.medal::text as award
    from v_final_ranks f
    join events e   on e.event_id = f.event_id
    join competitions c on c.competition_id = e.competition_id
    where f.medal is not null
      and coalesce(c.competition_type, '') <> 'Selection Trial'
    union all
    -- A trial selects four; that is what it produced and what it counts for.
    select t.athlete_id, 'Selected' as award
    from trial_standings t
    where t.selected and t.athlete_id is not null
)
select
    a.athlete_id, a.aai_id, a.display_name, a.state_association,
    count(*) filter (where p.award = 'Gold')     as gold,
    count(*) filter (where p.award = 'Silver')   as silver,
    count(*) filter (where p.award = 'Bronze')   as bronze,
    count(*) filter (where p.award = 'Selected') as selected,
    count(*) filter (where p.award <> 'Selected') as total_medals
from podium p
join athletes a on a.athlete_id = p.athlete_id
group by a.athlete_id, a.aai_id, a.display_name, a.state_association
order by gold desc, silver desc, bronze desc, selected desc;

comment on view v_medal_table is
    'Medals per archer, with selection trials counted as team selections '
    'rather than medals. A trial awards no medal - it picks four archers - so '
    'counting its bracket podium alongside a championship podium made the two '
    'mean the same thing when they do not.';
