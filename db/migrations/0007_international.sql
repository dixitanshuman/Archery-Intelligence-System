-- 0007_international.sql
--
-- World Archery results, from the 2016 Rio Olympics onward, for every athlete of
-- every nation.
--
-- **These are separate tables, deliberately.** `athletes` is the national
-- roster: 12,604 archers, each with an AAI number, and the whole of this
-- project's identity work rests on that number meaning something. The
-- international archive adds tens of thousands of archers who have no AAI
-- number and never will, keyed instead on a World Archery player id. Merging
-- the two would put mostly-foreign rows into the table every national query
-- reads and would end the AAI id's role as the thing that identifies an archer.
--
-- So the international side is self-contained and joins back at exactly one
-- point: `wa_athletes.athlete_id`, set only where a World Archery athlete has
-- been matched to somebody on the national roster. That column is what answers
-- "how did our archers do abroad"; everything else stays out of the way.
--
-- Four grains, from coarsest to finest: a competition, a category within it, an
-- archer's result in that category, and - for eliminations only - every
-- individual arrow. The last of those is the reason this migration exists at
-- all: World Archery publishes arrow-by-arrow match data that the national
-- documents simply do not contain.

-- ------------------------------------------------------------- competitions

create table wa_competitions (
    -- The feed's own id, not a serial. It is stable, it is what every other
    -- endpoint is keyed on, and it is how a re-harvest recognises a competition
    -- it already holds.
    wa_competition_id  integer primary key,
    name               text    not null,
    start_date         date,
    place              text,
    country            text,
    venue              text,
    -- World Archery's own classification, e.g. 'Olympic Games' / 'World Cup',
    -- and the finer tag its result cards show, e.g. 'World Cup Stage'. Kept as
    -- the feed spells them rather than mapped onto `competition_types`: the
    -- national vocabulary was built for national events and has no row that
    -- means "Asian Grand Prix Circuit".
    level              text,
    sub_level          text,
    season             smallint,
    created_at         timestamptz not null default now()
);

create index wa_competitions_date_idx  on wa_competitions (start_date);
create index wa_competitions_level_idx on wa_competitions (sub_level);

comment on table wa_competitions is
    'One row per World Archery outdoor target competition with published '
    'results, from Rio 2016 onward.';

-- ------------------------------------------------------------------ events

create table wa_events (
    wa_event_id        bigserial primary key,
    wa_competition_id  integer not null
        references wa_competitions on delete cascade,
    -- The feed's category code: RM, RW, CM, CW, RU21M, CU18W and so on. Only
    -- the twelve individual recurve/compound categories are loaded; barebow,
    -- longbow, traditional, masters, para classes and every team event ride in
    -- the same feed and are excluded at extraction, not here.
    category_code      text    not null,
    bow_style          text    not null,
    gender             text    not null,
    age_level          text    not null,
    distance_m         smallint,
    created_at         timestamptz not null default now(),

    constraint wa_events_unique unique (wa_competition_id, category_code)
);

create index wa_events_competition_idx on wa_events (wa_competition_id);

comment on table wa_events is
    'A category shot at an international competition - the international twin '
    'of `events`, and the row every international result hangs off.';

-- ---------------------------------------------------------------- athletes

create table wa_athletes (
    -- Text, not integer: the feed hands these out as strings and there is no
    -- benefit in asserting they will always be numeric.
    wa_athlete_id      text primary key,
    name               text not null,
    noc                text,

    -- The single join back to the national side. Null for the overwhelming
    -- majority - a Korean recurve archer has no AAI number and is not missing
    -- one. Set only where a World Archery athlete has actually been matched to
    -- the roster, never guessed from a name.
    athlete_id         bigint references athletes on delete set null,

    first_seen         date,
    last_seen          date,
    created_at         timestamptz not null default now()
);

create index wa_athletes_noc_idx     on wa_athletes (noc);
create index wa_athletes_athlete_idx on wa_athletes (athlete_id)
    where athlete_id is not null;

comment on column wa_athletes.athlete_id is
    'The national roster archer this is the same person as, where that has been '
    'established. Null means "not matched", which for a foreign archer is the '
    'expected and correct state.';

-- ----------------------------------------------------------- qualification

create table wa_qualification (
    wa_qualification_id bigserial primary key,
    wa_event_id        bigint not null references wa_events on delete cascade,
    wa_athlete_id      text   not null references wa_athletes on delete cascade,

    rank               smallint check (rank > 0),
    total              integer  check (total between 0 and 720),

    -- The feed publishes two tally columns and *names* them per competition:
    -- usually '10+X' and 'X', but not always. The header is stored beside the
    -- count because a 10+X tally and a 10 tally are different numbers and the
    -- column alone cannot say which one a row holds.
    gold_count         smallint check (gold_count >= 0),
    gold_header        text,
    x_count            smallint check (x_count >= 0),
    x_header           text,

    -- Per-distance halves, from the athlete's scorecard. Null where the
    -- scorecard was not published or not harvested - the project's standing
    -- rule is that a split is read, never invented.
    score_1            smallint check (score_1 between 0 and 360),
    score_2            smallint check (score_2 between 0 and 360),
    distances_recorded smallint check (distances_recorded >= 0),

    created_at         timestamptz not null default now(),

    constraint wa_qualification_unique unique (wa_event_id, wa_athlete_id)
);

