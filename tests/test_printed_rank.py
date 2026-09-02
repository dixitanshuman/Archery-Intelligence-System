"""The columns printed to the right of the total: X, 10, and the rank.

These went into the archive with no test of their own, and two defects rode
along with them. Both are pinned here.
"""

from __future__ import annotations

from extractors.archery.rows import (
    ScoreGroup,
    _shoot_off_arrow,
    _trailing_counts,
)
from extractors.loaders.base import Word


def _words(*values: int, start: float = 500.0, step: float = 20.0) -> list[Word]:
    """Integer words laid out left to right, past the end of the score group."""
    return [
        Word(text=str(v), x0=start + i * step, x1=start + i * step + 10.0,
             top=0.0, bottom=10.0, page=1)
        for i, v in enumerate(values)
    ]


def _group() -> tuple[ScoreGroup, ...]:
    """A single finished round whose rightmost column ends well before 500."""
    return (ScoreGroup(score_1=356, score_2=354,
                       positions=(400.0, 440.0, 480.0)),)


class TestTrailingCounts:
    def test_reads_x_ten_and_rank_in_that_order(self) -> None:
        assert _trailing_counts(_words(31, 31, 1), _group()) == (1, 31, 31)

    def test_keeps_x_and_ten_when_the_rank_runs_out(self) -> None:
        """The defect that cost 9,211 rows their counts.

        Most documents print a rank only down to the bracket cut. Below it the
        row still carries its X and 10 and the rank column is simply empty.
        Requiring all three discarded both counts along with the absent rank.
        """
        assert _trailing_counts(_words(18, 23), _group()) == (None, 18, 23)

    def test_a_lone_trailing_integer_is_not_enough(self) -> None:
        assert _trailing_counts(_words(18), _group()) == (None, None, None)

    def test_an_impossible_rank_does_not_cost_the_counts(self) -> None:
        """A misread rank column says nothing about X and 10.

        They are read positionally from the two columns straight after the
        total, which is sound whatever follows them.
        """
        assert _trailing_counts(_words(26, 32, 9999), _group()) == (None, 26, 32)
        assert _trailing_counts(_words(26, 32, 0), _group()) == (None, 26, 32)

    def test_counts_beyond_any_round_are_a_misread(self) -> None:
        """No round in this archive is longer than 90 arrows."""
        assert _trailing_counts(_words(910, 23), _group()) == (None, None, None)

    def test_a_multi_round_table_yields_no_rank(self) -> None:
        """Selection trials carry three groups and no per-round placing."""
        three = (ScoreGroup(score_1=330, score_2=330),
                 ScoreGroup(score_1=331, score_2=331),
                 ScoreGroup(score_1=332, score_2=332))
        assert _trailing_counts(_words(31, 31, 1), three) == (None, None, None)


class TestShootOffArrow:
    def test_the_hyphen_form(self) -> None:
        assert _shoot_off_arrow("... 639 26 32 SO - 8") == 8

    def test_the_equals_form(self) -> None:
        """21 of 142 markers in the first twelve documents are written this way.

        Every one was missed while the pattern allowed only a hyphen.
        """
        assert _shoot_off_arrow("... 701 26 32 (SO=10)") == 10
        assert _shoot_off_arrow("... 701 26 32 (so=9)") == 9
        assert _shoot_off_arrow("... 701 26 32 SO =10") == 10

    def test_the_dotted_form(self) -> None:
        assert _shoot_off_arrow("... 701 26 32 S.O. 8") == 8

    def test_a_row_with_no_marker(self) -> None:
        assert _shoot_off_arrow("... 688 18 23") is None
