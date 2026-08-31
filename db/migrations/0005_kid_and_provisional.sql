-- Khelo India codes, and marking the archers who hold no real AAI number.
--
-- Two documents in the corpus print no AAI number at all and identify their
-- archers by a Khelo India code instead: ARAA250F07. The code carries the
-- archer's gender in the letter and their birth year in the last two digits,
-- which is what let 154 of them be matched to real AAI ids. It is kept because
-- it identifies an archer where nothing else does, and because it is the join
-- key for any future Khelo India document.
--
-- `is_provisional` already existed but was never set. An archer with no roster
-- entry is given a PROV-#### id so their results stay attached to a person;
-- flagging them lets an analysis exclude unregistered archers without having to
-- know the shape of the identifier.

alter table athletes add column if not exists kid text;

comment on column athletes.kid is
  'Khelo India athlete code (ARAA250F07): letter is gender, last two digits the birth year.';

create index if not exists athletes_kid_idx on athletes (kid) where kid is not null;

-- Backfilled by the loader on every run; set here so an existing database is
-- correct even before the next load.
update athletes set is_provisional = true where aai_id like 'PROV-%';

create index if not exists athletes_provisional_idx on athletes (is_provisional)
  where is_provisional;
