# VBF Archery Webapp, Plan 1 of 5: Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On the operator's machine, a VBF staff member signs in with an emailed code (printed to the terminal in dev) and opens any Indian archer's page: header, Final Points rating, headline numbers under the competition-type filter, score history against world lines, arrow averages on a target face, and every result, in both themes.

**Architecture:** `webapp_publisher/` (Python) builds one JSON document per archer plus a search index, reusing `analysis.pipeline.PerformancePipeline` for the rating, and writes them to a local `webapp` schema in one transaction. `webapp/` holds a React + Vite + TypeScript app and two Netlify functions: `auth` (codes, sessions) and `data` (documents behind the session check). `netlify dev` runs the whole thing against local Postgres.

**Tech Stack:** Python 3.12, psycopg 3, pytest. Node 24, React 19, React Router 7, Vite, TypeScript 5, Vitest, `pg`, `d3-scale`, `d3-shape`, `@fontsource/*`, `netlify-cli`.

**Specs:** [Part 1: what the site shows](../specs/2026-09-23-vbf-archery-webapp-design.md) · [Part 2: how it is built](../specs/2026-09-23-vbf-archery-webapp-build-design.md) · [mockups](../specs/2026-09-23-vbf-archery-webapp-mockups.html). Read both specs before starting.

## Global Constraints

- **Every number is computed in Python.** The browser only chooses a pre-computed block or hides points outside the filter. It never averages, sums or ranks.
- **The rating is Final Points, read from `PerformancePipeline`'s own output**, fed exactly what `build_performance_analysis.py` feeds it. The rating maths is never written a second time.
- **Filter values:** exactly `all, national, nrt, trial, nationals, final_nrt, khelo, national_games, international, olympics, world_ch, world_cup, continental, other_intl`.
- **Rules:** scores under 400 are excluded from statistics. Single-distance rounds (`total` NULL) are listed but never counted. Byes, walkovers and shoot-off arrows never count. Win % needs 6 matches. The rating is ranked from 3 competitions and provisional below. A missing value shows "—", never 0.
- **Sign-in:**
  - the domain is exactly `vijayibharat.org`, lowercased and trimmed;
  - the code is 6 digits, lasts 10 minutes, and allows 5 attempts;
  - codes are limited to 1 a minute and 5 an hour per address, and kept for 7 days;
  - the cookie is `vbf_session`, `HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=2592000` (30 days, fixed);
  - there is no sign-out route;
  - codes and cookie values are never logged. The one exception is `MAIL_MODE=console`, which prints the code, works only under `netlify dev`, and is refused otherwise.
- **The site's database role is `webapp_site`.** It reads `webapp.*`, reads and writes `webapp_auth.*` (sessions: select and insert only), and has **no privilege on `public`**.
- **The site's migrations live in `db/webapp/`,** never in `db/migrations/`.
- **Themes:** `html[data-theme="night"]` is mockup A (Night Range) and `html[data-theme="light"]` is mockup B (Broadcast). The default follows `prefers-color-scheme`, the choice is stored in `localStorage` key `vbf-theme` inside try/catch, and the fonts are self-hosted through `@fontsource`.
- **Production headers** are written to `dist/_headers` at build time, with this exact CSP:
  `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'`.
