# Session handoff — Archery Result Analysis, 2026-09-02

Paste this into a fresh session to pick up exactly where the last one stopped.

---

## DONE: the printed rank is read, stored, and in the database

The four columns every qualification table prints and the archive never kept
now travel the whole chain — `rows.py` → `COLUMNS` → schema → Excel → loader →
Postgres (migration 0020):

    printed_rank      the finishing order the document prints
    x_count           X count, the first tie-break
    ten_count         10 count, the second
    shoot_off_arrow   from "SO - 8", the arrow that settled a tie

**All 42 documents were re-extracted.** Two passes: 28 of 47 succeeded first,
then 14 of 19 on retry once the unreadable-table guard was downgraded to a
warning; the remaining 5 were duplicate copies, not failures.

    qualification rows   15,557   (was 15,536)
      with printed rank   6,346   (was 653 — Bokaro only)
      shoot-off markers     283   (was 24)
      single-distance        84
    elimination_matches   7,869    round_robin_matches  6,448
    final_ranks           3,315    round_robin_standings  592

Rank coverage is not uniform, and that is correct rather than a gap:

    National Games           96%      NRT                     68%
    Khelo India Games        92%      Selection Trial          0%
    National Championship    80%

**Selection trials print no rank at all.** Their tables carry three score
groups — Event 1, 2, 3 — and no per-round finishing order, so `_trailing_counts`
returns nothing rather than inventing one. A NULL here means "the document did
not print one", never "this archer had no rank". Migration 0020 says so in a
column comment; keep it that way.

**The loose end closed.** The Bokaro Recurve Women Senior table jumped rank 15
to 17, and rank 16 *was* the cut. Pooja, `AAI-8333`, was lost because her id
printed with a space inside it and `_integer_words` only ever matched a single
word. The fix joins each word to the one before it. She scored 639, tied
Tamnna, and **won** the shoot-off 9–8 — so the report's old claim that Tamnna
was three points short of a cut of 642 was wrong twice over. 47 spaced ids
across 7 documents came back with her.

**Prefer `printed_rank` over any ordering by total.** The two disagree wherever
archers tie, which is exactly where a bracket cut is decided.

---

## Still open

**The Neon mirror is rebuilt and verified**, 2026-09-02. 170 MB of 512 MB
(33%). Data Singh reports 0 of 29 tables differing: 27 by content checksum,
`wa_match_arrows` (1.06M rows) on row count alone because it is past
`CHECKSUM_ROW_LIMIT`, and `wa_qualification_arrows` (2.9M rows) not mirrored
by decision - it is what keeps the archive inside the free tier.

**What that rebuild taught, and it will recur.** A full re-extract reassigns
every surrogate id: athlete `AAI-011881` was 12536 here and 12552 there. Data
Singh's staging merge matches on the primary key, so a row whose id moved
collides on the table's *other* unique constraint - `athletes_aai_id_key`,
`source_documents_sha256_key`, the competition business key - and the children
then break on foreign keys to ids the cloud has never had. 8 of 15 tables
refreshed, 7 failed. **Its incremental path is for appends and edits, not for
a re-extract.** After one, rebuild:

    drop schema public cascade; create schema public;   -- on the cloud
    python migrate_to_cloud.py

The drop is not optional: `migrate_to_cloud.py` calls `pg_restore` **without
`--clean`**, having been written to fill an empty database, so over a
populated cloud every row either duplicates or collides.

**Schema drift is a separate and cheaper problem.** Data Singh refuses to copy
anything while the cloud is missing a migration. Where the migration is purely
additive - 0020 was - apply just that one to the cloud through the project's
own `discover()`, so the recorded checksum matches. Refuse to auto-apply
anything carrying `drop column`, `drop table`, `drop constraint`, `truncate`
or `delete from`.

**Derived outputs are stale for the same reason** — dossiers, the performance
workbooks and the Rita reports were all built before the re-extract.

**NRT final ranks, the operator's next task, not started.** NRTs shoot a
5th–6th place match, an 11th–12th, and so on. Those matches make the finishing
order computable down to 16th, which qualification rank alone cannot give.

**95 `data_quality_issues` remain**, down from 7,063. The 6,976 that vanished
were `duplicate_round_robin_match` warnings with a mundane cause: `Complete/`
held 89 files for 42 distinct documents, so the round-robin sweep read every
one twice. The data was never wrong — the loader skipped each repeat — but the
noise buried everything else. `Complete/` is deduped; keep it that way.

---

## What changed this session

**Analyzer** (`python -m analyzer`) — rebuilds what new results made stale, in
dependency order, and refuses to run a stage whose inputs are not ready.

**Data Singh** (`python -m data_singh`) — mirrors local Postgres to Neon.
Parents before children; alphabetical order sent `elimination_matches` before
`events` and broke on a foreign key the first time a competition added events.

**The cloud is Neon**, project `archery-intelligence` (`autumn-frost-60560217`),
PG 18, Singapore. `.env` holds `NEON_DATABASE_URL` (direct, for restores) and
`NEON_POOLED_URL` (PgBouncer, for the Vercel app). Aiven is emptied and
powered off; the API still listed the service after the console delete, so
confirm it is gone.

**Single-distance rounds are stored, never analysed.** Bokaro 2026's Senior
Recurve Men shot one 70 m distance; 80 archers had been silently dropped.
They now load with `score_1` set, `total` null and `distances_recorded = 1`.
Every analysis path filters on `total`, so they are excluded automatically;
Rita has no such filter, so squad reports show them. Migrations 0018 and 0019.

**Benchmarks are 100/90/75/50** at qualification ranks 1/3/8/32, built from
the international archive rather than the API cache. One workbook a distance.

**Reports**: `1 Overall Report.pdf` (renamed from Qualification), bracket-only
athlete pages for archers with no comparable score, and a near-miss section.

---

## What exists

**Three agents and one application.** Every one is manual - no cron, no
watcher, no background worker - and each takes `--dry-run` and `--status`.

| | run it with | what it does |
| --- | --- | --- |
| **National Hero** | `python -m national_hero` | Drive PDFs to a verified database: extract, sweep, correct, derive medals, refresh, verify, and only then promote to Complete |
| **International Superstar** | `python -m international_superstar` | World Archery to Postgres, incrementally: harvest, cache, build, load |
| **Rita Reporter** | `python -m rita_reporter` | the squad report for the competition most recently ingested, English and Korean plus one per athlete |
| **Archery Intelligence** | `python -m archery_intel` | a reading interface over the whole archive at <http://127.0.0.1:8000> |

The first three write; the fourth only reads. `fetch_athlete_birthdays.py` is a
script rather than an agent - it fetches one column for a chosen cohort and
stops.

## Where the project is

**Two archives, deliberately separate.**

