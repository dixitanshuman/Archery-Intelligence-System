-- 0008_international_match_key.sql
--
-- Gives an international match a natural key, which it needs for two reasons.
--
-- **Reloading must not duplicate.** `wa_elimination_matches` had only a serial
-- primary key, so nothing stopped a second load of the same file from inserting
-- all 57,066 matches again. Every other table in this schema already has a
-- natural unique constraint; this one was the gap.
--
-- **The arrows have to find their match.** They are written to their own file -
-- a million rows, far past what a spreadsheet holds - and a database id does
-- not exist until the match is inserted, so the two files cannot be linked by
-- one. They share this key instead, derived from what the feed itself provides:
-- competition, category, phase, and the bracket slot the first competitor held.
--
-- Nullable, because the column is added to a table that may already hold rows.
-- The loader always sets it, and the unique index ignores nulls.

alter table wa_elimination_matches
    add column if not exists match_key text;

create unique index if not exists wa_elim_match_key_idx
    on wa_elimination_matches (match_key)
    where match_key is not null;

comment on column wa_elimination_matches.match_key is
    'Stable identifier shared with the arrow files: '
    '<competition>:<category>:<phase>:<bracket slot>. Derived from the feed, so '
    'it is the same on every rebuild, and it is what makes a reload an update '
    'rather than a duplicate.';
