"""A hand-corrected score has to take the winner with it.

The winner is worked out while the page is read, which is *before* a correction
from ``Elimination ID Decisions.xlsx`` is applied. So a correction that changes
which archer scored more used to leave the old winner in place, and the row
went out naming a winner with the lower score.

Page 42 of the February 2025 ranking tournament is the case, and it needed two
passes to get right. The operator's decision was that the final's 4 and 6 are
transposed - Bishal changmai won 6-4. But the scan had dropped Bishal's number
altogether, so the reader had already called the match a **walkover** to
Chetan, and revisiting only score-decided winners left that untouched. A
walkover is a claim that somebody did not shoot, and supplying their score
withdraws it.

What is *not* revisited: a winner the document stated some other way. The
archer reprinted in the next column, a star beside a tie, a bye - the reader
trusts each of those over a printed number already, and a correction to the
number does not disturb them.
"""

from __future__ import annotations

import pytest

from extractors.archery.elimination.bracket import (
    WINNER_ADVANCED,
    WINNER_BYE,
    WINNER_SCORE,
    WINNER_STAR,
    WINNER_WALKOVER,
    Entry,
    Match,
    Score,
)
from extractors.archery.elimination.extractor import _redecide_winner
from extractors.archery.elimination.rounds import parse_round_label


def archer(name: str, value: int | None) -> Entry:
    score = (
        None if value is None
        else Score(raw=str(value), value=value, shoot_off=None, starred=False, status="")
    )
    return Entry(
        band=0, top=0.0, bottom=0.0, page=42, name=name, unit="", aai_id="",
        seed=None, target=None, score=score, loser_of=None, name_x0=0.0, raw=name,
    )


def final(a: Entry, b: Entry, winner: Entry, source: str) -> Match:
    played = Match(page=42, band=3, round=parse_round_label("Finals"), a=a, b=b)
    played.winner, played.winner_source = winner, source
    return played


class TestTheWinnerFollowsTheCorrection:
    def test_a_score_decided_winner_is_settled_again(self) -> None:
        bishal, chetan = archer("Bishal changmai", 6), archer("Chetan", 4)
        played = final(bishal, chetan, chetan, WINNER_SCORE)
        _redecide_winner(played)
        assert played.winner is bishal

    def test_a_walkover_is_withdrawn_once_both_archers_have_a_score(self) -> None:
        """The page-42 case: the walkover was read from a missing number."""
        bishal, chetan = archer("Bishal changmai", 6), archer("Chetan", 4)
        played = final(bishal, chetan, chetan, WINNER_WALKOVER)
        _redecide_winner(played)
        assert played.winner is bishal
        assert played.winner_source == WINNER_SCORE

    def test_a_correction_that_changes_nothing_leaves_the_winner_alone(self) -> None:
        bishal, chetan = archer("Bishal changmai", 6), archer("Chetan", 4)
        played = final(bishal, chetan, bishal, WINNER_SCORE)
        _redecide_winner(played)
        assert played.winner is bishal


class TestWhatIsNotRevisited:
    @pytest.mark.parametrize("source", [WINNER_ADVANCED, WINNER_STAR, WINNER_BYE])
    def test_the_document_s_own_statement_outranks_the_scores(self, source: str) -> None:
        bishal, chetan = archer("Bishal changmai", 6), archer("Chetan", 4)
        played = final(bishal, chetan, chetan, source)
        _redecide_winner(played)
        assert played.winner is chetan

    def test_a_walkover_stands_while_one_archer_still_has_no_score(self) -> None:
        """Correcting one side does not prove the other one shot."""
        bishal, chetan = archer("Bishal changmai", None), archer("Chetan", 4)
        played = final(bishal, chetan, chetan, WINNER_WALKOVER)
        _redecide_winner(played)
        assert played.winner is chetan

    def test_a_tie_is_left_for_the_shoot_off_to_decide(self) -> None:
        bishal, chetan = archer("Bishal changmai", 5), archer("Chetan", 5)
        played = final(bishal, chetan, chetan, WINNER_SCORE)
        _redecide_winner(played)
        assert played.winner is chetan
