-- 0001_foundation.sql
--
-- Who an archer is, what a competition is, and where every fact came from.
-- Result tables hang off this and are added by 0002.
--
-- Conventions follow the Judo Intelligence System, so the two projects can be
-- read by the same person without re-learning anything: snake_case unquoted
-- identifiers, timestamptz stored UTC, every record traceable to the document
-- it came from, forward-only migrations.
--
-- The one modelling decision worth stating up front: the workbooks are flat, so
-- "Recurve Women Senior 70m at the 1st NTPC NRT" is repeated on every row. Here
-- that splits into a competition (the tournament) and an event (the category
-- shot inside it). Every result then points at an event, which is what makes
-- "show me every Compound Junior Women result" a join rather than a string
-- match across four columns.

-- ---------------------------------------------------------------- enumerations

-- Closed sets. A new bow style or gender is a schema change, and should be.
create type bow_style         as enum ('Recurve', 'Compound');
create type gender            as enum ('Male', 'Female');
create type competition_scope as enum ('national', 'international');
create type medal_type        as enum ('Gold', 'Silver', 'Bronze');
create type issue_severity    as enum ('critical', 'error', 'warning', 'info');

-- Values are stored in the spelling the source documents use, rather than
-- lowercase codes, because every one of them is displayed verbatim in a report
-- and a webapp. Translating them twice is how a label drifts.

-- ------------------------------------------------------------ reference tables

-- Open sets get a table, not an enum: these grow, and adding a row must not
-- require a migration. Each carries the sort order the domain has but the
-- alphabet does not - "Sub Junior, Junior, Senior" is an age progression.
create table age_levels (
    age_level   text     primary key,
    sort_order  smallint not null unique,
    description text
);

create table competition_types (
    competition_type text     primary key,
    sort_order       smallint not null unique,
    -- Whether results here feed the national ranking. A selection trial and a
    -- ranking tournament are different tests of an archer, and an analysis that
    -- averages them together is answering no question anyone asked.
    is_ranking_event boolean  not null default false,
    description      text
);

-- The vocabulary of a knockout draw, in the order it is shot. `sort_order` is
-- what lets a webapp put R64 before the Final without a CASE expression in
-- every query.
create table elimination_rounds (
    round                 text     primary key,
    sort_order            smallint not null unique,
    -- A place decider settles a specific pair of positions (the bronze match
    -- settles 3rd and 4th); a main-draw round advances the winner.
    is_place_decider      boolean  not null default false,
    decides_position_from smallint,
    decides_position_to   smallint,
    description           text
);

-- ------------------------------------------------------------------- lineage

-- Every file a fact can be traced back to. `sha256` is unique, which is what
-- makes re-ingesting the same document a no-op rather than a duplicate - the
-- same guarantee the extraction pipeline's content-hash ledger already gives.
create table source_documents (
    source_document_id bigserial   primary key,
    filename           text        not null,
    sha256             char(64)    unique,
    source_type        text        not null default 'pdf',
    pages              integer,
    extracted_at       timestamptz,
    run_id             text,
    loaded_at          timestamptz not null default now()
);

create index source_documents_filename_idx on source_documents (filename);

-- One row per load of a workbook into this database, so a row can be attributed
-- to the run that wrote it and a bad load can be found and undone.
create table load_runs (
    load_run_id  bigserial   primary key,
    started_at   timestamptz not null default now(),
    finished_at  timestamptz,
    source       text        not null,
    rows_read    integer,
    rows_loaded  integer,
    rows_skipped integer,
    succeeded    boolean,
    notes        text
);

-- Findings that need a human. The elimination validator's failures land here,
-- so "what is wrong with the data" is a query rather than a console transcript
-- someone has to remember to run.
create table data_quality_issues (
    issue_id           bigserial   primary key,
    severity           issue_severity not null,
    code               text        not null,
    message            text        not null,
    entity_type        text,
    entity_id          bigint,
    source_document_id bigint      references source_documents on delete set null,
    detected_at        timestamptz not null default now(),
    resolved_at        timestamptz,
    resolution         text
);

create index data_quality_issues_open_idx
    on data_quality_issues (severity, code) where resolved_at is null;

-- ------------------------------------------------------------------- athletes

-- One row per archer. The AAI id is the natural key and is unique here, but it
-- is nullable on purpose: elimination brackets print names with no identifier
-- at all, and an archer who cannot be identified is still a real competitor
-- whose matches must be recorded.
create table athletes (
    athlete_id        bigserial primary key,
    aai_id            text      unique,
    display_name      text      not null,
    -- Lowercased, punctuation-free, single-spaced. Written by utils/names.py so
    -- the database agrees with the rating engine about what a name is.
    normalized_name   text      not null,
    -- The same name with its words sorted, so "Smaran Sarvesh" and "Sarvesh
    -- Smaran" collapse to one key. Indexed, never unique - collisions are the
    -- point, and resolving them is the identity work's job.
    name_key          text      not null,
    gender            gender,
    date_of_birth     date,
    birth_year        smallint  generated always as
                          (extract(year from date_of_birth)::smallint) stored,
    state_association text,
    association_name  text,
    playing_category  text,
    profile_image     text,
    wa_player_id      text,
    -- True when the athlete was found in player_profile_master.xlsx. False means
    -- they exist only because they appear in a result, which is why their date
    -- of birth and state are blank.
    in_profile_master boolean   not null default false,
    -- True until a human confirms this is a distinct person. A provisional
    -- athlete is a real, usable record; it is one that may later be merged.
    is_provisional    boolean   not null default true,
    created_at        timestamptz not null default now(),
    updated_at        timestamptz not null default now()
);

