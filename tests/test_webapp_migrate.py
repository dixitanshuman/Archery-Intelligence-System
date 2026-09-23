"""The site's migration runner: order, checksums, and the additive-only rule."""

from __future__ import annotations

import pytest

from database.migrate import destructive_statements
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
    assert [m.version for m in found] == ["0001_webapp", "0002_webapp_auth"]
    assert all(not destructive_statements(m.sql) for m in found)
