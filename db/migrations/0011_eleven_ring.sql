-- 0011_eleven_ring.sql
--
-- An arrow can score 11.
--
-- `arrow_value` was bounded at 10, which is the highest score on a World
-- Archery target face and was wrong for exactly one competition in the archive.
-- Antalya 2025 Hyundai Archery World Cup stage 3 was shot under a trial scoring
-- system where the inner ring counts 11 rather than 10, and its match scores
-- are consistent with that throughout:
--
--     Arr : 10,10,11,11,10,10,11,11,10,10,11,11,11,9,11
--     SP  : 31|31|32|32|31          -> 157 over fifteen arrows
--
-- Thirty-one from three arrows is impossible on a ten-ring face and ordinary on
-- an eleven-ring one. The ends add up, the match totals add up, and 1,781
-- arrows across 240 matches say the same thing. The data is right and the
-- constraint was wrong.
--
-- **This does not make those scores comparable with the rest of the archive.**
-- A 157 here and a 150 elsewhere are not the same achievement, in the same way
-- a 1440 qualification is not a 720. The scores are admitted so that nothing is
-- silently destroyed by a load; whether this competition belongs in a
-- comparison is a separate question, and one the extractor can answer by
-- excluding it the way it excludes the 1440 round.

alter table wa_match_arrows
    drop constraint if exists wa_match_arrows_arrow_value_check;

alter table wa_match_arrows
    add constraint wa_match_arrows_arrow_value_check
    check (arrow_value is null or arrow_value between 0 and 11);

alter table wa_qualification_arrows
    drop constraint if exists wa_qualification_arrows_arrow_value_check;

alter table wa_qualification_arrows
    add constraint wa_qualification_arrows_arrow_value_check
    check (arrow_value is null or arrow_value between 0 and 11);

comment on column wa_match_arrows.arrow_value is
    'What the arrow scored. Normally 0-10; 11 occurs where a competition was '
    'shot under the trial inner-ring-counts-eleven system.';