create index athletes_name_key_idx    on athletes (name_key);
create index athletes_normalized_idx  on athletes (normalized_name);
create index athletes_gender_year_idx on athletes (gender, birth_year);
create index athletes_state_idx       on athletes (state_association);

comment on column athletes.aai_id is
    'Unique, so one id is one archer. Where a single id demonstrably names two '
    'different people the pair is recorded in data_quality_issues rather than '
    'being split automatically - splitting on a name difference would discard '
    'legitimate rows, which this project has already measured.';

-- Every spelling ever seen for an archer, and where it was seen. This is what
-- lets a name that appears once, misspelled, still resolve years later.
create table athlete_aliases (
    alias_id        bigserial   primary key,
    athlete_id      bigint      not null references athletes on delete cascade,
    alias           text        not null,
    normalized_name text        not null,
    name_key        text        not null,
    source          text        not null,
    first_seen      timestamptz not null default now(),
    last_seen       timestamptz not null default now(),
    unique (athlete_id, alias, source)
);

create index athlete_aliases_name_key_idx on athlete_aliases (name_key);
create index athlete_aliases_norm_idx     on athlete_aliases (normalized_name);

-- --------------------------------------------------------------- competitions

create table competitions (
    competition_id     bigserial primary key,
    scope              competition_scope not null default 'national',
    name               text      not null,
    comp_date          date,
    date_to            date,
    venue              text,
    competition_type   text      references competition_types,
    -- The archery season runs 1 April to 31 March, so "2025-26" is the season
    -- containing 23 July 2025. Stored rather than derived because it is a
    -- grouping key in almost every question a coach asks.
    season             text,
    wa_competition_id  text,
    source_document_id bigint    references source_documents on delete set null,
    pages              integer,
    bracket_pages      integer,
    draw_check         text,
    created_at         timestamptz not null default now(),
    updated_at         timestamptz not null default now(),
    -- A tournament is identified by its name, its date and where the results
    -- came from. Age level is deliberately NOT part of this: it belongs to the
    -- event, which is the fix for the flat-file problem where the Senior and
    -- Junior sections of one tournament had to be treated as two competitions.
    unique (scope, name, comp_date)
);

create index competitions_date_idx   on competitions (comp_date desc);
create index competitions_season_idx on competitions (season);
create index competitions_type_idx   on competitions (competition_type);

-- --------------------------------------------------------------------- events

-- One category shot at one competition: bow, gender, age level and distance.
-- This is the unit an archer actually enters, and the unit a benchmark applies
-- to.
create table events (
    event_id       bigserial primary key,
    competition_id bigint    not null references competitions on delete cascade,
    bow_style      bow_style not null,
    gender         gender    not null,
    age_level      text      not null references age_levels,
    -- Metres, as a number. The workbooks carry '70m' as text; a number sorts,
    -- compares and filters correctly, and a webapp needs no parsing to chart it.
    distance_m     smallint  not null check (distance_m between 10 and 90),
    created_at     timestamptz not null default now(),
    unique (competition_id, bow_style, gender, age_level, distance_m)
);

create index events_competition_idx on events (competition_id);
create index events_category_idx    on events (bow_style, gender, age_level, distance_m);

-- ------------------------------------------------------------------- triggers

create or replace function touch_updated_at() returns trigger
language plpgsql as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

create trigger athletes_touch     before update on athletes
    for each row execute function touch_updated_at();
create trigger competitions_touch before update on competitions
    for each row execute function touch_updated_at();

-- --------------------------------------------------------------- seed values

insert into age_levels (age_level, sort_order, description) values
    ('Sub Junior', 1, 'Youngest age section in this corpus'),
    ('Junior',     2, 'Middle age section'),
    ('Senior',     3, 'Open age');

-- The types the corpus contains today, classified from the in-document title.
-- Ranking events are the ones whose results feed national ranking.
insert into competition_types (competition_type, sort_order, is_ranking_event, description) values
    ('NRT',                    1, true,  'National Ranking Tournament'),
    ('Final NRT',              2, true,  'Final National Ranking Tournament'),
    ('Final Women NRT',        3, true,  'Final Women''s National Ranking Tournament'),
    ('Khelo India NRT',        4, true,  'Khelo India National Ranking Tournament'),
    ('National Championship',  5, false, 'National Championship'),
    ('Selection Trial',        6, false, 'Trial for national team selection'),
    ('National Games',         7, false, 'National Games'),
    ('Khelo India Games',      8, false, 'Khelo India Games');

-- Main draw first, in shooting order, then the place deciders in the order they
-- finish. `Lower bracket` is last because it is the catch-all for a round that
-- settled no specific pair of places.
insert into elimination_rounds
    (round, sort_order, is_place_decider, decides_position_from, decides_position_to, description) values
    ('R64',           1,  false, null, null, 'Round of 64'),
    ('R32',           2,  false, null, null, 'Round of 32'),
    ('R16',           3,  false, null, null, 'Round of 16'),
    ('Quarter',       4,  false, null, null, 'Quarter-final'),
    ('Semi',          5,  false, null, null, 'Semi-final'),
    ('Final',         6,  false, 1,    2,    'Gold medal match'),
    ('3rd-4th',       7,  true,  3,    4,    'Bronze medal match'),
    ('5th-6th',       8,  true,  5,    6,    'Place decider'),
    ('7th-8th',       9,  true,  7,    8,    'Place decider'),
    ('9th-10th',      10, true,  9,    10,   'Place decider'),
    ('11th-12th',     11, true,  11,   12,   'Place decider'),
    ('13th-14th',     12, true,  13,   14,   'Place decider'),
    ('15th-16th',     13, true,  15,   16,   'Place decider'),
    ('Lower bracket', 14, false, null, null,
        'A classification round that settled no specific pair of places');
