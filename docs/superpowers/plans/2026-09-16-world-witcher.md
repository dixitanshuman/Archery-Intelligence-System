# World Witcher Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An on-demand agent, World Witcher, that fetches World Archery's four senior individual world ranking lists, stores every issue in `wa_world_ranking_history`, exposes each list's newest issue as the view `wa_world_rankings`, and mirrors the result to Neon.

**Architecture:** A pure parser/validator (`scrapers/worldarchery/world_rankings.py`) sits between one new request method on the existing `WorldArcheryApi` and a small store (`database/world_rankings.py`) that compares a fetched list with the stored one and replaces a list-and-issue slice whole, one transaction per list. `world_witcher/` only orchestrates, reports and triggers Data Singh. Migration `0023` adds the table and view; `database/migrate.py` gains a `--cloud` option that applies additive migrations to Neon and refuses destructive ones.

**Tech Stack:** Python 3.12, psycopg 3, PostgreSQL 18 (local) and Neon, pytest, urllib (through the existing client).

**Spec:** `docs/superpowers/specs/2026-09-16-world-witcher-design.md`

## Global Constraints

- Run every command from the project root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis`, with `.venv/Scripts/python.exe`.
- Tests are offline: no network, no database. Anything that needs either is verified live in Task 8.
- Lists are exactly `RM`, `RW`, `CM`, `CW`. No para, youth or team lists.
- Names: migration `db/migrations/0023_world_rankings.sql`, table `wa_world_ranking_history`, view `wa_world_rankings`, agent package `world_witcher`, command `python -m world_witcher`.
- World Witcher writes only `wa_world_ranking_history`. It never inserts into `wa_athletes` and never calls `build_database.py --refresh`.
- Requests go through `WorldArcheryApi` (0.4 s spacing), host `https://api.worldarchery.sport`, `content=WORLDRANKINGS`.
- **Do not run `python -m data_singh` between Task 2 and Task 8.** Once `0023` is applied locally, Data Singh refuses to mirror until the cloud has it too, which happens in Task 8.
- Every commit message ends with `Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>`.
- Match the codebase: docstrings and comments say *why*, in full sentences.

## File Structure

| File | Status | Responsibility |
| --- | --- | --- |
| `database/migrate.py` | modify | `destructive_statements()`; a `--cloud` option that applies pending migrations to Neon only when none of them is destructive |
| `db/migrations/0023_world_rankings.sql` | create | The history table, its checks, the per-archer index, the `wa_world_rankings` view |
| `scrapers/worldarchery/api.py` | modify | `_data()` gains `page_size`; new `world_rankings(category, *, limit)` |
| `scrapers/worldarchery/world_rankings.py` | create | `CATEGORIES`, `RankingEntry`, `RankingRefused`, `parse_list()`, `check_length()` — pure |
| `database/world_rankings.py` | create | `compare()`, `RankingStore` (stored / newest / replace / total_rows, context manager), `open_store()` |
| `world_witcher/__init__.py` | create | Package docstring and exports |
| `world_witcher/runner.py` | create | `WorldWitcher.run()` / `.status()`, `RunReport`, `ListOutcome`, `StatusLine`, `run_data_singh()` |
| `world_witcher/__main__.py` | create | Command line: `--status`, `--dry-run`, `--local-only`; printing; exit code |
| `tests/test_migrate_cloud.py` | create | Destructive-statement detection |
| `tests/test_world_rankings_migration.py` | create | The migration's shape |
| `tests/test_world_rankings_api.py` | create | The request and the unchanged existing requests |
| `tests/test_world_rankings_parse.py` | create | Parsing real rows, and every refusal |
| `tests/test_world_rankings_store.py` | create | Compare logic and the replace guards |
| `tests/test_world_witcher.py` | create | The run and the status, with fakes |
| `tests/test_world_witcher_cli.py` | create | Arguments, output and exit code |
| `HANDOFF.md` | modify | A short section introducing World Witcher |
| `docs/superpowers/specs/2026-09-16-world-witcher-design.md` | modify | Two refusal rules and the `--cloud` rollout wording (Tasks 1 and 4) |

---

### Task 1: Apply additive migrations to the cloud, refuse destructive ones

**Files:**
- Modify: `database/migrate.py`
- Modify: `docs/superpowers/specs/2026-09-16-world-witcher-design.md` (Rollout, step 2)
- Test: `tests/test_migrate_cloud.py`

**Interfaces:**
- Consumes: `migrate_to_cloud.cloud_url() -> str` and `migrate_to_cloud.MigrationError` (both existing).
- Produces: `database.migrate.destructive_statements(sql: str) -> list[str]`; the command `python -m database.migrate --cloud [--status]`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_migrate_cloud.py`:

```python
"""Which migrations may be applied to the cloud on their own.

HANDOFF.md, 2026-09-02: an additive migration can go straight to the cloud
through the project's own runner, so its recorded checksum matches the local
one. Anything carrying a drop column, drop table, drop constraint, truncate or
delete from goes through a cloud rebuild instead.
"""

from __future__ import annotations

import pytest

from database.migrate import destructive_statements


class TestDestructiveStatements:
    @pytest.mark.parametrize("sql, found", [
        ("alter table t drop column x;", ["drop column"]),
        ("DROP TABLE wa_events;", ["drop table"]),
        ("alter table t drop constraint c;", ["drop constraint"]),
        ("truncate athletes cascade;", ["truncate"]),
        ("delete from final_ranks where true;", ["delete from"]),
        ("alter table t drop   column x;", ["drop column"]),
    ])
    def test_each_destructive_phrase_is_found(self, sql, found) -> None:
        assert destructive_statements(sql) == found

    def test_an_additive_migration_is_clean(self) -> None:
        sql = ("create table if not exists t (a int);\n"
               "create index if not exists t_a on t (a);\n"
               "create or replace view v as select a from t;\n"
               "alter table t add column if not exists b int;")
        assert destructive_statements(sql) == []

    def test_a_phrase_inside_a_comment_does_not_count(self) -> None:
        """Migrations here explain themselves at length, destruction included."""
        sql = "-- the old loader used to truncate this table\ncreate table t (a int);"
        assert destructive_statements(sql) == []

    def test_several_phrases_are_each_reported_once(self) -> None:
        sql = "truncate a; truncate b; delete from c;"
        assert destructive_statements(sql) == ["delete from", "truncate"]

    def test_a_word_that_only_contains_a_phrase_does_not_count(self) -> None:
        assert destructive_statements("create table backdrop_tables (a int);") == []
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_migrate_cloud.py -v`
Expected: FAIL — `ImportError: cannot import name 'destructive_statements'`.

- [ ] **Step 3: Add `destructive_statements` to `database/migrate.py`**

Add `import re` beside the existing `import hashlib`. Then, directly after the `_RULE = "=" * 70` line, add:

```python
#: What a migration must not contain to be applied to the cloud on its own.
#: HANDOFF.md, 2026-09-02: an additive migration may go straight to the cloud
#: through this runner, so its recorded checksum matches the local one. One
#: that removes structure or rows goes through a cloud rebuild instead,
#: because the cloud holds only what Data Singh has copied into it.
_DESTRUCTIVE = re.compile(
    r"\b(drop\s+column|drop\s+table|drop\s+constraint|truncate|delete\s+from)\b",
    re.IGNORECASE,
)
_SQL_COMMENT = re.compile(r"--[^\n]*")


def destructive_statements(sql: str) -> list[str]:
    """The destructive phrases in *sql*, outside comments, each once, sorted."""
    code = _SQL_COMMENT.sub("", sql)
    return sorted({" ".join(m.group(1).lower().split())
                   for m in _DESTRUCTIVE.finditer(code)})


def _cloud_url() -> str:
    """The cloud database, from the settings migrate_to_cloud.py reads.

    Imported here rather than at the top: only ``--cloud`` needs it.
    """
    from migrate_to_cloud import cloud_url

    return cloud_url()
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_migrate_cloud.py -v`
Expected: PASS, 10 tests.

- [ ] **Step 5: Add the `--cloud` option to `main()`**

In the module docstring, replace the usage block with:

```python
    python -m database.migrate                  apply anything outstanding
    python -m database.migrate --status         list without applying
    python -m database.migrate --create         create the database first, if missing
    python -m database.migrate --cloud --status the same list, for the cloud database
    python -m database.migrate --cloud          apply outstanding additive migrations to the cloud
```

In `main()`, replace:

```python
    status_only = "--status" in argv
    create = "--create" in argv

    try:
        settings = DatabaseSettings.load()
    except ConfigError as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return 2

    print(_RULE)
    print("  DATABASE MIGRATIONS")
    print(_RULE)
    print(f"  target : {redact(settings.database_url)}")
