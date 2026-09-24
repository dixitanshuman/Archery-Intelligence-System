-- 0025_wa_athletes_athlete_id_comment.sql
--
-- The description of wa_athletes.athlete_id, brought up to date.
--
-- 0015 described the column as "refreshed by link_wa_athletes.py". That was
-- true while the linker was the only thing that repaired it, and it meant a
-- national refresh left the column pointing wherever the reissued serial
-- happened to land until someone ran the linker. Since d30c636 the load itself
-- re-points it from aai_id after every refresh (database/wa_links.py), so the
-- description names both. A comment only: no structure or row changes.

comment on column wa_athletes.athlete_id is
    'Convenience join to the roster. A serial, so every national reload '
    'reissues it; build_database.py re-points it from aai_id after each load, '
    'and link_wa_athletes.py does the same when it writes a link. '
    'aai_id is what the link actually is.';
