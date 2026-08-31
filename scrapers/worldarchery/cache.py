"""A durable store of raw World Archery responses.

The international harvest is a long job - every athlete's arrows is one request
each, and there are of the order of a hundred thousand of them. A run that
length is going to be interrupted: a laptop sleeps, a network drops, a schema
turns out to be wrong. Three things follow, and they are why this layer exists
rather than the scraper writing its workbook directly.

**Interrupted work must not be repeated.** Every response is written here as it
arrives, keyed by exactly the parameters that produced it. A resumed run asks
the cache first and only reaches the network for what is genuinely missing.

**Rebuilding must not re-fetch.** The shape of the output will change - a column
gets added, a round gets named differently, a bad assumption gets corrected.
Harvesting and building are therefore separate: the cache is the raw record, and
the workbooks are derived from it in seconds, offline, as many times as needed.

**The raw response is the evidence.** When a row looks wrong the question is
always whether the scraper misread it or the feed said something unexpected, and
that is only answerable if what the feed actually said was kept. Responses are
stored verbatim, exactly as received.

SQLite rather than a directory of JSON files: a hundred thousand small files is
slow to enumerate on Windows and awkward to move, and the atomicity of a single
transaction is worth having when the process may be killed mid-write.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

__all__ = ["ResponseCache", "CachedCall", "has_rows"]

_SCHEMA = """
create table if not exists responses (
    content      text    not null,
    comp_id      integer not null,
    cat_code     text    not null default '',
    athlete_id   text    not null default '',
    body         text    not null,
    fetched_at   text    not null,
    primary key (content, comp_id, cat_code, athlete_id)
);

create index if not exists responses_comp_idx on responses (comp_id);
create index if not exists responses_content_idx on responses (content);

