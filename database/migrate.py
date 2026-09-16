"""Forward-only SQL migrations.

    python -m database.migrate                  apply anything outstanding
    python -m database.migrate --status         list without applying
    python -m database.migrate --create         create the database first, if missing
    python -m database.migrate --cloud --status the same list, for the cloud database
    python -m database.migrate --cloud          apply outstanding additive migrations to the cloud

Files live in ``db/migrations`` and are named ``NNNN_description.sql``. Each is
applied once, inside a transaction, and recorded in ``schema_migrations`` with a
checksum - so an already-applied file that later changes on disk is reported
rather than silently ignored.

There is no down-migration. Undoing a schema change means writing the next
migration, which keeps a live database and a fresh one on the same path.
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql as pgsql

from database.settings import PROJECT_ROOT, ConfigError, DatabaseSettings, redact

MIGRATIONS_DIR = PROJECT_ROOT / "db" / "migrations"

TRACKING_TABLE = """
create table if not exists schema_migrations (
    version     text primary key,
    filename    text        not null,
    checksum    char(64)    not null,
    applied_at  timestamptz not null default now(),
    duration_ms integer
)
"""

_RULE = "=" * 70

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


@dataclass(frozen=True)
class Migration:
    version: str
    path: Path
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


def discover() -> list[Migration]:
    """Every migration on disk, in version order."""
    if not MIGRATIONS_DIR.exists():
        return []
    out: list[Migration] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        version = path.stem.split("_", 1)[0]
        if not version.isdigit():
            raise ConfigError(
                f"{path.name} does not start with a numeric version "
                f"(expected NNNN_description.sql)"
            )
        out.append(
            Migration(version=version, path=path, sql=path.read_text(encoding="utf-8"))
        )
    versions = [m.version for m in out]
    duplicates = {v for v in versions if versions.count(v) > 1}
    if duplicates:
        raise ConfigError(f"duplicate migration version(s): {sorted(duplicates)}")
    return out


def applied(conn: psycopg.Connection) -> dict[str, str]:
    """version -> checksum, for everything already applied."""
    with conn.cursor() as cur:
        cur.execute(TRACKING_TABLE)
        cur.execute("select version, checksum from schema_migrations")
        return {row[0]: row[1] for row in cur.fetchall()}


def ensure_database(settings: DatabaseSettings) -> bool:
    """Create the target database if it does not exist. Returns True if created.

    ``create database`` cannot run inside a transaction and cannot run from
    inside the database being created, so this connects to ``postgres`` in
    autocommit mode. It is a separate, explicitly requested step because
    creating a database is not something a migration run should do by surprise.
    """
    name = settings.database_name
    with psycopg.connect(settings.admin_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("select 1 from pg_database where datname = %s", (name,))
            if cur.fetchone():
                return False
            # The name comes from our own settings, not from user input, but it
            # is still quoted rather than interpolated.
            cur.execute(
                pgsql.SQL("create database {} encoding 'UTF8'").format(
                    pgsql.Identifier(name)
                )
            )
    return True


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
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

    migrations = discover()
    if not migrations:
        print(f"  no migrations found in {MIGRATIONS_DIR}")
        return 0

    if create:
        try:
            if ensure_database(settings):
                print(f"  created database {settings.database_name}")
            else:
                print(f"  database {settings.database_name} already exists")
        except psycopg.Error as exc:
            print(f"\n  could not create the database: {exc}\n", file=sys.stderr)
            return 1

    try:
        conn = psycopg.connect(url)
    except psycopg.OperationalError as exc:
        detail = str(exc).strip().splitlines()[0]
        print(f"\n  cannot connect: {detail}")
        print("\n  If the database does not exist yet, run with --create.\n")
        return 1

    with conn:
        done = applied(conn)
        conn.commit()

        # A file that changed after being applied is a real hazard: the database
        # and the repository now disagree and nothing would tell you.
        drifted = [
            m for m in migrations if m.version in done and done[m.version] != m.checksum
        ]
        for m in drifted:
            print(
                f"  [WARN] {m.path.name} has changed since it was applied. "
                f"Write a new migration instead of editing this one."
            )

        pending = [m for m in migrations if m.version not in done]
        print(f"  {len(done)} applied, {len(pending)} pending\n")

        for m in migrations:
            mark = "applied" if m.version in done else "PENDING"
            print(f"    [{mark:>7}] {m.path.name}")

        if status_only or not pending:
            print("\n" + _RULE)
            print(
                "  MIGRATIONS: UP TO DATE"
                if not pending
                else "  MIGRATIONS: STATUS ONLY, NOTHING APPLIED"
            )
            print(_RULE)
            return 0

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

        print()
        for m in pending:
            print(f"  applying {m.path.name} ...", end=" ", flush=True)
            try:
                with conn.transaction():
                    with conn.cursor() as cur:
                        cur.execute("select clock_timestamp()")
                        start = cur.fetchone()[0]
                        cur.execute(m.sql)
                        cur.execute("select clock_timestamp()")
                        end = cur.fetchone()[0]
                        ms = int((end - start).total_seconds() * 1000)
                        cur.execute(
                            "insert into schema_migrations "
                            "(version, filename, checksum, duration_ms) "
                            "values (%s, %s, %s, %s)",
                            (m.version, m.path.name, m.checksum, ms),
                        )
            except Exception as exc:  # noqa: BLE001
                print("FAILED")
                detail = str(exc).strip().splitlines()[0] if str(exc) else repr(exc)
                print(f"\n  {m.path.name}: {detail}")
                print(
                    "\n  The migration was rolled back; the database is "
                    "unchanged by it."
                )
                print("\n" + _RULE)
                print("  MIGRATIONS: FAILED")
                print(_RULE)
                return 1
            print(f"ok ({ms} ms)")

    print("\n" + _RULE)
    print("  MIGRATIONS: SUCCESS")
    print(_RULE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