```

with:

```python
    status_only = "--status" in argv
    create = "--create" in argv
    cloud = "--cloud" in argv

    if cloud and create:
        print("\n  --create cannot be used with --cloud: the cloud database is "
              "provisioned by its host.\n", file=sys.stderr)
        return 2

    from migrate_to_cloud import MigrationError

    try:
        settings = DatabaseSettings.load()
        url = _cloud_url() if cloud else settings.database_url
    except (ConfigError, MigrationError) as exc:
        print(f"\n{exc}\n", file=sys.stderr)
        return 2

    print(_RULE)
    print("  DATABASE MIGRATIONS" + ("  ·  CLOUD" if cloud else ""))
    print(_RULE)
    print(f"  target : {redact(url)}")
```

Replace `conn = psycopg.connect(settings.database_url)` with `conn = psycopg.connect(url)`.

Directly after the `if status_only or not pending:` block (the one that ends with `return 0`) and before `print()` / `for m in pending:`, insert:

```python
        if cloud:
            refused = [(m, destructive_statements(m.sql)) for m in pending]
            refused = [(m, found) for m, found in refused if found]
            if refused:
                for m, found in refused:
                    print(f"  REFUSED {m.path.name}: contains {', '.join(found)}")
                print(
                    "\n  Nothing was applied. A migration that removes structure "
                    "or rows reaches the cloud by rebuilding it:\n"
                    "      drop schema public cascade; create schema public;"
                    "   -- on the cloud\n"
                    "      python migrate_to_cloud.py"
                )
                print("\n" + _RULE)
                print("  MIGRATIONS: REFUSED")
                print(_RULE)
                return 1
```

- [ ] **Step 6: Check the option against the cloud without changing it**

Run: `.venv/Scripts/python.exe -m database.migrate --cloud --status`
Expected: the target line shows the Neon host with the password as `***`, `22 applied, 0 pending`, and `MIGRATIONS: UP TO DATE`. Nothing is applied.

Run: `.venv/Scripts/python.exe -m database.migrate --status`
Expected: the local database, `22 applied, 0 pending`.

- [ ] **Step 7: Update the spec's rollout wording**

In `docs/superpowers/specs/2026-09-16-world-witcher-design.md`, replace the Rollout step 2 paragraph with:

```markdown
2. Apply `0023` to Neon with `python -m database.migrate --cloud`, the same
   migration code, so its recorded checksum matches; Data Singh refuses to
   mirror while the cloud is missing a migration. `--cloud` applies pending
   migrations only when none carries `drop column`, `drop table`,
   `drop constraint`, `truncate` or `delete from`, and applies nothing
   otherwise. This is a one-time change to the cloud schema, approved with
   this design.
```

- [ ] **Step 8: Run the whole suite, then commit**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: all tests pass (867 before this plan, plus the new ones).

```bash
git add database/migrate.py tests/test_migrate_cloud.py docs/superpowers/specs/2026-09-16-world-witcher-design.md
git commit -m "Apply an additive migration to the cloud, refuse a destructive one" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 2: Migration 0023 — the history table and the latest view

**Files:**
- Create: `db/migrations/0023_world_rankings.sql`
- Test: `tests/test_world_rankings_migration.py`

**Interfaces:**
- Consumes: `database.migrate.destructive_statements`, `MIGRATIONS_DIR`, `discover` (Task 1).
- Produces: table `wa_world_ranking_history(category, issued_on, wa_athlete_id, name, noc, rank, previous_rank, points, rank_since, fetched_at)`; view `wa_world_rankings(category, issued_on, rank, previous_rank, points, rank_since, wa_athlete_id, name, noc, aai_id, athlete_id, fetched_at)`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_world_rankings_migration.py`:

```python
"""The world rankings migration: its shape, and that the cloud may take it alone."""

from __future__ import annotations

from database.migrate import MIGRATIONS_DIR, destructive_statements, discover

PATH = MIGRATIONS_DIR / "0023_world_rankings.sql"


def _flat() -> str:
    """The migration lower-cased with whitespace collapsed, for phrase checks."""
    return " ".join(PATH.read_text(encoding="utf-8").lower().split())


def test_it_is_discovered() -> None:
    assert any(m.path == PATH for m in discover())


def test_it_only_adds() -> None:
    assert destructive_statements(PATH.read_text(encoding="utf-8")) == []


def test_only_the_four_senior_lists_are_accepted() -> None:
    assert "check (category in ('rm', 'rw', 'cm', 'cw'))" in _flat()


def test_one_row_per_archer_per_list_per_issue() -> None:
    assert "primary key (category, issued_on, wa_athlete_id)" in _flat()


def test_a_rank_is_positive() -> None:
    assert "check (rank > 0)" in _flat()


def test_ranked_archers_need_not_be_in_wa_athletes() -> None:
    """No foreign key: 543 ranked recurve men have no harvested results."""
    assert "references wa_athletes" not in _flat()


def test_the_latest_view_is_defined() -> None:
    assert "create or replace view wa_world_rankings" in _flat()


def test_the_per_archer_index_serves_the_time_series() -> None:
    assert "on wa_world_ranking_history (wa_athlete_id, category, issued_on)" in _flat()
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_migration.py -v`
Expected: FAIL — `FileNotFoundError` for `0023_world_rankings.sql`.

- [ ] **Step 3: Write the migration**

Create `db/migrations/0023_world_rankings.sql`:

```sql
-- 0023_world_rankings.sql
--
-- World Archery's world ranking lists, every issue kept.
--
-- Four lists are stored, the senior individual ones - recurve and compound,
-- men and women. Para, youth and team lists are out of scope by decision
-- (2026-09-16), and the check below keeps them out rather than a comment.
--
-- One row is one archer on one list in one issue. World Witcher stores a list
-- whole: it replaces the (category, issued_on) slice in one transaction, so a
-- list is never half-written and re-reading an issue changes nothing.
--
-- There is no foreign key to wa_athletes. That table means "seen in a
-- harvested competition"; 543 of the 1,352 recurve men ranked on 2026-09-14
-- never were, and a ranking row stands on its own name and NOC instead.

create table if not exists wa_world_ranking_history (
    category        text          not null,
    issued_on       date          not null,
    wa_athlete_id   text          not null,
    name            text          not null,
    noc             text,
    rank            smallint      not null,
    previous_rank   smallint,
    points          numeric(7,2)  not null,
    rank_since      date,
    fetched_at      timestamptz   not null default now(),
    primary key (category, issued_on, wa_athlete_id),
    constraint wa_world_ranking_history_category_check
        check (category in ('RM', 'RW', 'CM', 'CW')),
    constraint wa_world_ranking_history_rank_check
        check (rank > 0)
);

-- One archer's rank and points over time, for the webapp's chart.
create index if not exists wa_world_ranking_history_athlete_idx
    on wa_world_ranking_history (wa_athlete_id, category, issued_on);

comment on table wa_world_ranking_history is
    'Every issue of the four senior individual World Archery ranking lists. '
    'Ties are stored as published. Read wa_world_rankings for the current lists.';
comment on column wa_world_ranking_history.previous_rank is
    'World Archery''s RnkOld. Null where the feed gave no previous rank.';
comment on column wa_world_ranking_history.rank_since is
    'World Archery''s RnkDtSince, stored exactly as published.';

-- The current lists: each list's newest issue. Chosen per list, so a list that
-- failed to refresh goes on showing its previous issue.
create or replace view wa_world_rankings as
select h.category,
       h.issued_on,
       h.rank,
       h.previous_rank,
       h.points,
       h.rank_since,
       h.wa_athlete_id,
       h.name,
       h.noc,
       w.aai_id,
       w.athlete_id,
       h.fetched_at
  from wa_world_ranking_history h
  left join wa_athletes w on w.wa_athlete_id = h.wa_athlete_id
 where h.issued_on = (
       select max(x.issued_on)
         from wa_world_ranking_history x
        where x.category = h.category
 );

comment on view wa_world_rankings is
    'The newest issue of each world ranking list, with the national roster '
    'link (aai_id) where the archer has one.';
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_migration.py -v`
Expected: PASS, 8 tests.

- [ ] **Step 5: Apply it locally**

Run: `.venv/Scripts/python.exe -m database.migrate`
Expected: `applying 0023_world_rankings.sql ... ok (N ms)` and `MIGRATIONS: SUCCESS`.

Run: `.venv/Scripts/python.exe -c "from database.connection import fetch_all; print(fetch_all('select count(*) as n from wa_world_rankings'))"`
Expected: `[{'n': 0}]`.

- [ ] **Step 6: Run the whole suite, then commit**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: all pass.

```bash
git add db/migrations/0023_world_rankings.sql tests/test_world_rankings_migration.py
git commit -m "Migration 0023: every world ranking issue, and a view of the newest" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 3: Request a world ranking list

**Files:**
- Modify: `scrapers/worldarchery/api.py` (`_data`, and a new method after `biography`)
- Test: `tests/test_world_rankings_api.py`

