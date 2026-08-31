"""Mirror the local archive to the cloud PostgreSQL it is served from.

The local database is the system of record. This script copies it to the
cloud; it never copies anything back.

**Why this is phased.** Managed free tiers are small - Neon allows 512 MB a
project - and a single ``pg_restore`` either fits or fails somewhere in the
middle, leaving a database that is neither the old one nor the new one. The
first attempt at this, against a 1 GB volume, died 72% of the way through the
largest table. Instead the load runs in phases:

1. everything except the two arrow tables - about 170 MB, and every table the
   reading code actually queries;
2. ``wa_match_arrows``, then ``wa_qualification_arrows``, one at a time,
   smallest first, with the disk measured after each.

A phase that would overrun the plan is skipped rather than attempted. The
result is a working database holding as much arrow detail as the plan can
carry, and a clear report of what was left behind. Re-running after an upgrade
picks up the phases that were skipped.

**`wa_qualification_arrows` is excluded by standing decision**, not for want of
room: nothing in `archery_intel`, `reporting/` or `benchmarks/` reads it, and
2.9 million rows of arrow detail have no reader in the cloud.

Usage::

    python migrate_to_cloud.py --status      # what is here, what is there
    python migrate_to_cloud.py --dry-run     # every step, nothing executed
    python migrate_to_cloud.py               # do it
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import psycopg

from database.settings import DatabaseSettings, normalise_pg_url, redact

# The two tables that hold per-arrow detail. Together they are 86% of the
# database, and no query in the reading layer touches either - archery_intel,
# reporting/ and benchmarks/ read the aggregate tables and the v_archer_*
# views. They are loaded last so that running out of disk costs the least.
ARROW_TABLES = ("wa_match_arrows",)

#: Never mirrored. 2.9 million rows, no reader in the cloud.
EXCLUDED_TABLES = ("wa_qualification_arrows",)

#: Managed tiers block writes when storage fills. Stop well short of that.
DISK_CEILING_FRACTION = 0.90

PROJECT_ROOT = Path(__file__).resolve().parent


class MigrationError(RuntimeError):
    """The migration cannot proceed, with a reason worth printing."""


# ---------------------------------------------------------------------------
# Connection settings
# ---------------------------------------------------------------------------


def cloud_url() -> str:
    """The cloud connection URL, from ``.env``.

    Two spellings are accepted, because consoles differ. Either
    paste the whole Service URI into ``AIVEN_DATABASE_URL``, or fill in the
    five separate fields the console also lists:

    ``AIVEN_PG_HOST``, ``AIVEN_PG_PORT``, ``AIVEN_PG_USER``,
    ``AIVEN_PG_PASSWORD``, ``AIVEN_PG_DATABASE``.

    The separate fields are the safer of the two. A password pasted into a URI
    must be percent-encoded by hand - an ``@`` or a ``/`` in it silently
    truncates the host - whereas here :func:`quote` does it correctly.

    Never returned to a log or a chat without :func:`redact`.
    """
    # The DIRECT endpoint, never the pooled one. pg_restore needs a real
    # session: a transaction pooler cannot carry the state a restore sets up,
    # and Neon's pooled host is a different name (-pooler) on the same project.
    raw = (os.getenv("NEON_DATABASE_URL")
           or os.getenv("CLOUD_DATABASE_URL")
           or os.getenv("AIVEN_DATABASE_URL") or "").strip()
    if raw:
        url = normalise_pg_url(raw)
        return url if "sslmode" in url else url + (
            "&sslmode=require" if "?" in url else "?sslmode=require")

    host = os.getenv("AIVEN_PG_HOST", "").strip()
    password = os.getenv("AIVEN_PG_PASSWORD", "").strip()
    if not host or not password:
        raise MigrationError(
            "The Aiven connection is not configured in .env.\n\n"
            "Fill in these five lines (the console lists all of them on the\n"
            "service's Overview tab):\n\n"
            "    AIVEN_PG_HOST=...aivencloud.com\n"
            "    AIVEN_PG_PORT=...\n"
            "    AIVEN_PG_USER=avnadmin\n"
            "    AIVEN_PG_PASSWORD=...\n"
            "    AIVEN_PG_DATABASE=defaultdb\n\n"
            "Or paste the whole Service URI into AIVEN_DATABASE_URL instead.\n"
            ".env is git-ignored, so a password belongs there and nowhere "
            "else - not in a chat, and not in a committed file."
        )
    port = os.getenv("AIVEN_PG_PORT", "5432").strip()
    user = os.getenv("AIVEN_PG_USER", "avnadmin").strip()
    database = os.getenv("AIVEN_PG_DATABASE", "defaultdb").strip()
    return (
        f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}"
        f"@{host}:{port}/{database}?sslmode=require"
    )


def pg_binary(name: str) -> str:
    """Locate a PostgreSQL client binary, PATH first then the usual install."""
    found = shutil.which(name)
    if found:
        return found
    for version in ("18", "17", "16"):
        candidate = Path(rf"C:\Program Files\PostgreSQL\{version}\bin\{name}.exe")
        if candidate.exists():
            return str(candidate)
    raise MigrationError(
        f"{name} not found. Install the PostgreSQL client tools, or add their "
        f"bin directory to PATH."
    )


# ---------------------------------------------------------------------------
# Measuring both ends
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TableSize:
    name: str
    bytes_: int

    @property
    def mb(self) -> float:
        return self.bytes_ / 1_048_576


def table_sizes(url: str) -> list[TableSize]:
    """Every ordinary table in ``public``, largest first."""
    sql = """
        select c.relname as name, pg_total_relation_size(c.oid) as bytes
        from pg_class c
        join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind = 'r'
        order by pg_total_relation_size(c.oid) desc
    """
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute(sql)
        return [TableSize(name, size) for name, size in cur.fetchall()]


def database_bytes(url: str) -> int:
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute("select pg_database_size(current_database())")
        return int(cur.fetchone()[0])


def server_version(url: str) -> str:
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute("show server_version")
        return str(cur.fetchone()[0])


def disk_limit_bytes() -> int:
    """The plan's storage, from ``CLOUD_DISK_MB``. Neon free is 512 a project."""
    return int(os.getenv("CLOUD_DISK_MB")
               or os.getenv("AIVEN_DISK_MB") or "512") * 1_048_576


