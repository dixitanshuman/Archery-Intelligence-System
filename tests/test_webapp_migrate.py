"""The site's migration runner: order, checksums, and the additive-only rule."""

from __future__ import annotations

import pytest
from psycopg.rows import dict_row

from database.migrate import destructive_statements
from webapp_publisher import migrate
from webapp_publisher.migrate import Migration, MigrationError, discover, pending


def test_discover_orders_numbered_files_and_skips_grants(tmp_path):
    (tmp_path / "0002_b.sql").write_text("select 2;", encoding="utf-8")
    (tmp_path / "0001_a.sql").write_text("select 1;", encoding="utf-8")
    (tmp_path / "grants.sql").write_text("grant select on x to y;", encoding="utf-8")
    assert [m.version for m in discover(tmp_path)] == ["0001_a", "0002_b"]


def test_pending_skips_what_is_applied():
    a, b = Migration("0001_a", "select 1;"), Migration("0002_b", "select 2;")
    assert pending([a, b], {"0001_a": a.checksum}, additive_only=False) == [b]


def test_an_applied_migration_edited_on_disk_is_refused():
    a = Migration("0001_a", "select 1;")
    with pytest.raises(MigrationError, match="changed on disk"):
        pending([a], {"0001_a": "not-the-same"}, additive_only=False)


def test_the_site_target_refuses_a_destructive_migration():
    bad = Migration("0003_x", "drop table webapp.documents;")
    with pytest.raises(MigrationError, match="not additive"):
        pending([bad], {}, additive_only=True)
    assert pending([bad], {}, additive_only=False) == [bad]


def test_the_real_migrations_are_additive_and_numbered():
    found = discover()
    assert [m.version for m in found] == ["0001_webapp", "0002_webapp_auth", "0003_password_gate"]
    assert all(not destructive_statements(m.sql) for m in found)


# --- grant() refuses a role that holds more than it should ---------------------

class _FakeCursor:
    def __init__(self, rows): self._rows = rows
    def fetchone(self): return self._rows[0] if self._rows else None
    def fetchall(self): return self._rows


class _FakeConn:
    """Just enough of psycopg's Connection for grant()'s queries.

    Rows are dictionaries because grant() opens its connection with
    ``row_factory=dict_row``; a test below pins that, so this fake mirrors
    production rather than hiding a tuple/dict mismatch.
    """

    def __init__(self, role_exists: bool, memberships: list[str]):
        self._role_exists = role_exists
        self._memberships = memberships
        self.executed: list[str] = []

    def execute(self, query, params=None):
        text = str(query)
        self.executed.append(text)
        if "pg_auth_members" in text:
            return _FakeCursor([{"rolname": r} for r in self._memberships])
        if "pg_roles" in text and "rolname" in text:
            return _FakeCursor([{"ok": 1}] if self._role_exists else [])
        return _FakeCursor([])


class _ctx:
    def __init__(self, conn): self._conn = conn
    def __enter__(self): return self._conn
    def __exit__(self, *_): return False


def test_elevated_memberships_lists_what_the_role_should_not_have():
    conn = _FakeConn(True, ["neon_superuser"])
    assert migrate.elevated_memberships(conn) == ["neon_superuser"]


def test_elevated_memberships_is_empty_for_a_plain_role():
    assert migrate.elevated_memberships(_FakeConn(True, [])) == []


def test_elevated_memberships_follows_indirect_membership():
    conn = _FakeConn(True, [])
    migrate.elevated_memberships(conn)
    query = conn.executed[-1].lower()
    assert "recursive" in query


def test_grant_refuses_a_role_carrying_neon_superuser(monkeypatch):
    conn = _FakeConn(True, ["neon_superuser"])
    monkeypatch.setattr(migrate.psycopg, "connect", lambda url, **kw: _ctx(conn))
    with pytest.raises(migrate.MigrationError, match="neon_superuser"):
        migrate.grant("postgresql://x/y")
    assert not any("grant" in q.lower() and "pg_" not in q.lower()
                   for q in conn.executed), "grants.sql must not run"


def test_grant_error_names_ensure_role_not_the_console(monkeypatch):
    conn = _FakeConn(False, [])
    monkeypatch.setattr(migrate.psycopg, "connect", lambda url, **kw: _ctx(conn))
    with pytest.raises(migrate.MigrationError) as caught:
        migrate.grant("postgresql://x/y")
    message = str(caught.value)
    assert "ensure_role" in message and "devenv" in message
    assert "neon_superuser" in message  # says why the console is wrong
    assert "create it in the neon console" not in message.lower()


def test_grant_opens_its_connection_with_dict_rows(monkeypatch):
    seen = {}

    def connect(url, **kw):
        seen.update(kw)
        return _ctx(_FakeConn(True, []))

    monkeypatch.setattr(migrate.psycopg, "connect", connect)
    migrate.grant("postgresql://x/y")
    assert seen.get("row_factory") is dict_row


def test_grant_applies_grants_to_a_plain_role(monkeypatch):
    conn = _FakeConn(True, [])
    monkeypatch.setattr(migrate.psycopg, "connect", lambda url, **kw: _ctx(conn))
    migrate.grant("postgresql://x/y")
    assert conn.executed[-1] == migrate.GRANTS_FILE.read_text(encoding="utf-8")