create index wa_qualification_athlete_idx on wa_qualification (wa_athlete_id);
create index wa_qualification_event_idx   on wa_qualification (wa_event_id);

-- ------------------------------------------------------------ eliminations

-- The international archive runs deeper than any national bracket: a field of
-- 128 is ordinary at a World Cup and unheard of at home. R128 is added to the
-- shared vocabulary rather than given an international spelling of its own, so
-- a round name means the same thing in both datasets.
insert into elimination_rounds (round, sort_order, is_place_decider, description)
values ('R128', 0, false, 'Round of 128')
on conflict (round) do nothing;

create table wa_elimination_matches (
    wa_match_id        bigserial primary key,
    wa_event_id        bigint not null references wa_events on delete cascade,

    round              text   not null references elimination_rounds (round),
    -- As the feed gave it. Kept because it is *not* a reliable name for the
    -- round: Rio 2016 calls the round of 64 phase 32 and everything since calls
    -- it phase 24. The round column above is derived from how many matches
    -- share a phase, which is stable across the whole archive; this column is
    -- kept so that derivation stays auditable.
    phase              smallint,

    -- 'Set' or 'Total'. Recurve is decided on set points out of six; compound
    -- on the arrow total. Both land in score_1/score_2, so without this column
    -- a 6 and a 145 in the same field cannot be told apart.
    match_mode         text not null check (match_mode in ('Set', 'Total')),

    athlete_1          text references wa_athletes on delete set null,
    athlete_2          text references wa_athletes on delete set null,
    seed_1             smallint,
    seed_2             smallint,
    score_1            smallint,
    score_2            smallint,

    went_to_shoot_off  boolean not null default false,
    shoot_off_1        text,
    shoot_off_2        text,

    winner             text references wa_athletes on delete set null,
    -- A bye is a real bracket row with no contest in it, kept rather than
    -- dropped: the archer advanced, and the seeding that gave them the bye is
    -- part of how the bracket ran.
    is_bye             boolean not null default false,
    -- The feed's irregularity mark - a withdrawal, retirement or
    -- disqualification. Empty on a normal match, and the reason a match can
    -- have a winner and no score.
    irm_1              text,
    irm_2              text,

    created_at         timestamptz not null default now()
);

create index wa_elim_event_idx    on wa_elimination_matches (wa_event_id);
create index wa_elim_round_idx    on wa_elimination_matches (round);
create index wa_elim_athlete1_idx on wa_elimination_matches (athlete_1);
create index wa_elim_athlete2_idx on wa_elimination_matches (athlete_2);

comment on table wa_elimination_matches is
    'One international elimination match. Round names follow the domestic '
    '`elimination_rounds` vocabulary so national and international brackets '
    'stack without translation.';

-- ------------------------------------------------------------------ arrows

create table wa_match_arrows (
    wa_arrow_id        bigserial primary key,
    wa_match_id        bigint not null
        references wa_elimination_matches on delete cascade,
    wa_athlete_id      text references wa_athletes on delete set null,

    -- Null on a shoot-off arrow: it belongs to no set, and folding it into the
    -- last one would corrupt that set's total.
    set_no             smallint check (set_no between 1 and 12),
    arrow_no           smallint not null check (arrow_no between 1 and 12),

    -- The face exactly as published - '10', 'X', 'M', and occasionally '9*'
    -- where the feed flags the arrow that settled a shoot-off on
    -- closest-to-centre.
    arrow              text not null,
    -- What it scored: X is ten, M is zero, a mark is ignored. Null only where
    -- the face could not be read at all.
    arrow_value        smallint check (arrow_value between 0 and 10),

    -- As published, not summed from the arrows. Where the two disagree the
    -- published figure is the competition's own record and the arrows are the
    -- more likely half to be incomplete.
    set_total          smallint check (set_total >= 0),
    is_shoot_off       boolean not null default false,

    created_at         timestamptz not null default now()
);

create index wa_arrows_match_idx   on wa_match_arrows (wa_match_id);
create index wa_arrows_athlete_idx on wa_match_arrows (wa_athlete_id);

comment on table wa_match_arrows is
    'Every arrow of every set of every athlete in every elimination round. '
    'Millions of rows, and the one thing the national corpus cannot offer at '
    'all - the PDFs publish match totals, never individual arrows.';

-- ---------------------------------------------- qualification arrows

