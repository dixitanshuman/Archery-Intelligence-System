"""A placement match with one score read, settled by the placings beside it.

The reader's last rule gave a match with one score to the archer holding it -
right for a match nobody contested, a guess otherwise. A placement match is
where that guess stands alone: it is the last column, so nobody is reprinted to
its right. But a ranking tournament prints the finishing places beside that
column, and for two archers placed side by side the better place is the win.

Checked against the PDFs on 2026-09-16, three compound placement matches had
the guess wrong. At Puri 2025 Bhagwan Das (no score read) and Priyansh (146)
met for 13th and 14th; page 18 ranks Bhagwan Das 13th. At Vijayawada 2026 the
same shape decided 3rd-4th and 5th-6th the wrong way round.
"""

from __future__ import annotations

from extractors.archery.elimination.bracket import (
    WINNER_ADVANCED,
    WINNER_PLACED,
    WINNER_SCORE,
    WINNER_WALKOVER,
    Entry,
    Match,
    Score,
)
from extractors.archery.elimination.records import _settle_from_placings
from extractors.archery.elimination.rounds import parse_round_label
from extractors.archery.elimination.tokens import STATUS_DNS


def archer(name: str, value: int | None, *, status: str = "") -> Entry:
    score = (None if value is None and not status
             else Score(raw=str(value), value=value, shoot_off=None,
                        starred=False, status=status))
    return Entry(
        band=0, top=0.0, bottom=0.0, page=18, name=name, unit="", aai_id="",
        seed=None, target=None, score=score, loser_of=None, name_x0=0.0, raw=name,
    )


def placement(a: Entry, b: Entry, winner: Entry, source: str) -> Match:
    match = Match(page=18, band=4, round=parse_round_label("Finals"), a=a, b=b)
    match.winner, match.winner_source = winner, source
    return match


def puri(source: str = WINNER_WALKOVER):
    bhagwan, priyansh = archer("Bhagwan Das", None), archer("PRIYANSH", 146)
    return bhagwan, priyansh, placement(bhagwan, priyansh, priyansh, source)


PURI_PLACES = {"bhagwan das": 13, "priyansh": 14}


class TestSettled:
    def test_the_better_placed_archer_won(self) -> None:
        bhagwan, _priyansh, match = puri()
        _settle_from_placings(match, PURI_PLACES)
        assert match.winner is bhagwan
        assert match.winner_source == WINNER_PLACED

    def test_the_change_is_recorded_on_the_match(self) -> None:
        _b, _p, match = puri()
        _settle_from_placings(match, PURI_PLACES)
        assert any("13th" in note for note in match.warnings)

    def test_a_guess_the_placings_confirm_is_kept_and_relabelled(self) -> None:
        _b, priyansh, match = puri()
        _settle_from_placings(match, {"bhagwan das": 14, "priyansh": 13})
        assert match.winner is priyansh
        assert match.winner_source == WINNER_PLACED


class TestLeftAlone:
    def test_a_real_no_show_stays_a_walkover(self) -> None:
        """DNS carries no number either; it is a walkover, not a missing score."""
        absent = archer("Bhagwan Das", None, status=STATUS_DNS)
        priyansh = archer("PRIYANSH", 146)
        match = placement(absent, priyansh, priyansh, WINNER_WALKOVER)
        _settle_from_placings(match, PURI_PLACES)
        assert (match.winner, match.winner_source) == (priyansh, WINNER_WALKOVER)

    def test_a_winner_the_bracket_advanced_is_not_touched(self) -> None:
        _b, priyansh, match = puri(WINNER_ADVANCED)
        _settle_from_placings(match, PURI_PLACES)
        assert (match.winner, match.winner_source) == (priyansh, WINNER_ADVANCED)

    def test_a_match_with_both_scores_is_not_touched(self) -> None:
        bhagwan, priyansh = archer("Bhagwan Das", 140), archer("PRIYANSH", 146)
        match = placement(bhagwan, priyansh, priyansh, WINNER_SCORE)
        _settle_from_placings(match, PURI_PLACES)
        assert (match.winner, match.winner_source) == (priyansh, WINNER_SCORE)

    def test_nothing_changes_without_both_places(self) -> None:
        _b, priyansh, match = puri()
        _settle_from_placings(match, {"bhagwan das": 13})
        assert (match.winner, match.winner_source) == (priyansh, WINNER_WALKOVER)

    def test_places_that_are_not_a_pair_decide_nothing(self) -> None:
        """8th and 9th, or 13th and 15th, is not what one match decided."""
        for places in ({"bhagwan das": 8, "priyansh": 9},
                       {"bhagwan das": 13, "priyansh": 15}):
            _b, priyansh, match = puri()
            _settle_from_placings(match, places)
            assert (match.winner, match.winner_source) == (priyansh, WINNER_WALKOVER)
