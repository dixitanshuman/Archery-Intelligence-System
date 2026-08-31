"""Database access.

One place that opens connections, so credentials are read from settings and
nowhere else. Nothing in the codebase should build a connection string itself.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

from database.settings import DatabaseSettings


@contextmanager
def connect(*, readonly: bool = False, url: str | None = None) -> Iterator[psycopg.Connection]:
    """Open a connection, committing on success and rolling back on failure.

    Rows come back as dicts because nearly every caller wants them by name, and
    positional access is what makes a column-order change silently wrong.
    """
    target = url or DatabaseSettings.load().database_url
    conn = psycopg.connect(target, row_factory=dict_row)
    if readonly:
        conn.read_only = True
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(sql: str, params: dict | tuple | None = None, *, url: str | None = None) -> list[dict]:
    """Run a read query and return every row."""
    with connect(readonly=True, url=url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def fetch_one(sql: str, params: dict | tuple | None = None, *, url: str | None = None) -> dict | None:
    """Run a read query and return the first row, or None."""
    with connect(readonly=True, url=url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()
