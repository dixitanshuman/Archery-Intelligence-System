"""The publisher can feed the testing site or the live site, and never mixes them up."""

import pytest

from webapp_publisher import migrate
from webapp_publisher.__main__ import main


def test_live_reads_site_database_url(monkeypatch):
    monkeypatch.setenv("SITE_DATABASE_URL", "postgresql://live")
    assert migrate.site_url() == "postgresql://live"
    assert migrate.site_url("live") == "postgresql://live"


def test_staging_reads_its_own_variable(monkeypatch):
    monkeypatch.setenv("SITE_DATABASE_URL", "postgresql://live")
    monkeypatch.setenv("STAGING_SITE_DATABASE_URL", "postgresql://staging")
    assert migrate.site_url("staging") == "postgresql://staging"


def test_staging_unset_is_an_error_not_a_fallback_to_live(monkeypatch):
    monkeypatch.setenv("SITE_DATABASE_URL", "postgresql://live")
    monkeypatch.delenv("STAGING_SITE_DATABASE_URL", raising=False)
    with pytest.raises(migrate.MigrationError, match="STAGING_SITE_DATABASE_URL is not set"):
        migrate.site_url("staging")


def test_staging_pointing_at_live_is_refused(monkeypatch):
    monkeypatch.setenv("SITE_DATABASE_URL", "postgresql://live")
    monkeypatch.setenv("STAGING_SITE_DATABASE_URL", " postgresql://live ")
    with pytest.raises(migrate.MigrationError, match="would change the live site"):
        migrate.site_url("staging")


def test_unknown_target_is_refused():
    with pytest.raises(migrate.MigrationError, match="must be one of"):
        migrate.site_url("prod")


def test_cli_passes_the_target_to_push(monkeypatch):
    seen = {}
    monkeypatch.setattr("webapp_publisher.push.push",
                        lambda *, dry_run, target: seen.update(dry_run=dry_run, target=target) or 0)
    assert main(["push", "--to", "staging", "--dry-run"]) == 0
    assert seen == {"dry_run": True, "target": "staging"}
    assert main(["push"]) == 0
    assert seen == {"dry_run": False, "target": "live"}