**Interfaces:**
- Produces: `WorldArcheryApi.world_rankings(category: str, *, limit: int | str = "ALL") -> list[dict]`; `WorldArcheryApi._data(content: str, *, page_size: int | str = "ALL", **params) -> list[dict]`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_world_rankings_api.py`:

```python
"""The world rankings request, and that every existing request is unchanged."""

from __future__ import annotations

import urllib.parse

from scrapers.worldarchery.api import WorldArcheryApi


class Recorder(WorldArcheryApi):
    """The real client with the network replaced by a canned payload."""

    def __init__(self, payload) -> None:
        super().__init__(delay=0)
        self.urls: list[str] = []
        self._payload = payload

    def _get(self, url, *, timeout=None):
        self.urls.append(url)
        return self._payload


def _params(url: str) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def test_a_whole_list_is_requested_by_default() -> None:
    api = Recorder({"items": [{"Rnk": 1}]})
    assert api.world_rankings("RM") == [{"Rnk": 1}]
    params = _params(api.urls[0])
    assert (params["content"], params["CatCode"], params["RBP"]) == (
        "WORLDRANKINGS", "RM", "ALL")
    assert api.urls[0].startswith("https://api.worldarchery.sport/")


def test_the_status_probe_asks_for_one_entry() -> None:
    api = Recorder({"items": []})
    api.world_rankings("CW", limit=1)
    assert _params(api.urls[0])["RBP"] == "1"


def test_a_refused_request_returns_nothing() -> None:
    """The host reports a bad request inside ``items``, not as an HTTP error."""
    api = Recorder({"items": {"error": "CONTENT request not valid"}})
    assert api.world_rankings("RM") == []


def test_existing_requests_still_ask_for_everything() -> None:
    api = Recorder({"items": []})
    api.qualification(901, "RM")
    assert _params(api.urls[0])["RBP"] == "ALL"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_api.py -v`
Expected: FAIL — `AttributeError: 'Recorder' object has no attribute 'world_rankings'`.

- [ ] **Step 3: Give `_data` a page size**

In `scrapers/worldarchery/api.py`, replace:

```python
    def _data(self, content: str, **params: Any) -> list[dict]:
        """Call the results host and return its ``items`` list."""
        params.update(content=content, v=3, RBP="ALL")
```

with:

```python
    def _data(self, content: str, *, page_size: int | str = "ALL",
              **params: Any) -> list[dict]:
        """Call the results host and return its ``items`` list.

        *page_size* is the host's ``RBP``. Every caller wants the whole result
        except the world rankings status probe, which needs one entry to read
        a list's issue date.
        """
        params.update(content=content, v=3, RBP=page_size)
```

- [ ] **Step 4: Add the request**

Directly after the `biography` method, add:

```python
    def world_rankings(self, category: str, *,
                       limit: int | str = "ALL") -> list[dict]:
        """One individual world ranking list, as World Archery publishes it.

        ``WORLDRANKINGS`` on the results host, confirmed against the live
        service on 2026-09-16: one entry per ranked archer, carrying ``Rnk``,
        ``RnkOld``, ``Cat``, ``Points``, ``RnkDtIssued``, ``RnkDtSince`` and an
        ``Athlete`` block. ``RM``, ``RW``, ``CM`` and ``CW`` are the senior
        individual lists. *limit* caps the entries returned; ``1`` is enough
        to read a list's issue date.
        """
        return self._data("WORLDRANKINGS", page_size=limit, CatCode=category)
```

- [ ] **Step 5: Run the test, then the whole suite**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_api.py -v`
Expected: PASS, 4 tests.

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: all pass. The International Superstar tests exercise `_data` through their stub, and must be unaffected.

- [ ] **Step 6: Commit**

```bash
git add scrapers/worldarchery/api.py tests/test_world_rankings_api.py
git commit -m "Request a World Archery world ranking list" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 4: Parse and check a list

**Files:**
- Create: `scrapers/worldarchery/world_rankings.py`
- Modify: `docs/superpowers/specs/2026-09-16-world-witcher-design.md` (the refusal list)
- Test: `tests/test_world_rankings_parse.py`

**Interfaces:**
- Consumes: `scrapers.worldarchery.build._name(athlete: dict) -> str` (existing).
- Produces:
  - `CATEGORIES: tuple[str, ...] = ("RM", "RW", "CM", "CW")`
  - `SHORT_LIST_FRACTION: float = 0.5`
  - `class RankingRefused(ValueError)`
  - `@dataclass(frozen=True, slots=True) class RankingEntry` with fields `category: str, issued_on: date, wa_athlete_id: str, name: str, noc: str | None, rank: int, previous_rank: int | None, points: Decimal, rank_since: date | None`
  - `parse_list(category: str, items: Sequence[dict]) -> list[RankingEntry]` — raises `RankingRefused`
  - `check_length(count: int, stored_count: int | None) -> None` — raises `RankingRefused`

- [ ] **Step 1: Write the failing test**

Create `tests/test_world_rankings_parse.py`. The five rows in `REAL` are copied unchanged from the live RM response of 2026-09-14; any row a test alters says so.

```python
"""Reading a world ranking list, and refusing one that must not be stored.

A list is stored whole, so every refusal here refuses the whole list: storing
the entries that passed would publish a ranking with holes in it as the latest.
"""

from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal

import pytest

from scrapers.worldarchery.world_rankings import (
    CATEGORIES, RankingRefused, check_length, parse_list,
)

#: Copied unchanged from the live RM list issued 2026-09-14.
REAL = [
    {"Rnk": 1, "RnkOld": 1, "Cat": "RM", "Points": 378.75,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-01-19",
     "Athlete": {"Id": "13787", "FName": "D\u2019Almeida", "GName": "Marcus",
                 "WNameOrd": False, "NOC": "BRA"}},
    {"Rnk": 3, "RnkOld": 4, "Cat": "RM", "Points": 276,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-14",
     "Athlete": {"Id": "13418", "FName": "Gazoz", "GName": "Mete",
                 "WNameOrd": False, "NOC": "TUR"}},
    {"Rnk": 4, "RnkOld": 10, "Cat": "RM", "Points": 261.75,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-14",
     "Athlete": {"Id": "22125", "FName": "Bommadevara", "GName": "Dhiraj",
                 "WNameOrd": False, "NOC": "IND"}},
    {"Rnk": 12, "RnkOld": 11, "Cat": "RM", "Points": 194.75,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-14",
     "Athlete": {"Id": "9954", "FName": "Tang", "GName": "Chih-Chun",
                 "WNameOrd": True, "NOC": "TPE"}},
    {"Rnk": 874, "RnkOld": 874, "Cat": "RM", "Points": 0,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-07",
     "Athlete": {"Id": "58298", "FName": "Cornett", "GName": "Nicholas",
                 "WNameOrd": False, "NOC": "USA"}},
]


def _real() -> list[dict]:
    return copy.deepcopy(REAL)


def _by_id(entries):
    return {e.wa_athlete_id: e for e in entries}


class TestReading:
    def test_the_four_senior_lists(self) -> None:
        assert CATEGORIES == ("RM", "RW", "CM", "CW")

    def test_dhiraj(self) -> None:
        dhiraj = _by_id(parse_list("RM", _real()))["22125"]
        assert (dhiraj.category, dhiraj.issued_on, dhiraj.name, dhiraj.noc) == (
            "RM", date(2026, 9, 14), "Dhiraj Bommadevara", "IND")
        assert (dhiraj.rank, dhiraj.previous_rank, dhiraj.points) == (
            4, 10, Decimal("261.75"))
        assert dhiraj.rank_since == date(2026, 9, 14)

    def test_a_family_name_first_archer_keeps_that_order(self) -> None:
        """WNameOrd is the feed saying the family name is written first."""
        assert _by_id(parse_list("RM", _real()))["9954"].name == "Tang Chih-Chun"

    def test_the_name_matches_the_results_side(self) -> None:
        """Built by the same function the results harvest uses."""
        assert _by_id(parse_list("RM", _real()))["13787"].name == "Marcus D\u2019Almeida"

    def test_points_arrive_as_integers_and_decimals(self) -> None:
        points = {e.wa_athlete_id: e.points for e in parse_list("RM", _real())}
        assert points["13787"] == Decimal("378.75")
        assert points["13418"] == Decimal("276")
        assert points["58298"] == Decimal("0")

    def test_ties_are_kept_as_published(self) -> None:
        """479 archers share rank 874 on zero points in this issue."""
        items = _real()
        tied = copy.deepcopy(items[-1])  # altered: a second archer on 874
        tied["Athlete"]["Id"] = "58299"
        items.append(tied)
        ranks = [e.rank for e in parse_list("RM", items) if e.points == 0]
        assert ranks == [874, 874]

    @pytest.mark.parametrize("value", [None, 0, "", "x"])
    def test_no_previous_rank_is_stored_as_null(self, value) -> None:
        items = _real()
        items[0]["RnkOld"] = value  # altered: every live entry has one
        assert _by_id(parse_list("RM", items))["13787"].previous_rank is None

    def test_a_missing_since_date_is_stored_as_null(self) -> None:
        items = _real()
        del items[0]["RnkDtSince"]  # altered: every live entry has one
        assert _by_id(parse_list("RM", items))["13787"].rank_since is None


