# World Witcher — World Archery world rankings, on demand

**Status:** design approved section by section on 2026-09-16; this document awaits review.
**Agent:** World Witcher, `python -m world_witcher`.

## Purpose

Keep World Archery's current world ranking lists in the database, and keep
every issue of them, so that:

- an athlete's current world rank and points can be read like any other table;
- a time-series chart of an athlete's rank and points can be drawn later in the
  webapp.

The agent runs when it is called. It has no schedule, watcher or background
process, like every other agent in this project.

## Scope

**In scope:** the four individual senior lists:

| Code | List |
| --- | --- |
| `RM` | Recurve Men |
| `RW` | Recurve Women |
| `CM` | Compound Men |
| `CW` | Compound Women |

**Out of scope, by decision:** para lists, youth lists, team and mixed-team
rankings, and any webapp or report change. The time-series chart is a later,
separate piece of work that reads what this builds.

## The source — verified against the live service on 2026-09-16

- **Endpoint:** `https://api.worldarchery.sport/?content=WORLDRANKINGS&v=3&CatCode=<code>&RBP=ALL`.
  This is the data host the existing scraper already uses. The same data is
  also served at `https://api.worldarchery.org/v3/WORLDRANKINGS/`, which is not
  used.
- **Invalid content names are refused** with `{"items": {"error": "CONTENT request not valid"}}`,
  which the existing `WorldArcheryApi._data` already treats as a refusal.
- **Payload shape:** `pageInfo` (`totalResults`, `resultsPerPage`, `page`) plus
  `items`, with one item per ranked archer:

  ```json
  {"Rnk": 1, "RnkOld": 1, "Cat": "RM", "Points": 378.75,
   "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-01-19",
   "Athlete": {"Id": "13787", "FName": "D'Almeida", "GName": "Marcus",
               "WNameOrd": false, "NOC": "BRA"}}
  ```

- **Size of the 2026-09-14 issue:** RM 1,352, RW 884, CM 1,211 and CW 674
  entries, 4,121 in total. Each list is one request.
- **Ties are published as ties.** The RM list runs to rank 874 with 0 points
  across 1,352 entries, so every zero-point archer shares one rank.
- **Linkage:** `Athlete.Id` is the same identifier as `wa_athletes.wa_athlete_id`.
  In RM, 809 of the 1,352 ranked archers are already in `wa_athletes`,
  including 761 of the 873 with points, and 23 are linked to the Indian roster.
  Dhiraj Bommadevara (id 22125) is #4 with 261.75 points.

## Data model

A new migration, `db/migrations/0023_world_rankings.sql`. It is additive only:
one table, one view and indexes, with no change to any existing object.

### Table `wa_world_ranking_history`

Each row is one archer on one list in one issue.

| Column | Type | Source | Notes |
| --- | --- | --- | --- |
| `category` | `text not null` | `Cat` | A check constraint limits it to `RM`, `RW`, `CM`, `CW` |
| `issued_on` | `date not null` | `RnkDtIssued` | The issue date |
| `wa_athlete_id` | `text not null` | `Athlete.Id` | Not a foreign key; see below |
| `name` | `text not null` | `Athlete` | As printed in that issue, built by `scrapers.worldarchery.build._name` so it matches the results side |
| `noc` | `text` | `Athlete.NOC` | |
| `rank` | `smallint not null` | `Rnk` | Must be positive; ties are kept as published |
| `previous_rank` | `smallint` | `RnkOld` | Null where the feed gives none |
| `points` | `numeric(8,3) not null` | `Points` | Stored exactly: World Archery awards points in eighths (19.875). First declared `numeric(7,2)` in 0023, which rounded 24 entries; widened by `0024_world_ranking_points_precision.sql`, and a value with more than three decimal places refuses its list |
| `rank_since` | `date` | `RnkDtSince` | Stored exactly as published |
| `fetched_at` | `timestamptz not null default now()` | — | When the agent read it |

- **Primary key:** `(category, issued_on, wa_athlete_id)`.
- **Index:** `(wa_athlete_id, category, issued_on)`, for the per-archer time series.

**No foreign key to `wa_athletes`.** That table means "seen in a harvested
competition", which is what its `first_seen` and `last_seen` record. Ranked
archers with no harvested results are therefore **not** inserted there: doing
so would change that meaning, pull them into the birthday sweep, and alter
archer counts. A ranking row stands on its own name and NOC.

### View `wa_world_rankings`

The newest issue of each list, one row per archer:

- the rows of `wa_world_ranking_history` whose `issued_on` is the maximum for
  their `category`;
- left-joined to `wa_athletes` on `wa_athlete_id`, exposing `aai_id` (and the
  national `athlete_id`) where that link exists, and null where it does not.

The newest issue is chosen per list, so a list that failed to refresh keeps
showing its previous issue.

**Size:** about 4,100 rows per issue. Neon currently holds 170 of 512 MB.

## The agent

### Commands

```
python -m world_witcher --status      # what is stored, and what World Archery publishes now
python -m world_witcher --dry-run     # fetch and compare; write nothing
python -m world_witcher               # store any list that changed, then mirror
python -m world_witcher --local-only  # the same, without mirroring
```

`--status` reads each list's current issue date from the service with a
one-entry request (`RBP=1`) and compares it with what is stored. It writes
nothing.

### A run, per list, each list independently

1. **Fetch** the whole list: one request at the client's usual 0.4 s spacing.
   The fetch is the check, so there is no response cache.
