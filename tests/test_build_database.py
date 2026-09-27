"""Tests for build_database.py.

The load is a truncate-and-reload, and a query planned between the reload and
Postgres's own autoanalyze is planned for empty tables. On 2026-09-23 the
dossier stage, run seconds after a refresh, planned ``v_archer_matches`` that
way and ran for eleven minutes; with fresh statistics it takes 0.07s.
"""

from __future__ import annotations

from contextlib import contextmanager

import build_database


class _Cursor:
    def __init__(self, log):
        self._log = log
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, statement, *args):
        self._log.append(" ".join(str(statement).split()).lower())


class _Connection:
    def __init__(self, log):
        self._log = log

    def cursor(self):
        return _Cursor(self._log)

    def execute(self, statement, *args):
        self._log.append(" ".join(str(statement).split()).lower())


class _Report:
    issues = ()

    def lines(self):
        return []


def _run_load(monkeypatch):
    log: list[str] = []

    @contextmanager
    def _connect(**_kwargs):
        yield _Connection(log)
        log.append("commit")

    class _Loader:
        def __init__(self, conn, settings):
            pass

        def run(self):
            log.append("load")
            return _Report()

    def _ranks(conn):
        log.append("ranks")
        return 0

    def _links(conn):
        log.append("links")
        return 0, 0

    monkeypatch.setattr(build_database, "connect", _connect)
    monkeypatch.setattr(build_database, "DatabaseLoader", _Loader)
    monkeypatch.setattr(build_database, "fill_computed_ranks", _ranks)
    monkeypatch.setattr(build_database, "carry_wa_links", _links)
    monkeypatch.setattr(build_database.Settings, "from_env", classmethod(lambda cls: None))

    assert build_database.run_load() == 0
    return log


class TestStatisticsAfterTheLoad:

    def test_the_load_analyzes_the_database(self, monkeypatch):
        log = _run_load(monkeypatch)
        assert "analyze" in log

    def test_analyze_follows_everything_the_load_writes(self, monkeypatch):
        """Statistics taken before the computed ranks would miss that update."""
        log = _run_load(monkeypatch)
        assert log.index("analyze") > log.index("load")
        assert log.index("analyze") > log.index("ranks")

    def test_statistics_are_committed_with_the_rows(self, monkeypatch):
        """Inside the load's transaction, so no reader sees one without the other."""
        log = _run_load(monkeypatch)
        assert log.index("analyze") < log.index("commit")


class TestWorldArcheryLinksAfterTheLoad:
    """A refresh empties the roster, and with it `athletes.wa_player_id`.

    The column was filled only when `link_wa_athletes.py` was run by hand, so
    every refresh left it blank: on 2026-09-23 it was empty on all 12,649 rows
    while 212 archers were linked on the international side.
    """

    def test_the_load_carries_the_links(self, monkeypatch):
        log = _run_load(monkeypatch)
        assert log.index("links") > log.index("load")

    def test_links_are_carried_before_the_statistics_are_taken(self, monkeypatch):
        log = _run_load(monkeypatch)
        assert log.index("links") < log.index("analyze") < log.index("commit")
