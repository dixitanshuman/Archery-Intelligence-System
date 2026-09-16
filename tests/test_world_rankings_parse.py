"""Reading a world ranking list, and refusing one that must not be stored.

A list is stored whole, so every refusal here refuses the whole list: storing
the entries that passed would publish a ranking with holes in it as the latest.
"""

from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal

import pytest

from scrapers.worldarchery.world_rankings import (
    CATEGORIES, RankingRefused, check_length, parse_list,
)

#: Copied unchanged from the live RM list issued 2026-09-14.
REAL = [
    {"Rnk": 1, "RnkOld": 1, "Cat": "RM", "Points": 378.75,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-01-19",
     "Athlete": {"Id": "13787", "FName": "D’Almeida", "GName": "Marcus",
                 "WNameOrd": False, "NOC": "BRA"}},
    {"Rnk": 3, "RnkOld": 4, "Cat": "RM", "Points": 276,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-14",
     "Athlete": {"Id": "13418", "FName": "Gazoz", "GName": "Mete",
                 "WNameOrd": False, "NOC": "TUR"}},
    {"Rnk": 4, "RnkOld": 10, "Cat": "RM", "Points": 261.75,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-14",
     "Athlete": {"Id": "22125", "FName": "Bommadevara", "GName": "Dhiraj",
                 "WNameOrd": False, "NOC": "IND"}},
    {"Rnk": 12, "RnkOld": 11, "Cat": "RM", "Points": 194.75,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-14",
     "Athlete": {"Id": "9954", "FName": "Tang", "GName": "Chih-Chun",
                 "WNameOrd": True, "NOC": "TPE"}},
    {"Rnk": 874, "RnkOld": 874, "Cat": "RM", "Points": 0,
     "RnkDtIssued": "2026-09-14", "RnkDtSince": "2026-09-07",
     "Athlete": {"Id": "58298", "FName": "Cornett", "GName": "Nicholas",
                 "WNameOrd": False, "NOC": "USA"}},
]


def _real() -> list[dict]:
    return copy.deepcopy(REAL)


def _by_id(entries):
    return {e.wa_athlete_id: e for e in entries}


class TestReading:
    def test_the_four_senior_lists(self) -> None:
        assert CATEGORIES == ("RM", "RW", "CM", "CW")

    def test_dhiraj(self) -> None:
        dhiraj = _by_id(parse_list("RM", _real()))["22125"]
        assert (dhiraj.category, dhiraj.issued_on, dhiraj.name, dhiraj.noc) == (
            "RM", date(2026, 9, 14), "Dhiraj Bommadevara", "IND")
        assert (dhiraj.rank, dhiraj.previous_rank, dhiraj.points) == (
            4, 10, Decimal("261.75"))
        assert dhiraj.rank_since == date(2026, 9, 14)

    def test_a_family_name_first_archer_keeps_that_order(self) -> None:
        """WNameOrd is the feed saying the family name is written first."""
        assert _by_id(parse_list("RM", _real()))["9954"].name == "Tang Chih-Chun"

    def test_the_name_matches_the_results_side(self) -> None:
        """Built by the same function the results harvest uses."""
        assert _by_id(parse_list("RM", _real()))["13787"].name == "Marcus D’Almeida"

    def test_points_arrive_as_integers_and_decimals(self) -> None:
        points = {e.wa_athlete_id: e.points for e in parse_list("RM", _real())}
        assert points["13787"] == Decimal("378.75")
        assert points["13418"] == Decimal("276")
        assert points["58298"] == Decimal("0")

    def test_ties_are_kept_as_published(self) -> None:
        """479 archers share rank 874 on zero points in this issue."""
        items = _real()
        tied = copy.deepcopy(items[-1])  # altered: a second archer on 874
        tied["Athlete"]["Id"] = "58299"
        items.append(tied)
        ranks = [e.rank for e in parse_list("RM", items) if e.points == 0]
        assert ranks == [874, 874]

    @pytest.mark.parametrize("value", [None, 0, "", "x"])
    def test_no_previous_rank_is_stored_as_null(self, value) -> None:
        items = _real()
        items[0]["RnkOld"] = value  # altered: every live entry has one
        assert _by_id(parse_list("RM", items))["13787"].previous_rank is None

    def test_a_missing_since_date_is_stored_as_null(self) -> None:
        items = _real()
        del items[0]["RnkDtSince"]  # altered: every live entry has one
        assert _by_id(parse_list("RM", items))["13787"].rank_since is None


def _mutate(change):
    items = _real()
    change(items)
    return items


class TestRefusal:
    @pytest.mark.parametrize("change, reason", [
        (lambda i: i[1].update(Cat="RW"), "not 'RM'"),
        (lambda i: i[2].update(RnkDtIssued="2026-09-07"), "issue dates"),
        (lambda i: [x.pop("RnkDtIssued") for x in i], "no issue date"),
        (lambda i: i[0].update(Rnk=0), "no valid rank"),
        (lambda i: i[0].pop("Rnk"), "no valid rank"),
        (lambda i: i[0].update(Rnk="first"), "no valid rank"),
        (lambda i: i[1]["Athlete"].update(Id="13787"), "appears twice"),
        (lambda i: i[1]["Athlete"].update(Id=""), "no athlete id"),
        (lambda i: i[1].pop("Points"), "no valid points"),
        (lambda i: i[1].update(Points=None), "no valid points"),
    ])
    def test_a_bad_list_is_refused_whole(self, change, reason) -> None:
        with pytest.raises(RankingRefused, match=reason):
            parse_list("RM", _mutate(change))

    def test_an_empty_list_is_refused(self) -> None:
        with pytest.raises(RankingRefused, match="empty"):
            parse_list("RM", [])


class TestShortList:
    def test_under_half_the_stored_list_is_refused(self) -> None:
        """A truncated response must never become the latest issue."""
        with pytest.raises(RankingRefused, match="truncated"):
            check_length(675, 1352)

    def test_exactly_half_is_accepted(self) -> None:
        check_length(676, 1352)

    def test_the_first_run_has_nothing_to_compare_with(self) -> None:
        check_length(3, None)


class TestPointsPrecision:
    def test_an_eighth_of_a_point_is_kept_exactly(self) -> None:
        """Athlete 5974 is ranked on 19.875 in the live RM list."""
        items = _real()
        items[0]["Points"] = 19.875  # altered: this archer has 378.75
        assert _by_id(parse_list("RM", items))["13787"].points == Decimal("19.875")

    @pytest.mark.parametrize("value", [19.8751, "nan", "inf"])
    def test_a_value_the_column_would_round_is_refused(self, value) -> None:
        """Stored rounded, it would compare as a correction on every run."""
        items = _real()
        items[0]["Points"] = value  # altered
        with pytest.raises(RankingRefused, match="points"):
            parse_list("RM", items)
