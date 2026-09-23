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
