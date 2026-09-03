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


# ---------------------------------------------------------------------------
# Where the counts sit between the halves and the total
# ---------------------------------------------------------------------------


class TestScoreGroupLayouts:
    """The gap to the total is not always the gap between the halves."""

    @staticmethod
    def _find(*values: int):
        from extractors.archery.rows import find_score_groups
        return find_score_groups(_words(*values))

    def test_the_compact_layout(self) -> None:
        """S1 S2 Total, side by side."""
        groups = self._find(341, 341, 682)
        assert [(g.score_1, g.score_2, g.total) for g in groups] == [
            (341, 341, 682)]
        assert not groups[0].split_counts

    def test_counts_after_each_distance(self) -> None:
        """S1 10s X  S2 10s X  Total - one stride throughout."""
        groups = self._find(319, 12, 5, 324, 14, 3, 643, 26, 8, 1)
        assert [(g.score_1, g.score_2, g.total) for g in groups] == [
            (319, 324, 643)]
        assert not groups[0].split_counts

    def test_counts_between_the_halves_and_the_total(self) -> None:
        """S1 S2 10+x x Total - the layout that lost 217 rows.

        The halves are adjacent and the total is three columns past the
        second, so no single stride reaches it.
        """
        groups = self._find(342, 344, 23, 10, 686, 46, 18, 1)
        assert [(g.score_1, g.score_2, g.total) for g in groups] == [
            (342, 344, 686)]
        assert groups[0].split_counts

    def test_that_layout_recovers_the_tens_by_subtraction(self) -> None:
        """After the total it prints the combined 10+X, then X.

        The archive stores tens and Xs apart, so the tens are the difference:
        46 - 18 = 28.
        """
        from extractors.archery.rows import find_score_groups
        words = _words(342, 344, 23, 10, 686, 46, 18, 1)
        groups = find_score_groups(words)
        assert _trailing_counts(words, groups) == (1, 18, 28)

    def test_the_layouts_cannot_be_told_apart_by_size(self) -> None:
        """Which number is larger says nothing: a Bokaro row runs X 38, tens 20.

        So the reading rests on the column layout, never on comparing the two.
        """
        from extractors.archery.rows import find_score_groups
        words = _words(356, 354, 710, 38, 20, 5)
        assert _trailing_counts(words, find_score_groups(words)) == (5, 38, 20)

    def test_an_impossible_subtraction_is_refused(self) -> None:
        """X above the combined count means the columns were misread."""
        from extractors.archery.rows import find_score_groups
        words = _words(342, 344, 23, 10, 686, 18, 46, 1)
        assert _trailing_counts(words, find_score_groups(words)) == (
            None, None, None)

    def test_the_ordinary_layout_still_yields_its_counts(self) -> None:
        from extractors.archery.rows import find_score_groups
        words = _words(356, 354, 710, 31, 31, 1)
        groups = find_score_groups(words)
        assert _trailing_counts(words, groups) == (1, 31, 31)

    def test_a_row_with_no_group_finds_nothing(self) -> None:
        assert self._find(12, 5, 3) == ()


# ---------------------------------------------------------------------------
# The page says which column is which
# ---------------------------------------------------------------------------


class TestCountOrder:
    """Three orders appear in the corpus; assuming one misfiles the others.

    The header is set vertically and the text layer flattens it a row at a
    time, so these are built as positioned words rather than as a line of
    text: "10+X" reaches the parser as "0 1" above "+ X".
    """

    @staticmethod
    def _header(*columns: tuple[float, str]):
        """A header line per row of the stack, from (x, text) columns."""
        from extractors.archery.layout import Line
        from extractors.archery.rows import read_count_order
        rows: dict[int, list] = {}
        for x, text in columns:
            for depth, piece in enumerate(text.split("|")):
                rows.setdefault(depth, []).append(
                    Word(text=piece, x0=x, x1=x + 8.0,
                         top=depth * 10.0, bottom=depth * 10.0 + 8.0, page=1))
        lines = [Line(page=1, top=depth * 10.0, words=words)
                 for depth, words in sorted(rows.items())]
        return read_count_order(lines)

    def test_the_common_order(self) -> None:
        assert self._header((100, "Total"), (120, "X"), (140, "10"),
                            (160, "Rank")) == ("x", "ten", "rank")

    def test_the_combined_count_first(self) -> None:
        """The corpus's most common layout: 19 documents print this."""
        assert self._header((100, "Total"), (120, "10+X"), (140, "X"),
                            (160, "Rank")) == ("sum", "x", "rank")

    def test_a_stacked_heading_is_read_down_its_column(self) -> None:
        """"10+X" arrives as "0 1" on one line and "+ X" on the next."""
        assert self._header((100, "Total|Score"), (120, "01|+X"),
                            (140, "|X"), (160, "|Rank")) == (
            "sum", "x", "rank")

    def test_the_rank_first_order(self) -> None:
        assert self._header((100, "TOTAL"), (120, "RANK"), (140, "X+10"),
                            (160, "X")) == ("rank", "sum", "x")

    def test_one_column_alone_is_not_trusted(self) -> None:
        """A lone "Rank" would read the first trailing number as a rank.

        Whatever it is. A partial reading is worse than none, so it is none.
        """
        assert self._header((100, "Total"), (120, "Rank")) == ()

    def test_a_header_with_no_total_column(self) -> None:
        assert self._header((100, "Name"), (120, "State")) == ()


class TestCountsFromOrder:
    @staticmethod
    def _read(values, order):
        from extractors.archery.rows import find_score_groups, _trailing_counts
        words = _words(*values)
        return _trailing_counts(words, find_score_groups(words), order)

    def test_rank_first_with_the_combined_count(self) -> None:
        """335 335 670 | rank 44 | 10+X 31 | X 7  ->  tens are 31 - 7."""
        assert self._read((335, 335, 670, 44, 31, 7),
                          ("rank", "sum", "x")) == (44, 7, 24)

    def test_the_common_order_is_unchanged(self) -> None:
        assert self._read((356, 354, 710, 31, 31, 1),
                          ("x", "ten", "rank")) == (1, 31, 31)

    def test_the_header_beats_the_layout_guess(self) -> None:
        """Without the header this row reads as X 44, tens 31 - and it is wrong.

        The columns are small integers that no pattern separates, so the page
        saying which is which has to win over anything inferred from the row.
        """
        unguided = self._read((335, 335, 670, 44, 31, 7), ())
        guided = self._read((335, 335, 670, 44, 31, 7), ("rank", "sum", "x"))
        assert unguided != guided
        assert guided == (44, 7, 24)

    def test_a_count_beyond_the_round_is_refused(self) -> None:
        """The rank survives; the impossible counts do not."""
        rank, x, ten = self._read((335, 335, 670, 44, 91, 7),
                                  ("rank", "sum", "x"))
        assert rank == 44
        assert (x, ten) == (None, None)