*National* — 41 competition PDFs, hand-corrected. The Excel masters in
`Results/` are the system of record; Postgres is a projection loaded from them.
**Every workbook change must be followed by `python build_database.py
--refresh`** — a plain `--load` can add and correct but never delete.

**To report on results, run Rita Reporter** — squad reports for the
competition most recently ingested:

```
.venv/Scripts/python.exe -m rita_reporter --status
.venv/Scripts/python.exe -m rita_reporter
```

**To ingest new results, run National Hero** — it takes PDFs from the Drive
folder `Archery National Results` all the way to a verified database:

```
.venv/Scripts/python.exe -m national_hero --dry-run
.venv/Scripts/python.exe -m national_hero
```

**Run it in a real terminal.** It asks about anything the extractor is unsure of
— an athlete it cannot place, a score it cannot read — and answering completes
that document in the same run. Piped or redirected it cannot prompt, so those
documents are deferred instead and retried next time.

*International* — World Archery, every outdoor target competition since the 2016
Rio Olympics, every nation. Machine-harvested and never hand-edited, so
**Postgres is the store**; spreadsheets are exports produced on demand by
`export_international.py`.

**To update it, run International Superstar** — it works out what changed and
does only that:

```
.venv/Scripts/python.exe -m international_superstar --status
.venv/Scripts/python.exe -m international_superstar --dry-run
.venv/Scripts/python.exe -m international_superstar
```

`--limit N`, `--skip-scorecards`, `--force-recheck`, `--no-refresh`, `--no-ask`.
It runs only when called: no cron, no scheduler, no loop.

Postgres `archery_analysis` on localhost:5432, migrations `0001`–`0016` applied.
Run everything with `.venv/Scripts/python.exe`. **721 tests pass**
(`python -m pytest -q`).

| national | | international | |
|---|---|---|---|
| archers | 12,603 | competitions | 218 |
| competitions / events | 41 / 282 | events | 1,020 |
| qualification scores | 14,853 | archers | 8,375 |
| elimination matches | 7,201 | qualification | 40,511 |
| final placings | 3,134 | matches | 56,730 |
| round robin lines / standings | 6,448 / 592 | final placings | 40,700 |
| trial standings | 400 | **arrows** | **3,967,290** |

**Open data-quality issues: 2**, both `implausible_arrow_average` and both
deliberate — see "Things deliberately left alone".

The two archives join at exactly one point: `wa_athletes.aai_id`. 212 of the 255
Indian archers are linked, and **`v_archer_*` is where they meet** — see item 8.

---

## Nothing from the sessions below is in flight

Everything recorded from here down is finished, loaded and verified. The only
open work is the four items under **Still open** at the top of this file.

---

## Completed this session

### 1. The international archive — built from nothing

`scrape_world_archery.py` plus four modules under `scrapers/worldarchery/`:
`rounds.py`, `cache.py`, `harvest.py`, `build.py`. Migrations `0007`–`0012`.

The old scraper called only `QUAIND` and took Indian qualification scores from a
two-year window. Probing the API found the two content types nobody had used:
**`MATCHIND`** (elimination, arrow by arrow) and **`RANKIND`** (the finishing
position of the entire field). `ELIMIND` is accepted by the host but always
empty — a trap worth remembering.

**Harvest and build are separate, and that is the whole design.** Fetching is
40,000+ requests and takes the better part of a day; building is local and takes
seconds. Every raw response is cached verbatim in
`Logs/state/worldarchery.sqlite` (102 MB), so an interrupted run loses nothing
and the output shape can change without re-fetching. It was interrupted twice
and cost nothing both times.

Two stages, and the naming matters:

- `--results` — qualification, matches and placings. ~1,900 calls, 36 minutes.
  **Every elimination arrow arrives inside the match payload**, so the whole
  bracket — 1,060,002 arrows — costs nothing beyond this.
- `--scorecards` — the qualification round, one request per athlete. 40,882
  requests, 16.8 hours, 2,907,288 arrows. Called `arrows` at first, which made a
  status line of "79/281" read as though most of the arrow data were missing.

Both stages are 281/281 complete with zero outstanding failures.

### 2. Three international extraction bugs, each found by disbelieving a number

**A third of the bracket was fictional.** World Archery fills an empty bracket
slot with a placeholder competitor — athlete id `"0"`, no name, no NOC — and
**its own `Bye` flag reads false on every one of the 17,440**. They were being
recorded as real contests against a nameless archer who lost them all, and the
placeholder was in `wa_athletes` as a person. Byes are now detected by the
placeholder. Set matches where neither side reached 6 fell from 11,010 to 46;
real matches missing arrows fell from 17,574 to 134.

**The World Games ran five semi-finals.** Rounds were derived from how many
matches share a phase, because the phase numbering changed between 2016 and 2018
(Rio calls the round of 64 `Phase 32`; everything since calls it `24`). But
`PHASE_HINT` already normalises both spellings, so the phase was always the
reliable signal — and counting breaks on small fields, where the World Games
shoot **exactly 2 matches in every phase**. Now phase-first, with the count kept
only to name an unrecognised phase and to reject a round *larger* than its name
allows.

**A competition name killed a 40-minute harvest.** A Turkish dotless `ı`
printed to a cp1252 console raised `UnicodeEncodeError` from inside the progress
line, after 136 competitions had been fetched successfully. The data was safe in
the cache; the hour was not. Console output is now lossy rather than fatal.

### 3. Selection trial standings — the extractor finished

All **50 of 50** tables now parse: 400 rows, 200 selected. Four separate causes,
each needing its own fix:

- **Tied totals** print tiebreak columns *between* total and rank
  (`10.75  1  1  3`), so "second-to-last cell is the total" read `1`. Cell counts
  vary 14–18 per row, so the total column's x-position is learned from the rows
  that have no tiebreak — a tiebreak can only push that position rightward, so
  the leftmost is the real column.
- **Long ids swallow the name**: `AAI-011254 Mohit Dagar` in one cell.
- **One page opens spaces inside every token**: `AAI-00 5 1`, `13.7 5`. Only
  digit-to-digit gaps close, and narrowly — the first attempt turned `3 5(X)`
  (rank 3 plus tiebreak) into rank 35.
- **One table ranks 1–7 and 9.** The eighth archer is not printed; demanding a
  contiguous run rejected a table that is correct as printed.

The phase split went from 43 to 243 of 400 by learning the three point-columns
from the rows where exactly one triple works, then applying those positions to
every row — still checking each row sums to its total.

Migration `0013` adds `trial_standings` and rewrites `v_medal_table`: **a
selection trial counts as selections (top 4), not medals.** A trial awards no
medal, it picks a team. Every other competition type is untouched, and
`final_ranks` keeps its bracket placings, so nothing was destroyed.

### 4. A bare heading meant Senior in a Junior document

Three extractors disagreed about the category on one document: qualification
said Junior, round robin and trial standings said Senior. Pages 31–34 head their
tables `RECURVE MEN` with no age, and the corpus rule is that a bare heading
means Senior — right in a senior document, wrong here.