- **English only.**
- **Python runs from the main checkout's venv.** In Git Bash, set this once per shell:
  `PY="/c/Users/ASUS-I71/PycharmProjects/Archery Result Analysis/.venv/Scripts/python.exe"`.
  All commands run from the worktree root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`.
- **Commit messages** follow this repo's voice: a plain sentence saying what changed and why, no `feat:` prefix, and ending with the trailer
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Roadmap: the five plans

| Plan | Delivers | Working software at the end |
| --- | --- | --- |
| **1. Foundation (this plan)** | Site migrations, publisher for archer documents and the search index, sign-in and data functions, app shell, sign-in page, home search, archer page (header, rating, headline numbers, score history, arrow target, results) | Sign in locally and open any archer, in both themes |
| 2. Live on Netlify | A `page/meta` document and the page footer "National results as of … · world results as of …" (Part 1, Freshness), the US East Neon project, `migrate --site`, `push`, `--status` against the site, `sessions`/`revoke`/`unblock`, Gmail authorisation and the consent-screen check, the Analyzer stage, `migrate_to_cloud.py --exclude-schema`, the Netlify site, environment variables, first deploy, README and HANDOFF | Staff sign in at `vbf-archery.netlify.app` |
| 3. Archer page complete and people pages | Trend, consistency, where they stand, qualification → finish, match play by round, abroad, pathway, talent index, bracket-only finishes; Home, Leaderboards (with the median gap-to-leader column), Compare, States, Squad, Talent ID | Every page built around archers |
| 4. Competitions and India vs the World | Competition and event pages (qualification table, bracket, podium, round robin, trial standings), "India at <event>" pages, world overview | Every results page |
| 5. Analytics and Method | The ten Analytics charts (10: leading score by competition, added 2026-09-25), the Method page, known-gap notes, palette validation against the dataviz skill | The whole of Part 1 |

Each later plan is written when the previous one is merged, so it can build on real code instead of guesses.

## File structure (this plan)

```
db/webapp/0001_webapp.sql              schema webapp: publish_runs, documents
db/webapp/0002_webapp_auth.sql         schema webapp_auth: login_codes, sessions, blocked, sign_ins
db/webapp/grants.sql                   privileges for webapp_site (idempotent)
webapp_publisher/__init__.py           package docstring
webapp_publisher/__main__.py           CLI: publish (default) | migrate | devenv
webapp_publisher/migrate.py            checksum-tracked runner for db/webapp/, role + grants
webapp_publisher/devenv.py             local webapp_site role and webapp/.env for netlify dev
webapp_publisher/categories.py         category keys (RM70 ...) and labels
webapp_publisher/filters.py            the 14 filter values and their mapping
webapp_publisher/names.py              display-name tidying
webapp_publisher/facts.py              Round / Match / RoundRobinMatch: SQL + pure builders
webapp_publisher/stats.py              headline numbers per filter value
webapp_publisher/rating.py             PerformancePipeline -> rating blocks
webapp_publisher/context.py            people, world ranks, world lines, VBF ids, as-of dates
webapp_publisher/documents/__init__.py
webapp_publisher/documents/archer.py   the archer document
webapp_publisher/documents/search.py   the search index
webapp_publisher/runner.py             build, guard, write, status
tests/test_webapp_migrate.py
tests/test_webapp_basics.py            categories, filters, names
tests/test_webapp_facts.py
tests/test_webapp_stats.py
tests/test_webapp_rating.py
tests/test_webapp_documents.py
tests/test_webapp_runner.py
webapp/package.json, tsconfig.json, vite.config.ts, vitest.config.ts, netlify.toml, index.html
webapp/public/theme-boot.js            sets data-theme before first paint
webapp/scripts/write-headers.mjs       writes dist/_headers after the build
webapp/netlify/lib/address.ts          address check
webapp/netlify/lib/codes.ts            code generation, hashing, limits
webapp/netlify/lib/cookie.ts           session cookie sign/read
webapp/netlify/lib/store.ts            AuthStore / DocStore interfaces
webapp/netlify/lib/pg-store.ts         Postgres implementations
webapp/netlify/lib/db.ts               the pg pool
webapp/netlify/lib/mail.ts             Gmail and console mailers
webapp/netlify/lib/auth.ts             request-code / verify / session handlers
webapp/netlify/lib/data.ts             the document handler
webapp/netlify/lib/http.ts             JSON responses
webapp/netlify/functions/auth.mts
webapp/netlify/functions/data.mts
webapp/tests/*.test.ts, webapp/tests/fake-store.ts
webapp/src/main.tsx, App.tsx, types.ts
webapp/src/lib/{api,session,theme,filters,format}.ts
webapp/src/styles/{tokens,app}.css
webapp/src/components/{AppBar,Brand,SearchBox,ThemeSwitch,FilterBar,StatTile,RatingBlock,ResultsTable}.tsx
webapp/src/charts/{ScoreHistory,ArrowTarget}.tsx
webapp/src/pages/{SignIn,Home,Archer,NotFound}.tsx
.claude/launch.json                    + "vbf-webapp" preview configuration
README.md                              + "Staff webapp" section
```

---

### Task 1: The site's schemas and their migration runner

**Files:**
- Create: `db/webapp/0001_webapp.sql`, `db/webapp/0002_webapp_auth.sql`, `db/webapp/grants.sql`
- Create: `webapp_publisher/__init__.py`, `webapp_publisher/migrate.py`
- Test: `tests/test_webapp_migrate.py`

**Interfaces:**
- Produces: `webapp_publisher.migrate.Migration(version: str, sql: str)` with `.checksum -> str`; `discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]`; `pending(migrations, applied: dict[str, str], *, additive_only: bool) -> list[Migration]`; `apply(url: str, *, additive_only: bool) -> list[str]`; `grant(url: str) -> None`; `ensure_role(url: str, password: str) -> bool`; `local_url() -> str`; `site_url() -> str`; `MigrationError`; `SITE_ROLE = "webapp_site"`.
- Tables: see the SQL below. Tasks 7, 10 and 11 depend on these exact column names.

- [ ] **Step 1: Write the failing tests**

`tests/test_webapp_migrate.py`:

```python
"""The site's migration runner: order, checksums, and the additive-only rule."""

from __future__ import annotations

import pytest

from database.migrate import destructive_statements
from webapp_publisher.migrate import Migration, MigrationError, discover, pending


def test_discover_orders_numbered_files_and_skips_grants(tmp_path):
    (tmp_path / "0002_b.sql").write_text("select 2;", encoding="utf-8")
    (tmp_path / "0001_a.sql").write_text("select 1;", encoding="utf-8")
    (tmp_path / "grants.sql").write_text("grant select on x to y;", encoding="utf-8")
    assert [m.version for m in discover(tmp_path)] == ["0001_a", "0002_b"]


def test_pending_skips_what_is_applied():
    a, b = Migration("0001_a", "select 1;"), Migration("0002_b", "select 2;")
    assert pending([a, b], {"0001_a": a.checksum}, additive_only=False) == [b]


def test_an_applied_migration_edited_on_disk_is_refused():
    a = Migration("0001_a", "select 1;")
    with pytest.raises(MigrationError, match="changed on disk"):
        pending([a], {"0001_a": "not-the-same"}, additive_only=False)


def test_the_site_target_refuses_a_destructive_migration():
    bad = Migration("0003_x", "drop table webapp.documents;")
    with pytest.raises(MigrationError, match="not additive"):
        pending([bad], {}, additive_only=True)
    assert pending([bad], {}, additive_only=False) == [bad]


def test_the_real_migrations_are_additive_and_numbered():
    found = discover()
    assert [m.version for m in found] == ["0001_webapp", "0002_webapp_auth"]
    assert all(not destructive_statements(m.sql) for m in found)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `"$PY" -m pytest tests/test_webapp_migrate.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'webapp_publisher'`

- [ ] **Step 3: Write the SQL**

`db/webapp/0001_webapp.sql`:

```sql
-- The site's page documents. webapp_publisher builds them; `push` copies the
-- latest publish, whole, to the site project. Outside db/migrations on purpose:
-- see docs/superpowers/specs/2026-09-23-vbf-archery-webapp-build-design.md.
create schema if not exists webapp;

create table webapp.publish_runs (
    run_id          bigserial primary key,
    started_at      timestamptz not null default now(),
    finished_at     timestamptz,
    national_as_of  timestamptz,   -- max(source_documents.extracted_at), never loaded_at
    world_as_of     date,          -- newest world competition in the archive
    documents       integer,
    bytes           bigint,
    notes           jsonb
);

create table webapp.documents (
    kind    text   not null,
    key     text   not null,
    filter  text   not null default 'all',
    doc     jsonb  not null,
    run_id  bigint not null references webapp.publish_runs (run_id),
    primary key (kind, key, filter)
);
```

`db/webapp/0002_webapp_auth.sql`:

```sql
-- Sign-in: emailed codes, 30-day sessions, per-person blocks, and the log.
create schema if not exists webapp_auth;

create table webapp_auth.login_codes (
    code_id    bigserial   primary key,
    email      text        not null,
    code_hash  text        not null,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    attempts   smallint    not null default 0,
    used_at    timestamptz,
    voided_at  timestamptz,
    ip         inet
);
create index login_codes_email_created on webapp_auth.login_codes (email, created_at desc);

create table webapp_auth.sessions (
    session_id uuid        primary key default gen_random_uuid(),
    email      text        not null,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    revoked_at timestamptz
);
create index sessions_email on webapp_auth.sessions (email);

create table webapp_auth.blocked (
    email      text        primary key,
    blocked_at timestamptz not null default now(),
    reason     text
);

create table webapp_auth.sign_ins (
    sign_in_id bigserial   primary key,
    email      text        not null,
    at         timestamptz not null default now(),
    outcome    text        not null check (outcome in (
                   'code_sent', 'signed_in', 'wrong_code', 'expired', 'locked',
                   'refused_domain', 'blocked', 'rate_limited', 'send_failed')),
    ip         inet,
    user_agent text
);
```

`db/webapp/grants.sql`:

```sql
-- What the website's own role may do. Idempotent; applied after the role exists.
-- Sessions are select + insert only, so the site can never un-revoke one.
grant usage on schema webapp, webapp_auth to webapp_site;
grant select on webapp.documents, webapp.publish_runs to webapp_site;
grant select, insert, update, delete on webapp_auth.login_codes to webapp_site;
grant select, insert on webapp_auth.sessions to webapp_site;
grant insert on webapp_auth.sign_ins to webapp_site;
grant select on webapp_auth.blocked to webapp_site;
grant usage on sequence webapp_auth.login_codes_code_id_seq,
                         webapp_auth.sign_ins_sign_in_id_seq to webapp_site;
```

- [ ] **Step 4: Write the runner**

`webapp_publisher/__init__.py`:

```python
"""The staff webapp's publisher: every number the site shows is computed here.

The site itself only displays and filters. See
docs/superpowers/specs/2026-09-23-vbf-archery-webapp-build-design.md.
"""
```

`webapp_publisher/migrate.py`:

```python
"""Migrations for the site's own schemas, applied locally or to the site project.

They live in ``db/webapp/``, outside the archive's numbered chain. Inside it,
``database.migrate --cloud`` would create them in the Singapore archive mirror,
and Data Singh's refusal to copy while the cloud "misses a migration" would come
to depend on them.

    python -m webapp_publisher migrate            the local database
    python -m webapp_publisher migrate --site     the site project (SITE_DATABASE_URL)
    python -m webapp_publisher migrate --grants   also grant webapp_site its privileges

Applied migrations are recorded with a checksum in ``webapp.schema_migrations``.
One whose file changed since is refused, never re-run. The site target also
refuses any destructive statement, as ``database.migrate --cloud`` does.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

from database.migrate import destructive_statements
from database.settings import DatabaseSettings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = PROJECT_ROOT / "db" / "webapp"
GRANTS_FILE = MIGRATIONS_DIR / "grants.sql"
SITE_ROLE = "webapp_site"

#: Created before anything is applied, so the record exists on a fresh database.
BOOTSTRAP = """
create schema if not exists webapp;
create table if not exists webapp.schema_migrations (
    version    text primary key,
    checksum   text not null,
    applied_at timestamptz not null default now()
);
"""


class MigrationError(RuntimeError):
    """A migration that must not be applied, said plainly."""


@dataclass(frozen=True, slots=True)
class Migration:
    version: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Every ``NNNN_name.sql`` in order. ``grants.sql`` is not a migration."""
    return [Migration(path.stem, path.read_text(encoding="utf-8"))
            for path in sorted(directory.glob("[0-9][0-9][0-9][0-9]_*.sql"))]


def pending(migrations: list[Migration], applied: dict[str, str], *,
            additive_only: bool) -> list[Migration]:
    """What is left to apply, refusing an edited or (on the site) destructive one."""
    changed = [m.version for m in migrations
               if m.version in applied and applied[m.version] != m.checksum]
    if changed:
        raise MigrationError(
            "Already applied, but changed on disk since: " + ", ".join(changed)
            + ". Write a new migration instead of editing an applied one.")
    todo = [m for m in migrations if m.version not in applied]
    if additive_only:
        for migration in todo:
            bad = destructive_statements(migration.sql)
            if bad:
                raise MigrationError(
                    f"{migration.version} is not additive, so it is not applied "
                    f"to the site project: {bad[0]!r}")
    return todo


def local_url() -> str:
    return DatabaseSettings.load().database_url


def site_url() -> str:
    url = os.environ.get("SITE_DATABASE_URL", "").strip()
    if not url:
        raise MigrationError(
            "SITE_DATABASE_URL is not set in .env. The site project's owner "
            "connection string belongs there, never in chat or in git.")
    return url


def apply(url: str, *, additive_only: bool) -> list[str]:
    """Apply what is pending in one transaction; return the versions applied."""
    migrations = discover()
    with psycopg.connect(url) as conn:
        conn.execute(BOOTSTRAP)
        applied = {version: checksum for version, checksum in
                   conn.execute("select version, checksum from webapp.schema_migrations")}
        todo = pending(migrations, applied, additive_only=additive_only)
        for migration in todo:
            conn.execute(migration.sql)
            conn.execute(
                "insert into webapp.schema_migrations (version, checksum) values (%s, %s)",
                (migration.version, migration.checksum))
    return [m.version for m in todo]


def _role_exists(conn: psycopg.Connection) -> bool:
    return conn.execute("select 1 from pg_roles where rolname = %s",
                        (SITE_ROLE,)).fetchone() is not None


def ensure_role(url: str, password: str) -> bool:
    """Create webapp_site with *password*, or reset its password. True if created."""
    with psycopg.connect(url) as conn:
        verb = "alter" if _role_exists(conn) else "create"
        conn.execute(sql.SQL("{} role {} with login password {}").format(
            sql.SQL(verb), sql.Identifier(SITE_ROLE), sql.Literal(password)))
        return verb == "create"


def grant(url: str) -> None:
    """Apply grants.sql. The role must exist: locally via devenv, on the site via the console."""
    with psycopg.connect(url) as conn:
        if not _role_exists(conn):
            raise MigrationError(
                f"Role {SITE_ROLE} does not exist yet. Locally, run "
                f"`python -m webapp_publisher devenv`; on the site project, "
                f"create it in the Neon console first.")
        conn.execute(GRANTS_FILE.read_text(encoding="utf-8"))
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `"$PY" -m pytest tests/test_webapp_migrate.py -q`
Expected: `5 passed`

- [ ] **Step 6: Apply locally and look**

Run:

```bash
"$PY" -c "from webapp_publisher.migrate import apply, local_url; print(apply(local_url(), additive_only=False))"
"$PY" -c "from database.connection import fetch_all; print(fetch_all(\"select table_schema, table_name from information_schema.tables where table_schema in ('webapp','webapp_auth') order by 1,2\"))"
```

Expected: first `['0001_webapp', '0002_webapp_auth']`, then seven rows: `webapp.documents`, `webapp.publish_runs`, `webapp.schema_migrations`, and the four `webapp_auth` tables. A second run of the first command prints `[]`.

- [ ] **Step 7: Commit**

```bash
git add db/webapp webapp_publisher/__init__.py webapp_publisher/migrate.py tests/test_webapp_migrate.py
git commit -m "The site's schemas, kept outside the archive's migration chain" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Category keys, the filter, and display names

**Files:**
- Create: `webapp_publisher/categories.py`, `webapp_publisher/filters.py`, `webapp_publisher/names.py`
- Test: `tests/test_webapp_basics.py`

**Interfaces:**
- Produces: `category_key(bow_style, gender, distance_m) -> str | None` (e.g. `"RM70"`); `category_label(key) -> str` (`"Recurve Men · 70 m"`); `DEFAULT_BENCHMARK: dict[str, str]`; `FILTERS: tuple[str, ...]`; `national_tags(competition_type) -> tuple[str, ...]`; `international_tags(level) -> tuple[str, ...]`; `present(tag_sets) -> list[str]`; `tidy_name(raw) -> str`.

- [ ] **Step 1: Write the failing tests**

`tests/test_webapp_basics.py`:

```python
"""Category keys, the competition-type filter, and display names."""

from __future__ import annotations

from webapp_publisher.categories import DEFAULT_BENCHMARK, category_key, category_label
from webapp_publisher.filters import (FILTERS, international_tags, national_tags,
                                      present)
from webapp_publisher.names import tidy_name


def test_category_keys():
    assert category_key("Recurve", "Male", 70) == "RM70"
    assert category_key("Recurve", "Female", 60) == "RW60"
    assert category_key("Compound", "Women", "50") == "CW50"
    assert category_key("Barebow", "Male", 50) is None
    assert category_key("Recurve", "", 70) is None
    assert category_key("Recurve", "Male", None) is None


def test_category_labels_and_default_benchmarks():
    assert category_label("RM70") == "Recurve Men · 70 m"
    assert category_label("CW50") == "Compound Women · 50 m"
    assert DEFAULT_BENCHMARK["RW60"] == "RU18W"


def test_the_fourteen_filter_values_in_order():
    assert FILTERS == ("all", "national", "nrt", "trial", "nationals", "final_nrt",
                       "khelo", "national_games", "international", "olympics",
                       "world_ch", "world_cup", "continental", "other_intl")


def test_every_national_type_maps():
    for ctype, tag in [("NRT", "nrt"), ("Selection Trial", "trial"),
                       ("National Championship", "nationals"), ("Final NRT", "final_nrt"),
                       ("Final Women NRT", "final_nrt"), ("Khelo India Games", "khelo"),
                       ("National Games", "national_games")]:
        assert national_tags(ctype) == ("all", "national", tag)
    assert national_tags("Something New") == ("all", "national")


def test_every_world_level_maps():
    for level, tag in [("Olympic Games", "olympics"), ("World Championships", "world_ch"),
                       ("World Cup", "world_cup"), ("Continental Championships", "continental"),
                       ("Multisport Continental Event", "continental"),
                       ("International Event Circuits", "other_intl"),
                       ("Other International Event", "other_intl"),
                       ("Multisport World Event", "other_intl")]:
        assert international_tags(level) == ("all", "international", tag)


def test_present_keeps_filter_order():
    assert present([("all", "international", "world_cup"), ("all", "national", "nrt")]) == [
        "all", "national", "nrt", "international", "world_cup"]
    assert present([]) == []


def test_display_names_are_tidied():
    assert tidy_name("BOMMADEVARA DHIRAJ") == "Bommadevara Dhiraj"
    assert tidy_name("OJAS  PRAVIN DEOTALE") == "Ojas Pravin Deotale"
    assert tidy_name("Neeraj chauhan") == "Neeraj Chauhan"
    assert tidy_name("anna-maria k.") == "Anna-Maria K."
    assert tidy_name(None) == ""
```

- [ ] **Step 2: Run to verify they fail**

Run: `"$PY" -m pytest tests/test_webapp_basics.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'webapp_publisher.categories'`

- [ ] **Step 3: Write the three modules**

`webapp_publisher/categories.py`:

```python
"""Category keys: bow x gender x distance, the only unit scores are compared in."""

from __future__ import annotations

_BOWS = {"recurve": "R", "compound": "C"}

#: The benchmark category whose world lines a key falls back to when the
#: archer has no rating (the rating's own benchmark label wins otherwise).
DEFAULT_BENCHMARK: dict[str, str] = {
    "RM70": "RM", "RW70": "RW", "RM60": "RU18M", "RW60": "RU18W", "CM50": "CM", "CW50": "CW",
}


def _gender_code(gender: str | None) -> str | None:
    text = (gender or "").strip().casefold()
    if text.startswith("m"):
        return "M"
    if text.startswith("f") or text.startswith("w"):
        return "W"
    return None


def category_key(bow_style: str | None, gender: str | None, distance_m) -> str | None:
    """``("Recurve", "Male", 70)`` -> ``"RM70"``; None when any part is unknown."""
    bow = _BOWS.get((bow_style or "").strip().casefold())
    sex = _gender_code(gender)
    try:
        distance = int(distance_m)
    except (TypeError, ValueError):
        return None
    if bow is None or sex is None or distance <= 0:
        return None
    return f"{bow}{sex}{distance}"


def category_label(key: str) -> str:
    bow = "Recurve" if key[0] == "R" else "Compound"
    sex = "Men" if key[1] == "M" else "Women"
    return f"{bow} {sex} · {key[2:]} m"
```

`webapp_publisher/filters.py`:

```python
"""The competition-type filter: 14 values, and which results each one covers.

Single-select. Every result carries the tuple of values it belongs to, so a
statistic for a value is just the statistic over results carrying it.
"""

from __future__ import annotations

from typing import Iterable

FILTERS: tuple[str, ...] = (
    "all", "national", "nrt", "trial", "nationals", "final_nrt", "khelo",
    "national_games", "international", "olympics", "world_ch", "world_cup",
    "continental", "other_intl",
)

#: competitions.competition_type -> filter value.
NATIONAL_TYPES: dict[str, str] = {
    "NRT": "nrt",
    "Selection Trial": "trial",
    "National Championship": "nationals",
    "Final NRT": "final_nrt",
    "Final Women NRT": "final_nrt",
    "Khelo India Games": "khelo",
    "National Games": "national_games",
}

#: wa_competitions.level -> filter value.
INTERNATIONAL_LEVELS: dict[str, str] = {
    "Olympic Games": "olympics",
    "World Championships": "world_ch",
    "World Cup": "world_cup",
    "Continental Championships": "continental",
    "Multisport Continental Event": "continental",
    "International Event Circuits": "other_intl",
    "Other International Event": "other_intl",
    "Multisport World Event": "other_intl",
}


def national_tags(competition_type: str | None) -> tuple[str, ...]:
    specific = NATIONAL_TYPES.get((competition_type or "").strip())
    return ("all", "national") + ((specific,) if specific else ())


def international_tags(level: str | None) -> tuple[str, ...]:
    specific = INTERNATIONAL_LEVELS.get((level or "").strip())
    return ("all", "international") + ((specific,) if specific else ())


def present(tag_sets: Iterable[Iterable[str]]) -> list[str]:
    """The filter values that occur in any of *tag_sets*, in FILTERS order."""
    seen = {tag for tags in tag_sets for tag in tags}
    return [value for value in FILTERS if value in seen]
```

`webapp_publisher/names.py`:

```python
"""How a name is shown on the site. The archive's own spelling never changes."""

from __future__ import annotations


def _word(word: str) -> str:
    return "-".join(part[:1].upper() + part[1:].lower() for part in word.split("-"))


def tidy_name(raw: str | None) -> str:
    """Title case with single spaces: 'BOMMADEVARA  DHIRAJ' -> 'Bommadevara Dhiraj'."""
    return " ".join(_word(word) for word in (raw or "").split())
```

- [ ] **Step 4: Run to verify they pass**

Run: `"$PY" -m pytest tests/test_webapp_basics.py -q`
Expected: `7 passed`

- [ ] **Step 5: Commit**

```bash
git add webapp_publisher/categories.py webapp_publisher/filters.py webapp_publisher/names.py tests/test_webapp_basics.py
git commit -m "Category keys, the fourteen filter values, and tidy display names" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Facts: every round, match and round-robin match, tagged

**Files:**
- Create: `webapp_publisher/facts.py`
- Test: `tests/test_webapp_facts.py`

**Interfaces:**
- Consumes: `category_key`, `national_tags`, `international_tags` (Task 2).
- Produces (Tasks 4, 6, 7 rely on these exact names):
  - `Round` (frozen dataclass): `aai_id, archive, event_id, competition_id, competition, day, category, filters, score, rounds, rank, rank_calculated=False, finish=None, medal=None, source=None, page=None, single_distance=False, first_distance=None, below_floor=False`, with the property `counts -> bool`.
  - `Match`: `aai_id, archive, competition_id, day, category, filters, round, won, shoot_off, walkover, points, arrows`.
  - `RoundRobinMatch`: `aai_id, competition_id, day, category, filters, won, score, arrows`.
  - `Facts(rounds, matches, round_robin, medals)`, with `.archers() -> set[str]`. `medals` is `dict[str, dict[str, int]]`, national medals by AAI id.
  - The pure builders: `national_placings`, `international_placings`, `build_national_rounds`, `build_international_rounds`, `build_national_matches`, `build_international_matches`, `build_round_robin`, `medal_counts`.
  - `load_facts() -> Facts`, and the constants `FLOOR = 400`, `COMPOUND_MATCH_ARROWS = 15`.

- [ ] **Step 1: Write the failing tests**

`tests/test_webapp_facts.py`:

```python
"""The rules that decide which results count, tested without a database."""

from __future__ import annotations

from datetime import date

from webapp_publisher.facts import (FLOOR, build_international_matches,
                                    build_international_rounds, build_national_matches,
                                    build_national_rounds, build_round_robin,
                                    medal_counts, national_placings)

DAY = date(2026, 5, 15)


def nat_row(total, round_no=1, *, distances=2, score_1=None, final_rank=None, printed_rank=None,
            ctype="Selection Trial", event_id=9):
    return {"aai_id": "AAI-1", "competition_id": 4, "competition": "Trial", "day": DAY,
            "ctype": ctype, "event_id": event_id, "bow_style": "Recurve", "gender": "Male",
            "age_level": "Senior", "distance_m": 70, "round_no": round_no, "total": total,
            "score_1": score_1, "distances_recorded": distances, "final_rank": final_rank,
            "printed_rank": printed_rank, "source": "trial.pdf"}


def test_a_trial_averages_its_full_rounds_and_has_no_single_rank():
    rows = [nat_row(682, 1, final_rank=1), nat_row(678, 2, final_rank=2), nat_row(686, 3, final_rank=1)]
    [r] = build_national_rounds(rows, {})
    assert r.score == 682.0 and r.rounds == 3 and r.rank is None
    assert r.category == "RM70" and r.filters == ("all", "national", "trial")
    assert r.competition_id == "n:4" and r.event_id == "n:9" and r.counts


def test_a_round_below_the_floor_is_left_out_of_the_average():
    [r] = build_national_rounds([nat_row(680, 1, final_rank=3), nat_row(FLOOR - 1, 2)], {})
    assert r.score == 680.0 and r.rounds == 1 and r.rank == 3 and r.counts


def test_only_below_floor_rounds_are_listed_but_never_counted():
    [r] = build_national_rounds([nat_row(350)], {})
    assert r.below_floor and not r.counts and r.score == 350.0


def test_a_single_distance_round_has_no_score():
    [r] = build_national_rounds([nat_row(None, distances=1, score_1=331, ctype="NRT")], {})
    assert r.single_distance and r.first_distance == 331 and r.score is None and not r.counts


def test_a_calculated_rank_is_marked():
    [printed] = build_national_rounds([nat_row(680, final_rank=4, printed_rank=4, ctype="NRT")], {})
    [calculated] = build_national_rounds([nat_row(680, final_rank=4, printed_rank=None, ctype="NRT")], {})
    assert not printed.rank_calculated and calculated.rank_calculated


def test_placings_take_the_best_position_and_the_best_medal():
    rows = [{"aai_id": "AAI-1", "event_id": 9, "position": 3, "medal": "Bronze", "page": 40, "source": "a.pdf"},
            {"aai_id": "AAI-1", "event_id": 9, "position": 1, "medal": None, "page": 41, "source": "a.pdf"}]
    placings = national_placings(rows)
    assert placings[("AAI-1", 9)] == (1, "Bronze", 41, "a.pdf")
    [r] = build_national_rounds([nat_row(680, ctype="NRT")], placings)
    assert (r.finish, r.medal, r.page) == (1, "Bronze", 41)


def test_medal_counts_are_national_placings():
    rows = [{"aai_id": "AAI-1", "event_id": 1, "position": 1, "medal": "Gold"},
            {"aai_id": "AAI-1", "event_id": 2, "position": 2, "medal": "Silver"},
            {"aai_id": "AAI-1", "event_id": 3, "position": 1, "medal": "Gold"}]
    assert medal_counts(rows)["AAI-1"] == {"gold": 2, "silver": 1, "bronze": 0}


def test_international_rounds_carry_the_world_level():
    row = {"aai_id": "AAI-1", "competition_id": 14535, "competition": "Madrid WC", "day": DAY,
           "level": "World Cup", "event_id": 3, "bow_style": "Recurve", "gender": "Male",
           "age_level": "Senior", "distance_m": 70, "total": 691, "score_1": 345,
           "distances_recorded": 2, "rank": 2}
    [r] = build_international_rounds([row], {("AAI-1", 3): (5, None)})
    assert r.archive == "international" and r.filters == ("all", "international", "world_cup")
    assert r.score == 691.0 and r.rank == 2 and r.finish == 5 and r.competition_id == "w:14535"


def match_row(bow, score_for, score_against, won=True):
    return {"aai_id": "AAI-1", "competition_id": 4, "day": DAY, "ctype": "NRT",
            "bow_style": bow, "gender": "Male", "distance_m": 70 if bow == "Recurve" else 50,
            "round": "1/8", "score_for": score_for, "score_against": score_against,
            "went_to_shoot_off": False, "won": won}


def test_national_compound_matches_give_arrow_points_and_spot_walkovers():
    [played] = build_national_matches([match_row("Compound", 147, 144)])
    assert played.points == 147.0 and played.arrows == 15 and not played.walkover
    [walkover] = build_national_matches([match_row("Compound", 150, 0)])
    assert walkover.walkover and walkover.points is None


def test_national_recurve_matches_have_set_points_only():
    [m] = build_national_matches([match_row("Recurve", 6, 4)])
    assert m.points is None and m.arrows is None and not m.walkover and m.category == "RM70"


def test_international_matches_use_the_arrow_table():
    base = {"aai_id": "AAI-1", "match_id": 1, "competition_id": 7, "day": DAY, "level": "World Cup",
            "bow_style": "Recurve", "gender": "Male", "distance_m": 70, "round": "1/16",
            "won": True, "went_to_shoot_off": False}
    [with_arrows] = build_international_matches([{**base, "points": 140, "arrows": 15}])
    [without] = build_international_matches([{**base, "points": None, "arrows": None}])
    assert (with_arrows.points, with_arrows.arrows) == (140.0, 15)
    assert (without.points, without.arrows) == (None, None)


def test_round_robin_rows():
    [r] = build_round_robin([{"aai_id": "AAI-1", "competition_id": 6, "day": DAY,
                               "ctype": "Selection Trial", "bow_style": "Recurve", "gender": "Male",
                               "distance_m": 70, "score": 144, "arrows": 15, "won": True}])
    assert (r.score, r.arrows, r.won, r.category) == (144, 15, True, "RM70")
    assert r.filters == ("all", "national", "trial")
```

- [ ] **Step 2: Run to verify they fail**

Run: `"$PY" -m pytest tests/test_webapp_facts.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'webapp_publisher.facts'`

- [ ] **Step 3: Write `webapp_publisher/facts.py`**

These queries were run against the local archive on 2026-09-23 and returned 16,211 national rounds, 1,086 international rounds, 16,386 national match rows, 2,867 international match rows and 6,448 round-robin rows, each in under 0.3 s.

```python
"""Every result an archer has, read once and tagged for the filter.

Three kinds of fact feed an archer's page: a Round (one event's qualification,
rounds 1-3 averaged), a Match (one elimination match) and a RoundRobinMatch.
Each carries its category key and the filter values it belongs to, so nothing
downstream re-derives either.

The SQL lives here and nowhere else. The builders below it are pure, so the
rules - the 400 floor, single-distance rounds, walkovers, set-point matches -
are tested without a database.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from statistics import fmean
from typing import Iterable

from database.connection import fetch_all
from webapp_publisher.categories import category_key
from webapp_publisher.filters import international_tags, national_tags

#: Below this a 720 is a retirement, not a performance.
FLOOR = 400
#: A national compound match is five ends of three arrows.
COMPOUND_MATCH_ARROWS = 15
_MEDAL_ORDER = {"Gold": 0, "Silver": 1, "Bronze": 2}

#: (finish, medal, page, source)
Placing = tuple[int | None, str | None, int | None, str | None]


@dataclass(frozen=True, slots=True)
class Round:
    aai_id: str
    archive: str                 # "national" | "international"
    event_id: str                # "n:29" | "w:3"
    competition_id: str          # "n:4" | "w:14535"
    competition: str
    day: date
    category: str
    filters: tuple[str, ...]
    score: float | None          # mean of the full rounds counted; None when none was shot in full
    rounds: int                  # full rounds at or above the floor inside the score
    rank: int | None             # the event's rank, only when exactly one round was counted
    rank_calculated: bool = False
    finish: int | None = None
    medal: str | None = None
    source: str | None = None
    page: int | None = None
    single_distance: bool = False
    first_distance: int | None = None
    below_floor: bool = False

    @property
    def counts(self) -> bool:
        """True when this result may enter a statistic."""
        return self.score is not None and not self.below_floor and not self.single_distance


@dataclass(frozen=True, slots=True)
class Match:
    aai_id: str
    archive: str
    competition_id: str
    day: date
    category: str
    filters: tuple[str, ...]
    round: str
    won: bool
    shoot_off: bool
    walkover: bool
    points: float | None         # arrow points toward the arrow average; None when the source has none
    arrows: int | None


@dataclass(frozen=True, slots=True)
class RoundRobinMatch:
    aai_id: str
    competition_id: str
    day: date
    category: str
    filters: tuple[str, ...]
    won: bool | None
    score: int | None
    arrows: int | None


@dataclass(slots=True)
class Facts:
    rounds: list[Round]
    matches: list[Match]
    round_robin: list[RoundRobinMatch]
    medals: dict[str, dict[str, int]]

    def archers(self) -> set[str]:
        return ({r.aai_id for r in self.rounds} | {m.aai_id for m in self.matches}
                | {x.aai_id for x in self.round_robin})


# -- SQL ---------------------------------------------------------------------

NATIONAL_ROUNDS_SQL = """
    select a.aai_id, c.competition_id, c.name as competition, c.comp_date as day,
           c.competition_type as ctype, e.event_id, e.bow_style, e.gender, e.age_level,
           e.distance_m, q.round_no, q.total, q.score_1, q.distances_recorded,
           q.final_rank, q.printed_rank, sd.filename as source
    from qualification_results q
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a using (athlete_id)
    left join source_documents sd on sd.source_document_id = q.source_document_id
    where c.scope = 'national' and a.aai_id is not null
"""

INTERNATIONAL_ROUNDS_SQL = """
    select w.aai_id, c.wa_competition_id as competition_id, c.name as competition,
           c.start_date as day, c.level, e.wa_event_id as event_id, e.bow_style, e.gender,
           e.age_level, e.distance_m, q.total, q.score_1, q.distances_recorded, q.rank
    from wa_qualification q
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w using (wa_athlete_id)
    where w.aai_id is not null
"""

NATIONAL_MATCHES_SQL = """
    select a.aai_id, c.competition_id, c.comp_date as day, c.competition_type as ctype,
           e.bow_style, e.gender, e.distance_m, m.round,
           case when m.athlete1_id = a.athlete_id then m.score_1 else m.score_2 end as score_for,
           case when m.athlete1_id = a.athlete_id then m.score_2 else m.score_1 end as score_against,
           m.went_to_shoot_off, (m.winner_athlete_id = a.athlete_id) as won
    from elimination_matches m
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a on a.athlete_id in (m.athlete1_id, m.athlete2_id)
    where m.athlete1_id is not null and m.athlete2_id is not null
      and m.winner_athlete_id is not null and a.aai_id is not null
"""

INTERNATIONAL_MATCHES_SQL = """
    with arrows as (
        select wa_match_id, wa_athlete_id, sum(arrow_value) as points, count(*) as arrows
        from wa_match_arrows
        where not is_shoot_off
        group by 1, 2
    )
    select w.aai_id, m.wa_match_id as match_id, c.wa_competition_id as competition_id,
           c.start_date as day, c.level, e.bow_style, e.gender, e.distance_m, m.round,
           (m.winner = w.wa_athlete_id) as won, m.went_to_shoot_off,
           ar.points, ar.arrows
    from wa_elimination_matches m
    join wa_events e using (wa_event_id)
    join wa_competitions c using (wa_competition_id)
    join wa_athletes w on w.wa_athlete_id in (m.athlete_1, m.athlete_2)
    left join arrows ar on ar.wa_match_id = m.wa_match_id and ar.wa_athlete_id = w.wa_athlete_id
    where w.aai_id is not null and not coalesce(m.is_bye, false)
      and m.irm_1 is null and m.irm_2 is null and m.winner is not null
"""

ROUND_ROBIN_SQL = """
    select a.aai_id, c.competition_id, c.comp_date as day, c.competition_type as ctype,
           e.bow_style, e.gender, e.distance_m, r.score, r.arrows, r.won
    from round_robin_matches r
    join events e using (event_id)
    join competitions c using (competition_id)
    join athletes a using (athlete_id)
    where a.aai_id is not null
"""

NATIONAL_PLACINGS_SQL = """
    select a.aai_id, f.event_id, f.position, f.medal, f.page, sd.filename as source
    from final_ranks f
    join athletes a using (athlete_id)
    left join source_documents sd on sd.source_document_id = f.source_document_id
    where a.aai_id is not null
"""

INTERNATIONAL_PLACINGS_SQL = """
    select w.aai_id, f.wa_event_id as event_id, f.position, f.medal
    from wa_final_ranks f
    join wa_athletes w using (wa_athlete_id)
    where w.aai_id is not null
"""


# -- placings ----------------------------------------------------------------

def _better_medal(current: str | None, new: str | None) -> str | None:
    if not new:
        return current
    if current is None or _MEDAL_ORDER.get(new, 9) < _MEDAL_ORDER.get(current, 9):
        return new
    return current


def national_placings(rows: Iterable[dict]) -> dict[tuple[str, int], Placing]:
    """(aai_id, event_id) -> best position, best medal, and that position's page and source."""
    out: dict[tuple[str, int], Placing] = {}
    for row in rows:
        key = (row["aai_id"], row["event_id"])
        finish, medal, page, source = out.get(key, (None, None, None, None))
        position = row["position"]
        if position is not None and (finish is None or position < finish):
            finish, page, source = position, row.get("page"), row.get("source")
        out[key] = (finish, _better_medal(medal, row.get("medal")), page, source)
    return out


def international_placings(rows: Iterable[dict]) -> dict[tuple[str, int], tuple[int | None, str | None]]:
    out: dict[tuple[str, int], tuple[int | None, str | None]] = {}
    for row in rows:
        key = (row["aai_id"], row["event_id"])
        finish, medal = out.get(key, (None, None))
        position = row["position"]
        if position is not None and (finish is None or position < finish):
            finish = position
        out[key] = (finish, _better_medal(medal, row.get("medal")))
    return out


def medal_counts(rows: Iterable[dict]) -> dict[str, dict[str, int]]:
    """National medals per archer, one per event (the best medal in it)."""
    best: dict[tuple[str, int], str] = {}
    for row in rows:
        if row.get("medal"):
            key = (row["aai_id"], row["event_id"])
            best[key] = _better_medal(best.get(key), row["medal"])
    out: dict[str, dict[str, int]] = defaultdict(lambda: {"gold": 0, "silver": 0, "bronze": 0})
    for (aai_id, _event), medal in best.items():
        out[aai_id][medal.lower()] += 1
    return dict(out)


# -- rounds ------------------------------------------------------------------

def _merge(*, totals, single, first_distances, ranks, **fields) -> Round:
    """One event's rounds -> one Round, by the performance-analysis rules."""
    full = [(t, rk) for t, rk in zip(totals, ranks) if t is not None]
    counted = [(t, rk) for t, rk in full if t >= FLOOR]
    if counted:
        final_rank, printed_rank = counted[0][1] if len(counted) == 1 else (None, None)
        return Round(**fields, score=round(fmean(t for t, _ in counted), 2),
                     rounds=len(counted), rank=final_rank,
                     rank_calculated=final_rank is not None and printed_rank is None)
    if full:
        return Round(**fields, score=round(fmean(t for t, _ in full), 2), rounds=0,
                     rank=None, below_floor=True)
    distance = next((d for d, s in zip(first_distances, single) if s and d is not None), None)
    return Round(**fields, score=None, rounds=0, rank=None,
                 single_distance=any(single), first_distance=distance)


def build_national_rounds(rows: Iterable[dict], placings: dict) -> list[Round]:
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["aai_id"], row["event_id"])].append(row)
    out: list[Round] = []
    for (aai_id, event_id), group in grouped.items():
        first = group[0]
        key = category_key(first["bow_style"], first["gender"], first["distance_m"])
        if key is None:
            continue
        finish, medal, page, placing_source = placings.get((aai_id, event_id), (None, None, None, None))
        out.append(_merge(
            aai_id=aai_id, archive="national", event_id=f"n:{event_id}",
            competition_id=f"n:{first['competition_id']}", competition=first["competition"],
            day=first["day"], category=key, filters=national_tags(first["ctype"]),
            finish=finish, medal=medal, page=page, source=first["source"] or placing_source,
            totals=[r["total"] for r in group],
            single=[r["distances_recorded"] == 1 for r in group],
            first_distances=[r["score_1"] for r in group],
            ranks=[(r["final_rank"], r["printed_rank"]) for r in group]))
    return out


def build_international_rounds(rows: Iterable[dict], placings: dict) -> list[Round]:
    out: list[Round] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        finish, medal = placings.get((row["aai_id"], row["event_id"]), (None, None))
        out.append(_merge(
            aai_id=row["aai_id"], archive="international", event_id=f"w:{row['event_id']}",
            competition_id=f"w:{row['competition_id']}", competition=row["competition"],
            day=row["day"], category=key, filters=international_tags(row["level"]),
            finish=finish, medal=medal, page=None, source="World Archery",
            totals=[row["total"]], single=[row["distances_recorded"] == 1],
            first_distances=[row["score_1"]], ranks=[(row["rank"], row["rank"])]))
    return out


# -- matches -----------------------------------------------------------------

def build_national_matches(rows: Iterable[dict]) -> list[Match]:
    out: list[Match] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        compound = (row["bow_style"] or "").casefold() == "compound"
        walkover = compound and 0 in (row["score_for"], row["score_against"])
        scored = compound and not walkover and row["score_for"] is not None
        out.append(Match(
            aai_id=row["aai_id"], archive="national", competition_id=f"n:{row['competition_id']}",
            day=row["day"], category=key, filters=national_tags(row["ctype"]),
            round=str(row["round"] or ""), won=bool(row["won"]),
            shoot_off=bool(row["went_to_shoot_off"]), walkover=walkover,
            points=float(row["score_for"]) if scored else None,
            arrows=COMPOUND_MATCH_ARROWS if scored else None))
    return out


def build_international_matches(rows: Iterable[dict]) -> list[Match]:
    out: list[Match] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        has_arrows = row["points"] is not None and bool(row["arrows"])
        out.append(Match(
            aai_id=row["aai_id"], archive="international",
            competition_id=f"w:{row['competition_id']}", day=row["day"], category=key,
            filters=international_tags(row["level"]), round=str(row["round"] or ""),
            won=bool(row["won"]), shoot_off=bool(row["went_to_shoot_off"]), walkover=False,
            points=float(row["points"]) if has_arrows else None,
            arrows=int(row["arrows"]) if has_arrows else None))
    return out


def build_round_robin(rows: Iterable[dict]) -> list[RoundRobinMatch]:
    out: list[RoundRobinMatch] = []
    for row in rows:
        key = category_key(row["bow_style"], row["gender"], row["distance_m"])
        if key is None:
            continue
        out.append(RoundRobinMatch(
            aai_id=row["aai_id"], competition_id=f"n:{row['competition_id']}", day=row["day"],
            category=key, filters=national_tags(row["ctype"]), won=row["won"],
            score=row["score"], arrows=row["arrows"]))
    return out


def load_facts() -> Facts:
    """Read the archive once. About a second on the 2026-09 archive."""
    national_rows = fetch_all(NATIONAL_PLACINGS_SQL)
    return Facts(
        rounds=build_national_rounds(fetch_all(NATIONAL_ROUNDS_SQL), national_placings(national_rows))
        + build_international_rounds(fetch_all(INTERNATIONAL_ROUNDS_SQL),
                                     international_placings(fetch_all(INTERNATIONAL_PLACINGS_SQL))),
        matches=build_national_matches(fetch_all(NATIONAL_MATCHES_SQL))
        + build_international_matches(fetch_all(INTERNATIONAL_MATCHES_SQL)),
        round_robin=build_round_robin(fetch_all(ROUND_ROBIN_SQL)),
        medals=medal_counts(national_rows),
    )
```

- [ ] **Step 4: Run to verify they pass**

Run: `"$PY" -m pytest tests/test_webapp_facts.py -q`
Expected: `12 passed`

- [ ] **Step 5: Check against the archive**

Run:

```bash
"$PY" -c "
from webapp_publisher.facts import load_facts
f = load_facts()
d = [m for m in f.matches if m.aai_id == 'AAI-2416' and m.archive == 'international']
print(len(f.rounds), len(f.matches), len(f.round_robin), len(f.archers()))
print('Dhiraj intl matches', len(d), 'won', sum(m.won for m in d))
"
```

Expected: four counts in the thousands (archers about 2,480), then `Dhiraj intl matches 100 won 71`.

- [ ] **Step 6: Commit**

```bash
git add webapp_publisher/facts.py tests/test_webapp_facts.py
git commit -m "Every round, match and round-robin match, tagged for the filter" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Headline numbers for each filter value

**Files:**
- Create: `webapp_publisher/stats.py`
- Test: `tests/test_webapp_stats.py`

**Interfaces:**
- Consumes: `Round`, `Match`, `RoundRobinMatch` (Task 3).
- Produces: `headline(rounds, matches, rr, *, today) -> dict` and `by_filter(rounds, matches, rr, *, today, filters) -> dict[str, dict]`. The block's keys are exactly: `competitions, best_12m, best_all, recent_avg, qual_arrow_avg, elimination, round_robin, form_line`. Constants: `RECENT_N = 4`, `QUAL_ARROWS = 72`, `MIN_MATCHES_FOR_WIN_PCT = 6`. Task 13's TypeScript `Stats` type mirrors this shape.

- [ ] **Step 1: Write the failing tests**

`tests/test_webapp_stats.py`:

```python
"""Headline numbers: what counts, what needs a minimum, and what each filter sees."""

from __future__ import annotations

from datetime import date

from webapp_publisher.facts import Match, Round, RoundRobinMatch
from webapp_publisher.stats import by_filter, headline

TODAY = date(2026, 9, 23)
NRT = ("all", "national", "nrt")
WC = ("all", "international", "world_cup")


def rnd(day, score, filters=NRT, **kw):
    return Round(aai_id="A", archive="national", event_id=f"n:{day}", competition_id=f"n:{day}",
                 competition=f"C {day}", day=date.fromisoformat(day), category="RM70",
                 filters=filters, score=score, rounds=1, rank=None, **kw)


def match(won, *, points=None, arrows=None, walkover=False, shoot_off=False, filters=NRT):
    return Match(aai_id="A", archive="national", competition_id="n:1", day=TODAY,
                 category="RM70", filters=filters, round="1/8", won=won, shoot_off=shoot_off,
                 walkover=walkover, points=points, arrows=arrows)


def test_best_scores_recent_average_and_arrow_average():
    rounds = [rnd("2024-10-01", 695.0), rnd("2025-10-27", 677.0), rnd("2026-01-25", 688.0),
              rnd("2026-03-07", 677.0), rnd("2026-05-15", 682.0)]
    block = headline(rounds, [], [], today=TODAY)
    assert block["competitions"] == 5
    assert block["best_all"] == {"score": 695.0, "day": "2024-10-01", "competition": "C 2024-10-01"}
    assert block["best_12m"]["score"] == 688.0
    assert block["recent_avg"] == {"value": 681.0, "n": 4}
    assert block["qual_arrow_avg"] == {"value": round((677 + 688 + 677 + 682) / 4 / 72, 2), "rounds": 4}


def test_rounds_that_do_not_count_are_ignored():
    rounds = [rnd("2026-05-15", 682.0), rnd("2026-06-01", 350.0, below_floor=True),
              rnd("2026-07-01", None, single_distance=True, first_distance=331)]
    block = headline(rounds, [], [], today=TODAY)
    assert block["competitions"] == 1 and block["best_all"]["score"] == 682.0


def test_nothing_to_show_is_none_not_zero():
    block = headline([], [], [], today=TODAY)
    assert block["best_all"] is None and block["recent_avg"] is None
    assert block["qual_arrow_avg"] is None and block["elimination"] is None
    assert block["round_robin"] is None and block["form_line"] == [] and block["competitions"] == 0


def test_win_percentage_needs_six_matches_and_skips_walkovers():
    five = [match(True)] * 4 + [match(False)] + [match(True, walkover=True)]
    e = headline([], five, [], today=TODAY)["elimination"]
    assert (e["matches"], e["wins"], e["losses"], e["win_pct"]) == (5, 4, 1, None)
    six = five + [match(True)]
    assert headline([], six, [], today=TODAY)["elimination"]["win_pct"] == 83.3


def test_elimination_arrow_average_and_set_point_matches():
    ms = [match(True, points=147.0, arrows=15), match(False, points=141.0, arrows=15),
          match(True, shoot_off=True)]
    e = headline([], ms, [], today=TODAY)["elimination"]
    assert e["arrow_avg"] == {"value": round(288 / 30, 2), "arrows": 30}
    assert e["set_points_only"] == 1 and e["shoot_offs"] == 1 and e["shoot_off_wins"] == 1


def test_round_robin_block():
    rr = [RoundRobinMatch("A", "n:6", TODAY, "RM70", NRT, True, 144, 15)] * 6
    block = headline([], [], rr, today=TODAY)["round_robin"]
    assert block == {"matches": 6, "wins": 6, "losses": 0, "win_pct": 100.0,
                     "arrow_avg": {"value": 9.6, "arrows": 90}}


def test_form_line_is_the_mean_of_the_latest_four_at_each_point():
    rounds = [rnd(f"2026-0{m}-01", s) for m, s in [(1, 670.0), (2, 674.0), (3, 678.0), (4, 682.0), (5, 686.0)]]
    line = headline(rounds, [], [], today=TODAY)["form_line"]
    assert line == [{"day": "2026-04-01", "value": 676.0}, {"day": "2026-05-01", "value": 680.0}]


def test_each_filter_sees_only_its_own_results():
    rounds = [rnd("2026-05-15", 682.0), rnd("2026-07-07", 691.0, filters=WC)]
    blocks = by_filter(rounds, [], [], today=TODAY,
                       filters=["all", "national", "nrt", "international", "world_cup"])
    assert blocks["all"]["best_all"]["score"] == 691.0
    assert blocks["nrt"]["best_all"]["score"] == 682.0
    assert blocks["world_cup"]["competitions"] == 1
```

- [ ] **Step 2: Run to verify they fail**

Run: `"$PY" -m pytest tests/test_webapp_stats.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'webapp_publisher.stats'`

- [ ] **Step 3: Write `webapp_publisher/stats.py`**

```python
"""The headline numbers, computed once for every filter value an archer has.

The browser never calculates a statistic. It chooses one of these blocks.
Nothing to show is None, which the site draws as "—", never 0.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import fmean
from typing import Iterable, Sequence

from webapp_publisher.facts import Match, Round, RoundRobinMatch

RECENT_N = 4
QUAL_ARROWS = 72
MIN_MATCHES_FOR_WIN_PCT = 6


def _counted(rounds: Iterable[Round]) -> list[Round]:
    return sorted((r for r in rounds if r.counts), key=lambda r: (r.day, r.event_id))


def _best(rounds: Sequence[Round]) -> dict | None:
    if not rounds:
        return None
    top = max(rounds, key=lambda r: (r.score, r.day))
    return {"score": round(top.score, 1), "day": top.day.isoformat(), "competition": top.competition}


def _pct(wins: int, played: int) -> float | None:
    return round(100 * wins / played, 1) if played >= MIN_MATCHES_FOR_WIN_PCT else None


def form_line(counted: Sequence[Round]) -> list[dict]:
    """At each round from the fourth on, the mean of the latest four up to it."""
    return [{"day": counted[i].day.isoformat(),
             "value": round(fmean(r.score for r in counted[i - RECENT_N + 1:i + 1]), 1)}
            for i in range(RECENT_N - 1, len(counted))]


def elimination(matches: Iterable[Match]) -> dict | None:
    played = [m for m in matches if not m.walkover]
    if not played:
        return None
    wins = sum(m.won for m in played)
    scored = [m for m in played if m.points is not None and m.arrows]
    arrows = sum(m.arrows for m in scored)
    return {
        "matches": len(played), "wins": wins, "losses": len(played) - wins,
        "win_pct": _pct(wins, len(played)),
        "shoot_offs": sum(m.shoot_off for m in played),
        "shoot_off_wins": sum(m.shoot_off and m.won for m in played),
        "arrow_avg": ({"value": round(sum(m.points for m in scored) / arrows, 2), "arrows": arrows}
                      if arrows else None),
        "set_points_only": len(played) - len(scored),
    }


def round_robin(matches: Iterable[RoundRobinMatch]) -> dict | None:
    rows = list(matches)
    if not rows:
        return None
    decided = [m for m in rows if m.won is not None]
    wins = sum(bool(m.won) for m in decided)
    scored = [m for m in rows if m.score is not None and m.arrows]
    arrows = sum(m.arrows for m in scored)
    return {
        "matches": len(decided), "wins": wins, "losses": len(decided) - wins,
        "win_pct": _pct(wins, len(decided)),
        "arrow_avg": ({"value": round(sum(m.score for m in scored) / arrows, 2), "arrows": arrows}
                      if arrows else None),
    }


def headline(rounds: Iterable[Round], matches: Iterable[Match],
             rr: Iterable[RoundRobinMatch], *, today: date) -> dict:
    counted = _counted(rounds)
    last_year = [r for r in counted if r.day > today - timedelta(days=365)]
    recent = counted[-RECENT_N:]
    return {
        "competitions": len(counted),
        "best_12m": _best(last_year),
        "best_all": _best(counted),
        "recent_avg": ({"value": round(fmean(r.score for r in recent), 1), "n": len(recent)}
                       if recent else None),
        "qual_arrow_avg": ({"value": round(fmean(r.score for r in last_year) / QUAL_ARROWS, 2),
                            "rounds": len(last_year)} if last_year else None),
        "elimination": elimination(matches),
        "round_robin": round_robin(rr),
        "form_line": form_line(counted),
    }


def by_filter(rounds: Sequence[Round], matches: Sequence[Match], rr: Sequence[RoundRobinMatch],
              *, today: date, filters: Iterable[str]) -> dict[str, dict]:
    return {value: headline([r for r in rounds if value in r.filters],
                            [m for m in matches if value in m.filters],
                            [x for x in rr if value in x.filters], today=today)
            for value in filters}
```

- [ ] **Step 4: Run to verify they pass**

Run: `"$PY" -m pytest tests/test_webapp_stats.py -q`
Expected: `8 passed`

- [ ] **Step 5: Commit**

```bash
git add webapp_publisher/stats.py tests/test_webapp_stats.py
git commit -m "Headline numbers for every filter value, with none rather than zero" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: The rating, straight from the performance pipeline

**Files:**
- Create: `webapp_publisher/rating.py`
- Test: `tests/test_webapp_rating.py`
- Environment: a directory junction `Results` in the worktree pointing at the main checkout's `Results/`. It is ignored by `.gitignore:20`.

**Interfaces:**
- Consumes: `category_key` (Task 2); `analysis.pipeline.PerformancePipeline`, `PipelineOutput`, `WorkbookData`, `AthleteRow`; `analysis.scoring.PerformanceMetrics`, `load_benchmark_rows`, `TAIL_TO_ZERO`.
- Produces: `run_pipeline(today: date) -> PipelineOutput`; `ratings_from_pipeline(output) -> dict[tuple[str, str], dict]`, keyed by `(aai_id, category_key)`, with the block `{"final_points", "potential": {"score","points"}, "average": {...}, "form": {...}, "competitions", "provisional", "benchmark"}`; `MIN_COMPETITIONS_RANKED = 3`.

- [ ] **Step 1: Give the worktree the workbooks**

The pipeline reads the national master, the profiles and the benchmarks from `Results/`, exactly as `build_performance_analysis.py` does. Link the folder rather than copying it, so the workbooks stay single-sourced. Run from the worktree root in Git Bash:

```bash
cmd //c mklink /J Results "C:\\Users\\ASUS-I71\\PycharmProjects\\Archery Result Analysis\\Results"
git check-ignore -v Results/x
ls Results | head -3
```

Expected: `Junction created ...`, then `.gitignore:20:Results/ Results/x`, then workbook names.

- [ ] **Step 2: Write the failing test**

`tests/test_webapp_rating.py`:

```python
"""The rating is read from the pipeline's own output, never recomputed."""

from __future__ import annotations

from analysis.categories import DISTANCE_GROUPS
from analysis.pipeline import AthleteRow, PipelineOutput, WorkbookData
from analysis.scoring import PerformanceMetrics
from webapp_publisher.rating import MIN_COMPETITIONS_RANKED, ratings_from_pipeline


def athlete(aai_id, gender, count, points=(88.714, 80.49, 93.81)):
    metrics = PerformanceMetrics(potential=691.0, average=678.26, form=683.25,
                                 potential_points=points[0], average_points=points[1],
                                 form_points=points[2], competition_count=count)
    return AthleteRow(aai_id=aai_id, name="X", profile=None, dob=None, age=25,
                      category="21 or above", gender=gender, state="", event="Recurve",
                      metrics=metrics, benchmark_label="Recurve Men(21 or above)",
                      scores_by_competition={})


def test_ratings_are_keyed_by_archer_and_category():
    seventy = next(g for g in DISTANCE_GROUPS if g.distance == "70m")
    output = PipelineOutput()
    output.workbooks.append(WorkbookData(seventy, [], [athlete("AAI-2416", "Male", 23),
                                                       athlete("AAI-9", "Female", 2)]))
    ratings = ratings_from_pipeline(output)
    dhiraj = ratings[("AAI-2416", "RM70")]
    assert dhiraj["final_points"] == 87.7
    assert dhiraj["potential"] == {"score": 691.0, "points": 88.7}
    assert dhiraj["form"] == {"score": 683.2, "points": 93.8}
    assert dhiraj["competitions"] == 23 and dhiraj["provisional"] is False
    assert dhiraj["benchmark"] == "Recurve Men(21 or above)"
    assert ratings[("AAI-9", "RW70")]["provisional"] is True
    assert MIN_COMPETITIONS_RANKED == 3
```

- [ ] **Step 3: Run to verify it fails**

Run: `"$PY" -m pytest tests/test_webapp_rating.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'webapp_publisher.rating'`

- [ ] **Step 4: Write `webapp_publisher/rating.py`**

```python
"""The rating is Final Points, taken from the performance pipeline itself.

`run_pipeline` gives `PerformancePipeline` exactly what
`build_performance_analysis.py` gives it, so the number on the site and the
number in the workbook are one computation, not two that agree. That includes
the pipeline's own choice of benchmark row by age category: an under-21 archer
at 70 m is scored against the world U21 anchors.
"""

from __future__ import annotations

from datetime import date

from analysis.pipeline import PerformancePipeline, PipelineOutput
from analysis.profiles import ProfileIndex
from analysis.scoring import TAIL_TO_ZERO, load_benchmark_rows
from analysis.sources import (CONFIRMED_ALIASES_FILE, EXCLUDED_NAMES_FILE, SOURCE_SPECS,
                              load_confirmed_aliases, load_excluded_names, read_sheet,
                              resolve_sources)
from config import Settings
from rita_reporter.history import international_rows
from webapp_publisher.categories import category_key

#: Ranked on a leaderboard from this many competitions in the window.
MIN_COMPETITIONS_RANKED = 3


def run_pipeline(today: date) -> PipelineOutput:
    """The performance workbooks' computation, without writing a workbook."""
    settings = Settings.from_env()
    results_dir = settings.paths.master_excel_path.parent
    wanted = tuple(s for s in SOURCE_SPECS if s.key in ("national", "profiles", "benchmarks"))
    sources = resolve_sources((results_dir, settings.paths.project_root), wanted)
    root = settings.paths.project_root
    pipeline = PerformancePipeline(
        profiles=ProfileIndex(read_sheet(sources["profiles"])),
        benchmarks=load_benchmark_rows(read_sheet(sources["benchmarks"]), tail=TAIL_TO_ZERO),
        today=today,
        excluded_names=load_excluded_names(root / EXCLUDED_NAMES_FILE),
        confirmed_aliases=load_confirmed_aliases(root / CONFIRMED_ALIASES_FILE),
    )
    return pipeline.run(read_sheet(sources["national"]), international_rows())


def _r(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def ratings_from_pipeline(output: PipelineOutput) -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    for book in output.workbooks:
        distance = int(book.group.distance.rstrip("m"))
        for row in book.athletes:
            key = category_key(book.group.event, row.gender, distance)
            if key is None:
                continue
            m = row.metrics
            out[(row.aai_id, key)] = {
                "final_points": _r(m.final_points),
                "potential": {"score": _r(m.potential), "points": _r(m.potential_points)},
                "average": {"score": _r(m.average), "points": _r(m.average_points)},
                "form": {"score": _r(m.form), "points": _r(m.form_points)},
                "competitions": m.competition_count,
                "provisional": m.competition_count < MIN_COMPETITIONS_RANKED,
                "benchmark": row.benchmark_label,
            }
    return out
```

- [ ] **Step 5: Run to verify it passes**

Run: `"$PY" -m pytest tests/test_webapp_rating.py -q`
Expected: `1 passed`

- [ ] **Step 6: Check against the real workbooks**

Run:

```bash
"$PY" -c "
from datetime import date
from webapp_publisher.rating import ratings_from_pipeline, run_pipeline
r = ratings_from_pipeline(run_pipeline(date.today()))
print(len(r), r.get(('AAI-2416', 'RM70')))
"
```

Expected: a count in the thousands, and Dhiraj's block with `final_points` about `87.7`. The exact value drifts slightly as the 2-year window moves. Open `Results/70m Performance Analysis.xlsx` and confirm his row shows the same Final Points; if the workbook is older than today's data, run `"$PY" build_performance_analysis.py --dry-run` to see the current figure.

- [ ] **Step 7: Commit**

```bash
git add webapp_publisher/rating.py tests/test_webapp_rating.py
git commit -m "The site's rating is the performance pipeline's own Final Points" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: The archer document and the search index

**Files:**
- Create: `webapp_publisher/context.py`, `webapp_publisher/documents/__init__.py`, `webapp_publisher/documents/archer.py`, `webapp_publisher/documents/search.py`
- Test: `tests/test_webapp_documents.py`

**Interfaces:**
- Consumes: Tasks 2 to 5.
- Produces:
  - `context.Person(aai_id, name, state, gender, date_of_birth, provisional)`
  - `context.WorldLines(by_code, code_by_label)`, with `.for_category(key, benchmark_label) -> list[dict]`
  - `context.world_lines(rows) -> WorldLines`
  - the loaders `load_people(ids)`, `load_world_ranks()`, `load_world_lines()`, `load_vbf_ids()`, `load_as_of()`
  - `documents.archer.build_archer_document(person, rounds, matches, rr, *, ratings, world_rank, lines, medals, vbf, today) -> dict`
  - `documents.search.build_search_index(archer_docs) -> dict`

  **The archer document's keys are the contract with the front end (Task 13):**
  - top level: `aai_id, name, state, gender, date_of_birth, age, age_category, provisional_id, vbf, world_rank, medals, last_competed, categories`;
  - each category: `key, label, rating, filters, stats, world_lines, results`;
  - each result: `day, competition, competition_id, archive, filters, score, rounds, rank, rank_calculated, finish, medal, source, page, single_distance, first_distance, below_floor`.

- [ ] **Step 1: Write the failing tests**

`tests/test_webapp_documents.py`:

```python
"""The archer document: the shape the site reads, built from facts."""

from __future__ import annotations

from datetime import date

from webapp_publisher.context import Person, world_lines
from webapp_publisher.documents.archer import build_archer_document
from webapp_publisher.documents.search import build_search_index
from webapp_publisher.facts import Match, Round

TODAY = date(2026, 9, 23)
ANCHORS = [
    {"label": "Recurve Men(21 or above)", "category_code": "RM", "anchor": a, "score": s}
    for a, s in [(100, 689.2), (90, 682.9), (75, 675.6), (50, 661.45)]
] + [{"label": "Compound Men(21 or above)", "category_code": "CM", "anchor": 100, "score": 711.0}]


def rnd(day, score, category="RM70", filters=("all", "national", "nrt"), **kw):
    return Round(aai_id="AAI-2416", archive="national", event_id=f"n:{day}{category}",
                 competition_id=f"n:{day}", competition=f"Comp {day}", day=date.fromisoformat(day),
                 category=category, filters=filters, score=score, rounds=1, rank=1, **kw)


PERSON = Person(aai_id="AAI-2416", name="Bommadevara Dhiraj", state="Delhi", gender="Male",
                date_of_birth=date(2001, 9, 3), provisional=False)
RATING = {"final_points": 87.7, "potential": {"score": 691.0, "points": 88.7},
          "average": {"score": 678.3, "points": 80.5}, "form": {"score": 683.2, "points": 93.8},
          "competitions": 23, "provisional": False, "benchmark": "Recurve Men(21 or above)"}


def build(**kw):
    args = dict(rounds=[rnd("2026-05-15", 682.0, medal="Gold"), rnd("2026-01-25", 688.0),
                        rnd("2025-03-01", 700.0, category="CM50")],
                matches=[], rr=[], ratings={("AAI-2416", "RM70"): RATING},
                world_rank={"category": "RM", "rank": 4, "points": 261.75, "issued_on": "2026-09-14"},
                lines=world_lines(ANCHORS), medals={"gold": 8, "silver": 1, "bronze": 0},
                vbf=False, today=TODAY)
    args.update(kw)
    return build_archer_document(PERSON, **args)


def test_header():
    doc = build()
    assert doc["aai_id"] == "AAI-2416" and doc["name"] == "Bommadevara Dhiraj"
    assert doc["age"] == 25 and doc["age_category"] == "Senior"
    assert doc["date_of_birth"] == "2001-09-03" and doc["last_competed"] == "2026-05-15"
    assert doc["medals"] == {"gold": 8, "silver": 1, "bronze": 0}
    assert doc["world_rank"]["rank"] == 4 and doc["vbf"] is False and doc["provisional_id"] is False


def test_rated_category_first_with_its_world_lines():
    doc = build()
    assert [c["key"] for c in doc["categories"]] == ["RM70", "CM50"]
    rm = doc["categories"][0]
    assert rm["label"] == "Recurve Men · 70 m" and rm["rating"]["final_points"] == 87.7
    assert rm["world_lines"][0] == {"label": "World #1", "score": 689.2}
    assert [l["label"] for l in rm["world_lines"]] == ["World #1", "#3", "#8", "#32"]
    cm = doc["categories"][1]
    assert cm["rating"] is None and cm["world_lines"] == [{"label": "World #1", "score": 711.0}]


def test_filters_stats_and_results_newest_first():
    rm = build()["categories"][0]
    assert rm["filters"] == ["all", "national", "nrt"]
    assert set(rm["stats"]) == {"all", "national", "nrt"}
    assert rm["stats"]["all"]["best_all"]["score"] == 688.0
    assert [r["day"] for r in rm["results"]] == ["2026-05-15", "2026-01-25"]
    first = rm["results"][0]
    assert first["medal"] == "Gold" and first["filters"] == ["all", "national", "nrt"]
    assert set(first) == {"day", "competition", "competition_id", "archive", "filters", "score",
                          "rounds", "rank", "rank_calculated", "finish", "medal", "source", "page",
                          "single_distance", "first_distance", "below_floor"}


def test_a_matches_only_category_still_gets_a_tab():
    m = Match("AAI-2416", "national", "n:1", TODAY, "RW70", ("all", "national", "final_nrt"),
              "QF", True, False, False, None, None)
    doc = build(rounds=[], matches=[m], ratings={})
    assert [c["key"] for c in doc["categories"]] == ["RW70"]
    assert doc["categories"][0]["stats"]["final_nrt"]["elimination"]["wins"] == 1


def test_no_birth_date_means_no_age():
    doc = build_archer_document(
        Person("PROV-0001", "Chirag", None, "Male", None, True),
        [], [], [], ratings={}, world_rank=None, lines=world_lines([]),
        medals={"gold": 0, "silver": 0, "bronze": 0}, vbf=False, today=TODAY)
    assert doc["age"] is None and doc["age_category"] is None and doc["provisional_id"] is True


def test_search_index():
    doc = build(vbf=True)
    index = build_search_index([doc])
    assert index == {"archers": [{"id": "AAI-2416", "name": "Bommadevara Dhiraj", "state": "Delhi",
                                  "cats": ["RM70", "CM50"], "vbf": True, "prov": False}]}
```

- [ ] **Step 2: Run to verify they fail**

Run: `"$PY" -m pytest tests/test_webapp_documents.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'webapp_publisher.context'`

- [ ] **Step 3: Write `webapp_publisher/context.py`**

```python
"""What an archer's header needs beyond their results.

World lines use the Average (A) anchors: the mean score that qualified 1st,
3rd, 8th and 32nd at world events (spec: "Reference lines").
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable

from database.connection import fetch_all, fetch_one
from webapp_publisher.categories import DEFAULT_BENCHMARK
from webapp_publisher.names import tidy_name

LINE_LABELS = {100: "World #1", 90: "#3", 75: "#8", 50: "#32"}

PEOPLE_SQL = """
    select aai_id, display_name, state_association, gender, date_of_birth
    from athletes where aai_id = any(%s)
"""
WORLD_RANKS_SQL = """
    select aai_id, category, rank, points, issued_on
    from wa_world_rankings where aai_id is not null
"""
ANCHORS_SQL = """
    select c.label, a.category_code, a.anchor, a.score
    from benchmark_anchors a join benchmark_categories c using (category_code)
    where a.measure = 'A'
"""
AS_OF_SQL = """
    select (select max(extracted_at) from source_documents) as national_as_of,
           (select max(start_date) from wa_competitions)      as world_as_of
"""


@dataclass(frozen=True, slots=True)
class Person:
    aai_id: str
    name: str
    state: str | None
    gender: str | None
    date_of_birth: date | None
    provisional: bool


@dataclass(frozen=True, slots=True)
class WorldLines:
    by_code: dict[str, list[dict]]
    code_by_label: dict[str, str]

    def for_category(self, key: str, benchmark_label: str | None) -> list[dict]:
        code = self.code_by_label.get(benchmark_label or "") or DEFAULT_BENCHMARK.get(key)
        return list(self.by_code.get(code, [])) if code else []


def world_lines(rows: Iterable[dict]) -> WorldLines:
    by_code: dict[str, list[tuple[int, float]]] = {}
    code_by_label: dict[str, str] = {}
    for row in rows:
        code_by_label[row["label"]] = row["category_code"]
        by_code.setdefault(row["category_code"], []).append((int(row["anchor"]), float(row["score"])))
    return WorldLines(
        by_code={code: [{"label": LINE_LABELS[a], "score": round(s, 1)}
                        for a, s in sorted(pairs, reverse=True) if a in LINE_LABELS]
                 for code, pairs in by_code.items()},
        code_by_label=code_by_label)


def load_people(ids: Iterable[str]) -> dict[str, Person]:
    rows = fetch_all(PEOPLE_SQL, (sorted(ids),))
    return {r["aai_id"]: Person(aai_id=r["aai_id"], name=tidy_name(r["display_name"]),
                                state=r["state_association"], gender=r["gender"],
                                date_of_birth=r["date_of_birth"],
                                provisional=r["aai_id"].startswith("PROV-"))
            for r in rows}


def load_world_ranks() -> dict[str, dict]:
    """AAI id -> the archer's best current world rank."""
    out: dict[str, dict] = {}
    for r in fetch_all(WORLD_RANKS_SQL):
        current = out.get(r["aai_id"])
        if current is None or r["rank"] < current["rank"]:
            out[r["aai_id"]] = {"category": r["category"], "rank": r["rank"],
                                "points": float(r["points"]), "issued_on": r["issued_on"].isoformat()}
    return out


def load_world_lines() -> WorldLines:
    return world_lines(fetch_all(ANCHORS_SQL))


def load_vbf_ids() -> frozenset[str]:
    """The squad, from the same workbook as Rita Reporter, by AAI id."""
    from rita_reporter.selection import vbf_roster
    roster, _source = vbf_roster()
    return frozenset(roster.ids)


def load_as_of() -> dict:
    return dict(fetch_one(AS_OF_SQL) or {})
```

- [ ] **Step 4: Write the two document builders**

`webapp_publisher/documents/__init__.py`:

```python
"""One module per document kind. Each returns plain JSON-ready dicts."""
```

`webapp_publisher/documents/archer.py`:

```python
"""The archer document: everything the archer page shows, for every filter value."""

from __future__ import annotations

from datetime import date
from typing import Sequence

from analysis.categories import SENIOR_CATEGORY, U18, U21, age_category, compute_age
from webapp_publisher.categories import category_label
from webapp_publisher.context import Person, WorldLines
from webapp_publisher.facts import Match, Round, RoundRobinMatch
from webapp_publisher.filters import present
from webapp_publisher.stats import by_filter

AGE_LABELS = {U18: "Sub Junior", U21: "Junior", SENIOR_CATEGORY: "Senior"}


def result_row(r: Round) -> dict:
    return {
        "day": r.day.isoformat(), "competition": r.competition, "competition_id": r.competition_id,
        "archive": r.archive, "filters": list(r.filters), "score": r.score, "rounds": r.rounds,
        "rank": r.rank, "rank_calculated": r.rank_calculated, "finish": r.finish, "medal": r.medal,
        "source": r.source, "page": r.page, "single_distance": r.single_distance,
        "first_distance": r.first_distance, "below_floor": r.below_floor,
    }


def _category_order(category: dict) -> tuple:
    points = (category["rating"] or {}).get("final_points")
    return (points is None, -(points or 0), -len(category["results"]), category["key"])


def build_archer_document(person: Person, rounds: Sequence[Round], matches: Sequence[Match],
                          rr: Sequence[RoundRobinMatch], *, ratings: dict, world_rank: dict | None,
                          lines: WorldLines, medals: dict, vbf: bool, today: date) -> dict:
    categories = []
    for key in sorted({x.category for x in (*rounds, *matches, *rr)}):
        own_rounds = [r for r in rounds if r.category == key]
        own_matches = [m for m in matches if m.category == key]
        own_rr = [x for x in rr if x.category == key]
        filters = present([*(r.filters for r in own_rounds), *(m.filters for m in own_matches),
                           *(x.filters for x in own_rr)])
        rating = ratings.get((person.aai_id, key))
        categories.append({
            "key": key,
            "label": category_label(key),
            "rating": rating,
            "filters": filters,
            "stats": by_filter(own_rounds, own_matches, own_rr, today=today, filters=filters),
            "world_lines": lines.for_category(key, rating["benchmark"] if rating else None),
            "results": [result_row(r) for r in
                        sorted(own_rounds, key=lambda r: (r.day, r.event_id), reverse=True)],
        })
    categories.sort(key=_category_order)

    age = compute_age(person.date_of_birth, today)
    days = [x.day for x in (*rounds, *matches, *rr)]
    return {
        "aai_id": person.aai_id,
        "name": person.name,
        "state": person.state,
        "gender": person.gender,
        "date_of_birth": person.date_of_birth.isoformat() if person.date_of_birth else None,
        "age": age,
        "age_category": AGE_LABELS.get(age_category(age)) if age is not None else None,
        "provisional_id": person.provisional,
        "vbf": vbf,
        "world_rank": world_rank,
        "medals": medals,
        "last_competed": max(days).isoformat() if days else None,
        "categories": categories,
    }
```

`webapp_publisher/documents/search.py`:

```python
"""The search index: every archer with a page, for type-ahead search."""

from __future__ import annotations

from typing import Iterable


def build_search_index(archer_docs: Iterable[dict]) -> dict:
    return {"archers": [
        {"id": d["aai_id"], "name": d["name"], "state": d["state"],
         "cats": [c["key"] for c in d["categories"]], "vbf": d["vbf"], "prov": d["provisional_id"]}
        for d in sorted(archer_docs, key=lambda d: (d["name"], d["aai_id"]))
    ]}
```

- [ ] **Step 5: Run to verify they pass**

Run: `"$PY" -m pytest tests/test_webapp_documents.py -q`
Expected: `6 passed`

- [ ] **Step 6: Commit**

```bash
git add webapp_publisher/context.py webapp_publisher/documents tests/test_webapp_documents.py
git commit -m "The archer document and the search index" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Publish: build, guard, write, and the command line

**Files:**
- Create: `webapp_publisher/runner.py`, `webapp_publisher/devenv.py`, `webapp_publisher/__main__.py`
- Test: `tests/test_webapp_runner.py`

**Interfaces:**
- Consumes: Tasks 1 to 6.
- Produces:
  - `Document(kind, key, filter, doc)`, with `.payload() -> str`
  - `guard(documents, *, previous_archers, rated, limit_bytes) -> list[str]` (reasons to refuse)
  - `build_documents(today) -> tuple[list[Document], dict, set[tuple[str, str]]]`
  - `publish(*, today, dry_run) -> int` (an exit code)
  - `status() -> int`
  - `devenv.write_devenv(target: Path) -> Path`
  - the CLI `python -m webapp_publisher [publish|migrate|devenv] [--dry-run] [--status] [--site] [--grants] [--as-of DATE]`
  - constants `SITE_LIMIT_BYTES = 512 * 1024 * 1024`, `SIZE_CEILING = 0.8`, `MAX_ARCHER_DROP = 0.02`, `MAX_UNRATED_SHARE = 0.01`

- [ ] **Step 1: Write the failing tests**

`tests/test_webapp_runner.py`:

```python
"""The guards that refuse a publish before anything is written."""

from __future__ import annotations

from webapp_publisher.runner import Document, guard

GOOD = {"aai_id": "A", "name": "A", "categories": [{"key": "RM70", "rating": {"final_points": 1}}]}


def archers(n, doc=GOOD):
    return [Document("archer", f"A{i}", "all", {**doc, "aai_id": f"A{i}"}) for i in range(n)]


def test_a_healthy_publish_passes():
    assert guard(archers(100), previous_archers=100, rated={("A1", "RM70")},
                 limit_bytes=10**9) == []


def test_losing_more_than_two_percent_of_archers_is_refused():
    reasons = guard(archers(97), previous_archers=100, rated=set(), limit_bytes=10**9)
    assert any("97 archer documents" in r for r in reasons)
    assert guard(archers(98), previous_archers=100, rated=set(), limit_bytes=10**9) == []


def test_the_first_publish_has_nothing_to_compare_with():
    assert guard(archers(5), previous_archers=None, rated=set(), limit_bytes=10**9) == []


def test_a_document_missing_its_keys_is_refused():
    reasons = guard([Document("archer", "A0", "all", {"aai_id": "A0"})], previous_archers=None,
                    rated=set(), limit_bytes=10**9)
    assert any("missing" in r for r in reasons)


def test_too_big_for_the_site_project_is_refused():
    reasons = guard(archers(10), previous_archers=None, rated=set(), limit_bytes=100)
    assert any("80%" in r for r in reasons)


def test_rated_archers_without_their_rating_are_refused_past_one_percent():
    rated = {(f"A{i}", "RW70") for i in range(10)}
    reasons = guard(archers(10), previous_archers=None, rated=rated, limit_bytes=10**9)
    assert any("rating" in r for r in reasons)
```

- [ ] **Step 2: Run to verify they fail**

Run: `"$PY" -m pytest tests/test_webapp_runner.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'webapp_publisher.runner'`

- [ ] **Step 3: Write `webapp_publisher/runner.py`**

```python
"""Build every document, refuse a bad publish, write the good one in one transaction.

Plan 2 adds `push` to the site project; until then a publish is local only.
"""

from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from psycopg.types.json import Jsonb

from database.connection import connect, fetch_one
from webapp_publisher.context import (load_as_of, load_people, load_vbf_ids, load_world_lines,
                                      load_world_ranks)
from webapp_publisher.documents.archer import build_archer_document
from webapp_publisher.documents.search import build_search_index
from webapp_publisher.facts import load_facts
from webapp_publisher.rating import ratings_from_pipeline, run_pipeline

SITE_LIMIT_BYTES = 512 * 1024 * 1024
SIZE_CEILING = 0.8
MAX_ARCHER_DROP = 0.02
MAX_UNRATED_SHARE = 0.01
REQUIRED_ARCHER_KEYS = frozenset({"aai_id", "name", "categories"})


@dataclass(frozen=True, slots=True)
class Document:
    kind: str
    key: str
    filter: str
    doc: dict

    def payload(self) -> str:
        return json.dumps(self.doc, separators=(",", ":"), ensure_ascii=False, default=str)


def guard(documents: list[Document], *, previous_archers: int | None,
          rated: set[tuple[str, str]], limit_bytes: int = SITE_LIMIT_BYTES) -> list[str]:
    """Reasons to refuse this publish. Empty means it may be written."""
    reasons: list[str] = []
    archers = [d for d in documents if d.kind == "archer"]
    if previous_archers and len(archers) < previous_archers * (1 - MAX_ARCHER_DROP):
        reasons.append(f"{len(archers)} archer documents against {previous_archers} last time: "
                       f"more than {MAX_ARCHER_DROP:.0%} lost.")
    malformed = [d.key for d in archers if not REQUIRED_ARCHER_KEYS <= d.doc.keys()]
    if malformed:
        reasons.append(f"{len(malformed)} archer document(s) missing required keys, e.g. {malformed[0]}.")
    size = sum(len(d.payload().encode("utf-8")) for d in documents)
    if size > limit_bytes * SIZE_CEILING:
        reasons.append(f"{size / 1e6:.1f} MB would take the site project past 80% of its limit.")
    by_key = {d.key: d.doc for d in archers}
    unrated = sorted(
        (aai, cat) for aai, cat in rated
        if aai in by_key and not any(c.get("key") == cat and c.get("rating")
                                     for c in by_key[aai].get("categories", [])))
    if rated and len(unrated) > len(rated) * MAX_UNRATED_SHARE:
        reasons.append(f"{len(unrated)} archer(s) the pipeline rated have no rating in their "
                       f"document, e.g. {unrated[0][0]} {unrated[0][1]}.")
    return reasons


def build_documents(today: date) -> tuple[list[Document], dict, set[tuple[str, str]]]:
    started = time.monotonic()
    facts = load_facts()
    people = load_people(facts.archers())
    ratings = ratings_from_pipeline(run_pipeline(today))
    ranks, lines, vbf = load_world_ranks(), load_world_lines(), load_vbf_ids()

    rounds, matches, rr = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in facts.rounds:
        rounds[r.aai_id].append(r)
    for m in facts.matches:
        matches[m.aai_id].append(m)
    for x in facts.round_robin:
        rr[x.aai_id].append(x)

    no_medals = {"gold": 0, "silver": 0, "bronze": 0}
    archer_docs = [
        build_archer_document(person, rounds[aai], matches[aai], rr[aai], ratings=ratings,
                              world_rank=ranks.get(aai), lines=lines,
                              medals=facts.medals.get(aai, no_medals), vbf=aai in vbf, today=today)
        for aai, person in sorted(people.items())
    ]
    documents = [Document("archer", d["aai_id"], "all", d) for d in archer_docs]
    documents.append(Document("page", "search", "all", build_search_index(archer_docs)))
    notes = {
        "archers": len(archer_docs),
        "facts_without_person": len(facts.archers() - set(people)),
        "rated": len(ratings),
        "vbf": len(vbf),
        "seconds": round(time.monotonic() - started, 1),
    }
    return documents, notes, set(ratings)


def _write(documents: list[Document], notes: dict, as_of: dict) -> int:
    size = sum(len(d.payload().encode("utf-8")) for d in documents)
    with connect() as conn:
        run_id = conn.execute(
            "insert into webapp.publish_runs (national_as_of, world_as_of) values (%s, %s) "
            "returning run_id", (as_of.get("national_as_of"), as_of.get("world_as_of"))
        ).fetchone()["run_id"]
        conn.execute("delete from webapp.documents")
        with conn.cursor() as cur:
            with cur.copy("copy webapp.documents (kind, key, filter, doc, run_id) from stdin") as copy:
                for d in documents:
                    copy.write_row((d.kind, d.key, d.filter, d.payload(), run_id))
        conn.execute(
            "update webapp.publish_runs set finished_at = now(), documents = %s, bytes = %s, "
            "notes = %s where run_id = %s", (len(documents), size, Jsonb(notes), run_id))
    return run_id


def publish(*, today: date, dry_run: bool) -> int:
    documents, notes, rated = build_documents(today)
    previous = fetch_one("select count(*) as n from webapp.documents where kind = 'archer'")
    reasons = guard(documents, previous_archers=(previous or {}).get("n") or None, rated=rated)
    size = sum(len(d.payload().encode("utf-8")) for d in documents)
    print(f"  documents : {len(documents)}  ({size / 1e6:.1f} MB)")
    for key, value in notes.items():
        print(f"  {key:<20}: {value}")
    if reasons:
        print("\n  REFUSED - nothing was written:")
        for reason in reasons:
            print(f"    - {reason}")
        return 3
    if dry_run:
        print("\n  Dry run: nothing written.")
        return 0
    run_id = _write(documents, {**notes, "bytes": size}, load_as_of())
    print(f"\n  Published run {run_id}.")
    return 0


def status() -> int:
    row = fetch_one("select run_id, finished_at, national_as_of, world_as_of, documents, bytes "
                    "from webapp.publish_runs where finished_at is not null "
                    "order by run_id desc limit 1")
    if not row:
        print("  No publish yet. Run: python -m webapp_publisher")
        return 0
    def day(value) -> str:
        return f"{value:%d %b %Y}" if value else "unknown"

    print(f"  last publish : run {row['run_id']} at {row['finished_at']:%Y-%m-%d %H:%M}")
    print(f"  documents    : {row['documents']} ({(row['bytes'] or 0) / 1e6:.1f} MB)")
    print(f"  national as of {day(row['national_as_of'])} · world as of {day(row['world_as_of'])}")
    return 0
```

- [ ] **Step 4: Write `webapp_publisher/devenv.py` and `webapp_publisher/__main__.py`**

`webapp_publisher/devenv.py`:

```python
"""Local development without anyone typing a password.

Creates (or resets) the local ``webapp_site`` role with a random password,
grants it the site's privileges, and writes ``webapp/.env`` for ``netlify dev``.
Re-running keeps the existing secrets and password. ``webapp/.env`` is ignored
by git through the root ``.gitignore`` rule ``.env``.
"""

from __future__ import annotations

from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import quote, unquote, urlsplit

from webapp_publisher.migrate import SITE_ROLE, ensure_role, grant, local_url

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEV_ENV = PROJECT_ROOT / "webapp" / ".env"


def _read(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()
             if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def write_devenv(target: Path = DEV_ENV) -> Path:
    existing = _read(target)
    old = urlsplit(existing.get("DATABASE_URL", ""))
    password = unquote(old.password) if old.username == SITE_ROLE and old.password else token_urlsafe(24)
    owner = local_url()
    base = urlsplit(owner)
    if not base.hostname:
        raise SystemExit("DATABASE_URL in .env must be a postgresql:// URL for devenv to read it.")
    ensure_role(owner, password)
    grant(owner)
    url = (f"postgresql://{SITE_ROLE}:{quote(password, safe='')}@{base.hostname}:{base.port or 5432}"
           f"{base.path}")
    values = {
        "DATABASE_URL": url,
        "SESSION_SECRET": existing.get("SESSION_SECRET") or token_urlsafe(32),
        "CODE_SECRET": existing.get("CODE_SECRET") or token_urlsafe(32),
        "MAIL_MODE": "console",
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# Written by `python -m webapp_publisher devenv`. Local development only.\n"
                      + "".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    return target
```

`webapp_publisher/__main__.py`:

```python
"""python -m webapp_publisher [publish|migrate|devenv]

    python -m webapp_publisher                 build and write every document (local)
    python -m webapp_publisher --dry-run       build and check, write nothing
    python -m webapp_publisher --status        the last publish
    python -m webapp_publisher migrate         apply db/webapp/ locally
    python -m webapp_publisher migrate --site  ... to the site project (Plan 2)
    python -m webapp_publisher devenv          local webapp_site role + webapp/.env
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from webapp_publisher import migrate, runner
from webapp_publisher.devenv import write_devenv


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m webapp_publisher",
                                     description="Publish the staff webapp's documents.")
    parser.add_argument("command", nargs="?", default="publish",
                        choices=("publish", "migrate", "devenv"))
    parser.add_argument("--dry-run", action="store_true", help="build and check, write nothing")
    parser.add_argument("--status", action="store_true", help="show the last publish")
    parser.add_argument("--site", action="store_true", help="migrate: target the site project")
    parser.add_argument("--grants", action="store_true", help="migrate: also apply grants.sql")
    parser.add_argument("--as-of", help="publish as at this ISO date instead of today")
    args = parser.parse_args(argv)

    if args.command == "migrate":
        try:
            url = migrate.site_url() if args.site else migrate.local_url()
            done = migrate.apply(url, additive_only=args.site)
            print(f"  applied: {', '.join(done) or 'nothing (up to date)'}")
            if args.grants:
                migrate.grant(url)
                print(f"  granted: {migrate.SITE_ROLE}")
        except migrate.MigrationError as exc:
            print(f"\n  {exc}\n")
            return 2
        return 0
    if args.command == "devenv":
        print(f"  wrote {write_devenv()}")
        return 0
    if args.status:
        return runner.status()
    today = date.fromisoformat(args.as_of) if args.as_of else date.today()
    return runner.publish(today=today, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `"$PY" -m pytest tests/test_webapp_runner.py -q`
Expected: `6 passed`

- [ ] **Step 6: Dry run, publish, status**

Run:

```bash
"$PY" -m webapp_publisher --dry-run
"$PY" -m webapp_publisher
"$PY" -m webapp_publisher --status
"$PY" -c "from database.connection import fetch_one; d = fetch_one(\"select doc from webapp.documents where kind='archer' and key='AAI-2416'\")['doc']; c = d['categories'][0]; print(d['name'], d['age_category'], c['key'], c['rating']['final_points'], c['filters'])"
```

Expected:
- The dry run prints about 2,480 archer documents and a size in MB (record it; the spec estimated 20–60 MB) and no REFUSED block.
- The publish prints `Published run 1.`
- The status shows run 1.
- The last line prints `Bommadevara Dhiraj Senior RM70 <about 87.7> ['all', 'national', 'nrt', 'trial', 'nationals', 'national_games', 'international', ...]`.

**If the guard refuses on "rating",** read the example it names. The likeliest cause is a gender or distance recorded differently between the workbook and Postgres. Fix the cause and do not loosen the guard; report it if unsure.

- [ ] **Step 7: Run the whole Python suite**

Run: `"$PY" -m pytest -q`
Expected: every test passes: the 964 existing plus the 45 new ones.

- [ ] **Step 8: Commit**

```bash
git add webapp_publisher/runner.py webapp_publisher/devenv.py webapp_publisher/__main__.py tests/test_webapp_runner.py
git commit -m "Publish the archer documents, refusing a publish that lost archers or ratings" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: The webapp scaffold and its production headers

**Files:**
- Create: `webapp/package.json`, `webapp/package-lock.json` (npm generates it), `webapp/tsconfig.json`, `webapp/vite.config.ts`, `webapp/vitest.config.ts`, `webapp/netlify.toml`, `webapp/index.html`, `webapp/.gitignore`
- Create: `webapp/public/theme-boot.js`, `webapp/public/favicon.svg`, `webapp/scripts/headers.ts`, `webapp/scripts/write-headers.ts`, `webapp/src/main.tsx` (a placeholder that Task 12 replaces)
- Test: `webapp/tests/headers.test.ts`

**Interfaces:**
- Produces: `npm run dev` (Vite on 5173), `npm run dev:netlify` (`netlify dev --offline` on 8888), `npm run build` (typecheck, `vite build`, then `dist/_headers`), `npm test` (Vitest). `scripts/headers.ts` exports `CSP` and `headersFile()`.

- [ ] **Step 1: Write the package manifest and install**

`webapp/package.json`:

```json
{
  "name": "vbf-archery-webapp",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "dev:netlify": "netlify dev --offline",
    "build": "tsc --noEmit && vite build && node scripts/write-headers.ts",
    "test": "vitest run",
    "typecheck": "tsc --noEmit"
  }
}
```

Run from `webapp/`:

```bash
cd webapp
npm install react@19 react-dom@19 react-router@7 d3-scale@4 d3-shape@3 pg@8 @fontsource/barlow-condensed @fontsource/inter @fontsource/saira-condensed @fontsource/titillium-web
npm install -D typescript@5 vite@7 @vitejs/plugin-react vitest@3 @types/react@19 @types/react-dom@19 @types/d3-scale @types/d3-shape @types/pg @types/node@24 @netlify/functions netlify-cli
cd ..
```

Expected: both commands finish without `ERR!`. `webapp/package.json` now lists the dependencies, and `webapp/package-lock.json` exists.

- [ ] **Step 2: Write the configuration files**

`webapp/.gitignore`:

```
node_modules/
dist/
.netlify/
```

`webapp/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true,
    "allowImportingTsExtensions": true,
    "esModuleInterop": true,
    "allowSyntheticDefaultImports": true,
    "isolatedModules": true,
    "skipLibCheck": true,
    "types": ["node", "vite/client"]
  },
  "include": ["src", "netlify", "tests", "scripts", "vite.config.ts", "vitest.config.ts"]
}
```

`webapp/vite.config.ts`:

```ts
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "dist", sourcemap: false },
});
```

`webapp/vitest.config.ts`:

```ts
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: { include: ["tests/**/*.test.ts"], environment: "node" },
});
```

`webapp/netlify.toml`:

```toml
# Deployed from this folder with the Netlify CLI (Plan 2). No Git-linked builds:
# each production deploy costs 15 of the Free plan's 300 monthly credits.
[build]
  command = "npm run build"
  publish = "dist"