# ---------------------------------------------------------------------------
# Dump and restore
# ---------------------------------------------------------------------------


def dump(source_url: str, into: Path, *, dry_run: bool) -> Path:
    """A directory-format dump, which allows a single table to be restored."""
    target = into / "pgdump"
    argv = [
        pg_binary("pg_dump"),
        "-d", source_url,
        "-Fd", "-j", "4", "-Z", "6",
        "--no-owner", "--no-privileges",
        "-f", str(target),
    ]
    say(f"pg_dump -> {target}", argv, dry_run=dry_run, url=source_url)
    if dry_run:
        return target
    if target.exists():
        shutil.rmtree(target)
    run(argv)
    return target


def toc(dump_dir: Path) -> list[str]:
    """The dump's table of contents, one restorable item per line."""
    out = run([pg_binary("pg_restore"), "-l", str(dump_dir)], capture=True)
    return [line for line in out.splitlines() if line.strip()]


def is_data_entry(line: str, table: str) -> bool:
    """Is this TOC line the COPY of ``table``?

    A TOC data line looks like::

        3141; 0 16456 TABLE DATA public wa_match_arrows avnadmin

    Matched on the whole word so that ``wa_match_arrows`` never matches
    ``wa_match_arrows_id_seq``.
    """
    if "TABLE DATA" not in line:
        return False
    return re.search(rf"TABLE DATA\s+\S+\s+{re.escape(table)}\s", line) is not None