`extractor.py` already solved this with `age_from_text`, but neither the
round-robin nor the trial-standings sweep used it. Both now do, **and consult
the filename too**: this document's internal title reads "Asia Cup Stage 1 World
Ranking Tournament" and names no age at all, while the file says "for the Junior
Archery Team".

Events fell 364 → 360 as the split records merged. **Zero events in the database
now carry no data.**

### 5. Komalika Bari — one archer, two roster numbers

The AAI register holds her twice: `AAI-5502` and `AAI-7845`, identical name,
date of birth, state, association, playing category and **the same profile
image file**. All 118 of her national results and 16 international placings were
already on `AAI-5502`; the duplicate carried none.

Three mechanisms now exist and each fixes a different defect:

| file | keys on | catches |
|---|---|---|
| `confirmed_aliases.csv` | id + spelling | a damaged name under the right id |
| `roster_duplicates.csv` | the retired number | that number only |
| `identity_pins.csv` | **the name** | **any number, including unseen ones** |

The pin is the strongest and the last resort. A rule written against `AAI-7845`
does nothing if the register issues a third number tomorrow. The pin catches
that, at the cost of swallowing a genuinely different archer of the same name —
so an override of a *different* printed number always raises
`identity_pin_overrode_id`, once per number rather than once per row.

### 6. Linking the archives

`link_wa_athletes.py`, Indians only. 212 of 255 linked by four tiers: 101
confirmed player-ids, 88 exact name + gender, 11 name reorderings, 3 spacing,
9 operator decisions. **43 deliberately left unmapped** — recorded, not skipped.

Gender is derived from the categories each athlete actually competed in, and is
what stops a men's recurve archer matching a woman of the same name.

`wa_athlete_decisions.csv` holds all 255 answers, so the whole linkage
reproduces from the file alone — proven by wiping all 8,375 rows and rebuilding.

### 7. Legacy international data retired

The 20 old international competitions (78 events, 274 qualification rows) were
verified present in the 218-competition `wa_*` archive, then removed.
`load_international()` is gone; `Master_Results_International.xlsx` is in
`Results/Retired/`; the old scraper is in `retired/`. Both directories carry a
README explaining what replaced them.

`athletes.wa_player_id` was populated *by that loader*, so removing it would have
destroyed the 101 confirmed mappings. `link_wa_athletes.py` now maintains the
column from the international side instead.

---

### 8. The two archives meet — `v_archer_*`

Migration `0016`. Four views, and the only place in the schema that mixes the
archives:

| view | rows | grain |
|---|---|---|
| `v_archer_qualification` | 15,937 | one round per archer — 14,851 national, 1,086 international |
| `v_archer_matches` | 17,267 | one match per archer, byes excluded on both sides |
| `v_archer_placings` | 4,237 | one finish per archer |
| `v_archer_career` | 2,418 | one row per archer, both archives side by side |

**210 archers now have a record on both sides.**

Three things had to be reconciled rather than assumed, and each is a trap for
anyone writing their own union:

- **A match score means two different things.** Recurve is set points, compound
  is the arrow total, and both share one column. Nationally the bow style
  settles it exactly — all 3,585 recurve matches score 7 or under, all compound
  run to 150. **Internationally it does not**: 78 recurve matches carry
  `match_mode = 'Total'` — one a bye, the other 77 scoring 0 to 97. So the
  national side derives `scoring` from the bow and the international side reads
  the feed's own field.
  **Averaging match scores without grouping on `scoring` averages two different
  units.**
- **Byes.** The national extractor drops them, the international one records
  them. Excluded here, so a win rate counts the same thing on each side.
- **Competition class.** `competition_type` has no row meaning "World Cup
  Stage". `competition_class` carries whichever side's own words apply, and
  `archive` says which vocabulary that is.

**Scope: the roster, not the world.** An international row appears only where
`wa_athletes.aai_id` links it — 212 of 255 Indians, none of the other 8,120
athletes. `v_wa_*` is still the way to query the whole field.

#### What they show

Of 180 archers with a mean qualification score on both sides, **121 (67%) score
lower internationally**, mean −5.4 points. Restricted to the 62 with five or
more rounds on each side, where the noise falls away: **50 of 62, mean −10.1
points.** Yet the same archers' win rate is **higher** abroad — 62% against 58%.

Resist reading that as nerves. The likelier explanation is selection: only an
archer's best form gets them onto a team, so their international appearances are
a filtered sample while domestically they shoot everything, off days included.
The higher win rate points the same way — a national team is a stronger subset
than a national field. These views let that be tested; they do not settle it.

---

### 9. International Superstar — incremental updates

`international_superstar/` — `state.py` (what needs what), `runner.py` (the
run), `identity.py` (asking about a new archer), `__main__.py` (the CLI).
Tests in `tests/test_international_superstar.py`, 27 of them.

Four existing files gained something rather than being replaced:
`cache.py` a shared `has_rows()`, `harvest.py` a `refetch_empty=` on
`harvest_results`, `international.py` an `only=` scope, and
`link_wa_athletes.py` a `resolve()` extracted from its `main`.

Not a second scraper: discovery, harvesting, caching, parsing and loading are all the
existing modules, called from an orchestration layer that decides *which*
competitions need *which* stage. A routine update costs a handful of requests
instead of the 42,000 the first harvest took, and a run against an unchanged
archive is 1.5 seconds and no requests at all.

**The gap it closes.** `Harvester.new_competitions` reports competitions the
cache has never held, which is right once and wrong afterwards. World Archery
publishes in instalments, and `harvest_results` skips a category whose block is
cached — `ResponseCache.has` is true for a block fetched while it was still
empty. A competition harvested on finals morning keeps its empty bracket
forever. So `state.py` reads a cached block for *what is in it*, and
`harvest_results` gained `refetch_empty=` to ask again.

Four states, decided with no network calls at all:

| state | means | action |
|---|---|---|
| `NEW` | nothing cached | full `results` stage |
| `INCOMPLETE` | empty blocks on a competition recent enough to still publish, or scorecards missing | re-ask about the gaps only |
| `UNLOADED` | harvested and complete, absent from Postgres | load only |
| `CURRENT` / `EXCLUDED` | nothing to do | skip |

`RECHECK_DAYS` (90) is what stops it re-asking forever: an empty bracket on a
2017 competition is not a gap, it is a competition that ran no bracket, and
dozens did. Re-checking all 218 every run would cost ~4,000 requests to learn
nothing.

**The loader became scopeable.** `InternationalLoader(conn, cache, only={ids})`
filters `_meta`, which scopes every build generator at once, and the arrow
tables delete only those competitions' rows rather than truncating 3.9 million
to add one.

