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
from psycopg.rows import dict_row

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


TARGETS = {"live": "SITE_DATABASE_URL", "staging": "STAGING_SITE_DATABASE_URL"}


def site_url(target: str = "live") -> str:
    """The site database for ``target``: ``live`` serves BullsAi, ``staging`` the testing URL."""
    if target not in TARGETS:
        raise MigrationError(f"The target must be one of {', '.join(TARGETS)}, not {target!r}.")
    name = TARGETS[target]
    url = os.environ.get(name, "").strip()
    if not url:
        raise MigrationError(
            f"{name} is not set in .env. The {target} site database's owner "
            "connection string belongs there, never in chat or in git.")
    if target == "staging" and url == os.environ.get(TARGETS["live"], "").strip():
        raise MigrationError(
            "STAGING_SITE_DATABASE_URL is the same as SITE_DATABASE_URL, so a staging "
            "push would change the live site. Point it at the Neon staging branch.")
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


#: Memberships that would make the site's own role far more than a reader. The
#: Neon console hands out neon_superuser when it creates a role, which is why the
#: site's role is created with ensure_role instead.
ELEVATED = ("neon_superuser", "pg_write_all_data", "pg_read_all_data", "rds_superuser")


def elevated_memberships(conn: psycopg.Connection) -> list[str]:
    """The ELEVATED roles *SITE_ROLE* is a member of, directly or by inheritance.

    Rows are read by name, so the connection must use ``row_factory=dict_row``.
    The walk is recursive: a role granted a role that holds an elevated one is
    just as elevated as one granted it directly.
    """
    rows = conn.execute(
        """
        with recursive held(oid) as (
            select m.roleid
              from pg_auth_members m
              join pg_roles r on r.oid = m.member
             where r.rolname = %s
            union
            select m.roleid
              from pg_auth_members m
              join held h on h.oid = m.member
        )
        select distinct g.rolname
          from held h
          join pg_roles g on g.oid = h.oid
         where g.rolname = any(%s)
        """,
        (SITE_ROLE, list(ELEVATED)),
    ).fetchall()
    return sorted(row["rolname"] for row in rows)


def grant(url: str) -> None:
    """Apply grants.sql to a role that holds nothing it should not."""
    with psycopg.connect(url, row_factory=dict_row) as conn:
        if not _role_exists(conn):
            raise MigrationError(
                f"Role {SITE_ROLE} does not exist yet. Create it with "
                f"`python -m webapp_publisher devenv` locally, or with "
                f"migrate.ensure_role() on the site project - never in the Neon "
                f"console, which would add neon_superuser.")
        elevated = elevated_memberships(conn)
        if elevated:
            raise MigrationError(
                f"Role {SITE_ROLE} is a member of {', '.join(elevated)} and must "
                f"not be: the site's own connection would inherit far more than "
                f"reading documents. Drop those memberships, or drop the role and "
                f"recreate it with migrate.ensure_role(), then grant again.")
        conn.execute(GRANTS_FILE.read_text(encoding="utf-8"))
