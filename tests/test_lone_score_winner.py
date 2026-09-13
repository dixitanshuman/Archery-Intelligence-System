"""A match with one score read: who won depends on what that score is.

The reader's last rule for a winner ran when neither the bracket's advance nor
a star nor a bye had settled a match and exactly one archer had a number: it
called that a walkover to the archer with the number. That is the right reading
of a match nobody contested, and a wrong one of a match that was shot but whose
other number never came off the page - and placement matches reach that rule
far more often than any other, because they are the last column and nobody is
reprinted to the right of them.

Measured on 2026-09-14: 87 matches in the archive had two archers and one
score, and in eleven recurve ones the "walkover" went to an archer holding
fewer than six set points. A set match is won at six. At the 1ST NTPC 2026
Recurve Men Junior bronze match, Soham Sharad Kanase is printed with 4 and
Divyansh Chaudhary with nothing; the reader gave the bronze to Kanase, and the
page's own final ranking prints Divyansh 3rd.

**One to five set points can only be a losing score.** Nobody earns a set
point without shooting, and nobody who reaches six has lost - so a lone score
in that range decides the match for the other archer, with certainty.

**Zero is not decided this way.** A bye's winner is printed with 0 - they shot
nothing because nobody turned up - so a lone 0 is either a walkover's winner or
a 0-6 loser, and the number cannot say which.
"""

from __future__ import annotations

import pytest

from extractors.archery.elimination.bracket import (
    WINNER_ADVANCED,
    WINNER_SET_POINTS,
    WINNER_WALKOVER,
    Entry,
    Match,
    Score,
    _decide_winner,
)
from extractors.archery.elimination.extractor import _redecide_winner
from extractors.archery.elimination.rounds import parse_round_label


def archer(name: str, value: int | None) -> Entry:
    score = (
        None if value is None
        else Score(raw=str(value), value=value, shoot_off=None, starred=False, status="")
    )
    return Entry(
        band=0, top=0.0, bottom=0.0, page=36, name=name, unit="", aai_id="",
        seed=None, target=None, score=score, loser_of=None, name_x0=0.0, raw=name,
    )


def bronze(a: Entry, b: Entry) -> Match:
    return Match(page=36, band=4, round=parse_round_label("Bronze"), a=a, b=b)


class TestALosingSetScore:
    def test_the_kanase_bronze_goes_to_divyansh(self) -> None:
        """The case that found it: 4 against nothing, and the page ranks the
        archer with nothing third."""
        kanase, divyansh = archer("Soham Sharad Kanase", 4), archer("Divyansh Chaudhary", None)
        match = bronze(kanase, divyansh)
        _decide_winner(match, advanced=None)
        assert match.winner is divyansh
        assert match.winner_source == WINNER_SET_POINTS

    @pytest.mark.parametrize("points", [1, 2, 3, 4, 5])
    def test_every_losing_total_decides_for_the_other_archer(self, points: int) -> None:
        shown, missing = archer("Shown", points), archer("Missing", None)
        match = bronze(missing, shown)  # either side of the pair
        _decide_winner(match, advanced=None)
        assert match.winner is missing

    @pytest.mark.parametrize("points", [6, 7])
    def test_a_winning_total_still_wins(self, points: int) -> None:
        shown, missing = archer("Shown", points), archer("Missing", None)
        match = bronze(shown, missing)
        _decide_winner(match, advanced=None)
        assert match.winner is shown
        assert match.winner_source == WINNER_SET_POINTS

    def test_the_decision_is_recorded_on_the_match(self) -> None:
        """So the row says why, and an operator reading it can check the page."""
        match = bronze(archer("Soham Sharad Kanase", 4), archer("Divyansh Chaudhary", None))
        _decide_winner(match, advanced=None)
        assert any("set point" in note for note in match.warnings)


class TestWhatItDoesNotDecide:
    def test_the_bracket_advance_outranks_the_lone_score(self) -> None:
        """The archer reprinted in the next column is the document's own
        statement of the result, and survives a missing score."""
        shown, missing = archer("Shown", 4), archer("Missing", None)
        match = bronze(shown, missing)
        _decide_winner(match, advanced=archer("Shown", None))
        assert match.winner is shown
        assert match.winner_source == WINNER_ADVANCED

    def test_a_lone_zero_is_not_decided_by_set_points(self) -> None:
        """A bye's winner is printed with 0, so 0 cannot say who lost."""
        match = bronze(archer("Shown", 0), archer("Missing", None))
        _decide_winner(match, advanced=None)
        assert match.winner_source != WINNER_SET_POINTS

    def test_a_lone_cumulative_total_is_not_decided_by_set_points(self) -> None:
        match = bronze(archer("Shown", 144), archer("Missing", None))
        _decide_winner(match, advanced=None)
        assert match.winner_source != WINNER_SET_POINTS


class TestACorrectionStillTakesTheWinnerWithIt:
    def test_a_set_point_decision_is_revisited_once_both_scores_exist(self) -> None:
        """Decided from a score, so a hand correction to the scores must be
        able to overturn it - the same rule the page-42 walkover follows."""
        kanase, divyansh = archer("Soham Sharad Kanase", 4), archer("Divyansh Chaudhary", None)
        match = bronze(kanase, divyansh)
        _decide_winner(match, advanced=None)
        kanase.score = Score(raw="6", value=6, shoot_off=None, starred=False, status="")
        divyansh.score = Score(raw="4", value=4, shoot_off=None, starred=False, status="")
        _redecide_winner(match)
        assert match.winner is kanase