[functions]
  directory = "netlify/functions"
  node_bundler = "esbuild"

[dev]
  framework = "#custom"
  command = "npm run dev"
  targetPort = 5173
  port = 8888

# One page app: any route that is not a file or a function serves index.html.
# Functions declare their own paths (/api/...) and are matched first.
[[redirects]]
  from = "/*"
  to = "/index.html"
  status = 200
```

`webapp/index.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>VBF Archery</title>
    <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
    <script src="/theme-boot.js"></script>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

`webapp/public/theme-boot.js`: it runs before the first paint, so the page never flashes the wrong theme. It is a file rather than an inline script because the CSP forbids inline scripts.

```js
(function () {
  var theme = null;
  try { theme = localStorage.getItem("vbf-theme"); } catch (e) { /* private window */ }
  if (theme !== "night" && theme !== "light") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "night" : "light";
  }
  document.documentElement.dataset.theme = theme;
})();
```

`webapp/public/favicon.svg`:

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 26 26"><circle cx="13" cy="13" r="12.5" fill="#fff"/><circle cx="13" cy="13" r="10.5" fill="#1a1a1a"/><circle cx="13" cy="13" r="8.3" fill="#1C9BD8"/><circle cx="13" cy="13" r="6" fill="#E5322D"/><circle cx="13" cy="13" r="3.6" fill="#FFD23F"/><circle cx="13" cy="13" r="1.2" fill="#1a1a1a"/></svg>
```

`webapp/src/main.tsx` (a placeholder; Task 12 replaces it):

```tsx
import { createRoot } from "react-dom/client";