create table wa_qualification_arrows (
    wa_qual_arrow_id   bigserial primary key,
    wa_event_id        bigint not null references wa_events on delete cascade,
    wa_athlete_id      text   not null references wa_athletes on delete cascade,

    -- Which half of the round. A 720 is two distances of 36 arrows, but a third
    -- block and a shorter end both occur in this archive and are recorded as
    -- shot rather than forced into the 720 shape.
    distance_no        smallint check (distance_no between 1 and 6),
    end_no             smallint check (end_no between 1 and 12),
    arrow_no           smallint not null check (arrow_no between 1 and 12),

    arrow              text not null,
    arrow_value        smallint check (arrow_value between 0 and 10),

    -- What the end scored, and what the archer stood on after it. Both are
    -- published and both are kept: a collapse or a run of tens is only visible
    -- in the running total.
    end_total          smallint check (end_total >= 0),
    running_total      integer  check (running_total >= 0),
    distance_score     smallint check (distance_score between 0 and 360),

    created_at         timestamptz not null default now()
);

create index wa_qual_arrows_event_idx   on wa_qualification_arrows (wa_event_id);
create index wa_qual_arrows_athlete_idx on wa_qualification_arrows (wa_athlete_id);

comment on table wa_qualification_arrows is
    'Every arrow of every end of every archer''s qualification round - 72 per '
    'archer for a standard 720. The national documents publish distance totals '
    'and never the arrows, so this exists only on the international side.';

-- ------------------------------------------------------------ final ranks

create table wa_final_ranks (
    wa_final_rank_id   bigserial primary key,
    wa_event_id        bigint not null references wa_events on delete cascade,
    wa_athlete_id      text   not null references wa_athletes on delete cascade,

    position           smallint not null check (position > 0),
    medal              medal_type,

    created_at         timestamptz not null default now(),

    constraint wa_final_ranks_unique unique (wa_event_id, wa_athlete_id)
);

create index wa_final_ranks_event_idx   on wa_final_ranks (wa_event_id);
create index wa_final_ranks_athlete_idx on wa_final_ranks (wa_athlete_id);

comment on table wa_final_ranks is
    'Where every archer finished, as World Archery published it. Unlike the '
    'national data no podium has to be derived from the bracket - the feed '
    'states the finishing position of the entire field.';

-- -------------------------------------------------------------------- views

create or replace view v_wa_events as
select
    e.wa_event_id,
    c.wa_competition_id, c.name as competition_name, c.start_date, c.season,
    c.venue, c.level, c.sub_level,
    e.category_code, e.bow_style, e.gender, e.age_level, e.distance_m,
    concat_ws(' ', e.bow_style, e.gender, e.age_level) as category_label
from wa_events e
join wa_competitions c on c.wa_competition_id = e.wa_competition_id;

create or replace view v_wa_qualification as
select
    q.wa_qualification_id, v.*,
    q.wa_athlete_id, w.name as athlete_name, w.noc, w.athlete_id,
    q.rank, q.total, q.gold_count, q.gold_header, q.x_count, q.x_header,
    q.score_1, q.score_2
from wa_qualification q
join v_wa_events v on v.wa_event_id = q.wa_event_id
join wa_athletes w on w.wa_athlete_id = q.wa_athlete_id;

create or replace view v_wa_final_ranks as
select
    f.wa_final_rank_id, v.*,
    f.wa_athlete_id, w.name as athlete_name, w.noc, w.athlete_id,
    f.position, f.medal
from wa_final_ranks f
join v_wa_events v on v.wa_event_id = f.wa_event_id
join wa_athletes w on w.wa_athlete_id = f.wa_athlete_id;

-- One row per archer per match rather than per match, so an international win
-- rate is counted the same way `v_match_participants` counts a national one.
create or replace view v_wa_match_participants as
select
    m.wa_match_id, v.*, m.round, m.phase, m.match_mode,
    side.wa_athlete_id, w.name as athlete_name, w.noc, w.athlete_id,
    side.seed, side.score, opponent.wa_athlete_id as opponent_id,
    o.name as opponent_name, o.noc as opponent_noc, opponent.score as opponent_score,
    (m.winner is not null and m.winner = side.wa_athlete_id) as won,
    m.went_to_shoot_off, m.is_bye
from wa_elimination_matches m
join v_wa_events v on v.wa_event_id = m.wa_event_id
cross join lateral (values
    (m.athlete_1, m.seed_1, m.score_1, m.athlete_2, m.score_2),
    (m.athlete_2, m.seed_2, m.score_2, m.athlete_1, m.score_1)
) as side (wa_athlete_id, seed, score, opponent_id, opponent_score)
cross join lateral (select side.opponent_id as wa_athlete_id,
                           side.opponent_score as score) as opponent
left join wa_athletes w on w.wa_athlete_id = side.wa_athlete_id
left join wa_athletes o on o.wa_athlete_id = opponent.wa_athlete_id
where side.wa_athlete_id is not null;

comment on view v_wa_match_participants is
    'One row per archer per international match, with the opponent alongside. '
    'The shape `v_match_participants` uses domestically, so a win rate across '
    'both is a union rather than two different calculations.';

-- What the whole thing was built for: how the national roster performs abroad.
create or replace view v_india_international as
select
    v.*, a.aai_id, a.display_name as roster_name
from v_wa_final_ranks v
join athletes a on a.athlete_id = v.athlete_id
where v.athlete_id is not null;

comment on view v_india_international is
    'Every international placing achieved by an archer on the national roster, '
    'matched through wa_athletes.athlete_id.';