2. **Check** the response. The list is **refused**, and nothing is written for
   it, when:
   - any entry's `Cat` differs from the code requested;
   - entries carry more than one `RnkDtIssued`, or none;
   - any `Rnk` is missing or not positive;
   - any `Athlete.Id` appears twice;
   - any entry has no `Athlete.Id` (the id is part of the primary key);
   - any entry has no valid `Points` (the column is not null);
   - the list is empty;
   - the list has **fewer than half** the entries of the newest stored issue of
     that list. A truncated response must never become "latest". On the first
     run, with nothing stored for that list, this rule does not apply.

   A missing or non-positive `RnkOld` and a missing `RnkDtSince` are stored as
   null rather than refused; in the 2026-09-14 issue every entry has both.
3. **Compare** with what is stored for the same list and issue date:
   - **new**: that issue date is not stored;
   - **unchanged**: stored and identical in every stored column except
     `fetched_at`, so nothing is written;
   - **corrected**: stored, but different.
4. **Store** a new or corrected list by deleting that `(category, issued_on)`
   slice and inserting the fetched rows, in **one transaction**. A list is
   stored whole or not at all.
5. **Report** each list's issue date, entry count and outcome: `new`,
   `unchanged`, `corrected`, `refused (reason)` or `failed (reason)`.
6. **Mirror.** If any list was new or corrected and `--local-only` was not
   given, run `python -m data_singh`, as Analyzer does for its last stage.

**One list's failure is only that list's.** A network error or refusal on one
list leaves the other three to proceed. The run exits non-zero if any list was
refused or failed, or if the mirror failed.

### What it never does

- write any table other than `wa_world_ranking_history`;
- insert into `wa_athletes`;
- call `build_database.py --refresh`;
- request para, youth or team lists.

## Components

| Unit | Responsibility |
| --- | --- |
| `WorldArcheryApi.world_rankings(category, limit="ALL")` in `scrapers/worldarchery/api.py` | One method on the existing client: the request, and the items it returns. `_data` currently forces `RBP=ALL`; it gains an optional page-size argument, defaulting to `ALL`, so `--status` can ask for one entry. Existing callers are unchanged |
| `scrapers/worldarchery/world_rankings.py` | Pure. Turns items into typed `RankingEntry` rows and applies the refusal checks. `CATEGORIES = ("RM", "RW", "CM", "CW")` lives here |
| `database/world_rankings.py` | Reads the stored slice, compares (`new` / `unchanged` / `corrected`), writes a slice in one transaction, and reports the newest stored count for the short-list rule |
| `world_witcher/` (`__init__`, `__main__`, `runner`) | Orchestration and reporting only, following `international_superstar/` |
| `db/migrations/0023_world_rankings.sql` | The table, constraint, index and view |

## Rollout

1. Apply `0023` to local Postgres through `database/migrate.py`.
2. Apply `0023` to Neon with `python -m database.migrate --cloud`, the same
   migration code, so its recorded checksum matches; Data Singh refuses to
   mirror while the cloud is missing a migration. `--cloud` applies pending
   migrations only when none carries `drop column`, `drop table`,
   `drop constraint`, `truncate` or `delete from`, and applies nothing
   otherwise. This is a one-time change to the cloud schema, approved with
   this design.
3. Run World Witcher to store the current issue; Data Singh then mirrors the
   new table like any other.

## Integration

- **Data Singh:** mirrors `wa_world_ranking_history` like any table. It
  compares tables above 100,000 rows by row count alone, and the history table
  passes that after roughly 25 issues. A new issue changes the count, so it is
  always mirrored. A **correction** to an already-stored issue may leave the
  count unchanged, so once the table is past that size World Witcher warns
  whenever it stores a correction, and prints `python -m data_singh --all`.
- **Analyzer:** no new stage and no fingerprint change; nothing is derived from
  rankings yet.
- **International Superstar and `wa_athletes`:** untouched.
- **Webapp and reports:** unchanged. The history table and the view are ready
  for them.

## Testing

All offline, like the existing suite: no network and no database.

- **Parsing:** a trimmed fixture of the real 2026-09-14 RM response; the name
  built the same way as the results side, including the family-name-first flag
  (`WNameOrd`); tied ranks and zero points kept as published; `RnkOld` absent.
- **Every refusal rule:** wrong `Cat`, mixed or missing issue dates, a
  non-positive or missing rank, an athlete twice, an empty list, a list under
  half the stored size.
- **Compare logic:** new, unchanged (only `fetched_at` differs) and corrected.
- **The run, with a fake API and a fake store:**
  - one list failing while the other three are stored;
  - the mirror runs only when something changed, and never with `--local-only`;
  - `--dry-run` writes nothing and does not mirror;
  - the exit code is non-zero when a list was refused or failed;
  - the correction warning appears past the row-count limit.

## Acceptance — against live data before the work is called done

- The 2026-09-14 issue is stored: 4,121 rows across the four lists.
- An immediate re-run reports all four lists `unchanged` and writes nothing.
- `wa_world_rankings` returns 4,121 rows; Dhiraj Bommadevara is RM #4 with
  261.75 points and his AAI id.
- `python -m data_singh --status` shows Neon in step, including the new table.
- The full test suite passes.

## Decisions

| Decision | Choice |
| --- | --- |
| Lists | RM, RW, CM, CW only; no para |
| Latest and history | A history table of every issue, plus a view of the newest issue per list |
| Ranked archers with no harvested results | Kept in the ranking rows only; not added to `wa_athletes` |
| Name | World Witcher, `world_witcher` |
| Re-running | Idempotent; a changed issue replaces its own slice whole |
