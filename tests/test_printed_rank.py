"""The columns printed to the right of the total: X, 10, and the rank.

These went into the archive with no test of their own, and two defects rode
along with them. Both are pinned here.
"""

from __future__ import annotations

import pytest

from extractors.archery.rows import (
    RankColumn,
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
    def test_reads_the_rank_and_no_counts(self) -> None:
        """The counts are not read at all, by decision of 2026-09-03.

        Three column orders follow the total and nothing in a row separates
        them, so a stored count was as likely to be a rank or a 10+X as an X.
        An absent count says "not known"; a wrong one is believed.
        """
        assert _trailing_counts(_words(31, 31, 1), _group()) == (1, None, None)

    def test_two_trailing_integers_are_not_a_rank(self) -> None:
        """The rank sits third. Two numbers cannot say which."""
        assert _trailing_counts(_words(18, 23), _group()) == (None, None, None)

    def test_a_lone_trailing_integer_is_not_enough(self) -> None:
        assert _trailing_counts(_words(18), _group()) == (None, None, None)

    def test_an_impossible_rank_is_refused(self) -> None:
        """A position in a field, not a score - and never a zero."""
        assert _trailing_counts(_words(26, 32, 9999), _group()) == (
            None, None, None)
        assert _trailing_counts(_words(26, 32, 0), _group()) == (
            None, None, None)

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

    def test_this_layout_still_yields_its_rank(self) -> None:
        """The group is found and the rank read; the counts are not."""
        from extractors.archery.rows import find_score_groups
        words = _words(342, 344, 23, 10, 686, 46, 18, 1)
        groups = find_score_groups(words)
        assert _trailing_counts(words, groups) == (1, None, None)

    def test_the_ordinary_layout_still_yields_its_rank(self) -> None:
        from extractors.archery.rows import find_score_groups
        words = _words(356, 354, 710, 31, 31, 1)
        groups = find_score_groups(words)
        assert _trailing_counts(words, groups) == (1, None, None)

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
    """The helper kept for a future attempt at reading the header.

    Nothing calls it: the extractor leaves the counts unread, because reading
    the header fixed them and broke the ranks. These pin what it does so the
    next attempt starts from something known rather than from scratch.
    """

    @staticmethod
    def _read(after, order):
        from extractors.archery.rows import _counts_from_order
        return _counts_from_order(after, order)

    def test_rank_first_with_the_combined_count(self) -> None:
        """rank 44 | 10+X 31 | X 7  ->  the tens are 31 - 7."""
        assert self._read((44, 31, 7), ("rank", "sum", "x")) == (44, 7, 24)

    def test_the_common_order(self) -> None:
        assert self._read((31, 31, 1), ("x", "ten", "rank")) == (1, 31, 31)

    def test_a_count_beyond_the_round_is_refused(self) -> None:
        """The rank survives; the impossible counts do not."""
        assert self._read((44, 91, 7), ("rank", "sum", "x")) == (44, None, None)

    def test_nothing_is_derived_when_both_parts_are_named(self) -> None:
        assert self._read((5, 20, 30), ("rank", "x", "ten")) == (5, 20, 30)


# ---------------------------------------------------------------------------
# The page says which column holds the rank
# ---------------------------------------------------------------------------


class TestRankColumn:
    """`TOTAL RANK X+10 X` puts the rank first, not third.

    One document in the corpus is set that way, and every rank in it was
    stored as an X count: Uday kamboj's `355 358 713 1 65 40` is ranked first
    and came out 40th. Positional reading cannot tell the two layouts apart,
    so the heading is asked where its rank column is.
    """

    @staticmethod
    def _header(*columns: tuple[float, str]):
        """A header line per row of the stack, from (x, text) columns."""
        from extractors.archery.layout import Line
        rows: dict[int, list] = {}
        for x, text in columns:
            for depth, piece in enumerate(text.split("|")):
                rows.setdefault(depth, []).append(
                    Word(text=piece, x0=x, x1=x + 8.0,
                         top=depth * 10.0, bottom=depth * 10.0 + 8.0, page=1))
        return [Line(page=1, top=depth * 10.0, words=words)
                for depth, words in sorted(rows.items())]

    def test_the_rank_first_layout_is_found(self) -> None:
        from extractors.archery.rows import rank_column
        found = rank_column(self._header((480, "TOTAL"), (520, "RANK"),
                                       (560, "X+10"), (600, "X")))
        assert found is not None and 516 <= found.x <= 532

    def test_the_common_layout_is_found_too(self) -> None:
        from extractors.archery.rows import rank_column
        found = rank_column(self._header((480, "TOTAL"), (520, "X"),
                                       (560, "10"), (600, "RANK")))
        assert found is not None and 596 <= found.x <= 612

    def test_a_stacked_heading_is_read_down_its_column(self) -> None:
        """"10+X" arrives as "0 1" on one line and "+ X" on the next."""
        from extractors.archery.rows import rank_column
        found = rank_column(self._header((480, "Total|Score"), (520, "01|+X"),
                                       (560, "|X"), (600, "|Rank")))
        assert found is not None and 596 <= found.x <= 612

    def test_a_header_naming_no_rank_returns_nothing(self) -> None:
        from extractors.archery.rows import rank_column
        assert rank_column(self._header((480, "TOTAL"), (520, "X"),
                                          (560, "10"))) is None

    def test_a_rank_left_of_the_total_is_not_the_rank_column(self) -> None:
        """These documents name a "Ranking Tournament" in their own heading."""
        from extractors.archery.rows import rank_column
        assert rank_column(self._header((100, "RANKING"), (480, "TOTAL"),
                                          (520, "X"), (560, "10"))) is None

    def test_the_number_under_the_column_is_the_rank(self) -> None:
        """The Indora row, read by column instead of by position."""
        words = _words(713, 1, 65, 40, start=500.0, step=20.0)
        groups = (ScoreGroup(score_1=355, score_2=358,
                             positions=(440.0, 470.0, 505.0)),)
        # 713 sits at 500-510, so the trailing numbers start at 520.
        column = RankColumn(x=525.0, others=(495.0, 555.0))
        assert _trailing_counts(words, groups, (), column) == (1, None, None)

    def test_the_positional_rule_still_applies_with_no_header(self) -> None:
        words = _words(31, 31, 18)
        groups = (ScoreGroup(score_1=356, score_2=354,
                             positions=(400.0, 440.0, 480.0)),)
        assert _trailing_counts(words, groups) == (18, None, None)

    def test_a_named_column_with_nothing_under_it_yields_no_rank(self) -> None:
        """Ordinary below a bracket cut - and never the neighbouring count."""
        words = _words(31, 31, 18)
        groups = (ScoreGroup(score_1=356, score_2=354,
                             positions=(400.0, 440.0, 480.0)),)
        column = RankColumn(x=900.0, others=(870.0,))
        assert _trailing_counts(words, groups, (), column) == (None, None, None)

    def test_an_impossible_value_under_the_column_is_refused(self) -> None:
        words = _words(9999, 31, 18)
        groups = (ScoreGroup(score_1=356, score_2=354,
                             positions=(400.0, 440.0, 480.0)),)
        column = RankColumn(x=505.0, others=(475.0, 535.0))
        assert _trailing_counts(words, groups, (), column) == (None, None, None)

    def test_a_tightly_set_page_does_not_reach_into_the_next_column(self) -> None:
        """The page states its own spacing, so no constant can be too wide.

        Real geometry, from the table that broke a fixed 18-point tolerance:
        TOTAL 478, X 501, 10 518, RANK 535, columns 17 points apart. Muskan
        Kirar's row prints no rank, and its 10 count sits 16.6 points from the
        RANK heading - inside any tolerance loose enough to be useful, and
        belonging unmistakably to the heading directly above it.
        """
        from extractors.archery.rows import RankColumn, _integer_under
        column = RankColumn(x=534.7, others=(477.8, 501.5, 518.1))

        def word(text: str, centre: float) -> Word:
            return Word(text=text, x0=centre - 4.0, x1=centre + 4.0,
                        top=0.0, bottom=10.0, page=1)

        # Ranked: the rank cell is filled and sits under the heading.
        assert _integer_under(
            [word("24", 501.5), word("31", 518.1), word("1", 534.8)],
            column).text == "1"
        # Unranked: nothing under the heading, and the 10 count is not it.
        assert _integer_under(
            [word("19", 501.5), word("24", 518.1)], column) is None

    def test_the_reach_comes_from_the_page_not_a_constant(self) -> None:
        tight = RankColumn(x=535.0, others=(478.0, 501.0, 518.0))
        wide = RankColumn(x=538.0, others=(512.8, 563.7))
        assert tight.reach == 17.0
        assert wide.reach == pytest.approx(25.2, abs=0.1)

    def test_two_numbers_straddling_the_heading_yield_no_rank(self) -> None:
        """Real geometry: Rank at 545.8, numbers 12.2 points either side.

        The row prints four trailing numbers where its neighbours print three.
        Picking the nearer of two equal distances ranked a 690 tenth in a field
        where 690 finished sixteenth, so an ambiguous cell is read as no rank
        and the computed rank fills in behind it.
        """
        from extractors.archery.rows import RankColumn, _integer_under
        column = RankColumn(x=545.8, others=(478.8, 500.1, 513.9))

        def word(text: str, centre: float) -> Word:
            return Word(text=text, x0=centre - 4.0, x1=centre + 4.0,
                        top=0.0, bottom=10.0, page=1)

        assert _integer_under([word("15", 533.6), word("10", 558.0)],
                              column) is None
        # One number clearly under the heading is still read.
        assert _integer_under([word("12", 547.2)], column).text == "12"