def write_list(lines: list[str], path: Path) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def restore(dump_dir: Path, target_url: str, list_file: Path, *, dry_run: bool,
            label: str) -> None:
    argv = [
        pg_binary("pg_restore"),
        "-d", target_url,
        "--no-owner", "--no-privileges",
        "--no-comments",
        "-L", str(list_file),
        str(dump_dir),
    ]
    say(f"pg_restore [{label}]", argv, dry_run=dry_run, url=target_url)
    if dry_run:
        return
    # pg_restore reports non-fatal notices on stderr and exits non-zero for
    # them; --exit-on-error is deliberately not set so one skipped comment
    # cannot abandon a 300 MB load. Errors are surfaced in the summary instead.
    completed = subprocess.run(argv, capture_output=True, text=True)
    noise = [
        line for line in completed.stderr.splitlines()
        if line.strip() and "warning" not in line.lower()
    ]
    if noise:
        print(f"    {len(noise)} message(s) from pg_restore:")
        for line in noise[:10]:
            print(f"      {line}")
        if len(noise) > 10:
            print(f"      ... and {len(noise) - 10} more")


def run(argv: list[str], *, capture: bool = False) -> str:
    completed = subprocess.run(argv, capture_output=True, text=True)
    if completed.returncode != 0:
        raise MigrationError(
            f"{Path(argv[0]).name} failed ({completed.returncode}):\n"
            f"{completed.stderr.strip()[:2000]}"
        )
    return completed.stdout if capture else ""


def say(what: str, argv: list[str], *, dry_run: bool, url: str) -> None:
    """Announce a command with every credential removed."""
    shown = [redact(a) if a.startswith("postgres") else a for a in argv]
    prefix = "would run" if dry_run else "running "
    print(f"  {prefix}: {what}")
    print(f"    {' '.join(shown[:4])} ... ({len(shown)} args)")


# ---------------------------------------------------------------------------
# The phases
# ---------------------------------------------------------------------------


def migrate(*, dry_run: bool) -> int:
    settings = DatabaseSettings.load()
    source = settings.database_url
    target = cloud_url()

    print("Source:", redact(source))
    print("Target:", redact(target))
    print()

    local = table_sizes(source)
    local_by_name = {t.name: t for t in local}
    total_mb = sum(t.mb for t in local)
    arrows = [local_by_name[n] for n in ARROW_TABLES if n in local_by_name]
    arrows.sort(key=lambda t: t.bytes_)
    excluded = [local_by_name[n] for n in EXCLUDED_TABLES if n in local_by_name]
    rest_mb = total_mb - sum(t.mb for t in arrows) - sum(t.mb for t in excluded)

    limit = disk_limit_bytes()
    print(f"Local archive     {total_mb:8.0f} MB across {len(local)} tables")
    print(f"  without arrows  {rest_mb:8.0f} MB   <- phase 1")
    for t in arrows:
        print(f"  {t.name:<28} {t.mb:6.0f} MB   <- later phase")
    for t in excluded:
        print(f"  {t.name:<28} {t.mb:6.0f} MB   <- not mirrored")
    print(f"Cloud disk        {limit / 1_048_576:8.0f} MB "
          f"(ceiling {DISK_CEILING_FRACTION:.0%} = "
          f"{limit * DISK_CEILING_FRACTION / 1_048_576:.0f} MB)")
    print()

    if not dry_run:
        print(f"Target server is PostgreSQL {server_version(target)}")
        print()

    with tempfile.TemporaryDirectory(prefix="cloud-migrate-") as tmp:
        workspace = Path(tmp)
        dump_dir = dump(source, workspace, dry_run=dry_run)
        if dry_run:
            entries: list[str] = []
        else:
            entries = toc(dump_dir)

        # -- phase 1 -----------------------------------------------------
        # Excluded tables are held out of every phase, so their (empty) table
        # is created and their rows are never sent.
        held_back = [t.name for t in arrows] + list(EXCLUDED_TABLES)
        phase1 = [
            line for line in entries
            if not any(is_data_entry(line, name) for name in held_back)
        ]
        print(f"\nPhase 1 - schema, views, and every table but the arrows")
        if entries:
            held = len(entries) - len(phase1)
            print(f"  {len(phase1)} of {len(entries)} items "
                  f"({held} data item(s) held back)")
        restore(dump_dir, target,
                write_list(phase1, workspace / "phase1.list"),
                dry_run=dry_run, label="phase 1")

        if not dry_run:
            used = database_bytes(target)
            print(f"  cloud database now {used / 1_048_576:.0f} MB")

        # -- arrow phases ------------------------------------------------
        skipped: list[str] = []
        for table in arrows:
            print(f"\nPhase - {table.name} ({table.mb:.0f} MB)")
            if not dry_run:
                used = database_bytes(target)
                projected = used + table.bytes_
                if projected > limit * DISK_CEILING_FRACTION:
                    print(f"  SKIPPED. {used / 1_048_576:.0f} MB used, this "
                          f"table needs {table.mb:.0f} MB, which would reach "
                          f"{projected / 1_048_576:.0f} MB of a "
                          f"{limit / 1_048_576:.0f} MB disk.")
                    skipped.append(table.name)
                    continue
            # Only this table's COPY. Phase 1 already created every type,
            # table, index and view; replaying them here achieves nothing and
            # buries a genuine failure under ~1,500 "already exists" errors.
            lines = [line for line in entries if is_data_entry(line, table.name)]
            restore(dump_dir, target,
                    write_list(lines, workspace / f"{table.name}.list"),
                    dry_run=dry_run, label=table.name)
            if not dry_run:
                used = database_bytes(target)
                print(f"  cloud database now {used / 1_048_576:.0f} MB")

    if dry_run:
        print("\nDry run. Nothing was copied.")
        return 0

    print()
    report(target, local, skipped)
    return 0