**A new archer nobody can identify becomes a question.** After the load, the
run links who it can - confirmed player id, exact name plus the gender of the
categories actually shot, reordering, spacing - and *asks* about the rest, in
the terminal, with each candidate's AAI number, state and birth year. Answers go
to `wa_athlete_decisions.csv`, so nobody is asked twice, and "not on the roster"
is recorded as firmly as a number. It never prompts in a dry run and never
without a terminal: a prompt reading EOF would hang at the end of a long
harvest. `--no-ask` lists them instead.

The evidence and the tiers come from `link_wa_athletes.resolve()`, extracted
from that script's `main` so one implementation answers "who is this archer"
wherever the question is asked.

Two bugs the build found, both mine:

- A **dry run** showed the 2026 Oceania Championships as needing a load forever.
  The build excludes it on its 1440-round *scores*, not by id, and the state
  layer only knew the id list. Both exclusions are now consulted.
- **The test suite wrote its fixtures into the production archive** — "Test
  Cup", "Bad" and "Good B" reached `wa_competitions` with ten result rows,
  because `run()` loads what it harvests and there was no way to say "not this
  time". Removed by hand, verified back to exact prior counts, and
  `use_database=False` now exists so it cannot recur.

---

### 10. National Hero — Drive to a verified database

`national_hero/` — `stages.py` (the chain), `checks.py` (before/after
verification), `runner.py`, `__main__.py`. Tests in
`tests/test_national_hero.py`, 25 of them. Nothing existing was modified;
`sync_drive.py`, the pipeline and every correction script are untouched.

**`sync_drive.py` already did the Drive half** — list `Archery National
Results`, download into `Results/Incomplete`, run the ordinary pipeline, promote
to `Complete`. None of that was rebuilt; National Hero imports
`resolve_folder`, `waiting` and `fetch` from it and uses the same `Drive` class
and credentials.

What it adds is everything after extraction, which until now was run by hand:

```
round robin sweep → trial standings sweep
    → normalise ids → fill round robin ids → fix arrow averages
    → fill missing athlete ids → fix misprinted ids
        → build_database.py --refresh
            → verify → promote in Drive
```

The sweeps come first because both read `Results/Complete/*.pdf`, so a document
only reaches them once the pipeline has filed it there. The corrections follow
in the documented order, and they run *whether or not* this batch extracted
cleanly — `extract_round_robin.py` rewrites its whole workbook every time, so
skipping the corrections after it is correction work lost.

**The definition of done is different from `sync_drive`'s, and that is the
point.** That script promotes a file when extraction succeeds; extraction is not
the end of the job, and a file promoted there is filed as done while its results
may not be in the database at all. Here a Drive file moves only after the whole
chain has succeeded *and* the database has been verified. A clean extraction
with a failed refresh promotes nothing.

**`checks.py` verifies rather than trusting the exit code.** It snapshots both
archives before and after and fails the run on any of: the international tables
changing at all, roster links being lost, or a document extracting while no
national table grew — which means the workbook was never really updated.

That first check is not hypothetical. A national refresh once deleted the entire
international archive through a cascade; migrations `0014`/`0015` removed the
path and this is the assertion that it stays removed.

**It asks rather than deferring.** The project already had the whole
clarification machinery - `InteractiveConsoleProvider`, answers keyed by content
hash, and `FileProcessor` re-running extraction once an answer arrives - and it
was simply never switched on from here. It is now: an athlete the extractor
cannot place or a score it cannot read becomes a question during the run, and
the document goes on to completion instead of waiting for
`answer_clarifications.py` and a second pass. An empty answer still defers
rather than fabricating a value, and the prompt only appears with a terminal
attached, because `input()` reading EOF would take the batch down at the first
uncertain field. `--no-interactive` records the questions instead.

Nothing here writes to Postgres directly, calls `reset_database`, or uses
`--load` in place of `--refresh`; four tests assert each of those.

---

### `--status` on both agents

`international_superstar --status` answers from the **cached** competition list
and the database: what is waiting, and how big the archive is. It takes two
seconds and makes no request.

`--dry-run` re-reads the list from the feed to find competitions the cache has
never seen, which is the right thing before a real run and takes minutes. The
two are not interchangeable - status cannot discover a new competition, and
says so in its own footer.

## India's Archery Intelligence System

```
.venv/Scripts/python.exe -m archery_intel
```

Then <http://127.0.0.1:8000>. `archery_intel/` with its own `README.md`, which
carries the reasoning; this is the short version.

A **reading** system over the Postgres archive - it never writes to it, never
re-extracts and never alters a verified result. FastAPI serving JSON plus a
single-page interface with no build step, so it runs from one command on a
coach's laptop. The whole corpus is read into memory at start-up (about three
seconds) and every page answers from there.

**Three decisions shape it, and two of them were wrong first.**

*Scores are comparable only within `(bow_style, gender, distance_m)`.* An
archer who shoots two categories has two profiles and the interface shows both.

*A benchmark is the world top 10%, not the world median.* Measured against the
median, **555 Indian archers were "international ready"** - half the
international field is below its own median by construction. At the 90th the
figure is 31, which is a cohort a federation can act on.

*Sample size travels with every number*, and a missing value renders as an em
dash rather than a zero.

**Two statistical corrections worth remembering.** The level estimate is shrunk
toward the category mean weighted on the archer's *whole* record - weighting it
on the recent-four window gave everyone the same half-and-half pull and dragged
a 34-round archer fourteen points. And the development trend is **Theil-Sen
over a minimum twelve months**: least squares pivots on a young archer's
anomalous debut, and annualising an eight-month window produced **"+260 points
a year"** on the front page. Below twelve months the observed change is shown
instead, because it happened.

The talent index weights age-adjusted standard highest (26%) and current
standard deliberately low (18%) - ranking by current standard just reproduces
the national ranking, which is what talent identification is meant to look
past. Every component reports its score, weight and reasoning; an unmeasurable
component has its weight redistributed rather than scored zero.

**The elite pathway** draws Olympic medalists' age-against-score careers with
an Indian archer over the top. It needed a date of birth, which the results feed
does not carry - `ATHLETEBIOGRAPHY` does, one athlete per request, and
`fetch_athlete_birthdays.py --olympians --linked` harvested 502 of them (all 502
returned a date). Migration `0017` holds the column. **This also fixed a
silent flaw**: the international age percentile was previously built from the
only internationals with a birthday, the Indians abroad, so it compared India
with India.

**Head to head takes names**, not only AAI ids, with autocomplete from
`/api/search`. An ambiguous name is put back to the reader with the candidates -
three archers are called Rahul, and guessing between them puts the wrong person
in a comparison.

**Archery AI** turns a question into a structured query over the same loaded
archive, so an answer there cannot disagree with a figure on the athlete page.

**Everything is precomputed at load.** The talent index is scored once when the
archive is read, and every percentile pool is sorted once so a percentile is a
binary search rather than a scan. Both were found by measurement, not guessed:
the insights page took **3.5 seconds** because `quantile()` re-sorted a pool of
12,500 scores for each of 2,693 profiles. It now takes **31 milliseconds**, and
no page exceeds 160.

