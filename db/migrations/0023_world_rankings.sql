-- 0023_world_rankings.sql
--
-- World Archery's world ranking lists, every issue kept.
--
-- Four lists are stored, the senior individual ones - recurve and compound,
-- men and women. Para, youth and team lists are out of scope by decision
-- (2026-09-16), and the check below keeps them out rather than a comment.
--
-- One row is one archer on one list in one issue. World Witcher stores a list
-- whole: it replaces the (category, issued_on) slice in one transaction, so a
-- list is never half-written and re-reading an issue changes nothing.
--
-- There is no foreign key to wa_athletes. That table means "seen in a
-- harvested competition"; 543 of the 1,352 recurve men ranked on 2026-09-14
-- never were, and a ranking row stands on its own name and NOC instead.

create table if not exists wa_world_ranking_history (
    category        text          not null,
    issued_on       date          not null,
    wa_athlete_id   text          not null,
    name            text          not null,
    noc             text,
    rank            smallint      not null,
    previous_rank   smallint,
    points          numeric(7,2)  not null,
    rank_since      date,
    fetched_at      timestamptz   not null default now(),
    primary key (category, issued_on, wa_athlete_id),
    constraint wa_world_ranking_history_category_check
        check (category in ('RM', 'RW', 'CM', 'CW')),
    constraint wa_world_ranking_history_rank_check
        check (rank > 0)
);

-- One archer's rank and points over time, for the webapp's chart.
create index if not exists wa_world_ranking_history_athlete_idx
    on wa_world_ranking_history (wa_athlete_id, category, issued_on);

comment on table wa_world_ranking_history is
    'Every issue of the four senior individual World Archery ranking lists. '
    'Ties are stored as published. Read wa_world_rankings for the current lists.';
comment on column wa_world_ranking_history.previous_rank is
    'World Archery''s RnkOld. Null where the feed gave no previous rank.';
comment on column wa_world_ranking_history.rank_since is
    'World Archery''s RnkDtSince, stored exactly as published.';

-- The current lists: each list's newest issue. Chosen per list, so a list that
-- failed to refresh goes on showing its previous issue.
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