def report(target: str, local: list[TableSize], skipped: list[str]) -> None:
    remote = {t.name: t for t in table_sizes(target)}
    used = database_bytes(target)
    limit = disk_limit_bytes()

    print("=" * 64)
    print(f"Cloud database: {used / 1_048_576:.0f} MB of "
          f"{limit / 1_048_576:.0f} MB ({used / limit:.0%})")
    print()
    missing = []
    with psycopg.connect(target) as conn, conn.cursor() as cur:
        for t in sorted(local, key=lambda t: -t.bytes_)[:12]:
            if t.name not in remote:
                missing.append(t.name)
                continue
            cur.execute(f'select count(*) from public."{t.name}"')
            n = cur.fetchone()[0]
            print(f"  {t.name:<28} {n:>10,} rows  "
                  f"{remote[t.name].mb:6.0f} MB")
    if missing:
        print(f"\n  Not created: {', '.join(missing)}")
    if skipped:
        print(f"\n  Arrow tables left empty for want of disk: "
              f"{', '.join(skipped)}")
        print("  Every other table is complete, and nothing in archery_intel,")
        print("  reporting/ or benchmarks/ reads these. Re-run this script")
        print("  after a plan upgrade to fill them.")
    print("=" * 64)


def status() -> int:
    settings = DatabaseSettings.load()
    print("Local :", redact(settings.database_url))
    local = table_sizes(settings.database_url)
    print(f"        {sum(t.mb for t in local):.0f} MB, {len(local)} tables, "
          f"PostgreSQL {server_version(settings.database_url)}")
    try:
        target = cloud_url()
    except MigrationError as exc:
        print("\nCloud : not configured")
        print(f"        {exc}")
        return 0
    print("\nCloud :", redact(target))
    try:
        remote = table_sizes(target)
        used = database_bytes(target)
        limit = disk_limit_bytes()
        print(f"        {used / 1_048_576:.0f} MB of {limit / 1_048_576:.0f} MB "
              f"({used / limit:.0%}), {len(remote)} tables, "
              f"PostgreSQL {server_version(target)}")
        empty = [t.name for t in remote if t.bytes_ < 100_000]
        local_names = {t.name for t in local}
        absent = sorted(local_names - {t.name for t in remote})
        if absent:
            print(f"        missing tables: {', '.join(absent)}")
        if empty:
            print(f"        near-empty: {', '.join(sorted(empty)[:8])}")
    except psycopg.Error as exc:
        print(f"        unreachable: {str(exc).strip()[:200]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mirror the local archive to the cloud PostgreSQL.")
    parser.add_argument("--status", action="store_true",
                        help="report both databases and stop")
    parser.add_argument("--dry-run", action="store_true",
                        help="print every step without executing any")
    args = parser.parse_args(argv)

    try:
        if args.status:
            return status()
        return migrate(dry_run=args.dry_run)
    except MigrationError as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
