-- 0010_match_key_and_720.sql
--
-- Two corrections to the international schema.
--
-- **The match key index could not be used for upserts.** 0008 created it as a
-- partial index (`where match_key is not null`), and Postgres will not infer a
-- partial index from a plain `on conflict (match_key)` - it raises "there is no
-- unique or exclusion constraint matching the ON CONFLICT specification". A
-- full unique index does the same job here: Postgres allows any number of nulls
-- in a unique index, so nothing is lost by dropping the predicate.
--
-- **The 1440 round is now excluded at extraction, so the bound goes back to
-- 720.** 0009 raised `wa_qualification.total` to 1440 to admit the one
-- competition in the archive shot over four distances. The decision since is
-- not to carry those competitions at all - a 1350 and a 680 are not comparable
-- scores, and keeping both in one column means every downstream average has to
-- know which is which.
--
-- With the extractor dropping them, the wider bound would only mean a 1440 row
-- that slipped through got stored silently. Better that it fails the load and
-- is looked at.

drop index if exists wa_elim_match_key_idx;

create unique index wa_elim_match_key_idx
    on wa_elimination_matches (match_key);

-- An earlier partial load had already written the 1440 competition's rows, and
-- the loader upserts rather than truncating - so dropping a competition from the
-- extractor does not remove what is already stored. It is deleted here, whole:
-- from `wa_competitions` down, which cascades to its events, its qualification,
-- its matches and its placings. Deleting only the offending scores would leave
-- an event whose archers have no qualification at all, which is worse than
-- either keeping or dropping it cleanly.
delete from wa_competitions
where wa_competition_id in (
    select e.wa_competition_id
    from wa_events e
    join wa_qualification q on q.wa_event_id = e.wa_event_id
    where q.total > 720
);

alter table wa_qualification
    drop constraint if exists wa_qualification_total_check;

alter table wa_qualification
    add constraint wa_qualification_total_check
    check (total is null or total between 0 and 720);

comment on column wa_qualification.total is
    'Qualification score as published, over a standard 720 round. Competitions '
    'shot over the older 1440 round are excluded before they reach here, so a '
    'value above 720 is a fault rather than a longer round.';
