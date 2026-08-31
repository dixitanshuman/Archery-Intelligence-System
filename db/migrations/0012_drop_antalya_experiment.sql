-- 0012_drop_antalya_experiment.sql
--
-- Removes Antalya 2025 Hyundai Archery World Cup stage 3, and puts the arrow
-- bound back to ten.
--
-- 0011 widened `arrow_value` to 11 so that competition could load, on the
-- reasoning that its scores were real and consistent rather than corrupt. They
-- are - but it was shot as an experiment: a 60-arrow qualification instead of
-- the standard 72, on a face whose inner ring counts 11. Nothing it produced is
-- comparable with the rest of the archive, in qualification or in the brackets,
-- so it is dropped whole rather than carried with a caveat attached.
--
-- The extractor now excludes it by id, so a rebuild will not bring it back.
-- This removes what is already stored: deleting the competition cascades to its
-- events, qualification, matches, placings and every arrow of both kinds.
--
-- With it gone, an 11 has no legitimate source left, so the bound returns to 10.
-- A future competition shooting eleven-ring will fail the load rather than be
-- absorbed silently - which is the outcome that gets it looked at.

delete from wa_competitions where wa_competition_id = 26295;

alter table wa_match_arrows
    drop constraint if exists wa_match_arrows_arrow_value_check;

alter table wa_match_arrows
    add constraint wa_match_arrows_arrow_value_check
    check (arrow_value is null or arrow_value between 0 and 10);

alter table wa_qualification_arrows
    drop constraint if exists wa_qualification_arrows_arrow_value_check;

alter table wa_qualification_arrows
    add constraint wa_qualification_arrows_arrow_value_check
    check (arrow_value is null or arrow_value between 0 and 10);

comment on column wa_match_arrows.arrow_value is
    'What the arrow scored, 0-10. The one competition in this archive shot on '
    'an eleven-ring face was an experiment and is excluded entirely.';
