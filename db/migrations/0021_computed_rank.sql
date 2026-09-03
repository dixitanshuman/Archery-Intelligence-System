-- The finishing order where the document did not print one.
--
-- `printed_rank` stays exactly what it is: what the page said, and NULL where
-- the page said nothing. That distinction is worth keeping - a NULL there means
-- "not printed", never "no rank" - so the derived order goes in a column of its
-- own rather than filling the gaps in the printed one.
--
-- The order is the operator's, given 2026-09-03: total score first, ties broken
-- by the X count, then by the 10 count. That is the archery convention and the
-- same one the documents use where they do print a rank, which is what makes
-- the two comparable - and comparing them is a check worth having, because a
-- derived rank that disagrees with a printed one means a score, a count or the
-- reading of them is wrong.
--
-- Ranked within (event, round): a selection trial publishes two or three rounds
-- per archer and each is its own standing. Ranking across an event would put
-- one archer's three rounds in competition with each other.

alter table qualification_results
    add column if not exists computed_rank smallint;

comment on column qualification_results.computed_rank is
    'Finishing position derived from total, then X count, then 10 count, '
    'within one event and round. Filled for every ranked row, including those '
    'that already carry a printed_rank, so the two can be compared. Prefer '
    'printed_rank and fall back to this: coalesce(printed_rank, computed_rank).';

create index if not exists qualification_results_event_computed_rank_idx
    on qualification_results (event_id, computed_rank)
    where computed_rank is not null;