def _mutate(change):
    items = _real()
    change(items)
    return items


class TestRefusal:
    @pytest.mark.parametrize("change, reason", [
        (lambda i: i[1].update(Cat="RW"), "not 'RM'"),
        (lambda i: i[2].update(RnkDtIssued="2026-09-07"), "issue dates"),
        (lambda i: [x.pop("RnkDtIssued") for x in i], "no issue date"),
        (lambda i: i[0].update(Rnk=0), "no valid rank"),
        (lambda i: i[0].pop("Rnk"), "no valid rank"),
        (lambda i: i[0].update(Rnk="first"), "no valid rank"),
        (lambda i: i[1]["Athlete"].update(Id="13787"), "appears twice"),
        (lambda i: i[1]["Athlete"].update(Id=""), "no athlete id"),
        (lambda i: i[1].pop("Points"), "no valid points"),
        (lambda i: i[1].update(Points=None), "no valid points"),
    ])
    def test_a_bad_list_is_refused_whole(self, change, reason) -> None:
        with pytest.raises(RankingRefused, match=reason):
            parse_list("RM", _mutate(change))

    def test_an_empty_list_is_refused(self) -> None:
        with pytest.raises(RankingRefused, match="empty"):
            parse_list("RM", [])


class TestShortList:
    def test_under_half_the_stored_list_is_refused(self) -> None:
        """A truncated response must never become the latest issue."""
        with pytest.raises(RankingRefused, match="truncated"):
            check_length(675, 1352)

    def test_exactly_half_is_accepted(self) -> None:
        check_length(676, 1352)

    def test_the_first_run_has_nothing_to_compare_with(self) -> None:
        check_length(3, None)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_parse.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'scrapers.worldarchery.world_rankings'`.

- [ ] **Step 3: Write the module**

Create `scrapers/worldarchery/world_rankings.py`:

```python
"""World Archery's individual world ranking lists, read and checked.

Pure: no network and no database. :meth:`WorldArcheryApi.world_rankings`
fetches a list and :mod:`database.world_rankings` stores it; this decides
whether what came back is fit to store, and turns it into rows.

**A list is refused whole, never trimmed.** A list is stored as a unit, so
storing the entries that passed would publish a ranking with holes in it as
the latest issue.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Final, Sequence

# The results harvest's own name builder, so an archer's name reads the same
# in a ranking row as in their results.
from scrapers.worldarchery.build import _name

__all__ = [
    "CATEGORIES", "SHORT_LIST_FRACTION", "RankingEntry", "RankingRefused",
    "check_length", "parse_list",
]

#: The senior individual lists: recurve and compound, men and women. Para,
#: youth and team lists are out of scope by decision (2026-09-16).
CATEGORIES: Final[tuple[str, ...]] = ("RM", "RW", "CM", "CW")

#: A list with fewer entries than this share of the newest stored issue is
#: taken for a truncated response rather than a real change.
SHORT_LIST_FRACTION: Final[float] = 0.5


class RankingRefused(ValueError):
    """A list that must not be stored. The message says why."""


@dataclass(frozen=True, slots=True)
class RankingEntry:
    """One archer on one list in one issue, as it is stored."""

    category: str
    issued_on: date
    wa_athlete_id: str
    name: str
    noc: str | None
    rank: int
    previous_rank: int | None
    points: Decimal
    rank_since: date | None


def _positive_int(value: object) -> int | None:
    """*value* as a whole number above zero, or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().isdigit():
        number = int(value)
        return number if number > 0 else None
    return None


def _date(value: object) -> date | None:
    """An ISO date from the feed, or None where there is none."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def parse_list(category: str, items: Sequence[dict]) -> list[RankingEntry]:
    """Rows for one list, or :class:`RankingRefused` naming what is wrong.

    Refused when the list is empty; when its entries carry no issue date or
    more than one; or when any entry is in another list, has no rank above
    zero, has no athlete id, repeats an athlete, or has no points. A missing
    or non-positive previous rank, and a missing since-date, are stored as
    null - there is no rank 0 to keep.
    """
    if not items:
        raise RankingRefused("the list is empty")

    issued = {str(item.get("RnkDtIssued") or "") for item in items}
    if len(issued) != 1:
        raise RankingRefused(
            f"entries carry {len(issued)} issue dates: {sorted(issued)[:3]}")
    issued_on = _date(issued.pop())
    if issued_on is None:
        raise RankingRefused("the list carries no issue date")

    entries: list[RankingEntry] = []
    seen: set[str] = set()
    for item in items:
        if item.get("Cat") != category:
            raise RankingRefused(
                f"an entry is in {item.get('Cat')!r}, not {category!r}")
        rank = _positive_int(item.get("Rnk"))
        if rank is None:
            raise RankingRefused(
                f"an entry has no valid rank: {item.get('Rnk')!r}")
        athlete = item.get("Athlete") or {}
        athlete_id = str(athlete.get("Id") or "").strip()
        if not athlete_id:
            raise RankingRefused(f"the entry ranked {rank} has no athlete id")
        if athlete_id in seen:
            raise RankingRefused(f"athlete {athlete_id} appears twice")
        seen.add(athlete_id)
        try:
            points = Decimal(str(item["Points"]))
        except (KeyError, InvalidOperation):
            raise RankingRefused(
                f"athlete {athlete_id} has no valid points") from None
        entries.append(RankingEntry(
            category=category,
            issued_on=issued_on,
            wa_athlete_id=athlete_id,
            name=_name(athlete),
            noc=str(athlete.get("NOC") or "").strip() or None,
            rank=rank,
            previous_rank=_positive_int(item.get("RnkOld")),
            points=points,
            rank_since=_date(item.get("RnkDtSince")),
        ))
    return entries


def check_length(count: int, stored_count: int | None) -> None:
    """Refuse a list much shorter than the newest issue stored for it."""
    if stored_count and count < stored_count * SHORT_LIST_FRACTION:
        raise RankingRefused(
            f"{count} entries where the newest stored issue has "
            f"{stored_count}; taken for a truncated response")
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_parse.py -v`
Expected: PASS, 25 tests.

- [ ] **Step 5: Update the spec's refusal list**

In `docs/superpowers/specs/2026-09-16-world-witcher-design.md`, under "A run", step 2, add these two bullets after "any `Athlete.Id` appears twice;":

```markdown
   - any entry has no `Athlete.Id` (the id is part of the primary key);
   - any entry has no valid `Points` (the column is not null);
```

And after the list of refusals, add:

```markdown
   A missing or non-positive `RnkOld` and a missing `RnkDtSince` are stored as
   null rather than refused; in the 2026-09-14 issue every entry has both.
```

- [ ] **Step 6: Commit**

```bash
git add scrapers/worldarchery/world_rankings.py tests/test_world_rankings_parse.py docs/superpowers/specs/2026-09-16-world-witcher-design.md
git commit -m "Read a world ranking list, and refuse one that must not be stored" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 5: Compare and store a list

**Files:**
- Create: `database/world_rankings.py`
- Test: `tests/test_world_rankings_store.py`

**Interfaces:**
- Consumes: `RankingEntry` (Task 4); table `wa_world_ranking_history` (Task 2); `database.settings.DatabaseSettings` (existing).
- Produces:
  - `NEW = "new"`, `UNCHANGED = "unchanged"`, `CORRECTED = "corrected"`
  - `compare(fetched: Sequence[RankingEntry], stored: Sequence[RankingEntry]) -> str`
  - `class RankingStore(conn)` with `stored(category: str, issued_on: date) -> list[RankingEntry]`, `newest(category: str) -> tuple[date, int] | None`, `replace(entries: Sequence[RankingEntry]) -> None`, `total_rows() -> int`, `close() -> None`, and `__enter__` / `__exit__`
  - `open_store() -> RankingStore`, connected to the local database in autocommit mode

- [ ] **Step 1: Write the failing test**

Create `tests/test_world_rankings_store.py`:

```python
"""Deciding whether a fetched list is new, unchanged or a correction.

The database half of the store is verified live (plan Task 8); what is tested
here is the decision, and the guards that refuse before any SQL runs.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from database.world_rankings import CORRECTED, NEW, UNCHANGED, RankingStore, compare
from scrapers.worldarchery.world_rankings import RankingEntry

ISSUE = date(2026, 9, 14)


def entry(athlete: str, rank: int, points: str = "100", *, category: str = "RM",
          issued_on: date = ISSUE) -> RankingEntry:
    return RankingEntry(
        category=category, issued_on=issued_on, wa_athlete_id=athlete,
        name=f"Archer {athlete}", noc="IND", rank=rank, previous_rank=rank,
        points=Decimal(points), rank_since=ISSUE)


LIST = [entry("1", 1, "300"), entry("2", 2, "200"), entry("3", 3, "0")]


