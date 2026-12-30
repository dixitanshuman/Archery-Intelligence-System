-- A final placing is unique per archer, not per name.
--
-- 0002 made (event_id, lower(athlete_name)) unique, on the reasoning that two
-- rows with one name in one event must be a source defect. They are not always:
-- the 41st Sub-Junior Nationals has two archers called Khushi Kumari in the same
-- event, one from Uttar Pradesh (AAI-7095) and one from SPSB, who finished 33rd.
-- The index let the first in and silently dropped the second.
--
-- An archer with an identifier is now unique by that identifier. A row with no
-- identifier (an ambiguous name the loader refused to guess at) is still kept
-- to one per name, so a name printed twice on a sheet is not loaded twice.
drop index if exists final_ranks_unique_athlete_idx;

create unique index final_ranks_unique_athlete_idx
    on final_ranks (event_id, athlete_id)
    where athlete_id is not null;

create unique index final_ranks_unique_unidentified_idx
    on final_ranks (event_id, lower(athlete_name))
    where athlete_id is null;
