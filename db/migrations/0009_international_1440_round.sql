-- 0009_international_1440_round.sql
--
-- Not every international qualification round is a 720.
--
-- `wa_qualification.total` was bounded at 720, which is the round this project
-- sees everywhere domestically and almost everywhere abroad: two distances of
-- 36 arrows, ten points each. The 2026 World Archery Oceania Target
-- Championships shoots the older 1440 instead - four distances, 144 arrows -
-- and its 52 qualification rows top out at 1350, so the load failed on them.
--
-- The constraint was the thing that was wrong. 1440 is a real World Archery
-- round and those are real scores; rejecting them would have quietly dropped a
-- championship from the archive.
--
-- The bound is raised rather than removed. A number above 1440 is not a longer
-- round, it is a misread, and that is still worth catching.
--
-- Note what this does *not* change: `score_1` and `score_2` remain the first
-- two distances, and `distances_recorded` says how many there actually were -
-- 4 on these rows. Anything needing the third and fourth distance reads
-- `wa_qualification_arrows`, which stores every distance as shot. The
-- project's separate rule that benchmarks use 720 rounds only is unaffected;
-- this is about what may be stored, not what may be compared.

alter table wa_qualification
    drop constraint if exists wa_qualification_total_check;

alter table wa_qualification
    add constraint wa_qualification_total_check
    check (total is null or total between 0 and 1440);

comment on column wa_qualification.total is
    'Qualification score as published. Usually a 720 round; the 1440 round '
    'still occurs in this archive, so the bound is 1440 rather than 720.';