class TestCompare:
    def test_nothing_stored_is_new(self) -> None:
        assert compare(LIST, []) == NEW

    def test_the_same_entries_in_another_order_are_unchanged(self) -> None:
        assert compare(LIST, list(reversed(LIST))) == UNCHANGED

    def test_the_database_scale_of_a_number_does_not_count(self) -> None:
        """numeric(7,2) hands 0 back as 0.00, and 300 as 300.00."""
        stored = [replace(e, points=e.points.quantize(Decimal("0.01"))) for e in LIST]
        assert compare(LIST, stored) == UNCHANGED

    def test_a_changed_rank_is_a_correction(self) -> None:
        stored = [LIST[0], replace(LIST[1], rank=5), LIST[2]]
        assert compare(LIST, stored) == CORRECTED

    def test_a_missing_archer_is_a_correction(self) -> None:
        assert compare(LIST, LIST[:2]) == CORRECTED


class TestReplaceGuards:
    """Refused before any SQL runs, so no connection is needed."""

    def test_an_empty_list_is_never_stored(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            RankingStore(conn=None).replace([])

    def test_one_list_and_issue_at_a_time(self) -> None:
        mixed = [entry("1", 1), entry("2", 1, category="RW")]
        with pytest.raises(ValueError, match="one list and issue at a time"):
            RankingStore(conn=None).replace(mixed)

    def test_one_issue_at_a_time(self) -> None:
        mixed = [entry("1", 1), entry("2", 2, issued_on=date(2026, 9, 7))]
        with pytest.raises(ValueError, match="one list and issue at a time"):
            RankingStore(conn=None).replace(mixed)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_store.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'database.world_rankings'`.

- [ ] **Step 3: Write the module**

Create `database/world_rankings.py`:

```python
"""Storing world ranking lists: compare with what is held, replace a list whole.

The table is ``wa_world_ranking_history`` (migration 0023): every issue of the
four senior individual lists. ``wa_world_rankings`` is a view of each list's
newest issue, so nothing here maintains a separate "latest" copy.
"""

from __future__ import annotations

from datetime import date
from typing import Sequence

import psycopg
from psycopg.rows import dict_row

from database.settings import DatabaseSettings
from scrapers.worldarchery.world_rankings import RankingEntry

__all__ = [
    "NEW", "UNCHANGED", "CORRECTED", "RankingStore", "compare", "open_store",
]

NEW = "new"
UNCHANGED = "unchanged"
CORRECTED = "corrected"

#: The stored columns, in the order of RankingEntry's fields. ``fetched_at`` is
#: left to its default and is not part of a comparison.
_COLUMNS = ("category", "issued_on", "wa_athlete_id", "name", "noc", "rank",
            "previous_rank", "points", "rank_since")


def compare(fetched: Sequence[RankingEntry],
            stored: Sequence[RankingEntry]) -> str:
    """Whether a fetched list is new, the same as stored, or a correction.

    Entries compare as values, so order does not matter, and ``points``
    compares as a number: the database returns 0 as ``0.00`` and the two are
    equal. ``fetched_at`` is not part of an entry, so re-reading an identical
    list is unchanged however long ago it was first read.
    """
    if not stored:
        return NEW
    return UNCHANGED if set(fetched) == set(stored) else CORRECTED


class RankingStore:
    """The history table, through one connection.

    :func:`open_store` opens that connection in autocommit mode, so each
    list's replacement is its own transaction: a failure storing one list
    cannot take a list stored before it with it.
    """

    def __init__(self, conn: psycopg.Connection | None) -> None:
        self._conn = conn

    def __enter__(self) -> "RankingStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()

    def stored(self, category: str, issued_on: date) -> list[RankingEntry]:
        """What is held for one list and issue; empty when nothing is."""
        with self._conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"select {', '.join(_COLUMNS)} from wa_world_ranking_history "
                "where category = %s and issued_on = %s",
                (category, issued_on),
            )
            return [RankingEntry(**row) for row in cur.fetchall()]

    def newest(self, category: str) -> tuple[date, int] | None:
        """The newest stored issue of a list, and how many entries it holds."""
        with self._conn.cursor() as cur:
            cur.execute(
                "select issued_on, count(*) from wa_world_ranking_history "
                "where category = %s group by issued_on "
                "order by issued_on desc limit 1",
                (category,),
            )
            row = cur.fetchone()
        return (row[0], int(row[1])) if row else None

    def replace(self, entries: Sequence[RankingEntry]) -> None:
        """Store one list and issue whole, in place of whatever was held for it."""
        if not entries:
            raise ValueError("an empty list is never stored")
        keys = {(e.category, e.issued_on) for e in entries}
        if len(keys) != 1:
            raise ValueError(f"one list and issue at a time, got {sorted(keys)}")
        ((category, issued_on),) = keys
        with self._conn.transaction():
            with self._conn.cursor() as cur:
                cur.execute(
                    "delete from wa_world_ranking_history "
                    "where category = %s and issued_on = %s",
                    (category, issued_on),
                )
                cur.executemany(
                    f"insert into wa_world_ranking_history ({', '.join(_COLUMNS)}) "
                    f"values ({', '.join(['%s'] * len(_COLUMNS))})",
                    [tuple(getattr(e, c) for c in _COLUMNS) for e in entries],
                )

    def total_rows(self) -> int:
        """Rows across every stored issue, for Data Singh's checksum limit."""
        with self._conn.cursor() as cur:
            cur.execute("select count(*) from wa_world_ranking_history")
            return int(cur.fetchone()[0])


def open_store() -> RankingStore:
    """A store on the local database, one transaction per list."""
    url = DatabaseSettings.load().database_url
    return RankingStore(psycopg.connect(url, autocommit=True))
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_rankings_store.py -v`
Expected: PASS, 8 tests.

- [ ] **Step 5: Commit**

```bash
git add database/world_rankings.py tests/test_world_rankings_store.py
git commit -m "Store a world ranking list whole, and tell a correction from a repeat" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 6: The World Witcher run

**Files:**
- Create: `world_witcher/__init__.py`
- Create: `world_witcher/runner.py`
- Test: `tests/test_world_witcher.py`

**Interfaces:**
- Consumes: `WorldArcheryApi.world_rankings` (Task 3); `CATEGORIES`, `RankingEntry`, `RankingRefused`, `parse_list`, `check_length` (Task 4); `NEW`, `UNCHANGED`, `CORRECTED`, `compare`, and the `RankingStore` methods (Task 5); `data_singh.runner.CHECKSUM_ROW_LIMIT` (existing, 100_000).
- Produces:
  - `REFUSED = "refused"`, `FAILED = "failed"`
  - `@dataclass ListOutcome(category: str, outcome: str, issued_on: date | None = None, count: int = 0, reason: str = "")`
  - `@dataclass RunReport(dry_run: bool = False, lists: list[ListOutcome], mirrored: bool = False, mirror_error: str = "", warnings: list[str])` with properties `changed -> bool` and `ok -> bool`
  - `@dataclass StatusLine(category: str, stored_issue: date | None, stored_count: int, published_issue: date | None, error: str = "")`
  - `run_data_singh() -> tuple[bool, str]`
  - `WorldWitcher(api, store, *, mirror=run_data_singh, categories=CATEGORIES)` with `.run(*, dry_run: bool = False, local_only: bool = False) -> RunReport` and `.status() -> list[StatusLine]`

- [ ] **Step 1: Write the failing test**

Create `tests/test_world_witcher.py`:

