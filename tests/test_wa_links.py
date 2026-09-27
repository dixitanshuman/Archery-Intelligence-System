"""Tests for database/wa_links.py - the World Archery link, carried on aai_id."""

from __future__ import annotations

from database.wa_links import carry_wa_links


class _Cursor:
    def __init__(self, counts):
        self.statements: list[str] = []
        self._counts = list(counts)
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, statement, *args):
        self.statements.append(" ".join(statement.split()).lower())
        self.rowcount = self._counts.pop(0)


class _Connection:
    def __init__(self, counts=(0, 0)):
        self.cur = _Cursor(counts)

    def cursor(self):
        return self.cur


class TestCarryWaLinks:

    def test_it_reports_what_each_statement_changed(self):
        assert carry_wa_links(_Connection(counts=(3, 212))) == (3, 212)

    def test_the_serial_is_repaired_from_the_aai_number_first(self):
        """athlete_id is reissued by every reload; aai_id is what the link is."""
        conn = _Connection()
        carry_wa_links(conn)
        repair = conn.cur.statements[0]
        assert repair.startswith("update wa_athletes")
        assert "w.aai_id = a.aai_id" in repair

    def test_the_roster_gets_the_world_archery_number(self):
        conn = _Connection()
        carry_wa_links(conn)
        carry = conn.cur.statements[1]
        assert carry.startswith("update athletes a set wa_player_id")
        assert "is distinct from" in carry

    def test_an_archer_with_two_world_archery_ids_gets_the_latest(self):
        """Isha Ketan Pawar is 27316 (2019) and 45109 (2022) to World Archery.

        An update joined to both rows would take whichever the planner met
        first. One per archer, the most recently seen, is chosen instead.
        """
        conn = _Connection()
        carry_wa_links(conn)
        carry = conn.cur.statements[1]
        assert "distinct on (aai_id)" in carry
        assert "order by aai_id, last_seen desc" in carry

    def test_nothing_is_committed_here(self):
        """The caller owns the transaction: the load commits it with the rows."""
        assert not hasattr(_Connection(), "commit")
        carry_wa_links(_Connection())
