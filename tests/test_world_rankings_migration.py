"""The world rankings migration: its shape, and that the cloud may take it alone."""

from __future__ import annotations

from database.migrate import MIGRATIONS_DIR, destructive_statements, discover

PATH = MIGRATIONS_DIR / "0023_world_rankings.sql"


def _flat() -> str:
    """The migration lower-cased with whitespace collapsed, for phrase checks."""
    return " ".join(PATH.read_text(encoding="utf-8").lower().split())


def test_it_is_discovered() -> None:
    assert any(m.path == PATH for m in discover())


def test_it_only_adds() -> None:
    assert destructive_statements(PATH.read_text(encoding="utf-8")) == []


def test_only_the_four_senior_lists_are_accepted() -> None:
    assert "check (category in ('rm', 'rw', 'cm', 'cw'))" in _flat()


def test_one_row_per_archer_per_list_per_issue() -> None:
    assert "primary key (category, issued_on, wa_athlete_id)" in _flat()


def test_a_rank_is_positive() -> None:
    assert "check (rank > 0)" in _flat()


def test_ranked_archers_need_not_be_in_wa_athletes() -> None:
    """No foreign key: 543 ranked recurve men have no harvested results."""
    assert "references wa_athletes" not in _flat()


def test_the_latest_view_is_defined() -> None:
    assert "create or replace view wa_world_rankings" in _flat()


def test_the_per_archer_index_serves_the_time_series() -> None:
    assert "on wa_world_ranking_history (wa_athlete_id, category, issued_on)" in _flat()
