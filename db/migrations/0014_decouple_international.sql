-- 0014_decouple_international.sql
--
-- Stops a routine national reload from destroying the international archive.
--
-- `reset_database.py` empties the national tables with
-- ``truncate ... restart identity cascade`` before every ``--refresh``. The
-- cascade follows foreign keys, and `wa_athletes.athlete_id` referenced
-- `athletes` - so truncating the roster truncated `wa_athletes`, and with it
-- `wa_qualification`, `wa_elimination_matches`, `wa_final_ranks` and both arrow
-- tables. A single refresh of the national masters silently deleted 1.06
-- million elimination arrows, 2.1 million qualification arrows and every
-- international result, and the load that followed reported success because it
-- had never been asked to load them.
--
-- Excluding those tables from the reset does not help: the cascade reaches them
-- through the key, not through the list. The key itself is the problem.
--
-- So it goes. The column stays - it is still the one join between the national
-- roster and the international archive - but as a plain identifier rather than
-- an enforced reference. That is what "separate international tables" has to
-- mean in practice: two schemas that share data by agreement, not two schemas
-- wired together such that emptying one empties the other.
--
-- The cost is that nothing now stops the column holding an athlete_id that no
-- longer exists. That is a real trade, and it is the smaller one: a stale
-- identifier is a row to re-check, while a truncate is hours of harvesting and
-- gives no warning at all. The curation pass that fills this column is where
-- the check belongs, and `v_india_international` joins on it anyway, so a stale
-- value simply drops out of the view rather than corrupting it.

alter table wa_athletes
    drop constraint if exists wa_athletes_athlete_id_fkey;

comment on column wa_athletes.athlete_id is
    'The national roster archer this is the same person as, where that has been '
    'established. Deliberately NOT a foreign key: the national reset truncates '
    'with cascade, and a reference here let it delete the entire international '
    'archive. Maintained by the identity-matching pass, not by the database.';
