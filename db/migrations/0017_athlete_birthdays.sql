-- A date of birth for international archers.
--
-- The national roster has carried one since the beginning; the international
-- side never did, because the results feed does not publish it. Without it an
-- international score has no age attached, so the whole international field
-- could say what a score is worth but not what it is worth *for someone that
-- age* - which is the question talent identification actually asks.
--
-- World Archery does publish it, on a different content type from the results:
-- `ATHLETEBIOGRAPHY` returns a `DoB`. It is fetched one athlete at a time, so
-- this is filled for the athletes a comparison needs rather than for all 8,375.
-- `birthday_source` records where a row came from and `birthday_checked_at`
-- when it was last asked, so a later sweep can tell "never asked" from "asked
-- and not published".

alter table wa_athletes
    add column if not exists date_of_birth date,
    add column if not exists birthday_source text,
    add column if not exists birthday_checked_at timestamptz;

comment on column wa_athletes.date_of_birth is
    'From World Archery ATHLETEBIOGRAPHY; null where not published or not yet asked.';
comment on column wa_athletes.birthday_checked_at is
    'When the biography was last fetched, so an unasked athlete is distinguishable from one with no published date.';

create index if not exists wa_athletes_dob_idx
    on wa_athletes (date_of_birth)
    where date_of_birth is not null;