createRoot(document.getElementById("root")!).render(<p>VBF Archery</p>);
```

- [ ] **Step 3: Write the failing headers test**

`webapp/tests/headers.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { CSP, headersFile } from "../scripts/headers";

describe("production headers", () => {
  it("carry the spec's content security policy exactly", () => {
    expect(CSP).toBe(
      "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
        "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'",
    );
  });

  it("apply to every path and forbid framing and sniffing", () => {
    const file = headersFile();
    expect(file.startsWith("/*\n")).toBe(true);
    expect(file).toContain(`  Content-Security-Policy: ${CSP}\n`);
    expect(file).toContain("  X-Frame-Options: DENY\n");
    expect(file).toContain("  X-Content-Type-Options: nosniff\n");
    expect(file).toContain("  Referrer-Policy: strict-origin-when-cross-origin\n");
  });
});
```

- [ ] **Step 4: Run it to verify it fails**

Run: `cd webapp && npx vitest run tests/headers.test.ts; cd ..`
Expected: FAIL: `Failed to resolve import "../scripts/headers"`

- [ ] **Step 5: Write the headers module and the build step**

`webapp/scripts/headers.ts`:

```ts
/**
 * Production-only security headers, written to dist/_headers after the build.
 * Kept out of netlify.toml so `netlify dev` never applies the CSP to Vite's
 * development server, whose hot-reload preamble is an inline script.
 */
export const CSP =
  "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
  "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'";

export function headersFile(): string {
  return [
    "/*",
    `  Content-Security-Policy: ${CSP}`,
    "  X-Content-Type-Options: nosniff",
    "  Referrer-Policy: strict-origin-when-cross-origin",
    "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()",
    "  X-Frame-Options: DENY",
    "",
  ].join("\n");
}
```

`webapp/scripts/write-headers.ts` (Node 24 runs TypeScript directly):

```ts
import { writeFileSync } from "node:fs";
import { headersFile } from "./headers.ts";

writeFileSync(new URL("../dist/_headers", import.meta.url), headersFile());
console.log("wrote dist/_headers");
```

- [ ] **Step 6: Run the tests and the build**

Run: `cd webapp && npm test && npm run build && cat dist/_headers; cd ..`
Expected: `2 passed`; the build ends with `wrote dist/_headers`; the file begins `/*` and contains the CSP line.

- [ ] **Step 7: Commit**

```bash
git add webapp/package.json webapp/package-lock.json webapp/tsconfig.json webapp/vite.config.ts webapp/vitest.config.ts webapp/netlify.toml webapp/index.html webapp/.gitignore webapp/public webapp/scripts webapp/src/main.tsx webapp/tests/headers.test.ts
git commit -m "The webapp's scaffold, with its security headers written at build time" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Addresses, codes and the session cookie

**Files:**
- Create: `webapp/netlify/lib/address.ts`, `webapp/netlify/lib/codes.ts`, `webapp/netlify/lib/cookie.ts`, `webapp/netlify/lib/filters.ts`
- Test: `webapp/tests/address.test.ts`, `webapp/tests/codes.test.ts`, `webapp/tests/cookie.test.ts`

**Interfaces:**
- Produces (Tasks 10 to 13 import these names):
  - `address.ts`: `DOMAIN`, `normaliseAddress(input: unknown): {ok: true; email: string} | {ok: false; reason: "empty" | "format" | "domain"}`
  - `codes.ts`: `CODE_TTL_MS, MAX_ATTEMPTS, SEND_GAP_MS, MAX_CODES_PER_HOUR, HOUR_MS, CODE_RETENTION_MS`, `newCode()`, `hashCode(secret, email, code)`, `sameHash(a, b)`, `looksLikeCode(value)`
  - `cookie.ts`: `COOKIE_NAME = "vbf_session"`, `SESSION_SECONDS = 2592000`, `signSession(secret, sessionId, expiresUnix)`, `readSession(secret, cookieHeader, nowUnix): {sessionId, expiresUnix} | null`, `cookieValue(header, name)`, `setCookieHeader(value, maxAgeSeconds)`
  - `filters.ts`: `FILTERS`, `type Filter`, `FILTER_LABELS`

- [ ] **Step 1: Write the failing tests**

`webapp/tests/address.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { normaliseAddress } from "../netlify/lib/address";

describe("normaliseAddress", () => {
  it("accepts a VBF address, trimmed and lowercased", () => {
    expect(normaliseAddress("  Name.Surname@VijayiBharat.org ")).toEqual({ ok: true, email: "name.surname@vijayibharat.org" });
  });
  it("accepts plus-addressing, the same mailbox", () => {
    expect(normaliseAddress("name+site@vijayibharat.org")).toEqual({ ok: true, email: "name+site@vijayibharat.org" });
  });
  it.each([
    ["x@vijayibharat.org.evil.com"],
    ["x@notvijayibharat.org"],
    ["x@gmail.com"],
    ["x@sub.vijayibharat.org"],
  ])("refuses another domain: %s", (input) => {
    expect(normaliseAddress(input)).toEqual({ ok: false, reason: "domain" });
  });
  it.each([["a@b@vijayibharat.org"], ["@vijayibharat.org"], ["x y@vijayibharat.org"], ["plainaddress"]])(
    "refuses a malformed address: %s",
    (input) => {
      expect(normaliseAddress(input)).toEqual({ ok: false, reason: "format" });
    },
  );
  it("treats nothing as empty", () => {
    expect(normaliseAddress("   ")).toEqual({ ok: false, reason: "empty" });
    expect(normaliseAddress(undefined)).toEqual({ ok: false, reason: "empty" });
    expect(normaliseAddress(42)).toEqual({ ok: false, reason: "empty" });
  });
});
```

`webapp/tests/codes.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { hashCode, looksLikeCode, newCode, sameHash } from "../netlify/lib/codes";

describe("codes", () => {
  it("are always six digits", () => {
    for (let i = 0; i < 500; i++) expect(newCode()).toMatch(/^\d{6}$/);
  });
  it("hash differently per address and per secret", () => {
    const a = hashCode("s1", "a@vijayibharat.org", "123456");
    expect(a).toBe(hashCode("s1", "a@vijayibharat.org", "123456"));
    expect(a).not.toBe(hashCode("s1", "b@vijayibharat.org", "123456"));
    expect(a).not.toBe(hashCode("s2", "a@vijayibharat.org", "123456"));
    expect(a).toMatch(/^[0-9a-f]{64}$/);
  });
  it("compare in constant time, and never match different lengths", () => {
    const h = hashCode("s", "a@vijayibharat.org", "000111");
    expect(sameHash(h, h)).toBe(true);
    expect(sameHash(h, hashCode("s", "a@vijayibharat.org", "000112"))).toBe(false);
    expect(sameHash(h, "abcd")).toBe(false);
  });
  it("recognise a code's shape", () => {
    expect(looksLikeCode("012345")).toBe(true);
    expect(looksLikeCode("12345")).toBe(false);
    expect(looksLikeCode("12a456")).toBe(false);
    expect(looksLikeCode(123456)).toBe(false);
  });
});
```

`webapp/tests/cookie.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { SESSION_SECONDS, cookieValue, readSession, setCookieHeader, signSession } from "../netlify/lib/cookie";

const ID = "3f2b8c1e-9a4d-4c2b-8f1e-2d3c4b5a6e7f";
const NOW = 1_790_000_000;

describe("session cookie", () => {
  it("round-trips", () => {
    const value = signSession("secret", ID, NOW + 100);
    expect(readSession("secret", `vbf_session=${value}`, NOW)).toEqual({ sessionId: ID, expiresUnix: NOW + 100 });
  });
  it("refuses a tampered signature, a moved expiry, a wrong secret and an expired one", () => {
    const value = signSession("secret", ID, NOW + 100);
    const [id, exp, sig] = value.split(".");
    const flipped = sig.slice(0, -1) + (sig.endsWith("A") ? "B" : "A");
    expect(readSession("secret", `vbf_session=${id}.${exp}.${flipped}`, NOW)).toBeNull();
    expect(readSession("secret", `vbf_session=${id}.${NOW + 999999}.${sig}`, NOW)).toBeNull();
    expect(readSession("other", `vbf_session=${value}`, NOW)).toBeNull();
    expect(readSession("secret", `vbf_session=${value}`, NOW + 100)).toBeNull();
  });
  it("refuses malformed values and a missing cookie", () => {
    expect(readSession("secret", null, NOW)).toBeNull();
    expect(readSession("secret", "vbf_session=nonsense", NOW)).toBeNull();
    expect(readSession("secret", "vbf_session=not-a-uuid.123.abc", NOW)).toBeNull();
  });
  it("finds its cookie among others", () => {
    expect(cookieValue("a=1; vbf_session=xyz; b=2", "vbf_session")).toBe("xyz");
    expect(cookieValue("a=1", "vbf_session")).toBeNull();
  });
  it("sets a 30-day, HttpOnly, Secure, SameSite=Lax cookie", () => {
    expect(SESSION_SECONDS).toBe(2592000);
    expect(setCookieHeader("v", SESSION_SECONDS)).toBe(
      "vbf_session=v; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000",
    );
  });
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd webapp && npx vitest run tests/address.test.ts tests/codes.test.ts tests/cookie.test.ts; cd ..`
Expected: FAIL: `Failed to resolve import "../netlify/lib/address"`

- [ ] **Step 3: Write the four modules**

`webapp/netlify/lib/address.ts`:

```ts
/** Only VBF addresses sign in. Checked on the server; the page's own check is a courtesy. */
export const DOMAIN = "vijayibharat.org";

