"""Keeping the cloud in step with the local archive.

**One way, always.** Local Postgres is the system of record: National Hero and
International Superstar write to it, every hand correction lands there, and the
Excel masters behind it are what the federation actually owns. The cloud is a
read replica for the deployed application. Nothing here ever reads the cloud
and writes it back, and a table that exists only in the cloud is reported as a
fault rather than preserved.

**How it decides what to send.** Row counts alone are not enough: correcting a
misprinted athlete id changes a row without changing the count, and that is
precisely the kind of change this archive receives. So every table small enough
to afford it carries a content checksum - an md5 over the whole table - and a
table is resent when either its count or its checksum differs.

Above `CHECKSUM_ROW_LIMIT` the checksum costs more than it is worth, and those
tables are compared on their row count alone. That is a real limitation and
`--status` says so rather than implying certainty it does not have. It is also
a narrow one: the only tables that large are the World Archery ones, and
International Superstar appends to them rather than editing them, so a change
that leaves the count identical is not a shape this data takes. `--all` forces
everything regardless, and is the answer whenever that assumption is in doubt.

**Schema drift stops the run.** If the cloud is missing a migration the local
database has applied, its tables are the wrong shape and copying rows into them
would either fail or silently write to a stale schema. Data Singh refuses, and
names the rebuild command instead of improvising.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import psycopg
from psycopg import sql

from cloud_sync import copy_table
from database.migrate import applied, discover
from database.settings import DatabaseSettings, redact
from migrate_to_cloud import EXCLUDED_TABLES, cloud_url

__all__ = ["Plan", "TableState", "survey", "sync"]

#: Above this, an md5 of the whole table costs more than it tells us.
CHECKSUM_ROW_LIMIT = 100_000


@dataclass(slots=True)
class TableState:
    name: str
    local_rows: int = 0
    cloud_rows: int | None = None
    local_sum: str = ""
    cloud_sum: str = ""
    checksummed: bool = False
    excluded: bool = False

    @property
    def missing(self) -> bool:
        return self.cloud_rows is None

    @property
    def differs(self) -> bool:
        if self.excluded:
            return False
        if self.missing:
            return True
        if self.local_rows != self.cloud_rows:
            return True
        return bool(self.checksummed and self.local_sum != self.cloud_sum)

    @property
    def reason(self) -> str:
        if self.excluded:
            return "not mirrored by decision"
        if self.missing:
            return "absent from the cloud"
        if self.local_rows != self.cloud_rows:
            return f"{self.cloud_rows:,} rows there, {self.local_rows:,} here"
        if self.checksummed and self.local_sum != self.cloud_sum:
            return "same row count, different contents"
        return "in step"


@dataclass(slots=True)
class Plan:
    tables: list[TableState] = field(default_factory=list)
    missing_migrations: list[str] = field(default_factory=list)
    orphan_tables: list[str] = field(default_factory=list)

    @property
    def stale(self) -> list[TableState]:
        return [t for t in self.tables if t.differs]

    @property
    def shrunk(self) -> list[TableState]:
        """Tables holding fewer rows here than there.

        **This sync cannot delete.** It adds and it updates; a row that is gone
        from the local archive stays in the cloud forever. So a table that has
        shrunk cannot be reconciled by copying, and trying is worse than
        refusing: on 2026-09-02 removing eighteen duplicate athletes renumbered
        every athlete above them, thirteen child tables were refreshed with the
        new numbering, and `athletes` then failed on its unique key - leaving a
        cloud whose `qualification_results` pointed at the old ids. Nothing was
        orphaned, because the stale rows were still there to be found, so every
        foreign key held and every row resolved to the wrong archer.
        """
        return [t for t in self.tables
                if not t.excluded and t.cloud_rows is not None
                and t.local_rows < t.cloud_rows]

    @property
    def blocked(self) -> bool:
        return bool(self.missing_migrations)


# ---------------------------------------------------------------------------
# Surveying both ends
# ---------------------------------------------------------------------------


def _tables(conn: psycopg.Connection) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("""
            select c.relname from pg_class c
            join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relkind = 'r'
            order by 1
        """)
        return [r[0] for r in cur.fetchall()]


def _count(conn: psycopg.Connection, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(sql.SQL("select count(*) from public.{}").format(
            sql.Identifier(table)))
        return int(cur.fetchone()[0])


#: Rendering settings pinned before any checksum. A row is hashed through
#: ``t::text``, so anything that changes how a value renders changes the hash
#: without changing the data. The first version of this reported 21 tables as
#: "same row count, different contents" on a mirror that had just been verified
#: row for row: the local server renders timestamptz at +05:30 and Neon at UTC,
#: so every table carrying a created_at looked modified. Pin the session and
#: the comparison is about content again.
_DETERMINISTIC = (
    "set local timezone to 'UTC'",
    "set local datestyle to 'ISO, YMD'",
    "set local extra_float_digits to 0",
    "set local intervalstyle to 'postgres'",
)


def dependency_order(conn: psycopg.Connection, tables: list[str]) -> list[str]:
    """Tables sorted parents-first, so a foreign key never arrives early.

    Alphabetical order sent `elimination_matches` before `events` and the copy
    failed on `elimination_matches_event_id_fkey` - the matches referenced
    events that had not been written yet. It only surfaced when a competition
    added new events; until then every parent row the children needed already
    happened to be there.

    A cycle cannot be ordered and is left in its original position rather than
    dropped: this schema has none, and a table that vanished from a sync
    because of one would be far worse than a table that fails loudly.
    """
    wanted = set(tables)
    parents: dict[str, set[str]] = {name: set() for name in tables}
    with conn.cursor() as cur:
        cur.execute("""
            select child.relname, parent.relname
            from pg_constraint c
            join pg_class child on child.oid = c.conrelid
            join pg_class parent on parent.oid = c.confrelid
            where c.contype = 'f' and child.relname <> parent.relname
        """)
        for child, parent in cur.fetchall():
            if child in wanted and parent in wanted:
                parents[child].add(parent)

    ordered: list[str] = []
    placed: set[str] = set()
    remaining = list(tables)
    while remaining:
        ready = [n for n in remaining if parents[n] <= placed]
        if not ready:                       # a cycle: keep the rest as given
            ordered.extend(remaining)
            break
        for name in ready:
            ordered.append(name)
            placed.add(name)
        remaining = [n for n in remaining if n not in placed]
    return ordered


def _checksum(conn: psycopg.Connection, table: str) -> str:
    """An md5 over the whole table, order-independent.

    Summing per-row hashes rather than hashing a concatenation: it needs no
    sort, and it does not depend on a primary key the table may not have.
    """
    with conn.transaction(), conn.cursor() as cur:
        for statement in _DETERMINISTIC:
            cur.execute(statement)
        cur.execute(sql.SQL(
            "select coalesce(md5(sum(('x' || substr(md5(t::text), 1, 8))"
            "::bit(32)::bigint)::text), '') from public.{} t"
        ).format(sql.Identifier(table)))
        return str(cur.fetchone()[0])


def survey(*, verbose: bool = False) -> Plan:
    """What differs between here and the cloud."""
    settings = DatabaseSettings.load()
    plan = Plan()

    with psycopg.connect(settings.database_url) as local, \
            psycopg.connect(cloud_url()) as cloud:

        here = applied(local)
        there = applied(cloud)
        plan.missing_migrations = sorted(set(here) - set(there))

        local_tables = _tables(local)
        cloud_tables = set(_tables(cloud))
        plan.orphan_tables = sorted(cloud_tables - set(local_tables))

        for name in local_tables:
            state = TableState(name=name,
                               excluded=name in EXCLUDED_TABLES)
            state.local_rows = _count(local, name)
            if name in cloud_tables:
                state.cloud_rows = _count(cloud, name)
            if state.excluded:
                plan.tables.append(state)
                continue
            if (state.local_rows <= CHECKSUM_ROW_LIMIT
                    and state.cloud_rows is not None
                    and state.local_rows == state.cloud_rows):
                state.checksummed = True
                state.local_sum = _checksum(local, name)
                state.cloud_sum = _checksum(cloud, name)
            plan.tables.append(state)
            if verbose:
                print(f"  checked {name}")

    return plan


# ---------------------------------------------------------------------------
# Doing it
# ---------------------------------------------------------------------------


def sync(*, dry_run: bool = False, force_all: bool = False,
         verbose: bool = False) -> int:
    settings = DatabaseSettings.load()
    print("Local :", redact(settings.database_url))
    print("Cloud :", redact(cloud_url()))
    print()

    started = time.monotonic()
    plan = survey(verbose=verbose)

    if plan.blocked:
        print("SCHEMA DRIFT - nothing copied.\n")
        print("  The cloud is missing these migrations:")
        for version in plan.missing_migrations:
            print(f"    {version}")
        print("\n  Its tables are the wrong shape, so rows would either be "
              "rejected\n  or written into a stale schema. Rebuild it:\n")
        print("    python migrate_to_cloud.py\n")
        return 1

    # Before anything is copied. Refusing half way through is what did the
    # damage last time: the children went over with the new ids and the parent
    # did not, and the mirror was silently wrong rather than visibly broken.
    if plan.shrunk:
        print("ROWS HAVE BEEN DELETED LOCALLY - nothing copied.\n")
        for table in plan.shrunk:
            print(f"    {table.name:<28} {table.cloud_rows:,} there, "
                  f"{table.local_rows:,} here")
        print("\n  This sync adds and updates; it cannot delete, so those rows"
              "\n  would survive in the cloud. Worse, deleting rows renumbers"
              "\n  the ids above them, and a mirror that took the new numbering"
              "\n  into the children while keeping the old parents resolves"
              "\n  every reference to the wrong row - with no broken foreign"
              "\n  key to show for it. Rebuild instead:\n")
        print("    drop schema public cascade; create schema public;"
              "   -- on the cloud")
        print("    python migrate_to_cloud.py\n")
        return 1

    if plan.orphan_tables:
        print(f"  Note: {len(plan.orphan_tables)} table(s) exist in the cloud "
              f"and not here: {', '.join(plan.orphan_tables)}")
        print("  Nothing is dropped automatically. Rebuild if that is wrong.\n")

    targets = ([t for t in plan.tables if not t.excluded] if force_all
               else plan.stale)
    if not targets:
        print(f"Everything is in step. {len(plan.tables)} tables checked in "
              f"{time.monotonic() - started:.0f}s.")
        return 0

    # Parents before children, or a child's foreign key finds nothing.
    with psycopg.connect(settings.database_url) as conn:
        order = dependency_order(conn, [t.name for t in targets])
    position = {name: i for i, name in enumerate(order)}
    targets.sort(key=lambda t: position.get(t.name, len(position)))

    print(f"{len(targets)} table(s) to refresh, parents first:")
    for t in targets:
        print(f"  {t.name:<28} {t.reason}")
    print()

    if dry_run:
        print("Dry run. Nothing was copied.")
        return 0

    source, target = settings.database_url, cloud_url()
    sent = failed = 0
    for t in targets:
        last = [0]

        def progress(done: int, total: int) -> None:
            if total > CHECKSUM_ROW_LIMIT and done - last[0] >= 250_000:
                print(f"    {done:,} / {total:,}", flush=True)
                last[0] = done

        result = copy_table(source, target, t.name, progress=progress)
        if result.ok:
            sent += 1
            note = f", {result.retries} retries" if result.retries else ""
            print(f"  {t.name:<28} {result.rows_sent:>9,} rows  "
                  f"{result.seconds:5.1f}s{note}")
        else:
            failed += 1
            print(f"  {t.name:<28} FAILED - {result.error}")

    print(f"\n{sent} table(s) refreshed, {failed} failed, "
          f"{time.monotonic() - started:.0f}s total.")
    return 1 if failed else 0


def status() -> int:
    settings = DatabaseSettings.load()
    print("Local :", redact(settings.database_url))
    print("Cloud :", redact(cloud_url()))
    print()
    plan = survey()

    if plan.missing_migrations:
        print(f"SCHEMA DRIFT: cloud is missing "
              f"{', '.join(plan.missing_migrations)}\n")

    width = max(len(t.name) for t in plan.tables)
    unchecked = 0
    for t in plan.tables:
        mark = "  " if not t.differs else "->"
        depth = ("checksum" if t.checksummed
                 else ("—" if t.excluded else "count only"))
        if depth == "count only" and not t.differs:
            unchecked += 1
        print(f"{mark} {t.name:<{width}} {t.local_rows:>10,} local  "
              f"{'—' if t.missing else format(t.cloud_rows, ',') :>10} cloud  "
              f"[{depth}] {t.reason}")

    stale = plan.stale
    print(f"\n{len(stale)} of {len(plan.tables)} table(s) differ.")
    if unchecked:
        print(f"{unchecked} table(s) were compared on row count alone - too "
              f"large to checksum.\nUse --all to resend them regardless.")
    return 0