-- A competition is only "done" when every call it needs has been made. Without
-- this a resumed run cannot tell a competition that genuinely has no matches
-- from one that was interrupted before its matches were fetched.
create table if not exists completed (
    comp_id      integer not null,
    stage        text    not null,
    finished_at  text    not null,
    primary key (comp_id, stage)
);
"""


def has_rows(payload: Any) -> bool:
    """Whether a cached response actually carries results.

    A response can be fetched successfully and hold nothing, and the two cases
    need telling apart in opposite directions depending on the question:

    * *Was it fetched?* - :meth:`ResponseCache.has`. An empty answer is a
      finished answer, and re-fetching it forever is how a harvest never ends.
    * *Does it hold anything yet?* - this. World Archery publishes a competition
      in instalments, so a block that was empty when it was fetched may not be
      empty now.

    Shapes differ by content type: ``QUAIND`` is a block carrying ``Results``,
    ``MATCHIND`` a block carrying ``Matches``, ``RANKIND`` a bare list.

    >>> has_rows(None), has_rows([]), has_rows([{"Results": []}])
    (False, False, False)
    >>> has_rows([{"Results": [1]}]), has_rows([{"Rnk": 1}])
    (True, True)
    """
    if payload is None:
        return False
    if isinstance(payload, list):
        if not payload:
            return False
        first = payload[0]
        if isinstance(first, dict):
            for key in ("Results", "Matches"):
                if key in first:
                    return bool(first.get(key))
        return True
    if isinstance(payload, dict):
        for key in ("Results", "Matches"):
            if key in payload:
                return bool(payload.get(key))
        return bool(payload)
    return False


class CachedCall:
    """One stored response."""

    __slots__ = ("content", "comp_id", "cat_code", "athlete_id", "payload")

    def __init__(self, content: str, comp_id: int, cat_code: str,
                 athlete_id: str, payload: Any) -> None:
        self.content = content
        self.comp_id = comp_id
        self.cat_code = cat_code
        self.athlete_id = athlete_id
        self.payload = payload


class ResponseCache:
    """Raw API responses, keyed by the call that produced them."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(str(self._path))
        self._connection.executescript(_SCHEMA)
        # The harvest is a long sequence of small writes on one thread; WAL and
        # a relaxed sync make that roughly an order of magnitude faster without
        # risking anything a re-run could not simply fetch again.
        self._connection.execute("pragma journal_mode=WAL")
        self._connection.execute("pragma synchronous=NORMAL")
        self._connection.commit()

    @property
    def path(self) -> Path:
        return self._path

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "ResponseCache":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- reading -----------------------------------------------------------

    def get(self, content: str, comp_id: int, cat_code: str = "",
            athlete_id: str = "") -> Any | None:
        """The stored payload, or ``None`` if this call was never made.

        ``None`` means "not fetched". A call that succeeded and returned
        nothing is stored as an empty list, so the two are distinguishable -
        without that, every competition with no matches would be re-fetched on
        every run forever.
        """
        row = self._connection.execute(
            "select body from responses where content=? and comp_id=? "
            "and cat_code=? and athlete_id=?",
            (content, comp_id, cat_code, athlete_id),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def has(self, content: str, comp_id: int, cat_code: str = "",
            athlete_id: str = "") -> bool:
        row = self._connection.execute(
            "select 1 from responses where content=? and comp_id=? "
            "and cat_code=? and athlete_id=?",
            (content, comp_id, cat_code, athlete_id),
        ).fetchone()
        return row is not None

    def iter_content(self, content: str) -> Iterator[CachedCall]:
        """Every stored response of one content type, competition by competition."""
        cursor = self._connection.execute(
            "select content, comp_id, cat_code, athlete_id, body from responses "
            "where content=? order by comp_id, cat_code, athlete_id",
            (content,),
        )
        with closing(cursor):
            for content_name, comp_id, cat_code, athlete_id, body in cursor:
                yield CachedCall(content_name, comp_id, cat_code, athlete_id,
                                 json.loads(body))

    # -- writing -----------------------------------------------------------

    def put(self, content: str, comp_id: int, payload: Any, *,
            cat_code: str = "", athlete_id: str = "") -> None:
        """Store one response, replacing any earlier copy of the same call."""
        self._connection.execute(
            "insert or replace into responses "
            "(content, comp_id, cat_code, athlete_id, body, fetched_at) "
            "values (?,?,?,?,?,?)",
            (content, comp_id, cat_code, athlete_id,
             json.dumps(payload, separators=(",", ":")), _now()),
        )
        self._connection.commit()

    # -- progress ----------------------------------------------------------

    def mark_done(self, comp_id: int, stage: str) -> None:
        self._connection.execute(
            "insert or replace into completed (comp_id, stage, finished_at) "
            "values (?,?,?)",
            (comp_id, stage, _now()),
        )
        self._connection.commit()

    def is_done(self, comp_id: int, stage: str) -> bool:
        row = self._connection.execute(
            "select 1 from completed where comp_id=? and stage=?", (comp_id, stage)
        ).fetchone()
        return row is not None

    def rename_stage(self, old: str, new: str) -> int:
        """Carry recorded progress from one stage name to another.

        A stage that gets renamed must not lose what it already finished - the
        scorecard stage had 79 competitions behind it when it was renamed, and
        re-fetching those is hours of requests for no new data. Idempotent, and
        a no-op once nothing is left under the old name.

        Rows already present under the new name win: a competition finished
        under both is finished, and the duplicate under the old name is simply
        dropped.
        """
        with self._connection:
            moved = self._connection.execute(
                "update or ignore completed set stage=? where stage=?", (new, old)
            ).rowcount
            self._connection.execute("delete from completed where stage=?", (old,))
        return moved or 0

    def done_competitions(self, stage: str) -> set[int]:
        return {
            int(row[0]) for row in self._connection.execute(
                "select comp_id from completed where stage=?", (stage,))
        }

    # -- reporting ---------------------------------------------------------

    def summary(self) -> dict[str, int]:
        """How much is stored, by content type."""
        return {
            str(content): int(count)
            for content, count in self._connection.execute(
                "select content, count(*) from responses group by content "
                "order by count(*) desc")
        }

    def competition_count(self) -> int:
        row = self._connection.execute(
            "select count(distinct comp_id) from responses").fetchone()
        return int(row[0]) if row else 0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