After an ingestion run, `POST /api/admin/reload` re-reads the archive without a
restart.

## Rita Reporter — the squad report, extended

`rita_reporter/`, run manually, reads the archive and writes nothing back:

```
.venv/Scripts/python.exe -m rita_reporter --status
.venv/Scripts/python.exe -m rita_reporter
.venv/Scripts/python.exe -m rita_reporter --competition "1ST NTPC" --folder "Rita - 1st NRT Report"
```

**It does not render anything itself.** The squad briefing — cover, ratings,
sparklines, benchmark and distribution charts, the level-wise table, the
per-athlete cards, the recommendations — is `reporting.pipeline`'s, unchanged.
An earlier version of this module rendered its own simplified report; it was a
worse document than the one the project already produced and it is gone. Four
modules remain: `selection.py` (which competition), `extras.py` (the new
sections, from Postgres), `history.py` (international history, from Postgres),
`weather.py` (conditions), plus `runner.py` and the CLI.

**What is new in the report** — three sections between the athlete cards and
the recommendations, numbered 5, 6, 7, with the recommendations moving to 8:

- **Elimination brackets** — every match, round by round, with opponent,
  scoreline, shoot-off badges and win/loss. Tiles above for matches shot, win
  rate, matches inside two points, shoot-offs.
- **Final placings** — where each entry finished against its seed, with
  movement arrows and medal pills.
- **Conditions** — observed weather over shooting hours.

They live in `reporting/competition_extras.py` and reach the report through
`render_report(extras=...)`, with `ReportPipeline(extras_for=...)` supplying
them. `extras_count()` renumbers what follows, so a competition with no bracket
shifts the headings rather than leaving a gap.

**"Latest" means most recently ingested, not most recently shot** —
`max(source_documents.extracted_at)`, written by the pipeline itself. Left to
itself it picked the February Khelo India women's event over the July NTPC,
which is correct: that document was ingested last. `loaded_at` is unusable, as
a refresh rewrites it for all 41 documents at once.

**The source PDF is found, not moved.** Qualification analysis is built from
the document, so `find_source()` locates it in `Results/Complete`; `move_source
=False` keeps the ingestion record undisturbed.

**International history now comes from Postgres.** `Master_Results_International
.xlsx` was retired with the legacy archive, so `resolve_sources` is asked only
for `national` and `benchmarks`, and `rita_reporter/history.py` rebuilds the
international rows — 1,086 results for 210 linked athletes — in the national
master's exact column shape.

**Weather was new work; there was none in this project before.** Open-Meteo's
historical archive, averaged 08:00–17:00 local, cached in
`Logs/state/weather_cache.json`. Venues resolve through a gazetteer in
`weather.py`, never a geocoder: the strings are free text typed by different
people, and `Jagatpura Archery Range , Jaipur Rajasthan` and `JAGATPURA ARCHERY
RANGE, JAIPUR, RAJASTHAN` are the same range. An unrecognised venue yields no
weather and the section says so. Conditions are written as what everyone shot
in, never as why anyone scored what they did.

**Output goes to `Results/Squad Reports/`, deliberately not `Results/Reports/`.**
Both systems name athlete files `NN Name (AAI-id)`, so sharing a folder means
two generations overwriting each other wherever an index coincides. This is not
hypothetical — it cost two of the approved 1st NRT athlete reports before the
roots were separated.

### Two rules for `reporting/i18n.py`

*Never add a bare common word to `PHRASES`.* Substitution is by substring and
phrases run before patterns, so `"Won" → "승"` turned `Won 3 and lost 1` into
`승 3 and lost 1` and broke the pattern that would have translated the whole
sentence. Match outcomes are `Match won` / `Match lost` for this reason, and
the pre-existing bare `athletes` entry is why prose says `entrants`. The same
trap bites in reverse: removing a numbered heading key left `4. 선수 detail`,
because the bare `Athlete` entry still fired.

*Proper nouns are held out of translation.* `localise` honours
`<span translate="no">` and holds `<title>` whole. Without it the cover read
`1ST NTPC National 순위ing Archery Tournament`. Section-heading keys carry no
number, so they translate whichever position they end up in.

### The elimination extractor dropped matches — FIXED, archive rebuilt

**An NRT plays four matches for every archer who reaches the bracket**, so a
complete event holds 16 x 4 / 2 = **32 matches**. Before this, 73 of 155 NRT
brackets held fewer; the 1st NRT's Recurve Male Senior held 13.

**The mechanism.** The pairings were always read correctly — all 32 of them.
What was lost were *scores*, and **a match is only written when both its scores
were read**, so one missing score silently deleted a whole match. On layouts
that print a rank column beside the score the two are sometimes set with no
gap, and the text layer returns them as one word: `MAYANK KUMAR Haryana 136`
is rank 13 and a score of **6**. `_read_entry` had a guard that discarded any
lone trailing number on that layout as "the rank, so no score" — right for a
bare rank, wrong for a glued pair, and wrong again for a lone compound total
like `150` where no rank was printed at all.

**The fix** is `unglue_rank_and_score()` in
`extractors/archery/elimination/bracket.py`. The ambiguous number rides on
`Entry.pending_rank_score` instead of being discarded, and is settled once the
page is read against the archer's **own seed**, which the first column prints
cleanly:

    pending equals the seed        the rank alone; no score was printed
    pending begins with the seed   the rest is the score
    pending is something else      the rank was not printed; it is a score

`_scores_compound()` reads the discipline off the page's **own clean scores**,
not the heading — no recurve match reaches 60, no compound match stops at 7.
That check exists because the first version of this fix did not have it and
read the rank column of every compound bracket as a page full of one-point
wins. The pipeline caught it as 142 clarification questions before any of it
reached a workbook. `tests/test_elimination_rank_score.py` covers each branch,
including one test named for that regression.

**The archive was rebuilt on 2026-08-24**: re-extract all 41 documents
(41/41 succeeded), the two sweeps, the five corrections in order, then
`derive_medals.py`, then `--refresh`.

| | before | after |
| --- | --- | --- |
| elimination matches | 7,201 | **7,473** |
| NRT brackets short of 32 | 73 of 155 | **42 of 155** |
| brackets matching their series exactly | 162 of 269 | **197 of 269** |
| brackets with no final | 10 | **0** |
| 1st NRT Recurve Male Senior | 13 of 32 | **32 of 32** |
| VBF squad matches at the 1st NRT | 17 | **31** |

`Results/*.before-rankscore.xlsx` holds the pre-rebuild masters, and
`Logs/state/clarification_answers.before-rankscore.json` the store.

