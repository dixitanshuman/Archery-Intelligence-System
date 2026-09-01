-- The finishing order the document printed, and the counts it breaks ties on.
--
-- Until now every rank in every report was computed by ordering on total. That
-- is right until two archers share a score, and then it is wrong - which is
-- precisely where it matters, because a bracket cut is decided among archers on
-- the same score.
--
-- Bokaro 2026 shows both failures. Paras Hooda is printed 27th and computes as
-- 25th. Tamnna Deshwal is printed 17th on 639, having lost a shoot-off for the
-- last place in the draw; the report called her three points short of a cut of
-- 642, because the cut was inferred from who appeared in the bracket rather
-- than read off the page.
--
--   printed_rank      what the document says, never derived
--   x_count           X count, the first tie-break
--   ten_count         10 count, the second
--   shoot_off_arrow   from a "SO - 8" marker; the arrow that settled a tie
--
-- All four are nullable and none is backfilled. A multi-round table carries
-- three score groups and no per-round rank, and a document that does not print
-- these columns must leave them empty rather than have a value invented. The
-- rows loaded before this migration keep NULL until their document is
-- re-extracted, so a NULL means "not read", never "no rank".
--
-- `shoot_off_arrow` is the only evidence a tie was settled by shooting again.
-- The scores cannot show it: two archers on 639 look identical, and only the
-- marker says which of them shot the extra arrow and what it scored.

alter table qualification_results
    add column if not exists printed_rank    smallint,
    add column if not exists x_count         smallint,
    add column if not exists ten_count       smallint,
    add column if not exists shoot_off_arrow smallint;

comment on column qualification_results.printed_rank is
    'Finishing position as printed by the source document. NULL means the '
    'document did not print one, or the row predates this column - never '
    'that the archer had no rank. Prefer this over any ordering by total: '
    'the two disagree wherever archers tie.';

comment on column qualification_results.shoot_off_arrow is
    'The arrow that settled a tie, from a "SO - 8" marker. Its presence is '
    'the only evidence a shoot-off happened.';

-- Finding an event's cut means reading its ranks, so index them by event.
create index if not exists qualification_results_event_rank_idx
    on qualification_results (event_id, printed_rank)
    where printed_rank is not null;
