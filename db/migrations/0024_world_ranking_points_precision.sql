-- 0024_world_ranking_points_precision.sql
--
-- World ranking points to the eighth of a point.
--
-- World Archery awards ranking points in eighths: every list of the
-- 2026-09-14 issue has values like 19.875, 0.375 or 0.625 alongside the
-- quarters and halves. 0023 declared the column numeric(7,2), which rounded
-- 24 of those entries on the way in - 19.875 was stored as 19.88 - so the
-- stored list never matched the published one again, and every re-read was
-- taken for a correction and stored and mirrored anew. numeric(8,3) holds an
-- eighth exactly and anything up to 99999.875; the largest value published is
-- 401.75.
--
-- Postgres will not change the type of a column a view reads, so the view is
-- dropped and recreated around the change, unchanged. A view holds no rows.

drop view if exists wa_world_rankings;

alter table wa_world_ranking_history
    alter column points type numeric(8,3);

create or replace view wa_world_rankings as
select h.category,
       h.issued_on,
       h.rank,
       h.previous_rank,
       h.points,
       h.rank_since,
       h.wa_athlete_id,
       h.name,
       h.noc,
       w.aai_id,
       w.athlete_id,
       h.fetched_at
  from wa_world_ranking_history h
  left join wa_athletes w on w.wa_athlete_id = h.wa_athlete_id
 where h.issued_on = (
       select max(x.issued_on)
         from wa_world_ranking_history x
        where x.category = h.category
 );

comment on view wa_world_rankings is
    'The newest issue of each world ranking list, with the national roster '
    'link (aai_id) where the archer has one.';
comment on column wa_world_ranking_history.points is
    'World Archery ranking points, stored exactly as published: they are '
    'awarded in eighths, so up to three decimal places.';