**`derive_medals.py` is not in the correction chain and must be run by hand
after any re-extraction.** Re-extracting resets the placings it writes: medals
fell from 269 of each to 259/261/258 and came back only after running it and
refreshing again. **Worth adding to `national_hero/stages.py` CORRECTIONS** —
it is the one step of this rebuild that is not automated.

**Still open.** 44 NRT brackets remain short and 15 brackets are missing more
than a third of their matches — a second pattern, not yet diagnosed, and none
of them the 1st NRT. One silver medal is unaccounted for (269 gold, 268 silver,
269 bronze). One shoot-off follows an untied score.

`validate_eliminations.py` gained the **under-count check** whose absence let
all of this pass: it flags any bracket missing more than a third of its
matches, which byes cannot explain. Its MATCH COUNTS checks still only test
the ceiling.

### Two more extractor defects — both FIXED, archive rebuilt again

Diagnosed and fixed 2026-08-24, after the first rebuild.

**1. A corrected heading kept the wrong distance.** The distance is *derived*
from bow style and age - compound 50m, recurve 60m as a sub junior and 70m
otherwise - but both places that correct a heading used
`dataclasses.replace`, which changes the field asked for and leaves the
derived one behind. Four pages of the 4th NTPC print `CADET CG/CB/RG/RB`
*inside* the bracket rather than heading the page, so `_shorthand_heading`
took bow style, gender and age from the shorthand and kept the inherited 70m.
`_bow_from_scores` had the same hole.

A compound sub junior bracket therefore sat at 70m while its qualification sat
at 50m, and **an event is identified by its distance**, so the category split
into two: one event holding all the qualifiers and no matches, the other all
the matches and no qualifiers. Four categories, all in competition 25.

**Fixed** with `headings.with_event()`, which replaces any of bow style, gender
or level and *always* recomputes the distance. Both call sites now use it;
`replace` is the trap. Split categories: **4 -> 0**.

**2. The final-rank reader took the archer's state instead of their name.**
`_placings_on` walks left from the ordinal and kept the **first** name-like
cell. On sheets printing `<name> <state> <ordinal>` with no AAI id in the
ranking column, that cell is the state - `6 Taniparthi Chikitha Telangana 3rd`
was filed as third place for "Telangana". Most such placings were dropped
rather than misfiled, which is why NRT events were ranking fewer than 16.

**Fixed:** the walk keeps the *furthest* name-like cell before it breaks on a
number or a score - the archer on the two-cell layout, the same single cell on
the one-cell layout. The 3rd Khelo India's Compound Women Senior went from 3
placings (two of them states) to 10 with correct names; the phantom athlete
rows `Telangana` and `Tamilnadu` are gone.

| | first rebuild | now |
| --- | --- | --- |
| categories split across two events | 4 | **0** |
| NRT events ranking fewer than 16 | 66 of 160 | **62 of 156** |
| medals (gold/silver/bronze) | 269/268/269 | **269/269/269** |
| ranked archers with no recorded match | 31 | **23** |
| phantom state athletes | 2 | **0** |

`Results/*.before-distancefix.xlsx` holds the masters from before this round.

**Still open.** 44 NRT brackets remain short of 32 and 15 are missing more than
a third of their matches - concentrated in competitions 15, 16, 17, 22 and 24,
heavily Female Junior and Sub Junior, with competition 22's Recurve Male Sub
Junior holding no matches at all. A third pattern, not yet diagnosed. One
shoot-off follows an untied score.

**`derive_medals.py` still is not in `national_hero/stages.py` CORRECTIONS**
and must run before the refresh after any re-extraction, or medals come back
short. It was folded into this rebuild by hand.

### The "short bracket" failures were the check, not the data

Twice calibrated, twice wrong, and now a note rather than a failure.

**First calibration - against a full draw (32 matches).** Flagged 15 brackets.
Every one was an **under-subscribed event**: seven archers in a sixteen-slot
draw, nine in another. The empty slots are byes and **a bye is never written**.
The proof is arithmetic - across every one,
`matches read - byes - walkovers` equalled the database row count exactly
(17 -> 17, 20 -> 20, 15 -> 15, 12 -> 12). Nothing was being lost.

**Second calibration - against what the archers present could play**
(`archers x rounds / 2`). Flagged 3. Those were complete too. The clearest is
the 3rd Khelo India's 7-archer Compound Women Junior: **all seven qualifiers
are in the bracket**, each with two or three recorded matches, and the rest of
their four fell against byes.

**Why no threshold works.** How many of an archer's matches fall against byes
depends on where the gaps land in the draw, and the rows do not say. A check
that only ever cries wolf teaches its readers to skip the failures that matter,
so the shortfall is now reported as a note with the figure, and the judgement
is left to the reader.

What does catch real loss sits either side of it: the **ceiling** checks, which
no correct bracket can breach, and the **coverage** check, which finds an event
with no bracket at all.

### A wrapped unit read as an archer - FIXED

Where a sheet sets a name on one line and the unit and score on the next, and
the gap is a shade wider than the wrap limit, the second line stands alone and
reads as a competitor: an archer called "Delhi" with a score of 144. Its column
then holds an odd number of archers, pairs into nothing, and **the whole column
is lost**. `_is_stranded_word` already drops the same leftover when it carries
no number; the score is what let these through.

`drop_wrapped_units()` in `extractors/archery/elimination/bracket.py`. Three
conditions, and **each was forced by a measurement**:

1. *A unit with no unit of its own.* The page identifies them itself - a real
   archer has a unit beside their name.
2. *Only columns that cannot pair as they stand.* Without this: **-12** matches
   on the Dehradun OCR scan against +4 on the wrapping page, **net -8**. A
   column with an even number already yields its matches, so taking anything
   out of it can only do harm.
3. *No scoreless archer may survive the drop.* Without this, competition 14
   gained 9 matches but invented `Amandeep Kaur - Aditi Jaiswal` with no scores
   on either side, pushing its bracket to 33 against a ceiling of 32. This
   condition cost real gains elsewhere (+8 -> +4, +4 -> 0) and is worth every
   one of them: **a fabricated match is worse than a missing one.**

Measured across all 41 documents: **+19 matches, no document losing any, and no
bracket pushed past its format.** The archive went 7,473 -> **7,488**.

**This defect had been attacked twice before and measured worse both times** -
the note in `_starts_an_entry` records 24 and 32 matches lost. What made a third
attempt worth trying was that the Khelo India University Games, which absorbed
one of those earlier losses, is now excluded from bracket extraction entirely.
**Measure before and after on the Dehradun scan before touching any of this.**

### A wrong seed turned a win into a loss - FIXED

Found by reading one archer's four matches against the page they came from.
Amit Kumar's 7th-8th place match at the 1st NRT was recorded as a **loss**; the
sheet shows him winning it **7-1**, and prints `7TH` beside his name and `8TH`
beside his opponent's.