export type AddressResult = { ok: true; email: string } | { ok: false; reason: "empty" | "format" | "domain" };

const LOCAL_PART = /^[a-z0-9._%+-]+$/;

export function normaliseAddress(input: unknown): AddressResult {
  const text = typeof input === "string" ? input.trim().toLowerCase() : "";
  if (!text) return { ok: false, reason: "empty" };
  const parts = text.split("@");
  if (parts.length !== 2) return { ok: false, reason: "format" };
  const [local, domain] = parts;
  if (!local || !LOCAL_PART.test(local) || !domain || /\s/.test(domain)) return { ok: false, reason: "format" };
  if (domain !== DOMAIN) return { ok: false, reason: "domain" };
  return { ok: true, email: `${local}@${domain}` };
}
```

`webapp/netlify/lib/codes.ts`:

```ts
import { createHmac, randomInt, timingSafeEqual } from "node:crypto";

export const CODE_TTL_MS = 10 * 60 * 1000;
export const MAX_ATTEMPTS = 5;
export const SEND_GAP_MS = 60 * 1000;
export const MAX_CODES_PER_HOUR = 5;
export const HOUR_MS = 60 * 60 * 1000;
export const CODE_RETENTION_MS = 7 * 24 * HOUR_MS;

/** Six digits from a cryptographic generator, leading zeros kept. */
export function newCode(): string {
  return randomInt(0, 1_000_000).toString().padStart(6, "0");
}

/** Only this is stored: HMAC-SHA256(secret, email + ":" + code), hex. */
export function hashCode(secret: string, email: string, code: string): string {
  return createHmac("sha256", secret).update(`${email}:${code}`).digest("hex");
}

export function sameHash(a: string, b: string): boolean {
  const x = Buffer.from(a, "hex");
  const y = Buffer.from(b, "hex");
  return x.length === y.length && x.length > 0 && timingSafeEqual(x, y);
}

export function looksLikeCode(value: unknown): value is string {
  return typeof value === "string" && /^\d{6}$/.test(value);
}
```

`webapp/netlify/lib/cookie.ts`:

```ts
import { createHmac, timingSafeEqual } from "node:crypto";

export const COOKIE_NAME = "vbf_session";
/** 30 days from sign-in, fixed: activity never extends it. */
export const SESSION_SECONDS = 30 * 24 * 60 * 60;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

function mac(secret: string, body: string): string {
  return createHmac("sha256", secret).update(body).digest("base64url");
}

/** `<session id>.<expires unix>.<HMAC of both>` */
export function signSession(secret: string, sessionId: string, expiresUnix: number): string {
  const body = `${sessionId}.${expiresUnix}`;
  return `${body}.${mac(secret, body)}`;
}

export function cookieValue(header: string | null, name: string): string | null {
  if (!header) return null;
  for (const part of header.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return rest.join("=");
  }
  return null;
}

export function readSession(
  secret: string,
  cookieHeader: string | null,
  nowUnix: number,
): { sessionId: string; expiresUnix: number } | null {
  const value = cookieValue(cookieHeader, COOKIE_NAME);
  if (!value) return null;
  const parts = value.split(".");
  if (parts.length !== 3) return null;
  const [sessionId, expires, signature] = parts;
  if (!UUID.test(sessionId) || !/^\d+$/.test(expires)) return null;
  const expected = Buffer.from(mac(secret, `${sessionId}.${expires}`));
  const given = Buffer.from(signature);
  if (expected.length !== given.length || !timingSafeEqual(expected, given)) return null;
  const expiresUnix = Number(expires);
  return expiresUnix > nowUnix ? { sessionId, expiresUnix } : null;
}

export function setCookieHeader(value: string, maxAgeSeconds: number): string {
  return `${COOKIE_NAME}=${value}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAgeSeconds}`;
}
```

`webapp/netlify/lib/filters.ts`: the one TypeScript copy of the filter values. The data function validates against it and the app labels it; the Python `webapp_publisher/filters.py` is the other end of the same contract.

```ts
export const FILTERS = [
  "all", "national", "nrt", "trial", "nationals", "final_nrt", "khelo", "national_games",
  "international", "olympics", "world_ch", "world_cup", "continental", "other_intl",
] as const;

export type Filter = (typeof FILTERS)[number];

export const FILTER_LABELS: Record<Filter, string> = {
  all: "All",
  national: "All national",
  nrt: "NRT",
  trial: "Selection Trial",
  nationals: "National Championship",
  final_nrt: "Final NRT",
  khelo: "Khelo India",
  national_games: "National Games",
  international: "All international",
  olympics: "Olympics",
  world_ch: "World Championships",
  world_cup: "World Cup",
  continental: "Continental",
  other_intl: "Other international",
};
```

- [ ] **Step 4: Run to verify they pass**

Run: `cd webapp && npm test; cd ..`
Expected: every test passes: headers 2, address 11, codes 4, cookie 5.

- [ ] **Step 5: Commit**

```bash
git add webapp/netlify/lib/address.ts webapp/netlify/lib/codes.ts webapp/netlify/lib/cookie.ts webapp/netlify/lib/filters.ts webapp/tests/address.test.ts webapp/tests/codes.test.ts webapp/tests/cookie.test.ts
git commit -m "VBF addresses only, hashed six-digit codes, and a signed 30-day cookie" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Sign-in: handlers, mail, storage and the `auth` function

**Files:**
- Create: `webapp/netlify/lib/store.ts`, `webapp/netlify/lib/mail.ts`, `webapp/netlify/lib/auth.ts`, `webapp/netlify/lib/http.ts`, `webapp/netlify/lib/db.ts`, `webapp/netlify/lib/pg-store.ts`, `webapp/netlify/functions/auth.mts`
- Test: `webapp/tests/fake-store.ts`, `webapp/tests/auth.test.ts`, `webapp/tests/mail.test.ts`

**Interfaces:**
- Consumes: Task 9.
- Produces:
  - `store.ts`: `type Outcome`, `CodeRow`, `RecentCodes`, `interface AuthStore`, `DocHit`, `interface DocStore`
  - `mail.ts`: `interface Mailer`, `codeMessage(code)`, `rawMessage(from, to, code)`, `ConsoleMailer`, `GmailMailer`, `mailerFromEnv(env?)`
  - `auth.ts`: `AuthDeps`, `Meta`, `Reply`, `requestCode(deps, input, meta)`, `verifyCode(deps, input, meta)`, `currentSession(deps, cookieHeader)`
  - `http.ts`: `jsonResponse(status, body, headers?)`
  - `db.ts`: `getPool()`, `isConnectionError(error)`, `withRetry(work)`
  - `pg-store.ts`: `PgAuthStore`, `PgDocStore`
  - Routes: `POST /api/auth/request-code {email}`, `POST /api/auth/verify {email, code}`, `GET /api/auth/session`

- [ ] **Step 1: Write the store interfaces and the in-memory fake**

`webapp/netlify/lib/store.ts`:

```ts
/** What sign-in and the data function need from the database, and nothing more. */
export type Outcome =
  | "code_sent" | "signed_in" | "wrong_code" | "expired" | "locked"
  | "refused_domain" | "blocked" | "rate_limited" | "send_failed";

export interface CodeRow { codeId: number; codeHash: string; expiresAt: Date; attempts: number }
export interface RecentCodes { count: number; lastAt: Date | null; oldestAt: Date | null }

export interface AuthStore {
  isBlocked(email: string): Promise<boolean>;
  recentCodes(email: string, since: Date): Promise<RecentCodes>;
  /** Voids the address's earlier unused codes, then stores this one. */
  insertCode(email: string, codeHash: string, expiresAt: Date, ip: string | null): Promise<number>;
  voidCode(codeId: number): Promise<void>;
  deleteCodesBefore(cutoff: Date): Promise<void>;
  /** The newest code neither used nor voided, expired or not. */
  latestCode(email: string): Promise<CodeRow | null>;
  /** Raises the attempt count and returns it, in one statement. */
  bumpAttempts(codeId: number): Promise<number>;
  markUsed(codeId: number): Promise<void>;
  createSession(email: string, expiresAt: Date): Promise<string>;
  findSession(sessionId: string, now: Date): Promise<{ email: string; expiresAt: Date } | null>;
  logSignIn(email: string, outcome: Outcome, ip: string | null, userAgent: string | null): Promise<void>;
  /** Runs `work` in one transaction holding an advisory lock on the address. */
  withAddressLock<T>(email: string, work: (store: AuthStore) => Promise<T>): Promise<T>;
}

export interface DocHit { doc: string; run: number }

export interface DocStore {
  /** One query: is the session live, and the document if it exists. */
  fetch(sessionId: string, kind: string, key: string, filter: string): Promise<{ ok: boolean; hit: DocHit | null }>;
}
```

`webapp/tests/fake-store.ts`:

```ts
import type { AuthStore, CodeRow, DocHit, DocStore, Outcome, RecentCodes } from "../netlify/lib/store";

interface StoredCode extends CodeRow { email: string; createdAt: Date; usedAt: Date | null; voidedAt: Date | null }

/** The AuthStore contract in memory, so the sign-in rules are tested without Postgres. */
export class FakeAuthStore implements AuthStore {
  codes: StoredCode[] = [];
  sessions = new Map<string, { email: string; expiresAt: Date; revoked: boolean }>();
  blocked = new Set<string>();
  log: { email: string; outcome: Outcome }[] = [];
  private nextId = 1;

  constructor(private readonly clock: () => Date) {}

  async isBlocked(email: string) { return this.blocked.has(email); }

  async recentCodes(email: string, since: Date): Promise<RecentCodes> {
    const times = this.codes.filter((c) => c.email === email && c.createdAt > since).map((c) => c.createdAt.getTime());
    return {
      count: times.length,
      lastAt: times.length ? new Date(Math.max(...times)) : null,
      oldestAt: times.length ? new Date(Math.min(...times)) : null,
    };
  }

  async insertCode(email: string, codeHash: string, expiresAt: Date) {
    for (const c of this.codes) if (c.email === email && !c.usedAt && !c.voidedAt) c.voidedAt = this.clock();
    const codeId = this.nextId++;
    this.codes.push({ codeId, email, codeHash, expiresAt, attempts: 0, createdAt: this.clock(), usedAt: null, voidedAt: null });
    return codeId;
  }

  async voidCode(codeId: number) { const c = this.find(codeId); if (c) c.voidedAt = this.clock(); }
  async deleteCodesBefore(cutoff: Date) { this.codes = this.codes.filter((c) => c.createdAt >= cutoff); }

  async latestCode(email: string) {
    const open = this.codes.filter((c) => c.email === email && !c.usedAt && !c.voidedAt);
    open.sort((a, b) => b.createdAt.getTime() - a.createdAt.getTime());
    const c = open[0];
    return c ? { codeId: c.codeId, codeHash: c.codeHash, expiresAt: c.expiresAt, attempts: c.attempts } : null;
  }

  async bumpAttempts(codeId: number) { const c = this.find(codeId)!; c.attempts += 1; return c.attempts; }
  async markUsed(codeId: number) { const c = this.find(codeId); if (c) c.usedAt = this.clock(); }

  async createSession(email: string, expiresAt: Date) {
    const id = `00000000-0000-4000-8000-${String(this.sessions.size + 1).padStart(12, "0")}`;
    this.sessions.set(id, { email, expiresAt, revoked: false });
    return id;
  }

  async findSession(sessionId: string, now: Date) {
    const s = this.sessions.get(sessionId);
    return s && !s.revoked && s.expiresAt > now ? { email: s.email, expiresAt: s.expiresAt } : null;
  }

  async logSignIn(email: string, outcome: Outcome) { this.log.push({ email, outcome }); }
  async withAddressLock<T>(_email: string, work: (store: AuthStore) => Promise<T>) { return work(this); }

  private find(codeId: number) { return this.codes.find((c) => c.codeId === codeId); }
}

export class FakeDocStore implements DocStore {
  constructor(private readonly live: Set<string>, private readonly docs: Map<string, DocHit>) {}
  async fetch(sessionId: string, kind: string, key: string, filter: string) {
    return { ok: this.live.has(sessionId), hit: this.docs.get(`${kind}|${key}|${filter}`) ?? null };
  }
}
```

- [ ] **Step 2: Write the failing tests**

`webapp/tests/auth.test.ts`:

```ts
import { beforeEach, describe, expect, it } from "vitest";
import { currentSession, requestCode, verifyCode, type AuthDeps } from "../netlify/lib/auth";
import type { Mailer } from "../netlify/lib/mail";
import { FakeAuthStore } from "./fake-store";

class RecordingMailer implements Mailer {
  sent: { to: string; code: string }[] = [];
  fail = false;
  async sendCode(to: string, code: string) {
    if (this.fail) throw new Error("mail down");
    this.sent.push({ to, code });
  }
}

const EMAIL = "staff@vijayibharat.org";
const META = { ip: "203.0.113.9", userAgent: "test" };
let now: Date;
let store: FakeAuthStore;
let mailer: RecordingMailer;
let deps: AuthDeps;
const advance = (ms: number) => { now = new Date(now.getTime() + ms); };
const lastCode = () => mailer.sent[mailer.sent.length - 1].code;

beforeEach(() => {
  now = new Date("2026-09-23T10:00:00Z");
  store = new FakeAuthStore(() => now);
  mailer = new RecordingMailer();
  deps = { store, mailer, codeSecret: "code-secret", sessionSecret: "session-secret", now: () => now };
});

describe("requesting a code", () => {
  it("refuses another domain, logs it, and sends nothing", async () => {
    const reply = await requestCode(deps, { email: "x@gmail.com" }, META);
    expect(reply.status).toBe(400);
    expect(reply.body.error).toBe("domain");
    expect(mailer.sent).toHaveLength(0);
    expect(store.log).toEqual([{ email: "x@gmail.com", outcome: "refused_domain" }]);
  });

  it("sends a code and stores only its hash", async () => {
    const reply = await requestCode(deps, { email: " Staff@VijayiBharat.org " }, META);
    expect(reply.status).toBe(200);
    expect(mailer.sent).toEqual([{ to: EMAIL, code: expect.stringMatching(/^\d{6}$/) }]);
    expect(store.codes[0].codeHash).toMatch(/^[0-9a-f]{64}$/);
    expect(store.codes[0].codeHash).not.toBe(lastCode());
    expect(store.log.at(-1)).toEqual({ email: EMAIL, outcome: "code_sent" });
  });

  it("allows one code a minute", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    advance(30_000);
    const early = await requestCode(deps, { email: EMAIL }, META);
    expect(early.status).toBe(429);
    expect(early.body.retry_after).toBe(30);
    advance(31_000);
    expect((await requestCode(deps, { email: EMAIL }, META)).status).toBe(200);
  });

  it("allows five codes an hour", async () => {
    for (let i = 0; i < 5; i++) {
      expect((await requestCode(deps, { email: EMAIL }, META)).status).toBe(200);
      advance(61_000);
    }
    const sixth = await requestCode(deps, { email: EMAIL }, META);
    expect(sixth.status).toBe(429);
    expect(store.log.at(-1)?.outcome).toBe("rate_limited");
  });

  it("refuses a blocked address", async () => {
    store.blocked.add(EMAIL);
    const reply = await requestCode(deps, { email: EMAIL }, META);
    expect(reply.status).toBe(403);
    expect(mailer.sent).toHaveLength(0);
  });

  it("voids the code when the mail cannot be sent", async () => {
    mailer.fail = true;
    const reply = await requestCode(deps, { email: EMAIL }, META);
    expect(reply.status).toBe(502);
    expect(await store.latestCode(EMAIL)).toBeNull();
  });
});

describe("verifying a code", () => {
  it("signs in with the right code and sets the 30-day cookie", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const reply = await verifyCode(deps, { email: EMAIL, code: lastCode() }, META);
    expect(reply.status).toBe(200);
    const cookie = reply.headers!["set-cookie"];
    expect(cookie).toMatch(/^vbf_session=.+; Path=\/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000$/);
    const session = await currentSession(deps, cookie.split(";")[0]);
    expect(session.status).toBe(200);
    expect(session.body.email).toBe(EMAIL);
    expect(session.body.expires_at).toBe("2026-10-23T10:00:00.000Z");
  });

  it("counts wrong tries and locks the code on the fifth", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const right = lastCode();
    const wrong = right === "000000" ? "111111" : "000000";
    for (const left of [4, 3, 2, 1]) {
      const reply = await verifyCode(deps, { email: EMAIL, code: wrong }, META);
      expect(reply.body).toMatchObject({ error: "wrong_code", tries_left: left });
    }
    expect((await verifyCode(deps, { email: EMAIL, code: wrong }, META)).body.error).toBe("locked");
    expect((await verifyCode(deps, { email: EMAIL, code: right }, META)).body.error).toBe("no_code");
  });

  it("refuses an expired code", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    advance(10 * 60 * 1000);
    expect((await verifyCode(deps, { email: EMAIL, code: lastCode() }, META)).body.error).toBe("expired");
  });

  it("a new code replaces the old one", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const first = lastCode();
    advance(61_000);
    await requestCode(deps, { email: EMAIL }, META);
    const second = lastCode();
    if (first !== second) {
      expect((await verifyCode(deps, { email: EMAIL, code: first }, META)).body.error).toBe("wrong_code");
    }
    expect((await verifyCode(deps, { email: EMAIL, code: second }, META)).status).toBe(200);
  });

  it("refuses a code that is not six digits", async () => {
    expect((await verifyCode(deps, { email: EMAIL, code: "12ab56" }, META)).body.error).toBe("code_format");
  });
});

describe("the session", () => {
  it("is 401 without a cookie, once revoked, and once expired", async () => {
    expect((await currentSession(deps, null)).status).toBe(401);
    await requestCode(deps, { email: EMAIL }, META);
    const reply = await verifyCode(deps, { email: EMAIL, code: lastCode() }, META);
    const cookie = reply.headers!["set-cookie"].split(";")[0];
    const [id] = [...store.sessions.keys()];
    store.sessions.get(id)!.revoked = true;
    expect((await currentSession(deps, cookie)).status).toBe(401);
    store.sessions.get(id)!.revoked = false;
    advance(30 * 24 * 60 * 60 * 1000);
    expect((await currentSession(deps, cookie)).status).toBe(401);
  });
});
```

`webapp/tests/mail.test.ts`:

```ts
import { describe, expect, it, vi } from "vitest";
import { ConsoleMailer, GmailMailer, mailerFromEnv, rawMessage } from "../netlify/lib/mail";

describe("mailerFromEnv", () => {
  it("allows console mail only under netlify dev", () => {
    expect(() => mailerFromEnv({ MAIL_MODE: "console" })).toThrow(/netlify dev/);
    expect(mailerFromEnv({ MAIL_MODE: "console", NETLIFY_DEV: "true" })).toBeInstanceOf(ConsoleMailer);
  });
  it("needs every Gmail setting", () => {
    expect(() => mailerFromEnv({ GMAIL_CLIENT_ID: "a" })).toThrow(/GMAIL_CLIENT_SECRET/);
  });
});

describe("the message", () => {
  it("puts the code in the subject and addresses the recipient", () => {
    const decoded = Buffer.from(rawMessage("me@vijayibharat.org", "you@vijayibharat.org", "042917"), "base64url").toString("utf-8");
    expect(decoded).toContain("From: me@vijayibharat.org\r\n");
    expect(decoded).toContain("To: you@vijayibharat.org\r\n");
    expect(decoded).toContain("Subject: VBF Archery sign-in code: 042917\r\n");
    expect(decoded).toContain("expires in 10 minutes");
  });
});

describe("GmailMailer", () => {
  it("swaps the refresh token once, then sends with it", async () => {
    const fetch = vi.fn(async (url: string | URL | Request, _init?: RequestInit) => {
      if (String(url).includes("oauth2")) {
        return new Response(JSON.stringify({ access_token: "tok", expires_in: 3600 }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    const mailer = new GmailMailer({ clientId: "c", clientSecret: "s", refreshToken: "r", sender: "me@vijayibharat.org", fetch: fetch as unknown as typeof globalThis.fetch });
    await mailer.sendCode("you@vijayibharat.org", "123456");
    await mailer.sendCode("you@vijayibharat.org", "654321");
    const urls = fetch.mock.calls.map((c) => String(c[0]));
    expect(urls.filter((u) => u.includes("oauth2"))).toHaveLength(1);
    expect(urls.filter((u) => u.includes("messages/send"))).toHaveLength(2);
    const sendInit = fetch.mock.calls[1][1] as RequestInit;
    expect((sendInit.headers as Record<string, string>).authorization).toBe("Bearer tok");
  });
  it("fails loudly when Gmail refuses", async () => {
    const fetch = vi.fn(async (_url: string | URL | Request, _init?: RequestInit) => new Response("no", { status: 401 }));
    const mailer = new GmailMailer({ clientId: "c", clientSecret: "s", refreshToken: "r", sender: "me@vijayibharat.org", fetch: fetch as unknown as typeof globalThis.fetch });
    await expect(mailer.sendCode("you@vijayibharat.org", "123456")).rejects.toThrow(/token exchange failed: 401/);
  });
});
```

- [ ] **Step 3: Run to verify they fail**

Run: `cd webapp && npx vitest run tests/auth.test.ts tests/mail.test.ts; cd ..`
Expected: FAIL: `Failed to resolve import "../netlify/lib/auth"`

- [ ] **Step 4: Write mail, handlers and the HTTP helper**

`webapp/netlify/lib/mail.ts`:

```ts
/** Sending the code. Gmail's REST API with a send-only refresh token; no Google library. */
export interface Mailer {
  sendCode(to: string, code: string): Promise<void>;
}

export function codeMessage(code: string): { subject: string; text: string } {
  return {
    subject: `VBF Archery sign-in code: ${code}`,
    text: [
      `Your sign-in code is ${code}.`,
      "",
      "It works once and expires in 10 minutes.",
      "",
      "If you didn't ask for this, ignore this email.",
    ].join("\n"),
  };
}

export function rawMessage(from: string, to: string, code: string): string {
  const { subject, text } = codeMessage(code);
  const mime = [
    `From: ${from}`,
    `To: ${to}`,
    `Subject: ${subject}`,
    "MIME-Version: 1.0",
    'Content-Type: text/plain; charset="UTF-8"',
    "",
    text,
  ].join("\r\n");
  return Buffer.from(mime, "utf-8").toString("base64url");
}

/** Development only: prints the code. mailerFromEnv refuses it outside netlify dev. */
export class ConsoleMailer implements Mailer {
  async sendCode(to: string, code: string): Promise<void> {
    console.log(`[dev mail] sign-in code for ${to}: ${code}`);
  }
}

interface GmailConfig {
  clientId: string;
  clientSecret: string;
  refreshToken: string;
  sender: string;
  fetch?: typeof fetch;
}

export class GmailMailer implements Mailer {
  private token: { value: string; until: number } | null = null;

  constructor(private readonly config: GmailConfig) {}

  private get fetcher(): typeof fetch {
    return this.config.fetch ?? fetch;
  }

  private async accessToken(): Promise<string> {
    if (this.token && this.token.until > Date.now() + 60_000) return this.token.value;
    const res = await this.fetcher("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        client_id: this.config.clientId,
        client_secret: this.config.clientSecret,
        refresh_token: this.config.refreshToken,
        grant_type: "refresh_token",
      }),
    });
    if (!res.ok) throw new Error(`token exchange failed: ${res.status}`);
    const body = (await res.json()) as { access_token: string; expires_in: number };
    this.token = { value: body.access_token, until: Date.now() + body.expires_in * 1000 };
    return body.access_token;
  }

  async sendCode(to: string, code: string): Promise<void> {
    const res = await this.fetcher("https://gmail.googleapis.com/gmail/v1/users/me/messages/send", {
      method: "POST",
      headers: { authorization: `Bearer ${await this.accessToken()}`, "content-type": "application/json" },
      body: JSON.stringify({ raw: rawMessage(this.config.sender, to, code) }),
    });
    if (!res.ok) throw new Error(`gmail send failed: ${res.status}`);
  }
}

export function mailerFromEnv(env: Record<string, string | undefined> = process.env): Mailer {
  if (env.MAIL_MODE === "console") {
    if (env.NETLIFY_DEV !== "true" && env.CONTEXT !== "dev") {
      throw new Error("MAIL_MODE=console works only under netlify dev.");
    }
    return new ConsoleMailer();
  }
  const need = (name: string): string => {
    const value = env[name];
    if (!value) throw new Error(`${name} is not set`);
    return value;
  };
  return new GmailMailer({
    clientId: need("GMAIL_CLIENT_ID"),
    clientSecret: need("GMAIL_CLIENT_SECRET"),
    refreshToken: need("GMAIL_REFRESH_TOKEN"),
    sender: need("GMAIL_SENDER"),
  });
}
```

`webapp/netlify/lib/http.ts`:

```ts
export function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...headers },
  });
}
```

`webapp/netlify/lib/auth.ts`:

