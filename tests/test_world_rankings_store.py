"""Deciding whether a fetched list is new, unchanged or a correction.

The database half of the store is verified live (plan Task 8); what is tested
here is the decision, and the guards that refuse before any SQL runs.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from database.world_rankings import CORRECTED, NEW, UNCHANGED, RankingStore, compare
from scrapers.worldarchery.world_rankings import RankingEntry

ISSUE = date(2026, 9, 14)


def entry(athlete: str, rank: int, points: str = "100", *, category: str = "RM",
          issued_on: date = ISSUE) -> RankingEntry:
    return RankingEntry(
        category=category, issued_on=issued_on, wa_athlete_id=athlete,
        name=f"Archer {athlete}", noc="IND", rank=rank, previous_rank=rank,
        points=Decimal(points), rank_since=ISSUE)


LIST = [entry("1", 1, "300"), entry("2", 2, "200"), entry("3", 3, "0")]


class TestCompare:
    def test_nothing_stored_is_new(self) -> None:
        assert compare(LIST, []) == NEW

    def test_the_same_entries_in_another_order_are_unchanged(self) -> None:
        assert compare(LIST, list(reversed(LIST))) == UNCHANGED

    def test_the_database_scale_of_a_number_does_not_count(self) -> None:
        """numeric(7,2) hands 0 back as 0.00, and 300 as 300.00."""
        stored = [replace(e, points=e.points.quantize(Decimal("0.01"))) for e in LIST]
        assert compare(LIST, stored) == UNCHANGED

    def test_a_changed_rank_is_a_correction(self) -> None:
        stored = [LIST[0], replace(LIST[1], rank=5), LIST[2]]
        assert compare(LIST, stored) == CORRECTED

    def test_a_missing_archer_is_a_correction(self) -> None:
        assert compare(LIST, LIST[:2]) == CORRECTED


class TestReplaceGuards:
    """Refused before any SQL runs, so no connection is needed."""

    def test_an_empty_list_is_never_stored(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            RankingStore(conn=None).replace([])

    def test_one_list_and_issue_at_a_time(self) -> None:
        mixed = [entry("1", 1), entry("2", 1, category="RW")]
        with pytest.raises(ValueError, match="one list and issue at a time"):
            RankingStore(conn=None).replace(mixed)

    def test_one_issue_at_a_time(self) -> None:
        mixed = [entry("1", 1), entry("2", 2, issued_on=date(2026, 9, 7))]
        with pytest.raises(ValueError, match="one list and issue at a time"):
            RankingStore(conn=None).replace(mixed)