The cause was not a missing score but a wrong one. These sheets print a target
number as well as a rank, and where the target wraps onto its own line it is
read as the seed - so Amit is seeded 7 in one column and 23 in another.
`unglue_rank_and_score` took the first seed it had seen, could not split `77`
against 23, and discarded it as an impossible recurve score. The match went with
it.

It now tries **every number the page gives an archer**, longest first. The
change is deliberately *additive*: the "rank alone" test still runs against the
first seed only. Testing it against every number an archer carries threw away
four real scores at the 1st NRT, because a pending value that is a good score
can also equal one of their other numbers.

**Measured across all 41 documents: 3 scores filled, 0 changed, 0 lost.**

The first measurement of this change reported nothing at all, because it counted
*matches* - and this fix does not add matches, it corrects a score on a match
that already existed. **Count what the change actually alters.**

Aditya wadhwa's score in the same archer's lower-bracket match was fixed the
other way, through the operator's `Score Corrections` sheet: his `6` sits at
x=524 and his cluster stops at x=515, so the fragment never reaches the entry.
Chasing that means going into `_split_line`, which has been measured down twice.
The page confirms the figure twice over - `11 6` in the Semifinals column and
`116` glued in the Finals column - which is what makes it a correction and not a
guess.

One-sided scores across the archive went **88 to 84**.

### Where the elimination archive stands

Three rebuilds this session, each re-extracting all 41 documents, re-running the
sweeps and the five corrections in order, deriving medals and refreshing.

| | at the start | now |
| --- | --- | --- |
| elimination matches | 7,201 | **7,488** |
| brackets with no final | 10 | **0** |
| medals (gold / silver / bronze) | 269 / 268 / 269 | **269 / 269 / 269** |
| categories split across two events | 4 | **0** |
| phantom athletes named after a state | 2 | **0** |
| NRT events ranking fewer than 16 | 66 of 160 | **62 of 156** |
| NRT brackets under 32 matches | 73 of 155 | **42 of 155** |

**The last row is not a defect count.** A bracket under 32 is usually a small
field padded with byes - see below. The rows that measure real loss are the
ones that reached zero.

`validate_eliminations.py` now reports **two** failures, and neither is an
extraction defect: one shoot-off following an untied score, and five events
whose source documents do not contain the bracket at all.

### A coverage check for events that have no bracket at all

`check_every_event_has_a_bracket` in `validate_eliminations.py`. **This is the
one gap every other check is blind to.** The rest read the elimination sheet
and reason about what is in it; an event whose bracket was never read
contributes no rows, so it is not merely unflagged - it cannot be seen. The
qualification sheet is what says the event existed, so the check reads that
too.

It skips fields under eight archers, formats that play no bracket, and the
documents in the extractor's own `_NO_BRACKETS` list - imported from
`extractors/archery/elimination/extractor.py` rather than restated, so the two
cannot drift.

**Five findings, in two kinds:**

- **Competition 22, Recurve Male Sub Junior - 23 archers, no bracket.** The
  document runs to fifty pages and prints eleven of its twelve elimination
  charts; there is no "SUB JR. RECURVE BOYS ELIMINATION CHART" anywhere in it.
  The sharpest case, and the reason this check exists.
- **Competition 35, the Asian Championship selection trial - four events,
  91 to 187 archers each.** Its document has no bracket pages at all: 33 pages
  of qualification and round robin. The round robin *was* read (48 standings),
  so this is a document that stops before the elimination stage rather than one
  that was misread.

Neither is an extraction defect. Both are the archive correctly reflecting
documents that do not carry the data - **which is exactly what a coverage check
should surface**, because until now the archive could be missing a whole event
and nothing would say so.

### The report no longer claims a missing match was lost

Rita Reporter's elimination section said the matches an archer was short were
"missing from the archive, not from the competition". **That was wrong**, and
the same mistake as the validator's shortfall check.

The squad's one short entry at the 1st NRT is KODANDAPANI Tharuneesh Jathya,
three matches of four - and his bracket, Recurve Male Junior, is precisely the
one carrying two byes and a walkover. His fourth was almost certainly a bye: an
archer drawn against an empty slot does not shoot and nothing is written down.

The callout now reads "Not every match this format plays is on record", says a
missing match is usually a bye, and says the sheet does not distinguish that
from an unread bracket. A test pins it against re-asserting the stronger claim.

**Seven of the squad's eight bracket entries now show all four matches**, up
from mostly one to three before this session's extractor work; the squad's
recorded matches at the 1st NRT went 17 -> 31.

### A partial bracket the report also names


At the 1st NRT, Recurve Male Sub Junior has no Final, semi-final or
quarter-final in the archive, yet `final_ranks` carries gold, silver and
bronze. An athlete therefore shows one won match and a silver medal, which
reads as a reporting error and is not one. `extras._attach_placing` detects it
and the bracket card says so. This is the same extractor defect as above —
**the rounds are in the PDF.**

---

## Two bugs that destroyed data and are now impossible

**A national `--refresh` silently deleted the entire international archive.**
`reset_database.py` truncates with `cascade`, and `wa_athletes.athlete_id` was a
foreign key to `athletes` — so emptying the roster cascaded through the whole
international schema. 1.06M elimination arrows, 2.1M qualification arrows and
every international result, gone, with the load afterwards reporting success
because it had never been asked to load them.

Excluding the tables from the reset does *not* help: the cascade travels the
key, not the list. Migration `0014` drops the constraint. Migration `0015` moves
the link to `aai_id`, because `athlete_id` is a bigserial that `restart
identity` reissues — identical input reproduces identical ids, which is exactly
what makes it dangerous.

**Re-running an extractor discards the correction scripts' work.** Re-extracting
the round-robin workbook brought back 41 unresolved athletes and the four
lost-decimal arrow averages. After re-extracting any master, re-run in order:
`normalise_aai_ids` → `fill_round_robin_ids` → `fix_arrow_averages` →
`fill_missing_athlete_ids` → `fix_misprinted_ids`.

---

## Things deliberately left alone

- **Two arrow averages.** Agastay Singh prints 9.2985 where 1425/153 is 9.3137;
  Mohit Dagar 9.5929 where 1614/168 is 9.6071. In both, total ÷ printed average
  is the arrow count **plus exactly 0.25**, and both archers' match lines sum to
  precisely the printed total. The scan read the page right; the page's own
  arithmetic is doing something unexplained.
- **63 national placings missing across 39 events**, positions 4–16 only. Every
  podium is complete.
- **13 national events with no bracket**: 5 NRT sub-junior, 4 Khelo India
  University Games, and the 4 categories of the Asian Championship trial — which
  ran **no elimination phase at all**. Zero pages of that 33-page document
  mention any bracket wording. An earlier audit called it "the biggest
  recoverable gap"; it is not a gap.
- **43 Indian archers unlinked**, by decision. Mostly single appearances years
  ago under very common names.
- **9 elimination sets of ~350,000** where the feed's `SP` column disagrees with
  its own arrows. Both stored as published; neither overwrites the other.
