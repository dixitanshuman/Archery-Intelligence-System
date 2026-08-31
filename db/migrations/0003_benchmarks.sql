-- 0003_benchmarks.sql
--
-- What "world class" means, per category, derived from Olympic, World
-- Championship, World Cup and Youth World Championship qualification rounds.
--
-- The workbook holds these as twelve wide rows - P(100), P(95), P(90), P(50),
-- A(100) ... F(50) as thirteen columns. Here they are long: one row per
-- category, measure and anchor. That is what turns "convert this score to
-- points" into a two-row lookup instead of a column name assembled from
-- strings, and it means adding a fifth anchor is an insert rather than a
-- migration.

create type benchmark_measure as enum ('P', 'A', 'F');

comment on type benchmark_measure is
    'P = Potential (mean of an archer''s best four rounds), A = Average (all '
    'rounds), F = Form (latest four by date). A single competition score is '
    'converted on the A anchors, because those are the like-for-like comparison '
    'for one observation.';

-- The twelve categories the benchmark table covers. These are benchmark
-- categories, not age sections: an archer's benchmark follows the distance they
-- shot, so a U-18 recurve benchmark is a 60m benchmark and comparing a 70m score
-- to it would be invalid.
create table benchmark_categories (
    category_code text      primary key,
    label         text      not null unique,
    bow_style     bow_style not null,
    gender        gender    not null,
    -- 'U-18' | 'U-21' | '21 or above'
    age_band      text      not null,
    -- The distance this category is shot over. Every comparison against these
    -- anchors must be a score shot at this distance.
    distance_m    smallint  not null check (distance_m between 10 and 90),
    sort_order    smallint  not null unique
);

create table benchmark_anchors (
    benchmark_anchor_id bigserial primary key,
    category_code       text      not null references benchmark_categories on delete cascade,
    measure             benchmark_measure not null,
    -- The rating this score is worth: 100, 95, 90 or 50 points. The 50 anchor is
    -- the world top-32 qualification score, which is why an athlete reaching it
    -- has met an international standard rather than approached one.
    anchor              smallint  not null check (anchor between 0 and 100),
    score               numeric(6,2) not null check (score >= 0 and score <= 720),
    unique (category_code, measure, anchor)
);

create index benchmark_anchors_lookup_idx on benchmark_anchors (category_code, measure);

-- The evidence behind each anchor: which world-level results were averaged, and
-- whether there were enough of them. A benchmark nobody can audit is a number
-- somebody will eventually distrust for the wrong reason.
create table benchmark_samples (
    benchmark_sample_id bigserial primary key,
    category_code       text      not null references benchmark_categories on delete cascade,
    -- The finishing rank these scores were taken from: 1, 2, 3 or 32.
    rank                smallint  not null,
    anchor              smallint  not null,
    scores_used         smallint  not null,
    -- Newest first, exactly as the workbook records them.
    scores              text,
    short_sample        boolean   not null default false,
    unique (category_code, rank, anchor)
);

-- One row per generation of the benchmark set, so a rating can be tied to the
-- benchmark edition it was computed against.
create table benchmark_runs (
    benchmark_run_id bigserial   primary key,
    generated_at     timestamptz not null default now(),
    source           text        not null,
    categories       smallint,
    notes            text
);

-- ------------------------------------------------------------ seed categories

-- Distance follows the project's rule: all compound is 50m, U-18 recurve is
-- 60m, and the remaining recurve categories are 70m.
insert into benchmark_categories
    (category_code, label, bow_style, gender, age_band, distance_m, sort_order) values
    ('RU18M', 'Recurve Men(U-18)',         'Recurve',  'Male',   'U-18',        60,  1),
    ('RU18W', 'Recurve Women(U-18)',       'Recurve',  'Female', 'U-18',        60,  2),
    ('RM',    'Recurve Men(21 or above)',  'Recurve',  'Male',   '21 or above', 70,  3),
    ('RW',    'Recurve Women(21 or above)','Recurve',  'Female', '21 or above', 70,  4),
    ('RU21M', 'Recurve Men(U-21)',         'Recurve',  'Male',   'U-21',        70,  5),
    ('RU21W', 'Recurve Women(U-21)',       'Recurve',  'Female', 'U-21',        70,  6),
    ('CM',    'Compound Men(21 or above)', 'Compound', 'Male',   '21 or above', 50,  7),
    ('CW',    'Compound Women(21 or above)','Compound','Female', '21 or above', 50,  8),
    ('CU21M', 'Compound Men(U-21)',        'Compound', 'Male',   'U-21',        50,  9),
    ('CU21W', 'Compound Women(U-21)',      'Compound', 'Female', 'U-21',        50, 10),
    ('CU18M', 'Compound Men(U-18)',        'Compound', 'Male',   'U-18',        50, 11),
    ('CU18W', 'Compound Women(U-18)',      'Compound', 'Female', 'U-18',        50, 12);