```ts
import { normaliseAddress } from "./address";
import {
  CODE_RETENTION_MS, CODE_TTL_MS, HOUR_MS, MAX_ATTEMPTS, MAX_CODES_PER_HOUR, SEND_GAP_MS,
  hashCode, looksLikeCode, newCode, sameHash,
} from "./codes";
import { SESSION_SECONDS, readSession, setCookieHeader, signSession } from "./cookie";
import type { Mailer } from "./mail";
import type { AuthStore } from "./store";

export interface AuthDeps {
  store: AuthStore;
  mailer: Mailer;
  codeSecret: string;
  sessionSecret: string;
  now: () => Date;
}
export interface Meta { ip: string | null; userAgent: string | null }
export interface Reply { status: number; body: Record<string, unknown>; headers?: Record<string, string> }

const MESSAGES = {
  empty: "Enter your VBF email address.",
  format: "That doesn't look like an email address.",
  domain: "Only @vijayibharat.org addresses can sign in.",
  blocked: "This address can't sign in. Ask the site's administrator.",
  code_format: "The code is the 6 digits in the email.",
  no_code: "There's no active code for this address. Ask for a new one.",
  expired: "That code has expired. Ask for a new one.",
  locked: "Too many wrong tries. Ask for a new code.",
  send_failed: "The email couldn't be sent. Try again in a minute.",
} as const;

const reply = (status: number, body: Record<string, unknown>, headers?: Record<string, string>): Reply =>
  ({ status, body, headers });

function field(input: unknown, name: string): unknown {
  return input && typeof input === "object" ? (input as Record<string, unknown>)[name] : undefined;
}

function waitText(seconds: number): string {
  return seconds < 90 ? `${seconds} seconds` : `${Math.ceil(seconds / 60)} minutes`;
}

export async function requestCode(deps: AuthDeps, input: unknown, meta: Meta): Promise<Reply> {
  const address = normaliseAddress(field(input, "email"));
  if (!address.ok) {
    if (address.reason === "domain") {
      const given = String(field(input, "email")).trim().toLowerCase().slice(0, 254);
      await deps.store.logSignIn(given, "refused_domain", meta.ip, meta.userAgent);
    }
    return reply(400, { error: address.reason, message: MESSAGES[address.reason] });
  }
  const email = address.email;
  const now = deps.now().getTime();

  return deps.store.withAddressLock(email, async (store) => {
    if (await store.isBlocked(email)) {
      await store.logSignIn(email, "blocked", meta.ip, meta.userAgent);
      return reply(403, { error: "blocked", message: MESSAGES.blocked });
    }
    const recent = await store.recentCodes(email, new Date(now - HOUR_MS));
    const sinceLast = recent.lastAt ? now - recent.lastAt.getTime() : Number.POSITIVE_INFINITY;
    if (sinceLast < SEND_GAP_MS || recent.count >= MAX_CODES_PER_HOUR) {
      const waitMs = sinceLast < SEND_GAP_MS
        ? SEND_GAP_MS - sinceLast
        : (recent.oldestAt ? recent.oldestAt.getTime() + HOUR_MS - now : HOUR_MS);
      const seconds = Math.max(1, Math.ceil(waitMs / 1000));
      await store.logSignIn(email, "rate_limited", meta.ip, meta.userAgent);
      return reply(429, {
        error: "rate_limited",
        retry_after: seconds,
        message: `Wait ${waitText(seconds)} before asking for another code.`,
      }, { "retry-after": String(seconds) });
    }
    const code = newCode();
    const codeId = await store.insertCode(email, hashCode(deps.codeSecret, email, code), new Date(now + CODE_TTL_MS), meta.ip);
    await store.deleteCodesBefore(new Date(now - CODE_RETENTION_MS));
    try {
      await deps.mailer.sendCode(email, code);
    } catch {
      await store.voidCode(codeId);
      await store.logSignIn(email, "send_failed", meta.ip, meta.userAgent);
      return reply(502, { error: "send_failed", message: MESSAGES.send_failed });
    }
    await store.logSignIn(email, "code_sent", meta.ip, meta.userAgent);
    return reply(200, { sent: true, email });
  });
}

export async function verifyCode(deps: AuthDeps, input: unknown, meta: Meta): Promise<Reply> {
  const address = normaliseAddress(field(input, "email"));
  if (!address.ok) return reply(400, { error: address.reason, message: MESSAGES[address.reason] });
  const email = address.email;
  const code = field(input, "code");
  if (!looksLikeCode(code)) return reply(400, { error: "code_format", message: MESSAGES.code_format });

  const now = deps.now();
  const log = (outcome: Parameters<AuthDeps["store"]["logSignIn"]>[1]) =>
    deps.store.logSignIn(email, outcome, meta.ip, meta.userAgent);

  const current = await deps.store.latestCode(email);
  if (!current) {
    await log("expired");
    return reply(400, { error: "no_code", message: MESSAGES.no_code });
  }
  if (current.expiresAt.getTime() <= now.getTime()) {
    await log("expired");
    return reply(400, { error: "expired", message: MESSAGES.expired });
  }
  // Counted before comparing, so parallel guesses cannot dodge the limit.
  const attempts = await deps.store.bumpAttempts(current.codeId);
  if (attempts > MAX_ATTEMPTS) {
    await deps.store.voidCode(current.codeId);
    await log("locked");
    return reply(400, { error: "locked", message: MESSAGES.locked });
  }
  if (!sameHash(current.codeHash, hashCode(deps.codeSecret, email, code))) {
    const left = MAX_ATTEMPTS - attempts;
    if (left <= 0) {
      await deps.store.voidCode(current.codeId);
      await log("locked");
      return reply(400, { error: "locked", message: MESSAGES.locked });
    }
    await log("wrong_code");
    return reply(400, {
      error: "wrong_code",
      tries_left: left,
      message: `That code isn't right. ${left} ${left === 1 ? "try" : "tries"} left.`,
    });
  }

  await deps.store.markUsed(current.codeId);
  const expiresAt = new Date(now.getTime() + SESSION_SECONDS * 1000);
  const sessionId = await deps.store.createSession(email, expiresAt);
  await log("signed_in");
  const value = signSession(deps.sessionSecret, sessionId, Math.floor(expiresAt.getTime() / 1000));
  return reply(200, { email, expires_at: expiresAt.toISOString() }, { "set-cookie": setCookieHeader(value, SESSION_SECONDS) });
}

export async function currentSession(
  deps: Pick<AuthDeps, "store" | "sessionSecret" | "now">,
  cookieHeader: string | null,
): Promise<Reply> {
  const now = deps.now();
  const token = readSession(deps.sessionSecret, cookieHeader, Math.floor(now.getTime() / 1000));
  if (!token) return reply(401, { error: "signin" });
  const session = await deps.store.findSession(token.sessionId, now);
  if (!session) return reply(401, { error: "signin" });
  return reply(200, { email: session.email, expires_at: session.expiresAt.toISOString() });
}
```

- [ ] **Step 5: Run to verify they pass**

Run: `cd webapp && npm test; cd ..`
Expected: every test passes, including auth 12 and mail 5.

- [ ] **Step 6: Write the Postgres store, the pool and the function**

`webapp/netlify/lib/db.ts`:

```ts
import pg from "pg";

let pool: pg.Pool | null = null;

/** One small pool per function instance, reused while it stays warm. */
export function getPool(): pg.Pool {
  if (pool) return pool;
  const connectionString = process.env.DATABASE_URL;
  if (!connectionString) throw new Error("DATABASE_URL is not set");
  pool = new pg.Pool({ connectionString, max: 2, idleTimeoutMillis: 30_000, connectionTimeoutMillis: 10_000 });
  pool.on("error", () => { pool = null; });
  return pool;
}

const RETRYABLE = new Set(["ECONNRESET", "ECONNREFUSED", "ETIMEDOUT", "57P01", "57P03", "08001", "08006"]);

export function isConnectionError(error: unknown): boolean {
  const code = (error as { code?: string } | null)?.code;
  const message = error instanceof Error ? error.message : "";
  return (code !== undefined && RETRYABLE.has(code)) ||
    /Connection terminated|timeout exceeded when trying to connect/i.test(message);
}

/** Retry once on a dropped or refused connection: a sleeping Neon compute is waking. */
export async function withRetry<T>(work: () => Promise<T>): Promise<T> {
  try {
    return await work();
  } catch (error) {
    if (!isConnectionError(error)) throw error;
    pool = null;
    return work();
  }
}
```

`webapp/netlify/lib/pg-store.ts`:

```ts
import type pg from "pg";
import type { AuthStore, CodeRow, DocHit, DocStore, Outcome, RecentCodes } from "./store";

type Queryable = pg.Pool | pg.PoolClient;

export class PgAuthStore implements AuthStore {
  constructor(private readonly db: Queryable, private readonly pool?: pg.Pool) {}

  async isBlocked(email: string): Promise<boolean> {
    const { rowCount } = await this.db.query("select 1 from webapp_auth.blocked where email = $1", [email]);
    return (rowCount ?? 0) > 0;
  }

  async recentCodes(email: string, since: Date): Promise<RecentCodes> {
    const { rows } = await this.db.query(
      `select count(*)::int as n, max(created_at) as last_at, min(created_at) as oldest_at
         from webapp_auth.login_codes where email = $1 and created_at > $2`, [email, since]);
    return { count: rows[0].n, lastAt: rows[0].last_at, oldestAt: rows[0].oldest_at };
  }

  async insertCode(email: string, codeHash: string, expiresAt: Date, ip: string | null): Promise<number> {
    await this.db.query(
      `update webapp_auth.login_codes set voided_at = now()
        where email = $1 and used_at is null and voided_at is null`, [email]);
    const { rows } = await this.db.query(
      `insert into webapp_auth.login_codes (email, code_hash, expires_at, ip)
       values ($1, $2, $3, $4) returning code_id`, [email, codeHash, expiresAt, ip]);
    return Number(rows[0].code_id);
  }

  async voidCode(codeId: number): Promise<void> {
    await this.db.query("update webapp_auth.login_codes set voided_at = now() where code_id = $1", [codeId]);
  }

  async deleteCodesBefore(cutoff: Date): Promise<void> {
    await this.db.query("delete from webapp_auth.login_codes where created_at < $1", [cutoff]);
  }

  async latestCode(email: string): Promise<CodeRow | null> {
    const { rows } = await this.db.query(
      `select code_id, code_hash, expires_at, attempts from webapp_auth.login_codes
        where email = $1 and used_at is null and voided_at is null
        order by created_at desc limit 1`, [email]);
    const r = rows[0];
    return r ? { codeId: Number(r.code_id), codeHash: r.code_hash, expiresAt: r.expires_at, attempts: r.attempts } : null;
  }

  async bumpAttempts(codeId: number): Promise<number> {
    const { rows } = await this.db.query(
      "update webapp_auth.login_codes set attempts = attempts + 1 where code_id = $1 returning attempts", [codeId]);
    return rows[0].attempts;
  }

  async markUsed(codeId: number): Promise<void> {
    await this.db.query("update webapp_auth.login_codes set used_at = now() where code_id = $1", [codeId]);
  }

  async createSession(email: string, expiresAt: Date): Promise<string> {
    const { rows } = await this.db.query(
      "insert into webapp_auth.sessions (email, expires_at) values ($1, $2) returning session_id", [email, expiresAt]);
    return rows[0].session_id;
  }

  async findSession(sessionId: string, now: Date): Promise<{ email: string; expiresAt: Date } | null> {
    const { rows } = await this.db.query(
      `select email, expires_at from webapp_auth.sessions
        where session_id = $1::uuid and revoked_at is null and expires_at > $2`, [sessionId, now]);
    return rows[0] ? { email: rows[0].email, expiresAt: rows[0].expires_at } : null;
  }

  async logSignIn(email: string, outcome: Outcome, ip: string | null, userAgent: string | null): Promise<void> {
    await this.db.query(
      "insert into webapp_auth.sign_ins (email, outcome, ip, user_agent) values ($1, $2, $3, $4)",
      [email, outcome, ip, userAgent?.slice(0, 300) ?? null]);
  }

  async withAddressLock<T>(email: string, work: (store: AuthStore) => Promise<T>): Promise<T> {
    if (!this.pool) throw new Error("withAddressLock needs the pool");
    const client = await this.pool.connect();
    try {
      await client.query("begin");
      await client.query("select pg_advisory_xact_lock(hashtext($1))", [email]);
      const result = await work(new PgAuthStore(client));
      await client.query("commit");
      return result;
    } catch (error) {
      await client.query("rollback");
      throw error;
    } finally {
      client.release();
    }
  }
}

const DOC_SQL = `
  select exists (select 1 from webapp_auth.sessions s
                  where s.session_id = $4::uuid and s.revoked_at is null and s.expires_at > now()) as ok,
         (select json_build_object('doc', d.doc::text, 'run', d.run_id)
            from webapp.documents d
           where d.kind = $1 and d.key = $2 and d.filter = $3) as hit`;

export class PgDocStore implements DocStore {
  constructor(private readonly db: Queryable) {}

  async fetch(sessionId: string, kind: string, key: string, filter: string): Promise<{ ok: boolean; hit: DocHit | null }> {
    const { rows } = await this.db.query(DOC_SQL, [kind, key, filter, sessionId]);
    return { ok: rows[0].ok, hit: rows[0].hit };
  }
}
```

`webapp/netlify/functions/auth.mts`:

```ts
import type { Config, Context } from "@netlify/functions";
import { currentSession, requestCode, verifyCode, type AuthDeps, type Reply } from "../lib/auth";
import { getPool } from "../lib/db";
import { jsonResponse } from "../lib/http";
import { mailerFromEnv } from "../lib/mail";
import { PgAuthStore } from "../lib/pg-store";