- **Two competitions excluded from the international build entirely** — the 2026
  Oceania Championships (a 1440 round, four distances, not comparable with a
  720) and Antalya 2025 World Cup stage 3 (an experiment: 60-arrow qualification
  on an eleven-ring face, where 31 from three arrows is ordinary).
- **50 unscoreable arrow faces** of 3,967,290, and **30 qualification entries
  with no published scorecard** — 16 of them withdrawals scoring zero.

---

## Rules worth knowing before touching anything

**Ask the PDF first.** When an archer cannot be identified, search
`Results/Complete/*.pdf` for `AAI-\w+\s+<name>` before reasoning from the
roster. Order of evidence: the document's own start list → the whole corpus →
name + gender + birth year → roster name similarity, last and only to rank
candidates that already agree.

**Read the lines, don't count them.** `AAI-3707` is printed against Ambika on 33
lines of 11 documents and against Muskan on 8 of 4 — and it is Muskan's. The
date of birth beside the number settles it where the head count misleads. The
same method settled `AAI-3118` (Harsh Kumar, 36 lines with DOB `04.01.2007`)
against a single line naming Prabal Pratap, who holds `AAI-012984`.

**Every roster date of birth is one day earlier than the documents'.** Document
`26.02.2008`, roster `2008-02-25`, no exceptions found.

**A test that drives a pipeline can reach production.** `Superstar.run` loads
what it harvests, so the first run of its own test suite wrote "Test Cup", "Bad"
and "Good B" into `wa_competitions`. Anything that ends in a database write
needs a way to be told not to — `use_database=False` is that switch, and every
test uses it.

**The two archives disagree on column types.** Bow style and gender are enum
types nationally and `text` internationally. Postgres refuses a union outright
rather than coercing, which is how the mismatch was found — cast the enums.

**Postgres row counts are the truth; workbook row counts are not.** A workbook
row can be skipped at load for a dozen reasons and the count will not tell you.

**Windows long paths.** Several PDF paths exceed MAX_PATH. Read bytes through
`open("\\\\?\\" + os.path.abspath(p), "rb")` and hand `io.BytesIO` to
`pypdfium2`.

**A state read into the archer column** is a recurring extractor slip, and if the
state is in `excluded_names.csv` the row is dropped entirely.

**`render_page.py "<filename fragment>" <page>`** renders a page to PNG in
`Logs/state/elimination_pages/` — the reliable way to read a bracket by eye.

Every script takes `--dry-run` and keeps a `.before-*.xlsx` backup beside the
file it changes.

---

## World Witcher — world rankings, on demand

`python -m world_witcher` fetches World Archery's four senior individual world
ranking lists (RM, RW, CM, CW; no para, youth or team lists) and stores every
issue in `wa_world_ranking_history`. `wa_world_rankings` is the view of each
list's newest issue, with the Indian roster link where there is one. `--status`
compares stored and published issues; `--dry-run` writes nothing;
`--local-only` skips the mirror.

- First stored 2026-09-16: the 2026-09-14 issue, 4,121 archers (RM 1,352,
  RW 884, CM 1,211, CW 674); 86 linked to the roster. Dhiraj Bommadevara is
  RM #4 on 261.75.
- A list is stored whole or not at all, and is refused — not stored — when its
  entries disagree with it, repeat an archer, carry points it cannot store
  exactly, or number fewer than half of the newest stored issue. A refused list
  leaves its previous issue in the view.
- **Points are awarded in eighths** (19.875). `0023` first declared them
  `numeric(7,2)`, which rounded 24 entries and made every re-read look like a
  correction; `0024` widened the column to `numeric(8,3)`.
- Ranked archers with no harvested results are **not** added to `wa_athletes`.
- `0023` and `0024` reached Neon through `python -m database.migrate --cloud`,
  which applies additive migrations and refuses destructive ones.
- Past 100,000 history rows, Data Singh compares the table by count alone, so a
  correction to an already-stored issue may need `python -m data_singh --all`;
  World Witcher says so when it happens.
- **Known, older, left alone:** `0016_archer_across_archives.sql` was edited
  after it was applied (2026-08-23), so `database.migrate` warns that its
  checksum has changed, locally and on Neon. It predates World Witcher and
  syncing is unaffected.
- Design and plan: `docs/superpowers/specs/2026-09-16-world-witcher-design.md`,
  `docs/superpowers/plans/2026-09-16-world-witcher.md`.

## Where to go next

Nothing is blocked. In rough order of value:

0. **Run National Hero** when there are national PDFs in Drive, and
   **International Superstar** when you want the international archive brought
   up to date. Dry-run either first; neither changes anything in that mode.
1. **Harvest more birthdays.** 502 international archers now have a date of
   birth - the Olympians and the roster-linked - out of 8,375. Every one of the
   502 asked returned a date, so the yield is high; `fetch_athlete_birthdays.py
   --all` would take about an hour of requests. The more that are known, the
   more of the international field the age-adjusted comparison rests on, and
   that component carries the most weight in the talent index.
2. **Rebuild the benchmarks on the full international archive.** The benchmark
   machinery was built when the international side held 274 qualification rows;
   it now holds 40,511, with the finishing position of every athlete and every
   arrow. `benchmark_anchors` still carries anchors computed the old way.
3. **Test the "lower abroad" finding properly.** `v_archer_career` shows a
   −10.1 point gap among archers with five or more rounds each side. Selection
   effect is the obvious confound and the data can now separate it — compare an
   archer's international scores against their *contemporaneous* domestic ones
   rather than their career mean, which is what the current column does.
4. **Five events have no bracket in their source document.**
   `validate_eliminations.py` names them. Competition 22's Recurve Male Sub
   Junior is the sharpest: 23 archers qualified and the 50-page document prints
   eleven of its twelve elimination charts. Nothing can be extracted that is
   not there, so the question is whether a corrected document can be obtained.
5. **One shoot-off follows an untied score.** A single match, and the last
   score-shape failure left.
6. **Missing NRT placings**, positions 4–16. Fewer than before the rank fix,
   and what remains is mostly small fields where a bye left nobody to place.
7. **The 43 unlinked Indians** stay unlinked by decision. A *new* one arriving
   through International Superstar is asked about during the run, so this list
   should not grow on its own.
8. **`competition_type` for international competitions.** `wa_competitions` has
   `level` and `sub_level` from the feed ("World Cup Stage", "Asian Grand Prix
   Circuit"); `competition_class` in the `v_archer_*` views passes them through
   unmapped, which is honest but means no query can group both archives by
   competition standing.

Two published references, both regenerated from the live database:

- Schema — https://claude.ai/code/artifact/77fd2c66-0cb2-4505-89da-cb64f4243310
- Data quality — https://claude.ai/code/artifact/209484f6-59d3-4b06-bd58-53fe0f4ce076
