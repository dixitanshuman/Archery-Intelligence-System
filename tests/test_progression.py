"""Following the archers through a bracket to check it against itself.

A bracket states the same fact twice - a match says who won, and the next round
says who turned up - so the two can be checked against each other without a
roster or an expected count. This is what catches a pairing read across a match
boundary: the column still holds an even number of archers, so no count
notices, but somebody who lost is drawn in the next round.
"""

from __future__ import annotations

from check_progression import _known, _seen_as


def match(a: str, b: str, winner: str = "") -> dict:
    return {"archer1": a, "archer2": b, "winner": winner}


class TestWhoCameThrough:
    def test_the_winner_advances_and_the_other_does_not(self) -> None:
        winners, losers = _seen_as([match("Ishita", "Nikki Sharma", "Ishita")])
        assert winners == ["Ishita"]
        assert losers == ["Nikki Sharma"]

    def test_a_match_with_no_winner_condemns_neither_archer(self) -> None:
        """An unread winner must not be reported as both archers losing."""
        winners, losers = _seen_as([match("Kashish", "Mansi vijay thete")])
        assert set(winners) == {"Kashish", "Mansi vijay thete"}
        assert losers == []

    def test_a_bye_is_not_an_archer(self) -> None:
        winners, losers = _seen_as([match("Pallavi Chouhan", "BYE", "Pallavi Chouhan")])
        assert winners == ["Pallavi Chouhan"]
        assert losers == []

    def test_the_same_archer_spelled_differently_is_not_a_loser(self) -> None:
        """The winner column and the pairing rarely agree on capitalisation."""
        winners, losers = _seen_as([match("HARPREET KAUR", "Sumandeep kaur", "harpreet kaur")])
        assert losers == ["Sumandeep kaur"]


class TestWhatCountsAsAnArcher:
    def test_a_name_counts(self) -> None:
        assert _known("Diksha Nayak")

    def test_a_blank_does_not(self) -> None:
        assert not _known("")

    def test_a_bye_or_an_absence_does_not(self) -> None:
        assert not _known("BYE")
        assert not _known("AB")
        assert not _known("DNS")
