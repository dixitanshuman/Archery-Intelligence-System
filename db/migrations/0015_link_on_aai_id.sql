-- 0015_link_on_aai_id.sql
--
-- Makes the link between the two archives survive a national reload.
--
-- `wa_athletes.athlete_id` held a `athletes.athlete_id`, which is a bigserial -
-- and `reset_database.py` empties the roster with ``truncate ... restart
-- identity`` before every ``--refresh``. The loader then re-inserts all 12,604
-- archers and the sequence hands out ids from 1 again. Identical input happens
-- to reproduce identical ids, which is exactly what makes the fault dangerous:
-- it works until one archer is added, removed or reordered upstream, and then
-- every id after that point shifts by one and 203 links quietly point at the
-- wrong archers.
--
-- Nothing would report it. The rows would still join, still return an archer,
-- and still look like international results for somebody on the roster.
--
-- So the link is stored on `aai_id` instead. That is the archer's actual
-- identifier - the number the federation issues, the one this project has spent
-- so much effort defending - and it does not change when a table is reloaded.
-- `athlete_id` stays as a convenience for joining, refreshed by the linker, but
-- `aai_id` is what the link *is*.

alter table wa_athletes
    add column if not exists aai_id text;

-- Carry across what the linker has already established.
update wa_athletes w
set aai_id = a.aai_id
from athletes a
where w.athlete_id = a.athlete_id
  and w.aai_id is null
  and a.aai_id is not null;

create index if not exists wa_athletes_aai_idx on wa_athletes (aai_id)
    where aai_id is not null;

comment on column wa_athletes.aai_id is
    'The national roster number this archer holds. The durable half of the link '
    'between the two archives: unlike athlete_id it is not a serial and does '
    'not change when the roster is reloaded.';

comment on column wa_athletes.athlete_id is
    'Convenience join to the roster, refreshed by link_wa_athletes.py. A '
    'serial, so it is rewritten by every national reload - aai_id is what the '
    'link actually is.';

-- Rebuilt to join on the durable identifier.
drop view if exists v_india_international;

-- `wa_athletes` is joined directly rather than through v_wa_final_ranks: that
-- view predates this column and does not carry it.
create view v_india_international as
select
    v.*, w.aai_id, a.athlete_id as roster_athlete_id,
    a.display_name as roster_name, a.state_association
from v_wa_final_ranks v
join wa_athletes w on w.wa_athlete_id = v.wa_athlete_id
join athletes a on a.aai_id = w.aai_id
where w.aai_id is not null;

comment on view v_india_international is
    'Every international placing achieved by an archer on the national roster, '
    'joined on the AAI number so a roster reload cannot silently repoint it.';
