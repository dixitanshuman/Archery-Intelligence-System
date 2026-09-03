-- One rank to read, so nobody has to remember which of the other two to use.
--
-- The operator's rule, 2026-09-03: **where the document printed a rank, that
-- rank is used and nothing else.** The computed one is for the archers the
-- page left unranked - most tables print a rank only down to the bracket cut,
-- and below it there is nothing to read.
--
-- Keeping that as a convention invites the mistake it describes: three rank
-- columns and a rule in a comment is a query away from ordering a report by
-- the wrong one. So the rule is the column.
--
--   printed_rank    what the page said. NULL means it printed none.
--   computed_rank   derived from total, the shoot-off arrow, then the counts.
--                   Filled for every row, including rows that already carry a
--                   printed rank, because comparing the two is a check worth
--                   having - it is what caught a rank of 44 stored as an X
--                   count, and later caught a bad fix of mine.
--   final_rank      what to use.
--
-- Generated and stored, so it cannot drift from its inputs and needs nothing
-- run to maintain it.

alter table qualification_results
    add column if not exists final_rank smallint
        generated always as (coalesce(printed_rank, computed_rank)) stored;

comment on column qualification_results.final_rank is
    'The rank to use: the printed one where the document gave it, the '
    'computed one where it did not. Prefer this over either input. Compare '
    'printed_rank against computed_rank to find pages that were misread.';

create index if not exists qualification_results_event_final_rank_idx
    on qualification_results (event_id, final_rank)
    where final_rank is not null;
