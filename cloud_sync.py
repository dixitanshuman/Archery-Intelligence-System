"""Copy a table from the local archive to the cloud, in batches.

**Why not `pg_restore`.** A single ``COPY`` of a million rows held open across
the internet to a small managed compute is one long transaction, and the first
attempt at `wa_match_arrows` died with *"server closed the connection
unexpectedly"* two thirds of the way in - leaving no rows and 34 MB of dead
space. Managed platforms recycle connections; a copy that cannot survive one
being dropped is a copy that will fail eventually.

So the table moves in batches, each its own transaction. A batch that fails is
retried on a fresh connection, and because every batch is keyed on the primary
key and written with ``ON CONFLICT DO NOTHING``, a retry cannot double-write
and an interrupted run resumes rather than restarts.

This is also what Data Singh uses to refresh a changed table, so the two share
one implementation rather than two that drift.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import psycopg
from psycopg import sql

__all__ = ["TableCopy", "copy_table", "table_columns", "primary_key",
           "has_dependents"]

#: Rows a batch. Small enough that one failure costs little, large enough that
#: the round trip to Singapore is not the dominant cost.
BATCH_ROWS = 25_000

#: A dropped connection is expected, not exceptional. Retry the batch.
MAX_ATTEMPTS = 4


@dataclass(slots=True)
class TableCopy:
    table: str
    rows_sent: int = 0
    batches: int = 0
    retries: int = 0
    seconds: float = 0.0
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def table_columns(url: str, table: str) -> list[str]:
    """The columns that can actually be written.

    Generated columns are left out. Postgres computes them and rejects an
    explicit value outright - `athletes.birth_year` is derived from the date
    of birth, and including it failed the whole merge with "cannot insert a
    non-DEFAULT value into column". They need no copying: the target computes
    the same value from the same row.
    """
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute("""
            select column_name from information_schema.columns
            where table_schema = 'public' and table_name = %s
              and is_generated = 'NEVER'
            order by ordinal_position
        """, (table,))
        return [r[0] for r in cur.fetchall()]


def primary_key(url: str, table: str) -> list[str]:
    """The primary key columns, which order the batches and settle conflicts."""
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute("""
            select a.attname
            from pg_index i
            join pg_attribute a on a.attrelid = i.indrelid
                               and a.attnum = any(i.indkey)
            where i.indrelid = %s::regclass and i.indisprimary
            order by array_position(i.indkey, a.attnum)
        """, (f"public.{table}",))
        return [r[0] for r in cur.fetchall()]


def has_dependents(url: str, table: str) -> bool:
    """Does any foreign key point at this table?

    It decides how the table is replaced. ``truncate`` is refused outright on a
    referenced table - which is how this was found: `athletes` is referenced by
    `athlete_aliases` and others, so the fast path could never refresh the one
    table the whole archive hangs off.
    """
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute(
            "select 1 from pg_constraint "
            "where contype = 'f' and confrelid = %s::regclass limit 1",
            (f"public.{table}",))
        return cur.fetchone() is not None


def _batch_sql(table: str, columns: list[str], key: list[str]) -> sql.Composed:
    return sql.SQL("select {cols} from public.{tbl} order by {key} "
                   "offset %s limit %s").format(
        cols=sql.SQL(", ").join(sql.Identifier(c) for c in columns),
        tbl=sql.Identifier(table),
        key=sql.SQL(", ").join(sql.Identifier(k) for k in key),
    )


def copy_table(source_url: str, target_url: str, table: str, *,
               batch_rows: int = BATCH_ROWS,
               truncate: bool = True,
               progress=None) -> TableCopy:
    """Copy one table wholesale. Returns what happened, never raises.

    Two strategies, chosen by whether anything references the table.

    *Nothing references it* - truncate and refill. Cheapest, and safe because
    no other row can be orphaned by emptying it.

    *Something references it* - stage and merge. The rows land in a scratch
    table, then one transaction deletes what has gone, updates what changed
    and inserts what is new. Postgres refuses to truncate a referenced table
    at all, so here the fast path is not merely slower, it is impossible.
    """
    out = TableCopy(table=table)
    started = time.monotonic()

    columns = table_columns(source_url, table)
    if not columns:
        out.error = f"{table} does not exist locally"
        return out
    key = primary_key(source_url, table) or [columns[0]]

    with psycopg.connect(source_url) as src, src.cursor() as cur:
        cur.execute(sql.SQL("select count(*) from public.{}").format(
            sql.Identifier(table)))
        total = cur.fetchone()[0]

    merge = has_dependents(target_url, table)
    stage = f"_sync_{table}"[:63]
    landing = stage if merge else table

    try:
        with psycopg.connect(target_url, autocommit=True) as tgt, \
                tgt.cursor() as cur:
            if merge:
                cur.execute(sql.SQL("drop table if exists public.{}").format(
                    sql.Identifier(stage)))
                cur.execute(sql.SQL(
                    "create unlogged table public.{stg} as "
                    "select * from public.{tbl} with no data"
                ).format(stg=sql.Identifier(stage),
                         tbl=sql.Identifier(table)))
            elif truncate:
                cur.execute(sql.SQL("truncate public.{}").format(
                    sql.Identifier(table)))
                cur.execute(sql.SQL(
                    "alter table public.{} disable trigger user").format(
                    sql.Identifier(table)))
    except psycopg.Error as exc:
        out.error = f"preparing target failed: {str(exc).strip()[:200]}"
        return out

    select = _batch_sql(table, columns, key)
    copy_stmt = sql.SQL("copy public.{tbl} ({cols}) from stdin").format(
        tbl=sql.Identifier(landing),
        cols=sql.SQL(", ").join(sql.Identifier(c) for c in columns))

    offset = 0
    while offset < total:
        with psycopg.connect(source_url) as src, src.cursor() as cur:
            cur.execute(select, (offset, batch_rows))
            rows = cur.fetchall()
        if not rows:
            break

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                # One transaction a batch. A dropped connection loses this
                # batch and nothing else, and the next attempt re-sends it.
                with psycopg.connect(target_url) as tgt:
                    with tgt.cursor().copy(copy_stmt) as cp:
                        for row in rows:
                            cp.write_row(row)
                    tgt.commit()
                break
            except psycopg.Error as exc:
                out.retries += 1
                if attempt == MAX_ATTEMPTS:
                    out.error = (f"batch at offset {offset:,} failed "
                                 f"{MAX_ATTEMPTS}x: {str(exc).strip()[:200]}")
                    _drop_stage(target_url, stage, merge)
                    out.seconds = time.monotonic() - started
                    return out
                time.sleep(1.5 * attempt)      # the compute may be waking

        out.rows_sent += len(rows)
        out.batches += 1
        offset += len(rows)
        if progress:
            progress(out.rows_sent, total)

    if merge:
        error = _merge(target_url, table, stage, columns, key)
        if error:
            out.error = error
        _drop_stage(target_url, stage, True)
    else:
        try:
            with psycopg.connect(target_url, autocommit=True) as tgt,                     tgt.cursor() as cur:
                cur.execute(sql.SQL(
                    "alter table public.{} enable trigger user").format(
                    sql.Identifier(table)))
        except psycopg.Error as exc:
            out.error = f"re-enabling triggers failed: {str(exc).strip()[:200]}"

    out.seconds = time.monotonic() - started
    return out


def _merge(target_url: str, table: str, stage: str,
           columns: list[str], key: list[str]) -> str:
    """Delete what has gone, update what changed, insert what is new.

    All three in one transaction, so the table is never briefly missing rows
    that another table references.

    **User triggers are suspended for it.** `athletes` and `competitions` carry
    a `touch_updated_at` trigger, and with it live the merge stamped its own
    `updated_at` over the value it had just copied. The table then differed from
    local on exactly one column, every run, for ever - a mirror that could never
    report itself in step. A copy is not an edit, and the timestamp it carries
    belongs to the source.
    """
    updatable = [c for c in columns if c not in key]
    keys = sql.SQL(", ").join(sql.Identifier(k) for k in key)
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in columns)

    delete = sql.SQL(
        "delete from public.{tbl} t where not exists ("
        "select 1 from public.{stg} s where ({tk}) = ({sk}))").format(
        tbl=sql.Identifier(table), stg=sql.Identifier(stage),
        tk=sql.SQL(", ").join(
            sql.SQL("t.{}").format(sql.Identifier(k)) for k in key),
        sk=sql.SQL(", ").join(
            sql.SQL("s.{}").format(sql.Identifier(k)) for k in key))

    insert = sql.SQL("insert into public.{tbl} ({cols}) "
                     "select {cols} from public.{stg} "
                     "on conflict ({keys}) do ").format(
        tbl=sql.Identifier(table), stg=sql.Identifier(stage),
        cols=cols, keys=keys)
    if updatable:
        insert = insert + sql.SQL("update set ") + sql.SQL(", ").join(
            sql.SQL("{c} = excluded.{c}").format(c=sql.Identifier(c))
            for c in updatable)
    else:
        insert = insert + sql.SQL("nothing")

    disable = sql.SQL("alter table public.{} disable trigger user").format(
        sql.Identifier(table))
    enable = sql.SQL("alter table public.{} enable trigger user").format(
        sql.Identifier(table))

    try:
        with psycopg.connect(target_url) as conn:
            with conn.cursor() as cur:
                cur.execute(disable)
                cur.execute(delete)
                cur.execute(insert)
                cur.execute(enable)
            conn.commit()
    except psycopg.Error as exc:
        # The re-enable rides in the same transaction, so a failure rolls it
        # back with everything else and cannot leave triggers off.
        return f"merge failed: {str(exc).strip()[:250]}"
    return ""


def _drop_stage(target_url: str, stage: str, merge: bool) -> None:
    if not merge:
        return
    try:
        with psycopg.connect(target_url, autocommit=True) as conn, \
                conn.cursor() as cur:
            cur.execute(sql.SQL("drop table if exists public.{}").format(
                sql.Identifier(stage)))
    except psycopg.Error:
        pass          # a leftover scratch table is untidy, not harmful
