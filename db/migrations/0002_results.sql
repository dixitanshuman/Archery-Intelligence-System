-- 0002_results.sql
--
-- The facts: what an archer shot in qualification, who they met in the brackets,
-- and where they finished.
--
-- Qualification and elimination stay in separate tables for the same reason the
-- project keeps them in separate workbooks - a qualification row is one archer's
-- round score, an elimination row is a contest between two archers, and they
-- share no columns beyond the event. Forcing them together would give every
-- qualification row an empty opponent.
--
-- International results are NOT a third table. They are qualification results
-- whose competition carries scope = 'international'. The shape is identical, and
-- splitting them would mean every "all results for this archer" query became a
-- union that somebody will eventually forget to write.

-- ------------------------------------------------------- qualification results

create table qualification_results (
    result_id          bigserial primary key,
    event_id           bigint    not null references events on delete cascade,
    athlete_id         bigint    not null references athletes on delete cascade,
    -- A multi-round competition shoots the same category more than once. The
    -- rating engine averages rounds 1-3; keeping them as separate rows means
    -- that averaging stays a decision the analysis makes, not one the storage
    -- has already made irreversibly.
    round_no           smallint  not null default 1 check (round_no between 1 and 9),
    -- The two halves of a 720 round. Either may be absent: the World Archery
    -- API does not always publish them, and an unpublished half is null rather
    -- than zero, because zero is a score an archer can actually shoot.
    score_1            smallint  check (score_1 between 0 and 400),
    score_2            smallint  check (score_2 between 0 and 400),
    total              smallint  not null check (total between 0 and 720),
    -- The name exactly as the document printed it. The athlete's canonical
    -- spelling lives on `athletes`; this is what was on the page, and the two
    -- differ often enough that provenance needs both.
    name_as_printed    text,
    source_document_id bigint    references source_documents on delete set null,
    load_run_id        bigint    references load_runs on delete set null,
    created_at         timestamptz not null default now(),
    -- One archer shoots one round of one event once. This is the constraint the
    -- project had to enforce by hand: round 1 is frequently published twice in
    -- the same document, which silently double-counted 77 rows until a validator
    -- disagreed with the pipeline. Here the database refuses it.
    unique (event_id, athlete_id, round_no)
);

create index qualification_results_athlete_idx on qualification_results (athlete_id);
create index qualification_results_event_idx   on qualification_results (event_id);
create index qualification_results_total_idx   on qualification_results (total desc);

comment on table qualification_results is
    'One archer''s score in one round of one event. Scores below 400 are '
    'retirements by the rating engine''s rule, but they are stored as shot - '
    'filtering is an analysis decision and belongs in the query, not the load.';

-- --------------------------------------------------------- elimination matches

create table elimination_matches (
    match_id            bigserial primary key,
    event_id            bigint    not null references events on delete cascade,
    round               text      not null references elimination_rounds,

    -- Both archers. The id is nullable because brackets print names with no
    -- identifier, and an archer the roster cannot resolve still shot the match.
    -- The printed name is never null, because that is what the page actually
    -- said and it is the only thing every match is guaranteed to have.
    athlete1_id         bigint    references athletes on delete set null,
    athlete1_name       text      not null,
    athlete2_id         bigint    references athletes on delete set null,
    athlete2_name       text      not null,

    -- Recurve is scored in set points (0-7), compound as a total out of 150.
    -- One column pair holds both, because which one applies is determined by
    -- the event's bow style and duplicating the columns would leave half of
    -- them null on every row.
    score_1             smallint  check (score_1 between 0 and 150),
    score_2             smallint  check (score_2 between 0 and 150),

    went_to_shoot_off   boolean   not null default false,
    shoot_off_1         text,
    shoot_off_2         text,

    -- Null where the source shows neither a higher score nor a mark separating
    -- the two archers. 123 such matches exist and inventing a winner for them
    -- would put a fabricated result on someone's record.
    winner_athlete_id   bigint    references athletes on delete set null,
    winner_name         text,

    source_document_id  bigint    references source_documents on delete set null,
    load_run_id         bigint    references load_runs on delete set null,
    created_at          timestamptz not null default now(),

    -- Nobody shoots themselves. This fires on state names misread as archers,
    -- which is the same class of defect excluded_names.csv already handles for
    -- qualification.
    constraint elimination_matches_distinct_archers
        check (athlete1_name is distinct from athlete2_name),
    -- The winner is one of the two people in the match, or nobody.
    constraint elimination_matches_winner_played
        check (
            winner_athlete_id is null
            or winner_athlete_id = athlete1_id
            or winner_athlete_id = athlete2_id
        )
);

create index elimination_matches_event_idx    on elimination_matches (event_id);
create index elimination_matches_athlete1_idx on elimination_matches (athlete1_id);
create index elimination_matches_athlete2_idx on elimination_matches (athlete2_id);
create index elimination_matches_winner_idx   on elimination_matches (winner_athlete_id);
create index elimination_matches_round_idx    on elimination_matches (round);

-- One pair meets once per round of an event. Built on the printed names because
-- they are the only values guaranteed to be present, and case-folded because the
-- documents are inconsistent about it.
create unique index elimination_matches_unique_pairing_idx
    on elimination_matches (event_id, round, lower(athlete1_name), lower(athlete2_name));

comment on table elimination_matches is
    'Byes and DNS walkovers are deliberately absent: nobody shot them, and a row '
    'would put a win on an archer''s record for turning up and divide every win '
    'rate by the wrong number.';

-- ------------------------------------------------------------- final placings

create table final_ranks (
    final_rank_id      bigserial primary key,
    event_id           bigint    not null references events on delete cascade,
    athlete_id         bigint    references athletes on delete set null,
    athlete_name       text      not null,
    position           smallint  not null check (position > 0),
    medal              medal_type,
    page               integer,
    source_document_id bigint    references source_documents on delete set null,
    load_run_id        bigint    references load_runs on delete set null,
    created_at         timestamptz not null default now()
);

-- An archer finishes an event in one place. Two archers sharing a position is a
-- source defect, not a tie: it is recorded in data_quality_issues and the second
-- row is not loaded. Expressed as an index rather than a table constraint
-- because it is case-folded, and Postgres allows expressions only on indexes.
create unique index final_ranks_unique_athlete_idx
    on final_ranks (event_id, lower(athlete_name));

create index final_ranks_event_idx    on final_ranks (event_id);
create index final_ranks_athlete_idx  on final_ranks (athlete_id);
create index final_ranks_position_idx on final_ranks (position);
create index final_ranks_medal_idx    on final_ranks (medal) where medal is not null;