```python
"""One World Witcher run, with World Archery, the database and the mirror faked."""

from __future__ import annotations

from datetime import date

from database.world_rankings import CORRECTED, NEW, UNCHANGED
from scrapers.worldarchery.world_rankings import CATEGORIES, parse_list
from world_witcher.runner import FAILED, REFUSED, WorldWitcher

ISSUE = "2026-09-14"
EARLIER = "2026-09-07"


def feed(category: str, count: int = 3, issue: str = ISSUE, top: int = 100) -> list[dict]:
    """A list shaped exactly like the live feed."""
    return [
        {"Rnk": n, "RnkOld": n, "Cat": category, "Points": top - n,
         "RnkDtIssued": issue, "RnkDtSince": issue,
         "Athlete": {"Id": f"{category}{n}", "FName": "Archer", "GName": f"No{n}",
                     "WNameOrd": False, "NOC": "IND"}}
        for n in range(1, count + 1)
    ]


class FakeApi:
    def __init__(self, lists: dict) -> None:
        self.lists = lists  # category -> items, or an exception to raise
        self.calls: list[tuple[str, object]] = []

    def world_rankings(self, category, *, limit="ALL"):
        self.calls.append((category, limit))
        found = self.lists[category]
        if isinstance(found, Exception):
            raise found
        return found if limit == "ALL" else found[: int(limit)]


class FakeStore:
    def __init__(self, rows: int = 0) -> None:
        self.slices: dict = {}
        self.replaced: list[str] = []
        self.rows = rows
        self.fail_on: set[str] = set()

    def seed(self, category: str, items: list[dict]) -> None:
        entries = parse_list(category, items)
        self.slices[(category, entries[0].issued_on)] = entries

    def stored(self, category, issued_on):
        return list(self.slices.get((category, issued_on), []))

    def newest(self, category):
        dates = sorted(d for c, d in self.slices if c == category)
        if not dates:
            return None
        return dates[-1], len(self.slices[(category, dates[-1])])

    def replace(self, entries):
        category = entries[0].category
        if category in self.fail_on:
            raise RuntimeError("disk full")
        self.slices[(category, entries[0].issued_on)] = list(entries)
        self.replaced.append(category)

    def total_rows(self):
        return self.rows


class FakeMirror:
    def __init__(self, result=(True, "")) -> None:
        self.calls = 0
        self.result = result

    def __call__(self):
        self.calls += 1
        return self.result


def all_lists(**overrides) -> dict:
    lists = {c: feed(c) for c in CATEGORIES}
    lists.update(overrides)
    return lists


def outcomes(report) -> dict[str, str]:
    return {item.category: item.outcome for item in report.lists}


class TestARun:
    def test_the_first_run_stores_all_four_and_mirrors_once(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run()
        assert outcomes(report) == {c: NEW for c in CATEGORIES}
        assert store.replaced == list(CATEGORIES)
        assert (mirror.calls, report.mirrored, report.ok) == (1, True, True)

    def test_only_the_four_senior_lists_are_requested(self) -> None:
        api = FakeApi(all_lists())
        WorldWitcher(api, FakeStore(), mirror=FakeMirror()).run()
        assert [c for c, _limit in api.calls] == list(CATEGORIES)

    def test_a_repeat_run_writes_nothing_and_mirrors_nothing(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        for category in CATEGORIES:
            store.seed(category, feed(category))
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run()
        assert outcomes(report) == {c: UNCHANGED for c in CATEGORIES}
        assert (store.replaced, mirror.calls, report.changed) == ([], 0, False)

    def test_a_changed_issue_is_a_correction(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM"))
        report = WorldWitcher(FakeApi(all_lists(RM=feed("RM", top=90))), store,
                              mirror=FakeMirror()).run()
        assert outcomes(report)["RM"] == CORRECTED
        assert "RM" in store.replaced

    def test_a_new_issue_is_kept_beside_the_old(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM", issue=EARLIER))
        WorldWitcher(FakeApi(all_lists()), store, mirror=FakeMirror()).run()
        assert {d for c, d in store.slices if c == "RM"} == {
            date(2026, 9, 7), date(2026, 9, 14)}


class TestEachListStandsAlone:
    def test_a_list_that_cannot_be_fetched_fails_alone(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        api = FakeApi(all_lists(RW=ConnectionError("timed out")))
        report = WorldWitcher(api, store, mirror=mirror).run()
        assert outcomes(report)["RW"] == FAILED
        assert store.replaced == ["RM", "CM", "CW"]
        assert mirror.calls == 1, "the lists that changed are still mirrored"
        assert report.ok is False

    def test_a_list_from_another_category_is_refused(self) -> None:
        store = FakeStore()
        report = WorldWitcher(FakeApi(all_lists(CM=feed("CW"))), store,
                              mirror=FakeMirror()).run()
        assert outcomes(report)["CM"] == REFUSED
        assert "CM" not in store.replaced
        assert report.ok is False

    def test_a_list_under_half_the_stored_one_is_refused(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM", count=10, issue=EARLIER))
        report = WorldWitcher(FakeApi(all_lists(RM=feed("RM", count=4))), store,
                              mirror=FakeMirror()).run()
        item = next(i for i in report.lists if i.category == "RM")
        assert (item.outcome, item.count) == (REFUSED, 4)
        assert "truncated" in item.reason

    def test_a_list_that_cannot_be_stored_fails_alone(self) -> None:
        store = FakeStore()
        store.fail_on = {"CW"}
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=FakeMirror()).run()
        assert outcomes(report)["CW"] == FAILED
        assert store.replaced == ["RM", "RW", "CM"]


class TestModes:
    def test_a_dry_run_writes_nothing_and_mirrors_nothing(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run(dry_run=True)
        assert outcomes(report) == {c: NEW for c in CATEGORIES}
        assert (store.replaced, mirror.calls, report.dry_run) == ([], 0, True)

    def test_local_only_stores_without_mirroring(self) -> None:
        store, mirror = FakeStore(), FakeMirror()
        report = WorldWitcher(FakeApi(all_lists()), store, mirror=mirror).run(local_only=True)
        assert store.replaced == list(CATEGORIES)
        assert (mirror.calls, report.mirrored) == (0, False)

    def test_a_failed_mirror_is_reported(self) -> None:
        mirror = FakeMirror(result=(False, "data_singh exited with 1"))
        report = WorldWitcher(FakeApi(all_lists()), FakeStore(), mirror=mirror).run()
        assert report.mirror_error == "data_singh exited with 1"
        assert report.ok is False


class TestCorrectionWarning:
    def _corrected(self, rows: int):
        store = FakeStore(rows=rows)
        store.seed("RM", feed("RM"))
        return WorldWitcher(FakeApi(all_lists(RM=feed("RM", top=90))), store,
                            mirror=FakeMirror()).run()

    def test_past_the_checksum_limit_a_correction_warns(self) -> None:
        report = self._corrected(rows=100_001)
        assert any("data_singh --all" in w for w in report.warnings)

    def test_under_the_limit_it_does_not(self) -> None:
        assert self._corrected(rows=100_000).warnings == []


class TestStatus:
    def test_status_compares_stored_and_published_issues(self) -> None:
        store = FakeStore()
        store.seed("RM", feed("RM", issue=EARLIER))
        api = FakeApi(all_lists())
        lines = {line.category: line for line in WorldWitcher(api, store).status()}
        assert (lines["RM"].stored_issue, lines["RM"].stored_count) == (date(2026, 9, 7), 3)
        assert lines["RM"].published_issue == date(2026, 9, 14)
        assert (lines["RW"].stored_issue, lines["RW"].stored_count) == (None, 0)
        assert all(limit == 1 for _c, limit in api.calls), "one entry per list"
        assert store.replaced == []

    def test_a_probe_that_fails_is_reported_on_its_line(self) -> None:
        api = FakeApi(all_lists(CW=ConnectionError("timed out")))
        lines = {line.category: line for line in WorldWitcher(api, FakeStore()).status()}
        assert "timed out" in lines["CW"].error
        assert lines["RM"].error == ""
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_witcher.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'world_witcher'`.

- [ ] **Step 3: Write the package marker**

Create `world_witcher/__init__.py`:

```python
"""World Witcher - World Archery's world rankings, fetched when called.

    .venv/Scripts/python.exe -m world_witcher --status
    .venv/Scripts/python.exe -m world_witcher --dry-run
    .venv/Scripts/python.exe -m world_witcher

Stores every issue of the four senior individual lists in
``wa_world_ranking_history``; ``wa_world_rankings`` is the view of each list's
newest issue. See `world_witcher.runner` for how a run decides what to store.
"""

from world_witcher.runner import (
    FAILED, REFUSED, ListOutcome, RunReport, StatusLine, WorldWitcher,
    run_data_singh,
)

__all__ = [
    "FAILED", "REFUSED", "ListOutcome", "RunReport", "StatusLine",
    "WorldWitcher", "run_data_singh",
]
```

- [ ] **Step 4: Write the runner**

Create `world_witcher/runner.py`:

```python
"""One World Witcher run: fetch the four lists, check, compare, store, mirror.

Orchestration only. The request is :meth:`WorldArcheryApi.world_rankings`, the
checks and rows are :mod:`scrapers.worldarchery.world_rankings`, the storing is
:mod:`database.world_rankings`, and the mirror is Data Singh.

**Each list stands alone.** A list that cannot be fetched, fails a check or
cannot be stored is reported, and the others carry on; the view goes on
showing that list's previous issue.

**It writes one table.** ``wa_world_ranking_history`` and nothing else - no
``wa_athletes`` row, and never ``build_database.py --refresh``.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Protocol, Sequence

from data_singh.runner import CHECKSUM_ROW_LIMIT
from database.world_rankings import CORRECTED, NEW, UNCHANGED, compare
from scrapers.worldarchery.world_rankings import (
    CATEGORIES, RankingEntry, RankingRefused, check_length, parse_list,
)
from utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "FAILED", "REFUSED", "ListOutcome", "RunReport", "StatusLine",
    "WorldWitcher", "run_data_singh",
]

REFUSED = "refused"
FAILED = "failed"


class RankingSource(Protocol):
    def world_rankings(self, category: str, *,
                       limit: int | str = "ALL") -> list[dict]: ...


class RankingHolder(Protocol):
    def stored(self, category: str, issued_on: date) -> list[RankingEntry]: ...
    def newest(self, category: str) -> tuple[date, int] | None: ...
    def replace(self, entries: Sequence[RankingEntry]) -> None: ...
    def total_rows(self) -> int: ...


Mirror = Callable[[], tuple[bool, str]]


@dataclass(slots=True)
class ListOutcome:
    """What happened to one list in one run."""

    category: str
    outcome: str
    issued_on: date | None = None
    count: int = 0
    reason: str = ""


@dataclass(slots=True)
class RunReport:
    """What one run found and did."""

    dry_run: bool = False
    lists: list[ListOutcome] = field(default_factory=list)
    mirrored: bool = False
    mirror_error: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        """Whether any list was stored new or corrected (or would have been)."""
        return any(item.outcome in (NEW, CORRECTED) for item in self.lists)

    @property
    def ok(self) -> bool:
        """No list refused or failed, and the mirror, if run, succeeded."""
        return not self.mirror_error and all(
            item.outcome not in (REFUSED, FAILED) for item in self.lists)


@dataclass(slots=True)
class StatusLine:
    """One list: what is stored, and what World Archery publishes now."""

    category: str
    stored_issue: date | None
    stored_count: int
    published_issue: date | None
    error: str = ""


def run_data_singh() -> tuple[bool, str]:
    """Mirror to the cloud the way Analyzer's last stage does."""
    done = subprocess.run([sys.executable, "-m", "data_singh"], check=False)
    if done.returncode == 0:
        return True, ""
    return False, f"data_singh exited with {done.returncode}"


class WorldWitcher:
    """Fetches, checks and stores the world ranking lists."""

    def __init__(self, api: RankingSource, store: RankingHolder, *,
                 mirror: Mirror = run_data_singh,
                 categories: Sequence[str] = CATEGORIES) -> None:
        self._api = api
        self._store = store
        self._mirror = mirror
        self._categories = tuple(categories)

    def run(self, *, dry_run: bool = False, local_only: bool = False) -> RunReport:
        report = RunReport(dry_run=dry_run)
        for category in self._categories:
            report.lists.append(self._one(category, dry_run=dry_run))

        corrected = any(item.outcome == CORRECTED for item in report.lists)
        if corrected and not dry_run and self._store.total_rows() > CHECKSUM_ROW_LIMIT:
            report.warnings.append(
                "a stored issue was corrected, and the history table is past "
                f"Data Singh's {CHECKSUM_ROW_LIMIT:,}-row checksum limit, so a "
                "correction that keeps the row count may not reach Neon: "
                "run python -m data_singh --all")

        if report.changed and not dry_run and not local_only:
            report.mirrored, report.mirror_error = self._mirror()
        return report

    def _one(self, category: str, *, dry_run: bool) -> ListOutcome:
        try:
            items = self._api.world_rankings(category)
        except Exception as exc:  # noqa: BLE001 - one list's failure is its own
            logger.warning("World rankings %s could not be fetched: %s", category, exc)
            return ListOutcome(category, FAILED, reason=f"fetch: {exc}")

        try:
            entries = parse_list(category, items)
        except RankingRefused as exc:
            return ListOutcome(category, REFUSED, count=len(items), reason=str(exc))
        issued_on = entries[0].issued_on

        try:
            newest = self._store.newest(category)
            stored = self._store.stored(category, issued_on)
        except Exception as exc:  # noqa: BLE001
            logger.warning("World rankings %s could not be read back: %s", category, exc)
            return ListOutcome(category, FAILED, issued_on, len(entries), f"read: {exc}")

        try:
            check_length(len(entries), newest[1] if newest else None)
        except RankingRefused as exc:
            return ListOutcome(category, REFUSED, issued_on, len(entries), str(exc))

        outcome = compare(entries, stored)
        if outcome != UNCHANGED and not dry_run:
            try:
                self._store.replace(entries)
            except Exception as exc:  # noqa: BLE001
                logger.warning("World rankings %s could not be stored: %s", category, exc)
                return ListOutcome(category, FAILED, issued_on, len(entries), f"store: {exc}")
        return ListOutcome(category, outcome, issued_on, len(entries))

    def status(self) -> list[StatusLine]:
        """Stored and published issue per list; nothing is written."""
        lines: list[StatusLine] = []
        for category in self._categories:
            newest = self._store.newest(category)
            line = StatusLine(
                category=category,
                stored_issue=newest[0] if newest else None,
                stored_count=newest[1] if newest else 0,
                published_issue=None,
            )
            try:
                probe = self._api.world_rankings(category, limit=1)
                if probe:
                    line.published_issue = date.fromisoformat(
                        str(probe[0]["RnkDtIssued"])[:10])
            except Exception as exc:  # noqa: BLE001 - reported on its own line
                line.error = str(exc)
            lines.append(line)
        return lines
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_witcher.py -v`
Expected: PASS, 16 tests.

- [ ] **Step 6: Commit**

```bash
git add world_witcher/__init__.py world_witcher/runner.py tests/test_world_witcher.py
git commit -m "World Witcher: fetch, check, compare and store each list on its own" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 7: The command line

**Files:**
- Create: `world_witcher/__main__.py`
- Test: `tests/test_world_witcher_cli.py`

**Interfaces:**
- Consumes: `WorldWitcher`, `RunReport`, `ListOutcome`, `StatusLine`, `REFUSED` (Task 6); `open_store` (Task 5); `WorldArcheryApi` (existing).
- Produces: `world_witcher.__main__.main(argv: list[str] | None = None, *, witcher=None) -> int`; `show_report(report)`; `show_status(lines)`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_world_witcher_cli.py`:

```python
"""World Witcher's command line: arguments, what it prints, how it exits."""

from __future__ import annotations

from datetime import date

import pytest

from database.world_rankings import NEW, UNCHANGED
from world_witcher.__main__ import main
from world_witcher.runner import REFUSED, ListOutcome, RunReport, StatusLine

ISSUE = date(2026, 9, 14)


class StubWitcher:
    def __init__(self, report: RunReport | None = None,
                 lines: list[StatusLine] | None = None) -> None:
        self.report = report or RunReport(lists=[ListOutcome("RM", UNCHANGED, ISSUE, 1352)])
        self.lines = lines or []
        self.runs: list[dict] = []
        self.statuses = 0

    def run(self, *, dry_run=False, local_only=False):
        self.runs.append({"dry_run": dry_run, "local_only": local_only})
        self.report.dry_run = dry_run
        return self.report

    def status(self):
        self.statuses += 1
        return self.lines


def test_a_clean_run_exits_zero(capsys) -> None:
    witcher = StubWitcher()
    assert main([], witcher=witcher) == 0
    out = capsys.readouterr().out
    assert "Recurve Men" in out and "2026-09-14" in out and "1,352" in out
    assert "SUCCESS" in out
    assert witcher.runs == [{"dry_run": False, "local_only": False}]


def test_a_refused_list_exits_one_and_says_why(capsys) -> None:
    report = RunReport(lists=[ListOutcome("CW", REFUSED, ISSUE, 12, "taken for a truncated response")])
    assert main([], witcher=StubWitcher(report)) == 1
    out = capsys.readouterr().out
    assert "truncated" in out and "ATTENTION NEEDED" in out


def test_dry_run_and_local_only_reach_the_run() -> None:
    witcher = StubWitcher()
    main(["--dry-run"], witcher=witcher)
    main(["--local-only"], witcher=witcher)
    assert witcher.runs == [{"dry_run": True, "local_only": False},
                            {"dry_run": False, "local_only": True}]


def test_a_dry_run_says_nothing_was_stored(capsys) -> None:
    report = RunReport(lists=[ListOutcome("RM", NEW, ISSUE, 1352)])
    main(["--dry-run"], witcher=StubWitcher(report))
    assert "nothing stored" in capsys.readouterr().out


def test_status_flags_a_newer_published_issue(capsys) -> None:
    lines = [StatusLine("RM", date(2026, 9, 7), 1350, ISSUE),
             StatusLine("RW", ISSUE, 884, ISSUE)]
    witcher = StubWitcher(lines=lines)
    assert main(["--status"], witcher=witcher) == 0
    out = capsys.readouterr().out
    assert witcher.statuses == 1 and witcher.runs == []
    rm, rw = [line for line in out.splitlines() if "Recurve" in line]
    assert "newer issue available" in rm
    assert "newer issue available" not in rw


def test_status_and_dry_run_cannot_be_combined() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--status", "--dry-run"], witcher=StubWitcher())
    assert exit_info.value.code == 2
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_witcher_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'world_witcher.__main__'`.

- [ ] **Step 3: Write the command line**

Create `world_witcher/__main__.py`:

