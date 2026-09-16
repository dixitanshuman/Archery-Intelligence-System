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
