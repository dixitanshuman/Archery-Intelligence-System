"""0025: the description of wa_athletes.athlete_id, brought up to date."""

from __future__ import annotations

from database.migrate import MIGRATIONS_DIR, destructive_statements, discover

PATH = MIGRATIONS_DIR / "0025_wa_athletes_athlete_id_comment.sql"


def _flat() -> str:
    return " ".join(PATH.read_text(encoding="utf-8").lower().split())


def test_it_is_discovered() -> None:
    assert any(m.path == PATH for m in discover())


def test_it_only_adds() -> None:
    """A comment only, so the cloud may take it without a rebuild."""
    assert destructive_statements(PATH.read_text(encoding="utf-8")) == []


def test_it_describes_the_column_it_means() -> None:
    assert "comment on column wa_athletes.athlete_id is" in _flat()


def test_it_names_the_refresh_as_well_as_the_linker() -> None:
    """0015 named only link_wa_athletes.py; every load now re-points it too."""
    flat = _flat()
    assert "build_database.py" in flat
    assert "link_wa_athletes.py" in flat
    assert "aai_id is what the link actually is" in flat