function need(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set`);
  return value;
}

function deps(): AuthDeps {
  const pool = getPool();
  return {
    store: new PgAuthStore(pool, pool),
    mailer: mailerFromEnv(),
    codeSecret: need("CODE_SECRET"),
    sessionSecret: need("SESSION_SECRET"),
    now: () => new Date(),
  };
}

const send = (r: Reply) => jsonResponse(r.status, r.body, r.headers);
const IP = /^[0-9a-fA-F:.]{2,45}$/;

export default async (req: Request, context: Context): Promise<Response> => {
  const path = new URL(req.url).pathname;
  const meta = { ip: IP.test(context.ip ?? "") ? context.ip : null, userAgent: req.headers.get("user-agent") };
  try {
    if (path === "/api/auth/session" && req.method === "GET") {
      return send(await currentSession(deps(), req.headers.get("cookie")));
    }
    if (req.method !== "POST") return jsonResponse(405, { error: "method" });
    // JSON only: a cross-site form cannot send it without a preflight.
    if (!(req.headers.get("content-type") ?? "").includes("application/json")) {
      return jsonResponse(415, { error: "content_type" });
    }
    const body = await req.json().catch(() => null);
    if (path === "/api/auth/request-code") return send(await requestCode(deps(), body, meta));
    if (path === "/api/auth/verify") return send(await verifyCode(deps(), body, meta));
    return jsonResponse(404, { error: "not_found" });
  } catch (error) {
    console.error("auth failed:", error instanceof Error ? error.message : "unknown error");
    return jsonResponse(500, { error: "server", message: "Something went wrong. Try again in a minute." });
  }
};

export const config: Config = { path: ["/api/auth/request-code", "/api/auth/verify", "/api/auth/session"] };
```

- [ ] **Step 7: Typecheck and test**

Run: `cd webapp && npm run typecheck && npm test; cd ..`
Expected: no type errors; every test passes.

- [ ] **Step 8: Commit**

```bash
git add webapp/netlify webapp/tests/fake-store.ts webapp/tests/auth.test.ts webapp/tests/mail.test.ts
git commit -m "Sign-in by emailed code: limits, locks, sessions, and the auth function" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: The data function

**Files:**
- Create: `webapp/netlify/lib/data.ts`, `webapp/netlify/functions/data.mts`
- Test: `webapp/tests/data.test.ts`

**Interfaces:**
- Consumes: `readSession` (Task 9), `DocStore`, `jsonResponse`, `withRetry`, `getPool`, `PgDocStore` (Task 10), `FILTERS` (Task 9).
- Produces: `KINDS`; `getDocument(deps: {store, sessionSecret, now}, req: Request): Promise<Response>`; the route `GET /api/doc/:kind/:key?filter=`.

- [ ] **Step 1: Write the failing test**

`webapp/tests/data.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { signSession } from "../netlify/lib/cookie";
import { getDocument } from "../netlify/lib/data";
import { isConnectionError } from "../netlify/lib/db";
import { FakeDocStore } from "./fake-store";

const LIVE = "00000000-0000-4000-8000-000000000001";
const DEAD = "00000000-0000-4000-8000-000000000002";
const NOW = new Date("2026-09-23T10:00:00Z");
const exp = Math.floor(NOW.getTime() / 1000) + 3600;
const cookie = (id: string) => `vbf_session=${signSession("s", id, exp)}`;
const store = new FakeDocStore(new Set([LIVE]), new Map([
  ["archer|AAI-2416|all", { doc: '{"aai_id":"AAI-2416"}', run: 7 }],
  ["analytics|age_score:RM70|nrt", { doc: '{"points":[]}', run: 7 }],
]));
const deps = { store, sessionSecret: "s", now: () => NOW };
const get = (path: string, headers: Record<string, string> = {}) =>
  getDocument(deps, new Request(`http://localhost${path}`, { headers }));

describe("GET /api/doc", () => {
  it("returns the document with its ETag and a private five-minute cache", async () => {
    const res = await get("/api/doc/archer/AAI-2416", { cookie: cookie(LIVE) });
    expect(res.status).toBe(200);
    expect(await res.text()).toBe('{"aai_id":"AAI-2416"}');
    expect(res.headers.get("etag")).toBe('"7"');
    expect(res.headers.get("cache-control")).toBe("private, max-age=300");
  });
  it("answers 304 when the publish has not changed", async () => {
    const res = await get("/api/doc/archer/AAI-2416", { cookie: cookie(LIVE), "if-none-match": '"7"' });
    expect(res.status).toBe(304);
  });
  it("decodes keys and takes the filter from the query", async () => {
    const res = await get("/api/doc/analytics/age_score%3ARM70?filter=nrt", { cookie: cookie(LIVE) });
    expect(res.status).toBe(200);
  });
  it("is 401 without a cookie or with a revoked session", async () => {
    expect((await get("/api/doc/archer/AAI-2416")).status).toBe(401);
    expect((await get("/api/doc/archer/AAI-2416", { cookie: cookie(DEAD) })).status).toBe(401);
  });
  it("is 404 for a document that does not exist", async () => {
    expect((await get("/api/doc/archer/AAI-0000", { cookie: cookie(LIVE) })).status).toBe(404);
  });
  it("is 400 for an unknown kind or filter", async () => {
    expect((await get("/api/doc/secrets/x", { cookie: cookie(LIVE) })).status).toBe(400);
    expect((await get("/api/doc/archer/AAI-2416?filter=everything", { cookie: cookie(LIVE) })).status).toBe(400);
  });
});

describe("isConnectionError", () => {
  it("recognises a dropped or refused connection, and nothing else", () => {
    expect(isConnectionError(Object.assign(new Error("x"), { code: "ECONNRESET" }))).toBe(true);
    expect(isConnectionError(new Error("Connection terminated unexpectedly"))).toBe(true);
    expect(isConnectionError(Object.assign(new Error("x"), { code: "42P01" }))).toBe(false);
  });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd webapp && npx vitest run tests/data.test.ts; cd ..`
Expected: FAIL: `Failed to resolve import "../netlify/lib/data"`

- [ ] **Step 3: Write the handler and the function**

`webapp/netlify/lib/data.ts`:

```ts
import { readSession } from "./cookie";
import { FILTERS } from "./filters";
import { jsonResponse } from "./http";
import type { DocStore } from "./store";

export const KINDS = ["archer", "leaderboard", "analytics", "competition", "world_event", "state", "talent", "page"] as const;
const KIND_SET = new Set<string>(KINDS);
const FILTER_SET = new Set<string>(FILTERS);
const PATH = /^\/api\/doc\/([^/]+)\/([^/]+)\/?$/;

export interface DataDeps { store: DocStore; sessionSecret: string; now: () => Date }

export async function getDocument(deps: DataDeps, req: Request): Promise<Response> {
  const url = new URL(req.url);
  const match = PATH.exec(url.pathname);
  if (!match) return jsonResponse(404, { error: "not_found" });
  let kind: string;
  let key: string;
  try {
    kind = decodeURIComponent(match[1]);
    key = decodeURIComponent(match[2]);
  } catch {
    return jsonResponse(400, { error: "bad_request" });
  }
  const filter = url.searchParams.get("filter") ?? "all";
  if (!KIND_SET.has(kind) || !FILTER_SET.has(filter) || key.length === 0 || key.length > 120) {
    return jsonResponse(400, { error: "bad_request" });
  }
  const now = deps.now();
  const token = readSession(deps.sessionSecret, req.headers.get("cookie"), Math.floor(now.getTime() / 1000));
  if (!token) return jsonResponse(401, { error: "signin" });

  const result = await deps.store.fetch(token.sessionId, kind, key, filter);
  if (!result.ok) return jsonResponse(401, { error: "signin" });
  if (!result.hit) return jsonResponse(404, { error: "not_found" });

  const etag = `"${result.hit.run}"`;
  const headers = { etag, "cache-control": "private, max-age=300" };
  if (req.headers.get("if-none-match") === etag) return new Response(null, { status: 304, headers });
  return new Response(result.hit.doc, { status: 200, headers: { ...headers, "content-type": "application/json; charset=utf-8" } });
}
```

`webapp/netlify/functions/data.mts`:

```ts
import type { Config } from "@netlify/functions";
import { getDocument } from "../lib/data";
import { getPool, withRetry } from "../lib/db";
import { jsonResponse } from "../lib/http";
import { PgDocStore } from "../lib/pg-store";

export default async (req: Request): Promise<Response> => {
  const sessionSecret = process.env.SESSION_SECRET;
  if (!sessionSecret) return jsonResponse(500, { error: "server" });
  try {
    return await withRetry(() =>
      getDocument({ store: new PgDocStore(getPool()), sessionSecret, now: () => new Date() }, req));
  } catch (error) {
    console.error("data failed:", error instanceof Error ? error.message : "unknown error");
    return jsonResponse(500, { error: "server" });
  }
};

export const config: Config = { path: "/api/doc/*" };
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd webapp && npm run typecheck && npm test; cd ..`
Expected: no type errors; every test passes, including data 7.

- [ ] **Step 5: Commit**

```bash
git add webapp/netlify/lib/data.ts webapp/netlify/functions/data.mts webapp/tests/data.test.ts
git commit -m "The data function: one query checks the session and fetches the document" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: The app shell, the two themes, and sign-in

**Files:**
- Create: `webapp/src/types.ts`, `webapp/src/lib/api.ts`, `webapp/src/lib/session.ts`, `webapp/src/lib/theme.ts`, `webapp/src/lib/format.ts`, `webapp/src/lib/search.ts`
- Create: `webapp/src/styles/tokens.css`, `webapp/src/styles/app.css`
- Create: `webapp/src/components/Brand.tsx`, `webapp/src/components/ThemeSwitch.tsx`, `webapp/src/components/SearchBox.tsx`, `webapp/src/components/AppBar.tsx`
- Create: `webapp/src/pages/SignIn.tsx`, `webapp/src/pages/Home.tsx`, `webapp/src/pages/NotFound.tsx`, `webapp/src/pages/Archer.tsx` (a placeholder that Task 13 replaces), `webapp/src/App.tsx`
- Modify: `webapp/src/main.tsx` (replace the placeholder)
- Test: `webapp/tests/format.test.ts`

**Interfaces:**
- Consumes: the document contract (Task 6), `FILTER_LABELS` (Task 9), the routes of Tasks 10 and 11.
- Produces:
  - `types.ts`: `Rating`, `RatingPart`, `BestScore`, `Elimination`, `RoundRobin`, `Stats`, `FormPoint`, `ResultRow`, `WorldLine`, `ArcherCategory`, `ArcherDoc`, `SearchEntry`, `SearchIndex`
  - `api.ts`: `Unauthorised`, `NotFound`, `fetchDoc`, `useDoc`, `postJson`, `signInPath`
  - `format.ts`: `DASH`, `MONTHS`, `fmtScore`, `fmtPct`, `fmtArrow`, `fmtDate`, `fmtDayMonth`, `ordinal`, `safeNext`, `worldLevel`
  - `search.ts`: `matchArchers`
  - components `Brand`, `TargetMark`, `ThemeSwitch`, `SearchBox`, `AppBar`

- [ ] **Step 1: Write the failing test for the pure helpers**

`webapp/tests/format.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { DASH, fmtArrow, fmtDate, fmtPct, fmtScore, ordinal, safeNext, worldLevel } from "../src/lib/format";
import { matchArchers } from "../src/lib/search";

describe("format", () => {
  it("shows a missing value as a dash, never zero", () => {
    expect(fmtScore(null)).toBe(DASH);
    expect(fmtScore(undefined)).toBe(DASH);
    expect(fmtPct(null)).toBe(DASH);
    expect(fmtArrow(null)).toBe(DASH);
  });
  it("shows whole scores without a decimal and others with one", () => {
    expect(fmtScore(691)).toBe("691");
    expect(fmtScore(683.25)).toBe("683.3");
    expect(fmtPct(87.3)).toBe("87.3");
    expect(fmtPct(100)).toBe("100");
    expect(fmtArrow(9.4)).toBe("9.40");
  });
  it("writes dates the way staff read them", () => {
    expect(fmtDate("2026-07-07")).toBe("7 Jul 2026");
  });
  it("writes ordinals", () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 22, 33].map(ordinal)).toEqual(
      ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "33rd"]);
  });
  it("only follows a same-site path after sign-in", () => {
    expect(safeNext("/archer/AAI-2416?cat=RM70")).toBe("/archer/AAI-2416?cat=RM70");
    expect(safeNext("//evil.com")).toBe("/");
    expect(safeNext("https://evil.com")).toBe("/");
    expect(safeNext(null)).toBe("/");
  });
  it("names the world level a rating sits at", () => {
    expect(worldLevel(87.7)).toBe("Between world #8 and #3 level");
    expect(worldLevel(100)).toBe("At the world #1 level");
    expect(worldLevel(12)).toBe("Below the world #32 level");
  });
});

describe("matchArchers", () => {
  const index = { archers: [
    { id: "AAI-2416", name: "Bommadevara Dhiraj", state: "Delhi", cats: ["RM70"], vbf: false, prov: false },
    { id: "AAI-6563", name: "Juyel Sarkar", state: "West Bengal", cats: ["RM70"], vbf: true, prov: false },
  ] };
  it("matches by name or id, case-insensitively, from two characters", () => {
    expect(matchArchers(index, "dhi").map((a) => a.id)).toEqual(["AAI-2416"]);
    expect(matchArchers(index, "aai-65").map((a) => a.id)).toEqual(["AAI-6563"]);
    expect(matchArchers(index, "d")).toEqual([]);
  });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd webapp && npx vitest run tests/format.test.ts; cd ..`
Expected: FAIL: `Failed to resolve import "../src/lib/format"`

- [ ] **Step 3: Write the types and the pure helpers**

`webapp/src/types.ts`: this mirrors the Python document exactly (Task 6). Change both together.

```ts
export interface RatingPart { score: number | null; points: number | null }
export interface Rating {
  final_points: number | null;
  potential: RatingPart;
  average: RatingPart;
  form: RatingPart;
  competitions: number;
  provisional: boolean;
  benchmark: string | null;
}
export interface BestScore { score: number; day: string; competition: string }
export interface Elimination {
  matches: number; wins: number; losses: number; win_pct: number | null;
  shoot_offs: number; shoot_off_wins: number;
  arrow_avg: { value: number; arrows: number } | null;
  set_points_only: number;
}
export interface RoundRobin {
  matches: number; wins: number; losses: number; win_pct: number | null;
  arrow_avg: { value: number; arrows: number } | null;
}
export interface FormPoint { day: string; value: number }
export interface Stats {
  competitions: number;
  best_12m: BestScore | null;
  best_all: BestScore | null;
  recent_avg: { value: number; n: number } | null;
  qual_arrow_avg: { value: number; rounds: number } | null;
  elimination: Elimination | null;
  round_robin: RoundRobin | null;
  form_line: FormPoint[];
}
export interface ResultRow {
  day: string; competition: string; competition_id: string; archive: "national" | "international";
  filters: string[]; score: number | null; rounds: number; rank: number | null; rank_calculated: boolean;
  finish: number | null; medal: string | null; source: string | null; page: number | null;
  single_distance: boolean; first_distance: number | null; below_floor: boolean;
}
export interface WorldLine { label: string; score: number }
export interface ArcherCategory {
  key: string; label: string; rating: Rating | null; filters: string[];
  stats: Record<string, Stats>; world_lines: WorldLine[]; results: ResultRow[];
}
export interface ArcherDoc {
  aai_id: string; name: string; state: string | null; gender: string | null;
  date_of_birth: string | null; age: number | null; age_category: string | null;
  provisional_id: boolean; vbf: boolean;
  world_rank: { category: string; rank: number; points: number; issued_on: string } | null;
  medals: { gold: number; silver: number; bronze: number };
  last_competed: string | null;
  categories: ArcherCategory[];
}
export interface SearchEntry { id: string; name: string; state: string | null; cats: string[]; vbf: boolean; prov: boolean }
export interface SearchIndex { archers: SearchEntry[] }
```

`webapp/src/lib/format.ts`:

```ts
/** Presentation only. Nothing here derives a statistic; it formats one Python computed. */
export const DASH = "—";
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const missing = (v: number | null | undefined): v is null | undefined => v === null || v === undefined;

export function fmtScore(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  return Number.isInteger(v) ? String(v) : v.toFixed(1);
}

export const fmtPct = fmtScore;

export function fmtArrow(v: number | null | undefined): string {
  return missing(v) ? DASH : v.toFixed(2);
}

export function fmtDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

export function fmtDayMonth(isoDateTime: string): string {
  const d = new Date(isoDateTime);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

export function ordinal(n: number): string {
  const teen = n % 100 >= 11 && n % 100 <= 13;
  const suffix = teen ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
  return `${n}${suffix}`;
}

export function safeNext(raw: string | null): string {
  return raw && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/";
}

/** Which band of the fixed benchmark anchors (50/75/90/100) a rating falls in. */
export function worldLevel(points: number): string {
  if (points >= 100) return "At the world #1 level";
  if (points >= 90) return "Between world #3 and #1 level";
  if (points >= 75) return "Between world #8 and #3 level";
  if (points >= 50) return "Between world #32 and #8 level";
  return "Below the world #32 level";
}
```

`webapp/src/lib/search.ts`:

```ts
import type { SearchEntry, SearchIndex } from "../types";

export function matchArchers(index: SearchIndex, query: string, limit = 8): SearchEntry[] {
  const q = query.trim().toLowerCase();
  if (q.length < 2) return [];
  return index.archers
    .filter((a) => a.name.toLowerCase().includes(q) || a.id.toLowerCase().includes(q))
    .slice(0, limit);
}
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd webapp && npx vitest run tests/format.test.ts; cd ..`
Expected: `7 passed`

- [ ] **Step 5: Write data access, session, theme**

`webapp/src/lib/api.ts`:

```ts
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

export class Unauthorised extends Error {}
export class NotFound extends Error {}

const cache = new Map<string, unknown>();

export async function fetchDoc<T>(kind: string, key: string, filter = "all"): Promise<T> {
  const id = `${kind}|${key}|${filter}`;
  if (cache.has(id)) return cache.get(id) as T;
  const res = await fetch(
    `/api/doc/${encodeURIComponent(kind)}/${encodeURIComponent(key)}?filter=${encodeURIComponent(filter)}`,
    { credentials: "same-origin" },
  );
  if (res.status === 401) throw new Unauthorised();
  if (res.status === 404) throw new NotFound();
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const doc = (await res.json()) as T;
  cache.set(id, doc);
  return doc;
}

export function signInPath(location: { pathname: string; search: string }): string {
  return `/signin?next=${encodeURIComponent(location.pathname + location.search)}`;
}

export interface DocState<T> { data?: T; error?: "not_found" | "failed"; loading: boolean }

/** Fetch a document once per visit; a 401 goes to sign-in and comes back here. */
export function useDoc<T>(kind: string, key: string | undefined, filter = "all"): DocState<T> {
  const navigate = useNavigate();
  const location = useLocation();
  const [state, setState] = useState<DocState<T>>({ loading: true });
  useEffect(() => {
    if (!key) return;
    let live = true;
    setState({ loading: true });
    fetchDoc<T>(kind, key, filter)
      .then((data) => { if (live) setState({ data, loading: false }); })
      .catch((error: unknown) => {
        if (!live) return;
        if (error instanceof Unauthorised) {
          navigate(signInPath(location), { replace: true });
          return;
        }
        setState({ error: error instanceof NotFound ? "not_found" : "failed", loading: false });
      });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, key, filter]);
  return state;
}

export async function postJson(path: string, body: unknown): Promise<{ status: number; body: Record<string, unknown> }> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify(body),
  });
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  return { status: res.status, body: data };
}
```

`webapp/src/lib/session.ts`:

```ts
import { useEffect, useState } from "react";

export type SessionState =
  | { status: "loading" }
  | { status: "in"; email: string; expiresAt: string }
  | { status: "out" };

export function useSession(): SessionState {
  const [state, setState] = useState<SessionState>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetch("/api/auth/session", { credentials: "same-origin" })
      .then(async (res) => {
        if (!live) return;
        if (!res.ok) { setState({ status: "out" }); return; }
        const body = (await res.json()) as { email: string; expires_at: string };
        setState({ status: "in", email: body.email, expiresAt: body.expires_at });
      })
      .catch(() => { if (live) setState({ status: "out" }); });
    return () => { live = false; };
  }, []);
  return state;
}
```

`webapp/src/lib/theme.ts`:

```ts
export type Theme = "night" | "light";
const KEY = "vbf-theme";

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "night";
}

export function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem(KEY, theme); } catch { /* a private window: this visit only */ }
}
```

- [ ] **Step 6: Write the two stylesheets, ported from the mockups**

`webapp/src/styles/tokens.css`: night is mockup A, light is mockup B. `--ink` and `--on-bg2` are for text on the page background; `--card-ink` and `--ink2` are for text inside cards.

```css
:root[data-theme="night"] {
  color-scheme: dark;
  --bg: #070B14; --card: #0E1524; --card-ink: #F3F5FA; --line: rgba(255,255,255,.08);
  --ink: #F3F5FA; --ink2: #8D98B1; --on-bg2: #8D98B1;
  --accent: #FFC400; --kicker: #FFC400; --series: #FFC400;
  --grid: rgba(255,255,255,.07); --world: rgba(255,255,255,.38); --world-t: #B3BDD2;
  --track: rgba(255,255,255,.10); --chip-line: rgba(255,255,255,.14); --chip-ink: #C9D1E3;
  --nav: #8D98B1; --nav-on: #FFC400; --me: rgba(255,196,0,.10);
  --vbf-bg: #FF3B30; --vbf-ink: #FFFFFF; --field: #0B1220; --danger: #FF7A6E;
  --disp: "Barlow Condensed", system-ui, sans-serif;
  --num: "Barlow Condensed", system-ui, sans-serif;
  --body: Inter, system-ui, sans-serif;
  --radius: 10px;
}

:root[data-theme="light"] {
  color-scheme: light;
  --bg: #041532; --card: #FFFFFF; --card-ink: #0A1F4D; --line: rgba(10,31,77,.12);
  --ink: #FFFFFF; --ink2: #5D6D8E; --on-bg2: #B9CBF0;
  --accent: #FFD200; --kicker: #FFD200; --series: #0B5ED7;
  --grid: #E7ECF4; --world: #8E99AF; --world-t: #5D6D8E;
  --track: #E4EAF3; --chip-line: rgba(255,255,255,.28); --chip-ink: #DCE6FF;
  --nav: #B9CBF0; --nav-on: #FFFFFF; --me: #FFF6CC;
  --vbf-bg: #0A1F4D; --vbf-ink: #FFD200; --field: #FFFFFF; --danger: #C62828;
  --disp: "Saira Condensed", system-ui, sans-serif;
  --num: "Saira Condensed", system-ui, sans-serif;
  --body: "Titillium Web", system-ui, sans-serif;
  --radius: 0px;
}
```

`webapp/src/styles/app.css`:

```css
* { box-sizing: border-box; }
html, body { margin: 0; }
body { background: var(--bg); color: var(--ink); font-family: var(--body); font-size: 15px; line-height: 1.5; }
:root[data-theme="light"] body { background: linear-gradient(135deg, #041532 0%, #0A3A88 58%, #0F57C6 100%) fixed; }
a { color: inherit; }
button:focus-visible, a:focus-visible, input:focus-visible, [tabindex]:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.page { max-width: 1240px; margin: 0 auto; padding-bottom: 40px; }

/* app bar */
.bar { display: flex; align-items: center; gap: 20px; padding: 12px 24px; border-bottom: 1px solid var(--line); flex-wrap: wrap; }
:root[data-theme="night"] .bar { background: #04070D; }
:root[data-theme="light"] .bar { background: rgba(0,0,0,.28); border-bottom: 3px solid #FFD200; }
.brand { display: flex; align-items: center; gap: 10px; font-family: var(--disp); font-weight: 800; letter-spacing: .05em; text-transform: uppercase; font-size: 19px; text-decoration: none; white-space: nowrap; color: var(--ink); }
.brand small { font-weight: 600; opacity: .7; font-size: 14px; letter-spacing: .08em; }
.nav { display: flex; gap: 16px; font-size: 13px; }
.nav a { color: var(--nav); text-decoration: none; }
.nav a.active { color: var(--nav-on); font-weight: 600; }
.bar-tools { display: flex; align-items: center; gap: 12px; margin-left: auto; }
.session { font-size: 12px; color: var(--on-bg2); white-space: nowrap; display: flex; align-items: center; gap: 6px; }
.session i { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); }
.icon-btn { background: transparent; border: 1px solid var(--chip-line); color: var(--ink); border-radius: 8px; padding: 6px 10px; font: inherit; font-size: 12px; cursor: pointer; }

/* search */
.search { position: relative; }
.search input { width: 240px; border: 1px solid var(--chip-line); background: transparent; color: var(--ink); border-radius: 8px; padding: 7px 12px; font: inherit; font-size: 13px; }
.search input::placeholder { color: var(--on-bg2); }
.search.big input { width: 100%; font-size: 18px; padding: 14px 18px; }
.search ul { position: absolute; z-index: 10; left: 0; right: 0; top: calc(100% + 4px); list-style: none; margin: 0; padding: 4px; background: var(--card); color: var(--card-ink); border: 1px solid var(--line); border-radius: 8px; box-shadow: 0 12px 30px rgba(0,0,0,.3); max-height: 360px; overflow: auto; }
.search li button { width: 100%; text-align: left; background: none; border: 0; color: inherit; padding: 8px 10px; border-radius: 6px; font: inherit; cursor: pointer; display: flex; justify-content: space-between; gap: 12px; }
.search li button[aria-selected="true"], .search li button:hover { background: var(--me); }
.search li small { color: var(--ink2); }

/* hero */
.hero { display: grid; grid-template-columns: 1.45fr 1fr; gap: 28px; padding: 30px 24px 20px; position: relative; overflow: hidden; }
:root[data-theme="night"] .hero { background: radial-gradient(circle at 86% 46%, rgba(255,196,0,.22), transparent 30%), repeating-radial-gradient(circle at 86% 46%, rgba(255,255,255,.07) 0 1.5px, transparent 1.5px 36px), linear-gradient(180deg, #0C1426, #070B14); }
:root[data-theme="light"] .hero { background: repeating-linear-gradient(115deg, rgba(255,255,255,.035) 0 2px, transparent 2px 26px); }
.kicker { font-size: 12px; letter-spacing: .16em; text-transform: uppercase; color: var(--kicker); font-weight: 700; }
.hero h1 { margin: 10px 0 14px; font-family: var(--disp); text-transform: uppercase; line-height: .9; }
.hero h1 .first { display: block; font-size: .42em; letter-spacing: .08em; color: var(--on-bg2); margin-bottom: 6px; }
.hero h1 .last { display: block; }
:root[data-theme="night"] .hero h1 { font-size: 80px; font-style: italic; font-weight: 800; }
:root[data-theme="light"] .hero h1 { font-size: 60px; font-weight: 800; line-height: 1; }
:root[data-theme="light"] .hero h1 .first { display: inline-block; background: #FFD200; color: #0A1F4D; font-size: 17px; letter-spacing: .14em; padding: 5px 14px 3px; margin: 0; clip-path: polygon(0 0, 100% 0, calc(100% - 12px) 100%, 0 100%); }
:root[data-theme="light"] .hero h1 .last { display: inline-block; background: #FFFFFF; color: #0A1F4D; padding: 6px 44px 2px 18px; clip-path: polygon(0 0, 100% 0, calc(100% - 28px) 100%, 0 100%); }
.chips { display: flex; gap: 8px; flex-wrap: wrap; }
.chips span { font-size: 12.5px; padding: 4px 11px; border-radius: 999px; border: 1px solid var(--chip-line); color: var(--chip-ink); }
.chips .accent { border-color: var(--accent); color: var(--accent); font-weight: 700; }
:root[data-theme="light"] .chips .accent { background: #FFD200; color: #0A1F4D; }
.badge { font-size: 10px; font-weight: 800; letter-spacing: .06em; padding: 2px 6px; border-radius: 3px; background: var(--vbf-bg); color: var(--vbf-ink); vertical-align: 2px; margin-left: 8px; }
.medals { margin-top: 16px; display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 15px; flex-wrap: wrap; }
.medals i { width: 15px; height: 15px; border-radius: 50%; display: inline-block; }
.medals i.g { background: radial-gradient(circle at 35% 35%, #FFE680, #C9960C); }
.medals i.s { background: radial-gradient(circle at 35% 35%, #FAFAFA, #8F959B); margin-left: 10px; }
.medals i.b { background: radial-gradient(circle at 35% 35%, #F0B98A, #9A5B2E); margin-left: 10px; }
.medals em { font-style: normal; font-weight: 500; color: var(--on-bg2); font-size: 13px; margin-left: 6px; }

/* rating */
.rating { align-self: center; position: relative; }
:root[data-theme="light"] .rating { background: #FFFFFF; color: #0A1F4D; padding: 18px 22px 16px; border-left: 6px solid #FFD200; clip-path: polygon(0 0, calc(100% - 26px) 0, 100% 26px, 100% 100%, 0 100%); }
.rl { font-size: 12px; letter-spacing: .14em; text-transform: uppercase; font-weight: 700; opacity: .8; }
.rv { font-family: var(--num); font-size: 96px; line-height: .92; margin: 4px 0 2px; }
:root[data-theme="night"] .rv { color: #FFC400; font-style: italic; font-weight: 800; text-shadow: 0 0 34px rgba(255,196,0,.35); }
:root[data-theme="light"] .rv { font-weight: 800; }
.rs { font-size: 13px; opacity: .8; margin-bottom: 10px; }
.pr { display: grid; grid-template-columns: 70px 1fr 44px; align-items: center; gap: 10px; font-size: 12.5px; margin-top: 8px; }
.pr span { opacity: .75; }
.pr em { font-style: normal; font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; }
.tr { position: relative; height: 8px; background: var(--track); border-radius: 4px; }
.tr i { position: absolute; left: 0; top: 0; bottom: 0; background: var(--series); border-radius: 4px; }
.tr b { position: absolute; top: -3px; bottom: -3px; width: 1px; background: currentColor; opacity: .45; }
.ticks { position: relative; height: 16px; margin: 4px 54px 0 80px; font-size: 10px; opacity: .7; }
.ticks span { position: absolute; transform: translateX(-50%); top: 2px; }
.note { font-size: 12px; opacity: .75; margin-top: 8px; }

/* tabs and the filter */
.tabs, .filters { display: flex; gap: 8px; padding: 0 24px 14px; flex-wrap: wrap; align-items: center; }
.filters label { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: var(--on-bg2); margin-right: 4px; font-weight: 700; }
.pill { font: inherit; font-size: 12.5px; padding: 5px 12px; border: 1px solid var(--chip-line); border-radius: 999px; color: var(--chip-ink); background: transparent; cursor: pointer; }
.pill[aria-pressed="true"] { background: var(--accent); color: #111111; border-color: var(--accent); font-weight: 700; }
:root[data-theme="light"] .pill[aria-pressed="true"] { color: #0A1F4D; }

/* tiles and cards */
.kpis { display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; padding: 0 24px; }
.kpi, .card { background: var(--card); color: var(--card-ink); border: 1px solid var(--line); border-radius: var(--radius); }
.kpi { padding: 14px 16px; }
:root[data-theme="night"] .kpi { background: linear-gradient(180deg, #111B2F, #0B1220); border-top: 2px solid #FFC400; }
:root[data-theme="light"] .kpi { border: 0; border-bottom: 4px solid #0B5ED7; clip-path: polygon(0 0, calc(100% - 16px) 0, 100% 16px, 100% 100%, 0 100%); }
.kpi .k { font-size: 11px; text-transform: uppercase; letter-spacing: .1em; color: var(--ink2); font-weight: 700; }
.kpi .v { font-family: var(--num); font-size: 40px; line-height: 1.05; margin: 6px 0 2px; font-variant-numeric: tabular-nums; }
:root[data-theme="night"] .kpi .v { font-style: italic; font-weight: 700; }
:root[data-theme="light"] .kpi .v { font-weight: 800; }
.kpi .v small { font-size: .5em; margin-left: 2px; }
.kpi .s { font-size: 12px; color: var(--ink2); line-height: 1.35; }
.row2 { display: grid; grid-template-columns: 1.75fr 1fr; gap: 14px; padding: 14px 24px 0; }
.row1 { padding: 14px 24px 0; }
.card { padding: 16px 18px; min-width: 0; }
:root[data-theme="light"] .card { border: 0; clip-path: polygon(0 0, calc(100% - 20px) 0, 100% 20px, 100% 100%, 0 100%); }
.card h3 { margin: 0 0 4px; font-family: var(--disp); text-transform: uppercase; letter-spacing: .06em; font-size: 18px; }
:root[data-theme="night"] .card h3 { font-weight: 800; font-style: italic; }
:root[data-theme="light"] .card h3 { border-left: 5px solid #FFD200; padding-left: 10px; font-weight: 800; }
.card .sub { font-size: 12px; color: var(--ink2); margin: 0 0 10px; }
.legend { display: flex; gap: 16px; flex-wrap: wrap; font-size: 12px; color: var(--ink2); margin-bottom: 6px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.lg-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--series); }
.lg-ring { width: 9px; height: 9px; border-radius: 50%; border: 2px solid var(--series); }
.lg-line { width: 16px; height: 3px; background: var(--series); border-radius: 2px; }
.lg-dash { width: 16px; border-top: 2px dashed var(--world); }

/* chart marks */
.chart text { font-family: var(--body); }
.gl { stroke: var(--grid); }
.ax { fill: var(--ink2); font-size: 11px; }
.wl { stroke: var(--world); stroke-width: 1.2; stroke-dasharray: 5 4; }
.wt { fill: var(--world-t); font-size: 11px; font-weight: 700; }
.form { fill: none; stroke: var(--series); stroke-width: 2.6; stroke-linejoin: round; stroke-linecap: round; }
.pn { fill: var(--series); }
.pi { fill: var(--card); stroke: var(--series); stroke-width: 2; }
.pn:focus, .pi:focus { outline: none; stroke: var(--card-ink); stroke-width: 3; }
.hl { fill: none; stroke: var(--series); stroke-width: 1.5; opacity: .55; }
.ann { fill: var(--card-ink); font-size: 12px; font-weight: 700; }
.empty { color: var(--ink2); font-size: 13px; padding: 24px 0; margin: 0; }

/* target */
.tgt { display: flex; gap: 18px; align-items: center; }
.tgt svg { flex: 0 0 200px; }
.tlist { font-size: 12.5px; line-height: 1.35; display: grid; gap: 10px; }
.tlist div { display: grid; grid-template-columns: 22px 1fr; gap: 8px; align-items: start; }
.tlist b.m { width: 20px; height: 20px; border-radius: 50%; background: #0B0F1A; color: #FFFFFF; font-size: 10px; display: grid; place-items: center; border: 2px solid #FFFFFF; box-shadow: 0 0 0 1px rgba(0,0,0,.3); }
.tlist strong { font-family: var(--num); font-size: 22px; font-weight: 700; display: block; line-height: 1.05; }
.tlist .na { color: var(--ink2); }

/* table */
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
th { text-align: left; font-size: 11px; letter-spacing: .08em; text-transform: uppercase; color: var(--ink2); font-weight: 700; padding: 6px 8px; border-bottom: 1px solid var(--line); white-space: nowrap; }
td { padding: 9px 8px; border-bottom: 1px solid var(--line); vertical-align: middle; }
td.n, th.n { text-align: right; }
td .cn { font-weight: 600; }
td .dt, .muted { color: var(--ink2); font-size: 12px; }
.md { font-size: 11.5px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }
.md.gold { background: #F2C12E; color: #1A1400; }
.md.silver { background: #C8CDD2; color: #16181A; }
.md.bronze { background: #D99A6C; color: #2A1406; }
.calc { color: var(--ink2); font-size: 11px; margin-left: 3px; font-weight: 400; }

/* sign-in, home, states */
.signin { min-height: 100vh; display: grid; place-items: center; padding: 24px 16px; }
.signin-card { width: min(420px, 100%); background: var(--card); color: var(--card-ink); border-radius: var(--radius); padding: 28px; border: 1px solid var(--line); }
.signin-card h1 { font-family: var(--disp); text-transform: uppercase; letter-spacing: .04em; margin: 12px 0 4px; font-size: 30px; }
.signin-card p { color: var(--ink2); font-size: 14px; margin: 0 0 18px; }
.signin-card label { display: block; font-size: 12px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--ink2); margin-bottom: 6px; }
.signin-card input { width: 100%; font: inherit; font-size: 16px; padding: 12px 14px; border-radius: 8px; border: 1px solid var(--line); background: var(--field); color: var(--card-ink); }
.signin-card input.code { font-family: var(--num); font-size: 30px; letter-spacing: .4em; text-align: center; }
.primary { margin-top: 14px; width: 100%; font: inherit; font-weight: 700; font-size: 15px; padding: 12px; border-radius: 8px; border: 0; background: var(--accent); color: #111111; cursor: pointer; }
.primary:disabled { opacity: .6; cursor: default; }
.link { background: none; border: 0; color: var(--ink2); font: inherit; font-size: 13px; text-decoration: underline; cursor: pointer; padding: 0; margin-top: 12px; }
.error { color: var(--danger); font-size: 13px; margin: 10px 0 0; }
.home { padding: 60px 24px; max-width: 760px; margin: 0 auto; }
.home h1 { font-family: var(--disp); text-transform: uppercase; font-size: 44px; margin: 0 0 8px; }
.home p { color: var(--on-bg2); margin: 0 0 22px; }
.loading, .problem { padding: 60px 24px; color: var(--on-bg2); }

@media (max-width: 980px) {
  .hero, .row2 { grid-template-columns: 1fr; }
  .kpis { grid-template-columns: repeat(2, 1fr); }
  .tgt { flex-direction: column; align-items: flex-start; }
  :root[data-theme="night"] .hero h1 { font-size: 56px; }
  :root[data-theme="light"] .hero h1 { font-size: 42px; }
  .bar-tools { width: 100%; margin-left: 0; }
  .search { flex: 1; }
  .search input { width: 100%; }
}
@media (max-width: 520px) {
  .bar, .hero, .tabs, .filters, .kpis, .row1, .row2 { padding-left: 16px; padding-right: 16px; }
  .rv { font-size: 72px; }
  .session { display: none; }
}
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
```

- [ ] **Step 7: Write the shell components and pages**

`webapp/src/components/Brand.tsx`:

```tsx
import { Link } from "react-router";

export function TargetMark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" aria-hidden="true">
      <circle cx="13" cy="13" r="12.5" fill="#fff" />
      <circle cx="13" cy="13" r="10.5" fill="#1a1a1a" />
      <circle cx="13" cy="13" r="8.3" fill="#1C9BD8" />
      <circle cx="13" cy="13" r="6" fill="#E5322D" />
      <circle cx="13" cy="13" r="3.6" fill="#FFD23F" />
      <circle cx="13" cy="13" r="1.2" fill="#1a1a1a" />
    </svg>
  );
}

export function Brand() {
  return (
    <Link to="/" className="brand">
      <TargetMark />VBF <small>Archery</small>
    </Link>
  );
}
```

`webapp/src/components/ThemeSwitch.tsx`:

```tsx
import { useState } from "react";
import { currentTheme, setTheme, type Theme } from "../lib/theme";

export function ThemeSwitch() {
  const [theme, set] = useState<Theme>(currentTheme);
  const next: Theme = theme === "night" ? "light" : "night";
  return (
    <button type="button" className="icon-btn" aria-label={`Switch to ${next} mode`}
      onClick={() => { setTheme(next); set(next); }}>
      {theme === "night" ? "☀ Light" : "☾ Night"}
    </button>
  );
}
```

`webapp/src/components/SearchBox.tsx`:

```tsx
import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useDoc } from "../lib/api";
import { matchArchers } from "../lib/search";
import type { SearchIndex } from "../types";

export function SearchBox({ big = false }: { big?: boolean }) {
  const { data } = useDoc<SearchIndex>("page", "search");
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const results = useMemo(() => (data ? matchArchers(data, query) : []), [data, query]);
  const go = (id: string) => { setQuery(""); navigate(`/archer/${encodeURIComponent(id)}`); };

  return (
    <div className={`search${big ? " big" : ""}`}>
      <input
        type="search" placeholder="Find an archer: name or AAI id" aria-label="Find an archer"
        role="combobox" aria-expanded={results.length > 0} aria-controls="search-results" aria-autocomplete="list"
        value={query}
        onChange={(e) => { setQuery(e.target.value); setActive(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(i + 1, results.length - 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
          else if (e.key === "Enter" && results[active]) go(results[active].id);
          else if (e.key === "Escape") setQuery("");
        }}
      />
      {results.length > 0 && (
        <ul id="search-results" role="listbox">
          {results.map((a, i) => (
            <li key={a.id}>
              <button type="button" role="option" aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()} onClick={() => go(a.id)}>
                <span>{a.name}{a.vbf && <span className="badge">VBF</span>}</span>
                <small>{a.state ? `${a.state} · ` : ""}{a.id}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
```

`webapp/src/components/AppBar.tsx`:

```tsx
import { NavLink } from "react-router";
import { fmtDayMonth } from "../lib/format";
import { Brand } from "./Brand";
import { SearchBox } from "./SearchBox";
import { ThemeSwitch } from "./ThemeSwitch";

export function AppBar({ expiresAt }: { expiresAt: string }) {
  return (
    <header className="bar">
      <Brand />
      <nav className="nav" aria-label="Main">
        <NavLink to="/" end>Home</NavLink>
      </nav>
      <div className="bar-tools">
        <SearchBox />
        <ThemeSwitch />
        <span className="session" title="Sessions last 30 days from sign-in">
          <i />Session ends {fmtDayMonth(expiresAt)}
        </span>
      </div>
    </header>
  );
}
```

`webapp/src/pages/SignIn.tsx`:

```tsx
import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { TargetMark } from "../components/Brand";
import { postJson } from "../lib/api";
import { safeNext } from "../lib/format";

const OFFLINE = "Can't reach the site. Check your connection.";

export function SignIn() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const next = safeNext(params.get("next"));
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function sendCode(event?: FormEvent) {
    event?.preventDefault();
    setBusy(true); setError(null); setInfo(null);
    const res = await postJson("/api/auth/request-code", { email }).catch(() => null);
    setBusy(false);
    if (!res) { setError(OFFLINE); return; }
    if (res.status === 200) {
      setStep("code"); setCode("");
      setInfo(`We sent a 6-digit code to ${String(res.body.email ?? email)}. It expires in 10 minutes.`);
      return;
    }
    setError(String(res.body.message ?? "Something went wrong."));
  }

  async function verify(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(null);
    const res = await postJson("/api/auth/verify", { email, code }).catch(() => null);
    setBusy(false);
    if (!res) { setError(OFFLINE); return; }
    if (res.status === 200) { navigate(next, { replace: true }); return; }
    setError(String(res.body.message ?? "Something went wrong."));
  }

  return (
    <main className="signin">
      <div className="signin-card">
        <TargetMark size={40} />
        <h1>VBF Archery</h1>
        {step === "email" ? (
          <form onSubmit={sendCode}>
            <p>For Vijayi Bharat staff. Sign in with your VBF email and we'll send you a code.</p>
            <label htmlFor="email">VBF email</label>
            <input id="email" type="email" autoComplete="email" required placeholder="name@vijayibharat.org"
              value={email} onChange={(e) => setEmail(e.target.value)} />
            <button className="primary" disabled={busy}>{busy ? "Sending…" : "Send code"}</button>
          </form>
        ) : (
          <form onSubmit={verify}>
            <p>{info}</p>
            <label htmlFor="code">Code</label>
            <input id="code" className="code" inputMode="numeric" autoComplete="one-time-code"
              pattern="[0-9]{6}" maxLength={6} required value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            <button className="primary" disabled={busy || code.length !== 6}>{busy ? "Checking…" : "Sign in"}</button>
            <button type="button" className="link" onClick={() => sendCode()}>Send a new code</button>
            {" · "}
            <button type="button" className="link" onClick={() => { setStep("email"); setError(null); }}>
              Use a different email
            </button>
          </form>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
    </main>
  );
}
```

`webapp/src/pages/Home.tsx`:

```tsx
import { SearchBox } from "../components/SearchBox";

export function Home() {
  return (
    <section className="home">
      <h1>Find an archer</h1>
      <p>Every Indian archer with a result on record, national and international: their rating, their numbers and every competition.</p>
      <SearchBox big />
    </section>
  );
}
```

`webapp/src/pages/NotFound.tsx`:

```tsx
import { Link } from "react-router";

export function NotFound() {
  return (
    <div className="problem">
      <h2>Not found</h2>
      <p>There's nothing at this address. The archer may have no result on record.</p>
      <Link to="/">Back to search</Link>
    </div>
  );
}
```

`webapp/src/pages/Archer.tsx` (a placeholder; Task 13 replaces it):

```tsx
export function Archer() {
  return <div className="loading">Archer page arrives in the next task.</div>;
}
```

`webapp/src/App.tsx`:

```tsx
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router";
import { AppBar } from "./components/AppBar";
import { signInPath } from "./lib/api";
import { useSession } from "./lib/session";
import { Archer } from "./pages/Archer";
import { Home } from "./pages/Home";
import { NotFound } from "./pages/NotFound";
import { SignIn } from "./pages/SignIn";

function Shell() {
  const session = useSession();
  const location = useLocation();
  if (session.status === "loading") return <div className="loading">Checking your session…</div>;
  if (session.status === "out") return <Navigate to={signInPath(location)} replace />;
  return (
    <>
      <AppBar expiresAt={session.expiresAt} />
      <main className="page"><Outlet /></main>
    </>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/signin" element={<SignIn />} />
        <Route element={<Shell />}>
          <Route index element={<Home />} />
          <Route path="archer/:aai" element={<Archer />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
```

`webapp/src/main.tsx` (replaces the placeholder):

```tsx
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/barlow-condensed/700.css";
import "@fontsource/barlow-condensed/800.css";
import "@fontsource/barlow-condensed/700-italic.css";
import "@fontsource/barlow-condensed/800-italic.css";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/saira-condensed/600.css";
import "@fontsource/saira-condensed/700.css";
import "@fontsource/saira-condensed/800.css";
import "@fontsource/titillium-web/400.css";
import "@fontsource/titillium-web/600.css";
import "@fontsource/titillium-web/700.css";
import "./styles/tokens.css";
import "./styles/app.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

- [ ] **Step 8: Typecheck, test, build**

Run: `cd webapp && npm run typecheck && npm test && npm run build; cd ..`
Expected: no errors; every test passes; `dist/` is built with `_headers`.

- [ ] **Step 9: Commit**

```bash
git add webapp/src webapp/tests/format.test.ts
git commit -m "The app shell in both themes, sign-in by code, and archer search" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: The archer page

**Files:**
- Create: `webapp/src/components/FilterBar.tsx`, `webapp/src/components/StatTile.tsx`, `webapp/src/components/RatingBlock.tsx`, `webapp/src/components/ResultsTable.tsx`, `webapp/src/charts/ScoreHistory.tsx`, `webapp/src/charts/ArrowTarget.tsx`
- Modify: `webapp/src/pages/Archer.tsx` (replace the placeholder)

**Interfaces:**
- Consumes: `ArcherDoc` and its parts (Task 12 types, Task 6 contract), `useDoc`, the format helpers, `FILTER_LABELS`.
- Produces: the page at `/archer/:aai?cat=&filter=`.

This task is presentation over data that is already tested, so its check is the browser run in Task 14 rather than unit tests. Typecheck and build gate it here.

- [ ] **Step 1: Write the small components**

`webapp/src/components/FilterBar.tsx`:

```tsx
import { FILTER_LABELS, type Filter } from "../../netlify/lib/filters";

export function FilterBar({ available, value, onChange }: {
  available: string[]; value: string; onChange: (filter: string) => void;
}) {
  if (available.length <= 1) return null;
  return (
    <div className="filters" role="group" aria-label="Competitions">
      <label>Competitions</label>
      {available.map((f) => (
        <button key={f} type="button" className="pill" aria-pressed={f === value} onClick={() => onChange(f)}>
          {FILTER_LABELS[f as Filter] ?? f}
        </button>
      ))}
    </div>
  );
}
```

`webapp/src/components/StatTile.tsx`:

```tsx
import { DASH } from "../lib/format";

export function StatTile({ label, value, unit, sub }: { label: string; value: string; unit?: string; sub?: string }) {
  return (
    <div className="kpi">
      <div className="k">{label}</div>
      <div className="v">{value}{unit && value !== DASH && <small>{unit}</small>}</div>
      {sub && <div className="s">{sub}</div>}
    </div>
  );
}
```

`webapp/src/components/RatingBlock.tsx`:

```tsx
import { DASH, fmtScore, worldLevel } from "../lib/format";
import type { Rating, RatingPart } from "../types";

const ANCHORS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];

export function RatingBlock({ rating }: { rating: Rating | null }) {
  if (!rating || rating.final_points === null) {
    return (
      <div className="rating">
        <div className="rl">Rating · Final Points</div>
        <div className="rv">{DASH}</div>
        <div className="rs">No rating in this category: no full 720 round in the last two years.</div>
      </div>
    );
  }
  const parts: [string, RatingPart][] = [["Potential", rating.potential], ["Average", rating.average], ["Form", rating.form]];
  return (
    <div className="rating">
      <div className="rl">Rating · Final Points{rating.provisional ? " · provisional" : ""}</div>
      <div className="rv">{fmtScore(rating.final_points)}</div>
      <div className="rs">
        {worldLevel(rating.final_points)} · {rating.competitions} competition{rating.competitions === 1 ? "" : "s"} in 2 years
      </div>
      {parts.map(([name, part]) => (
        <div className="pr" key={name}>
          <span>{name}</span>
          <div className="tr">
            <i style={{ width: `${Math.min(part.points ?? 0, 100)}%` }} />
            {ANCHORS.map((a) => <b key={a.at} style={{ left: `${a.at}%` }} />)}
          </div>
          <em>{fmtScore(part.points)}</em>
        </div>
      ))}
      <div className="ticks">{ANCHORS.map((a) => <span key={a.at} style={{ left: `${a.at}%` }}>{a.label}</span>)}</div>
      <div className="note">
        The VBF rating, not the AAI ranking. It ignores the competition filter.
        {rating.provisional ? " Provisional: fewer than 3 competitions." : ""}
      </div>
    </div>
  );
}
```

`webapp/src/components/ResultsTable.tsx`:

```tsx
import { DASH, fmtDate, fmtScore, ordinal } from "../lib/format";
import type { ResultRow } from "../types";

function Score({ r }: { r: ResultRow }) {
  if (r.single_distance) return <span className="muted">{r.first_distance ?? DASH} · one distance</span>;
  if (r.below_floor) return <span className="muted">{fmtScore(r.score)} · below 400</span>;
  return <b>{fmtScore(r.score)}{r.rounds > 1 && <span className="calc">avg of {r.rounds}</span>}</b>;
}

function Finish({ r }: { r: ResultRow }) {
  if (r.medal) return <span className={`md ${r.medal.toLowerCase()}`}>{r.medal}</span>;
  return r.finish ? <b>{ordinal(r.finish)}</b> : <>{DASH}</>;
}

export function ResultsTable({ rows }: { rows: ResultRow[] }) {
  if (rows.length === 0) return <p className="empty">No qualification results for this filter.</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Competition</th><th className="n">Score</th><th>Rank → Finish</th><th>Source</th></tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.competition_id}:${i}`}>
              <td>
                <div className="cn">{r.competition}</div>
                <div className="dt">{fmtDate(r.day)} · {r.archive === "national" ? "National" : "International"}</div>
              </td>
              <td className="n"><Score r={r} /></td>
              <td>
                {r.rank ? <>Q{r.rank}{r.rank_calculated && <span className="calc" title="Calculated: the page printed no rank">calc.</span>}</> : DASH}
                {" → "}<Finish r={r} />
              </td>
              <td className="muted">{r.source ?? DASH}{r.page ? `, p. ${r.page}` : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

- [ ] **Step 2: Write the two charts**

`webapp/src/charts/ScoreHistory.tsx`:

```tsx
import { scaleLinear, scaleUtc } from "d3-scale";
import { line } from "d3-shape";
import { MONTHS, fmtDate, fmtScore } from "../lib/format";
import type { BestScore, FormPoint, ResultRow, WorldLine } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 104, t: 16, b: 30 };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

/** Every counted 720 round in the filter, the Form line, and the world qualifying scores. */
export function ScoreHistory({ results, formLine, worldLines, filter, best }: {
  results: ResultRow[]; formLine: FormPoint[]; worldLines: WorldLine[]; filter: string; best: BestScore | null;
}) {
  const points = results.filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor && !r.single_distance);
  if (points.length === 0) return <p className="empty">No full 720 round for this filter.</p>;

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = [...points.map((p) => p.score as number), ...worldLines.map((l) => l.score)];
  const lo = Math.floor((Math.min(...values) - 5) / 10) * 10;
  const hi = Math.ceil((Math.max(...values) + 5) / 10) * 10;
  const times = points.map((p) => utc(p.day).getTime());
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const formPath = line<FormPoint>().x((p) => x(utc(p.day))).y((p) => y(p.value))(formLine) ?? "";
  const bestPoint = best ? points.find((p) => p.day === best.day && Math.round((p.score as number) * 10) === Math.round(best.score * 10)) : undefined;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Qualification scores over time: ${points.length} rounds`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">
          {MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}
        </text>
      ))}
      {worldLines.map((l) => (
        <g key={l.label}>
          <line className="wl" x1={M.l} x2={W - M.r} y1={y(l.score)} y2={y(l.score)} />
          <text className="wt" x={W - M.r + 8} y={y(l.score) + 4}>{l.label} · {Math.round(l.score)}</text>
        </g>
      ))}
      {formLine.length > 1 && <path className="form" d={formPath} />}
      {points.map((p, i) => {
        const label = `${p.competition}, ${fmtDate(p.day)}: ${fmtScore(p.score)}`;
        return (
          <circle key={i} className={p.archive === "national" ? "pn" : "pi"} cx={x(utc(p.day))} cy={y(p.score as number)}
            r={4.6} tabIndex={0} aria-label={label}>
            <title>{label}</title>
          </circle>
        );
      })}
      {bestPoint && best && (
        <g>
          <circle className="hl" cx={x(utc(bestPoint.day))} cy={y(best.score)} r={10} />
          <text className="ann" x={x(utc(bestPoint.day)) + 14} y={y(best.score) + 4}>{fmtScore(best.score)} · best</text>
        </g>
      )}
    </svg>
  );
}
```

`webapp/src/charts/ArrowTarget.tsx`:

```tsx
import { DASH, fmtArrow } from "../lib/format";

