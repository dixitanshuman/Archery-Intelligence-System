"""A compound zero opposite a total nobody could have shot.

The bye rule keeps compound matches an archer did not turn up for, scoring the
absentee 0. Three of the matches it newly keeps have an *opponent* score that
is no more believable than the missing one - 28, 25 and 30, where a compound
total runs 120-150.

The operator's rule of 2026-08-20: *remove matches where one score is 0 and the
other is less than 100.* If the surviving number cannot be trusted either, the
match records a result nobody played.

It applies to **compound only**. A recurve 0 is an ordinary set score - most
first rounds in the corpus contain one - so reading this rule across the bows
would delete real matches by the hundred.
"""

from __future__ import annotations

import pytest

from extractors.archery.elimination.bracket import Entry, Match, Score
from extractors.archery.elimination.records import _is_absentee_against_nonsense
from extractors.archery.elimination.rounds import parse_round_label


def archer(name: str, value: int | None) -> Entry:
    score = (
        None if value is None
        else Score(raw=str(value), value=value, shoot_off=None, starred=False, status="")
    )
    return Entry(
        band=0, top=0.0, bottom=0.0, page=1, name=name, unit="", aai_id="",
        seed=None, target=None, score=score, loser_of=None, name_x0=0.0, raw=name,
    )


def played(a_value: int | None, b_value: int | None) -> Match:
    return Match(
        page=1, band=0, round=parse_round_label("1/8 Elimination"),
        a=archer("A", a_value), b=archer("B", b_value),
    )


class TestTheMatchesTheRuleRemoves:
    @pytest.mark.parametrize(
        "a, b",
        [(28, 0), (0, 25), (30, 0), (0, 99), (99, 0), (0, 0)],
    )
    def test_a_zero_against_an_impossible_total(self, a: int, b: int) -> None:
        assert _is_absentee_against_nonsense(played(a, b))


class TestWhatSurvives:
    def test_a_zero_against_a_real_total_is_a_genuine_walkover(self) -> None:
        """Samiksha Manaktala's 0 against Kumud Saini's 144 is kept."""
        assert not _is_absentee_against_nonsense(played(0, 144))

    def test_the_threshold_is_a_hundred(self) -> None:
        assert not _is_absentee_against_nonsense(played(0, 100))

    def test_two_real_totals_are_untouched(self) -> None:
        assert not _is_absentee_against_nonsense(played(138, 145))

    def test_a_low_total_without_a_zero_is_not_this_rule_s_business(self) -> None:
        """A 53 against a 148 is a separate question, already answered."""
        assert not _is_absentee_against_nonsense(played(53, 148))

    def test_a_missing_score_is_not_a_zero(self) -> None:
        assert not _is_absentee_against_nonsense(played(None, 25))
