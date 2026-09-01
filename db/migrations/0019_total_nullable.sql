-- `total` must be allowed to be null.
--
-- 0018 introduced `distances_recorded` and a check constraint saying a
-- single-distance round carries no total. It could not take effect: `total`
-- has been NOT NULL since the foundation migration, written when every round
-- in the archive had two distances and a missing total could only mean a
-- misread. Bokaro 2026's senior men have no second distance to add, so the
-- loader raised NotNullViolation on all 84 rows and the event stayed out of
-- the database even after the extractor learned to read it.
--
-- The check constraint from 0018 still holds the shape: a two-distance round
-- must have a total, a one-distance round must not. Dropping NOT NULL widens
-- the column exactly as far as that constraint permits and no further.

alter table qualification_results
    alter column total drop not null;