const C = 100;
const W = 18;
const RINGS: [number, string][] = [[6, "#1C9BD8"], [7, "#E5322D"], [8, "#E5322D"], [9, "#FFD23F"], [10, "#FFD23F"]];

/** Places an average on the face: a ring's middle is its value, so 9.5 sits on the 9/10 line. */
function Marker({ value, degrees, letter }: { value: number | null; degrees: number; letter: string }) {
  if (value === null) return null;
  const r = Math.min(Math.max(0, (10.5 - value) * W), 5 * W);
  const a = (degrees * Math.PI) / 180;
  const x = C + r * Math.cos(a);
  const y = C + r * Math.sin(a);
  return (
    <g>
      <circle cx={x} cy={y} r={9} fill="#0B0F1A" stroke="#fff" strokeWidth={2} />
      <text x={x} y={y + 3.5} textAnchor="middle" fontSize={9.5} fontWeight={800} fill="#fff">{letter}</text>
    </g>
  );
}

function Entry({ letter, value, label }: { letter: string; value: number | null; label: string }) {
  return (
    <div>
      <b className="m" style={value === null ? { opacity: 0.35 } : undefined}>{letter}</b>
      <span className={value === null ? "na" : undefined}><strong>{fmtArrow(value)}</strong>{label}</span>
    </div>
  );
}

export function ArrowTarget({ qual, roundRobin, matches, setOnly }: {
  qual: number | null; roundRobin: number | null; matches: number | null; setOnly: number;
}) {
  return (
    <div className="tgt">
      <svg viewBox="0 0 200 200" width="200" height="200" role="img" aria-label="Arrow averages placed on the target face">
        {RINGS.map(([k, colour]) => <circle key={k} cx={C} cy={C} r={(11 - k) * W} fill={colour} stroke="rgba(0,0,0,.28)" />)}
        <circle cx={C} cy={C} r={W / 2} fill="none" stroke="rgba(0,0,0,.28)" />
        {[6, 7, 8, 9].map((k) => (
          <text key={k} x={C - (10.5 - k) * W} y={C + 4} textAnchor="middle" fontSize={10} fontWeight={700}
            fill={k >= 9 ? "#5a4700" : "#fff"}>{k}</text>
        ))}
        <Marker value={qual} degrees={-55} letter="Q" />
        <Marker value={roundRobin} degrees={35} letter="R" />
        <Marker value={matches} degrees={125} letter="M" />
      </svg>
      <div className="tlist">
        <Entry letter="Q" value={qual} label="Qualification · last 12 months" />
        <Entry letter="R" value={roundRobin} label="Round robin" />
        <Entry letter="M" value={matches} label="Elimination matches" />
        {setOnly > 0 && (
          <div>
            <b className="m" style={{ opacity: 0.35 }}>N</b>
            <span className="na"><strong>{DASH}</strong>
              {setOnly} match{setOnly === 1 ? "" : "es"} with set points only, so no arrow scores</span>
          </div>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Write the page**

`webapp/src/pages/Archer.tsx` (replaces the placeholder):

```tsx
import { useParams, useSearchParams } from "react-router";
import { ArrowTarget } from "../charts/ArrowTarget";
import { ScoreHistory } from "../charts/ScoreHistory";
import { FilterBar } from "../components/FilterBar";
import { RatingBlock } from "../components/RatingBlock";
import { ResultsTable } from "../components/ResultsTable";
import { StatTile } from "../components/StatTile";
import { useDoc } from "../lib/api";
import { DASH, fmtArrow, fmtDate, fmtPct, fmtScore } from "../lib/format";
import type { ArcherDoc } from "../types";
import { NotFound } from "./NotFound";

export function Archer() {
  const { aai } = useParams();
  const [params, setParams] = useSearchParams();
  const { data, error, loading } = useDoc<ArcherDoc>("archer", aai);

  if (loading) return <div className="loading">Loading the archer…</div>;
  if (error === "not_found") return <NotFound />;
  if (error || !data) return <div className="problem">The archer couldn't be loaded. Try again in a minute.</div>;

  const category = data.categories.find((c) => c.key === params.get("cat")) ?? data.categories[0];
  if (!category) return <div className="problem">No results on record for this archer.</div>;
  const requested = params.get("filter") ?? "all";
  const filter = category.filters.includes(requested) ? requested : "all";
  const stats = category.stats[filter];
  const e = stats?.elimination ?? null;
  const rr = stats?.round_robin ?? null;

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v === null) next.delete(k); else next.set(k, v);
    }
    setParams(next, { replace: true });
  };

  const words = data.name.split(" ");
  const last = words.pop() ?? data.name;
  const lead = words.join(" ");

  return (
    <>
      <section className="hero">
        <div className="who">
          <div className="kicker">{category.label}{data.age_category ? ` · ${data.age_category}` : ""}</div>
          <h1>{lead && <span className="first">{lead}</span>}<span className="last">{last}</span></h1>
          <div className="chips">
            <span>{data.aai_id}</span>
            {data.state && <span>{data.state}</span>}
            {data.age !== null && <span>Age {data.age}{data.date_of_birth ? ` · born ${fmtDate(data.date_of_birth)}` : ""}</span>}
            {data.world_rank && <span className="accent">World #{data.world_rank.rank}</span>}
            {data.vbf && <span className="accent">VBF squad</span>}
            {data.provisional_id && <span>Not on the AAI roster</span>}
          </div>
          <div className="medals">
            <i className="g" />{data.medals.gold}<i className="s" />{data.medals.silver}<i className="b" />{data.medals.bronze}
            <em>national medals{data.last_competed ? ` · last competed ${fmtDate(data.last_competed)}` : ""}</em>
          </div>
        </div>
        <RatingBlock rating={category.rating} />
      </section>

      {data.categories.length > 1 && (
        <div className="tabs" role="group" aria-label="Categories">
          {data.categories.map((c) => (
            <button key={c.key} type="button" className="pill" aria-pressed={c.key === category.key}
              onClick={() => update({ cat: c.key, filter: null })}>{c.label}</button>
          ))}
        </div>
      )}

      <FilterBar available={category.filters} value={filter}
        onChange={(f) => update({ filter: f === "all" ? null : f })} />

      <section className="kpis">
        <StatTile label="Best · 12 months" value={fmtScore(stats?.best_12m?.score)}
          sub={stats?.best_12m ? `${stats.best_12m.competition} · ${fmtDate(stats.best_12m.day)}` : "no full round in 12 months"} />
        <StatTile label="Best ever" value={fmtScore(stats?.best_all?.score)}
          sub={stats?.best_all ? fmtDate(stats.best_all.day) : undefined} />
        <StatTile label="Recent average" value={fmtScore(stats?.recent_avg?.value)}
          sub={stats?.recent_avg ? `latest ${stats.recent_avg.n} round${stats.recent_avg.n === 1 ? "" : "s"}` : undefined} />
        <StatTile label="Qual. arrow avg" value={fmtArrow(stats?.qual_arrow_avg?.value)}
          sub={stats?.qual_arrow_avg ? `${stats.qual_arrow_avg.rounds} rounds · last 12 months` : "no round in 12 months"} />
        <StatTile label="Elimination" value={fmtPct(e?.win_pct)} unit="%"
          sub={e ? `${e.wins}–${e.losses}${e.win_pct === null ? " · win % from 6 matches" : ""}${e.shoot_offs ? ` · shoot-offs ${e.shoot_off_wins}/${e.shoot_offs}` : ""}` : "no matches"} />
        <StatTile label="Round robin" value={fmtPct(rr?.win_pct)} unit="%"
          sub={rr ? `${rr.wins}–${rr.losses} in selection trials` : "no round-robin matches"} />
      </section>

      <section className="row2">
        <div className="card">
          <h3>Score history</h3>
          <p className="sub">Every full 720 round, against the scores that qualify at world events</p>
          <div className="legend">
            <span><i className="lg-dot" />National</span>
            <span><i className="lg-ring" />International</span>
            <span><i className="lg-line" />Form · mean of the latest 4</span>
            <span><i className="lg-dash" />World qualifying score</span>
          </div>
          <ScoreHistory results={category.results} formLine={stats?.form_line ?? []}
            worldLines={category.world_lines} filter={filter} best={stats?.best_all ?? null} />
        </div>
        <div className="card">
          <h3>Arrow average</h3>
          <p className="sub">Where the average arrow lands, by stage</p>
          <ArrowTarget qual={stats?.qual_arrow_avg?.value ?? null} roundRobin={rr?.arrow_avg?.value ?? null}
            matches={e?.arrow_avg?.value ?? null} setOnly={e?.set_points_only ?? 0} />
        </div>
      </section>

      <section className="row1">
        <div className="card">
          <h3>Results</h3>
          <p className="sub">Qualification rank → where they finished{filter !== "all" ? "" : ` · ${DASH} means none on record`}</p>
          <ResultsTable rows={category.results.filter((r) => r.filters.includes(filter))} />
        </div>
      </section>
    </>
  );
}
```

- [ ] **Step 4: Typecheck, test, build**

Run: `cd webapp && npm run typecheck && npm test && npm run build; cd ..`
Expected: no errors; every test passes; the build succeeds.

- [ ] **Step 5: Commit**

```bash
git add webapp/src
git commit -m "The archer page: rating, filtered numbers, score history and arrows on the target" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: Run it end to end, locally, and write it down

**Files:**
- Modify: `.claude/launch.json` (add the `vbf-webapp` configuration)
- Modify: `README.md` (add a short "Staff webapp" section)

**Interfaces:**
- Consumes: everything above.
- Produces: proof that Plan 1's goal is met.

- [ ] **Step 1: Add the preview configuration**

Add this entry to the `configurations` array in `.claude/launch.json`, keeping `archery-intel`:

```json
{
  "name": "vbf-webapp",
  "runtimeExecutable": "cmd",
  "runtimeArgs": ["/c", "npm --prefix webapp run dev:netlify"],
  "port": 8888
}
```

- [ ] **Step 2: Local role, secrets and a fresh publish**

Run:

```bash
"$PY" -m webapp_publisher devenv
git check-ignore -v webapp/.env
"$PY" -m webapp_publisher
```

Expected:
- `wrote ...webapp\.env`;
- `.gitignore:<n>:.env webapp/.env`, which proves the file is ignored;
- `Published run 2.`

Do not print or paste the contents of `webapp/.env`.

- [ ] **Step 3: Start the site and prove the routing**

Start it with the preview tool (`preview_start` with name `vbf-webapp`), then run:

```bash
curl -s -i http://localhost:8888/api/auth/session | head -5
curl -s -i http://localhost:8888/api/doc/archer/AAI-2416 | head -5
```

Expected: both return `HTTP/1.1 401` with a JSON body `{"error":"signin"}`. **If either returns the HTML of `index.html`,** the SPA rewrite is shadowing the functions. Stop and report it rather than guessing at a fix.

- [ ] **Step 4: Sign in, in the browser**

1. Open `http://localhost:8888/`. It redirects to `/signin?next=%2F`.
2. Enter `someone@gmail.com` → the message "Only @vijayibharat.org addresses can sign in."
3. Enter the operator's address, `dixit.anshuman@vijayibharat.org` → the code step.
4. Read the code from the server log (`preview_logs` with search `[dev mail]`). Enter one wrong code first → "That code isn't right. 4 tries left." Then enter the right code → Home.
5. The top bar shows "Session ends <30 days from today>".

Check the database recorded it without the code:

```bash
"$PY" -c "from database.connection import fetch_all; print(fetch_all('select outcome, count(*) from webapp_auth.sign_ins group by 1 order by 1')); print(fetch_all('select count(*) from webapp_auth.sessions'))"
```

Expected: `code_sent`, `refused_domain`, `signed_in` and `wrong_code` counts; one session or more.

- [ ] **Step 5: Walk the archer page**

1. Type "dhiraj" in the search and pick **Bommadevara Dhiraj**.
2. Confirm: the rating matches Task 7's printed Final Points; World #4; medals; the six tiles; the score history with world lines and a Form line; the target with Q, R and M markers; the results table with medal chips.
3. Click the filters **NRT**, **World Cup** and **All international**. The tiles, chart points and table all change, the rating does not, and the URL carries `?filter=`.
4. Open an archer with a provisional id (search `PROV-`) and an archer with two categories; both render without errors.
5. Check `read_console_messages` for errors: expect none.

- [ ] **Step 6: Both themes, and a phone**

Take screenshots as proof:
- Dhiraj in night mode at desktop width;
- the same page after the theme switch (light mode);
- light mode at the `mobile` preset.

At phone width, confirm there is no horizontal page scroll (`document.documentElement.scrollWidth <= innerWidth` through `javascript_tool`), the results table scrolls inside its own box, and the tiles stack in two columns. Reset the viewport to `desktop` afterwards.

- [ ] **Step 7: Add the README section**

Append this to `README.md`:

````markdown
## Staff webapp (in progress)

A sign-in-only site for VBF staff: every Indian archer, their rating, their
numbers and every competition. Specs and plans are in `docs/superpowers/`.

Local development:

```bash
.venv/Scripts/python.exe -m webapp_publisher migrate   # the site's schemas, once
.venv/Scripts/python.exe -m webapp_publisher devenv    # local site role + webapp/.env
.venv/Scripts/python.exe -m webapp_publisher           # build the page documents
cd webapp && npm install && npm run dev:netlify        # http://localhost:8888
```

In development the sign-in code is printed in the server log, never emailed.
Every number is computed by `webapp_publisher/`; the site only displays it.
````

- [ ] **Step 8: Run everything one last time**

Run:

```bash
"$PY" -m pytest -q
cd webapp && npm run typecheck && npm test && npm run build; cd ..
```

Expected: all Python tests pass; the webapp has no type errors, every test passes, and the build succeeds.

- [ ] **Step 9: Commit**

```bash
git add .claude/launch.json README.md
git commit -m "Plan 1 runs end to end: sign in locally and open any archer" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