```python
"""World Witcher - World Archery's world rankings, fetched when called.

    .venv/Scripts/python.exe -m world_witcher --status
    .venv/Scripts/python.exe -m world_witcher --dry-run
    .venv/Scripts/python.exe -m world_witcher
    .venv/Scripts/python.exe -m world_witcher --local-only

Stores the four senior individual lists - recurve and compound, men and
women - in ``wa_world_ranking_history``, every issue kept, and mirrors to the
cloud when anything changed. ``wa_world_rankings`` is the view of each list's
newest issue.

It runs when you run it. No schedule, no watcher, no background process.
"""

from __future__ import annotations

import argparse
import sys

from world_witcher.runner import RunReport, StatusLine, WorldWitcher

_RULE = "=" * 66

_NAMES = {
    "RM": "Recurve Men",
    "RW": "Recurve Women",
    "CM": "Compound Men",
    "CW": "Compound Women",
}


def _make_console_printable() -> None:
    """An archer's name must not be able to kill a run.

    The console is cp1252 on Windows and ranking lists carry names it cannot
    encode, so output is made lossy rather than fatal.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def show_report(report: RunReport) -> None:
    print(f"\n{_RULE}\nWORLD WITCHER" + ("  ·  DRY RUN" if report.dry_run else ""))
    print(_RULE)
    for item in report.lists:
        issue = item.issued_on.isoformat() if item.issued_on else "-"
        line = (f"  {_NAMES.get(item.category, item.category):<16} "
                f"{issue:<11} {item.count:>6,}  {item.outcome}")
        if item.reason:
            line += f" ({item.reason})"
        print(line)
    for warning in report.warnings:
        print(f"\n  WARNING: {warning}")
    if report.dry_run:
        print("\n  Dry run: nothing stored, nothing mirrored.")
    elif report.mirror_error:
        print(f"\n  Mirror FAILED: {report.mirror_error}")
    elif report.mirrored:
        print("\n  Mirrored to the cloud.")
    elif report.changed:
        print("\n  Stored locally; not mirrored (--local-only).")
    else:
        print("\n  Nothing changed; nothing to mirror.")
    print(f"\nSTATUS: {'SUCCESS' if report.ok else 'ATTENTION NEEDED'}\n{_RULE}\n")


def show_status(lines: list[StatusLine]) -> None:
    print(f"\n{_RULE}\nWORLD WITCHER  ·  STATUS\n{_RULE}")
    print(f"  {'list':<16} {'stored':<11} {'entries':>7}  published")
    for line in lines:
        stored = line.stored_issue.isoformat() if line.stored_issue else "-"
        if line.error:
            published = f"error: {line.error}"
        else:
            published = line.published_issue.isoformat() if line.published_issue else "-"
        newer = bool(line.published_issue) and (
            line.stored_issue is None or line.published_issue > line.stored_issue)
        print(f"  {_NAMES.get(line.category, line.category):<16} {stored:<11} "
              f"{line.stored_count:>7,}  {published}"
              + ("  <- newer issue available" if newer else ""))
    print(_RULE + "\n")


def _run(witcher, args: argparse.Namespace) -> int:
    if args.status:
        show_status(witcher.status())
        return 0
    report = witcher.run(dry_run=args.dry_run, local_only=args.local_only)
    show_report(report)
    return 0 if report.ok else 1


def main(argv: list[str] | None = None, *, witcher=None) -> int:
    parser = argparse.ArgumentParser(prog="world_witcher",
                                     description=__doc__.split("\n")[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true",
                      help="what is stored, and what World Archery publishes now")
    mode.add_argument("--dry-run", action="store_true",
                      help="fetch and compare; write nothing")
    parser.add_argument("--local-only", action="store_true",
                        help="store, but do not mirror to the cloud")
    args = parser.parse_args(argv)
    _make_console_printable()

    if witcher is not None:
        return _run(witcher, args)

    from database.world_rankings import open_store
    from scrapers.worldarchery.api import WorldArcheryApi

    with open_store() as store:
        return _run(WorldWitcher(WorldArcheryApi(), store), args)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_world_witcher_cli.py -v`
Expected: PASS, 6 tests.

- [ ] **Step 5: Run the whole suite, then commit**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: all pass.

```bash
git add world_witcher/__main__.py tests/test_world_witcher_cli.py
git commit -m "World Witcher's command line" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 8: Roll out and accept against live data

**Files:**
- Modify: `HANDOFF.md` (a new section directly before `## Where to go next`)

**Interfaces:**
- Consumes: everything above; `python -m database.migrate --cloud` (Task 1); `python -m data_singh --status` (existing).

The counts below are the 2026-09-14 issue. If World Archery has issued a newer list since, record the counts and ranks the run reports, and check them against the fetched list rather than these numbers.

- [ ] **Step 1: Run the whole suite**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: all pass.

- [ ] **Step 2: See what the cloud is missing**

Run: `.venv/Scripts/python.exe -m database.migrate --cloud --status`
Expected: `22 applied, 1 pending`, with `[PENDING] 0023_world_rankings.sql`, and nothing applied.

- [ ] **Step 3: Apply 0023 to the cloud**

Run: `.venv/Scripts/python.exe -m database.migrate --cloud`
Expected: `applying 0023_world_rankings.sql ... ok (N ms)`, `MIGRATIONS: SUCCESS`.

Run: `.venv/Scripts/python.exe -m database.migrate --cloud --status`
Expected: `23 applied, 0 pending`.

- [ ] **Step 4: Status, then a dry run**

Run: `.venv/Scripts/python.exe -m world_witcher --status`
Expected: four lines, stored `-` with 0 entries, published `2026-09-14` (or newer), each marked `<- newer issue available`.

Run: `.venv/Scripts/python.exe -m world_witcher --dry-run`
Expected: four lists `new` — Recurve Men 1,352, Recurve Women 884, Compound Men 1,211, Compound Women 674 — then `Dry run: nothing stored, nothing mirrored.` and `STATUS: SUCCESS`.

Run: `.venv/Scripts/python.exe -c "from database.connection import fetch_all; print(fetch_all('select count(*) as n from wa_world_ranking_history'))"`
Expected: `[{'n': 0}]`.

- [ ] **Step 5: The real run**

Run: `.venv/Scripts/python.exe -m world_witcher`
Expected: four lists `new` with the counts above, Data Singh's output, `Mirrored to the cloud.`, `STATUS: SUCCESS`.

- [ ] **Step 6: The repeat run**

Run: `.venv/Scripts/python.exe -m world_witcher`
Expected: all four `unchanged`, `Nothing changed; nothing to mirror.`, `STATUS: SUCCESS`.

- [ ] **Step 7: Check the stored data**

Run:

```bash
.venv/Scripts/python.exe -c "
from database.connection import fetch_all
print(fetch_all('select category, issued_on, count(*) as n from wa_world_rankings group by 1, 2 order by 1'))
print(fetch_all(\"select category, rank, points, name, noc, aai_id from wa_world_rankings where wa_athlete_id = '22125'\"))
print(fetch_all('select count(*) as n from wa_world_rankings where aai_id is not null'))
"
```

Expected:
- four rows, all `2026-09-14`: CM 1211, CW 674, RM 1352, RW 884 (4,121 in total);
- Dhiraj: `RM`, rank `4`, points `261.75`, `Dhiraj Bommadevara`, `IND`, and a non-null `aai_id`;
- a non-zero count of ranked archers linked to the Indian roster (23 in RM alone).

- [ ] **Step 8: Check the cloud**

Run: `.venv/Scripts/python.exe -m data_singh --status`
Expected: `wa_world_ranking_history  4,121 local  4,121 cloud  [checksum] in step`, and `0 of 30 table(s) differ.`

- [ ] **Step 9: Record the agent in HANDOFF.md**

Directly before the line `## Where to go next` in `HANDOFF.md`, insert:

```markdown
## World Witcher — world rankings, on demand

`python -m world_witcher` fetches World Archery's four senior individual world
ranking lists (RM, RW, CM, CW; no para, youth or team lists) and stores every
issue in `wa_world_ranking_history`. `wa_world_rankings` is the view of each
list's newest issue, with the Indian roster link where there is one. `--status`
compares stored and published issues; `--dry-run` writes nothing;
`--local-only` skips the mirror.

- A list is stored whole or not at all, and is refused — not stored — when its
  entries disagree with it, repeat an archer, or number fewer than half of the
  newest stored issue. A refused list leaves its previous issue in the view.
- Ranked archers with no harvested results are **not** added to `wa_athletes`.
- Migration `0023` was applied to Neon with `python -m database.migrate
  --cloud`, which applies additive migrations and refuses destructive ones.
- Past 100,000 history rows, Data Singh compares the table by count alone, so a
  correction to an already-stored issue may need `python -m data_singh --all`;
  World Witcher says so when it happens.
- Design and plan: `docs/superpowers/specs/2026-09-16-world-witcher-design.md`,
  `docs/superpowers/plans/2026-09-16-world-witcher.md`.
```

- [ ] **Step 10: Commit**

```bash
git add HANDOFF.md
git commit -m "World Witcher is live: the 2026-09-14 rankings stored and mirrored" -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```
