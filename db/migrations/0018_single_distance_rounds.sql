-- How many distances a qualification score was shot over.
--
-- Every national qualification in this archive was a 720 - two 360-arrow
-- distances, summed to a total - until Bokaro 2026. Its Senior Recurve Men
-- event shot the first distance and never the second: the weather closed in.
-- The page prints one score column and no total, and 80 archers sit under it.
--
-- The extractor found none of them. It recognises a score by arithmetic, two
-- halves that sum to a third, so a row with a single 340 and no total yielded
-- nothing - and the rows were dropped silently, with 80 results and a fifth
-- place among them never reaching the archive and no issue recorded to say so.
--
-- Storing them needs this column, because a 360-arrow score cannot be allowed
-- to look like a 720. `total` stays null for these rows: it is the column every
-- average, benchmark and level estimate reads, and a 340 sitting in it would
-- quietly drag down every figure that touches the archer. The score lives in
-- `score_1` alone, and `distances_recorded` says why the total is missing.
--
--   distances_recorded = 2  a standard 720. total = score_1 + score_2.
--   distances_recorded = 1  one distance only. total is null by design.
--
-- Existing rows are all 720s, so the default backfills them correctly.
--
-- **Analysis must exclude the single-distance rows and reporting must not.**
-- They are a true record of what an archer shot and belong in a squad report,
-- which describes one competition; they are not comparable with anything and
-- must stay out of the performance analysis, the benchmarks and the dossiers,
-- which compare across competitions.

alter table qualification_results
    add column if not exists distances_recorded smallint not null default 2;

comment on column qualification_results.distances_recorded is
    'Distances shot: 2 = standard 720 with a total, 1 = one distance only '
    'and total is null. Single-distance rows are reportable but never '
    'comparable - exclude them from any cross-competition analysis.';

-- A total and the distance count must agree, so a later loader cannot write a
-- half-round with a total or a full round without one.
alter table qualification_results
    drop constraint if exists qualification_results_distance_total_agree;

alter table qualification_results
    add constraint qualification_results_distance_total_agree
    check (
        (distances_recorded = 2 and total is not null)
        or (distances_recorded = 1 and total is null)
    );

create index if not exists qualification_results_distances_idx
    on qualification_results (distances_recorded)
    where distances_recorded <> 2;
