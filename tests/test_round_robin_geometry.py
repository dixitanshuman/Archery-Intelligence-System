"""The two rules that let a round-robin block be cut out of a page.

Both were written against a real failure. The block windows are derived from
the ``MATCH`` labels, and the offset from a label to its score column is not
constant - it runs -10.1 to -12.6 across page 23 of the junior Asia Cup trial,
because the pitch itself is irregular. At -12.0 that page's sixth block opened
at 480.1 and its score ``148`` starts at 479.5, so the score fell out of the
block and every value in it shifted one column left: 16 read as the score, 1 as
the arrow count.

The tests below pin the two things that fixed it - a boundary never lands
inside a number, and the facing page's summary is found by what it contains
rather than by counting columns.
"""

from __future__ import annotations

from extractors.archery.round_robin import (
    _BLOCK_STARTS_AT,
    _aai_id,
    _event_two_at,
    _number,
    _rejoin_decimals,
    _snap,
    _split_name_and_unit,
    _who,
    _windows,
)
from extractors.loaders.base import Word


def _word(text: str, x0: float, width: float = 14.0) -> Word:
    return Word(text=text, x0=x0, x1=x0 + width, top=100.0, bottom=110.0,
                page=1)


class TestSnap:
    def test_a_boundary_in_open_space_does_not_move(self) -> None:
        numbers = [_word("148", 479.5), _word("16", 493.9)]
        assert _snap(470.0, numbers, floor=420.0) == 470.0

    def test_a_boundary_inside_a_number_moves_left_of_it(self) -> None:
        """The junior Asia Cup case, at its real coordinates."""
        numbers = [_word("148", 479.5), _word("16", 493.9)]
        assert _snap(480.1, numbers, floor=422.5) == 479.0

    def test_a_boundary_is_never_moved_past_the_previous_one(self) -> None:
        """A block that swallowed its neighbour would be the worse reading."""
        numbers = [_word("148", 479.5)]
        assert _snap(480.1, numbers, floor=480.0) == 480.1

    def test_touching_the_left_edge_is_not_inside(self) -> None:
        """``x0`` belongs to the block the number opens, so it is not straddled."""
        numbers = [_word("148", 479.5)]
        assert _snap(479.5, numbers, floor=400.0) == 479.5


class TestWindows:
    def test_blocks_run_from_one_label_to_the_next(self) -> None:
        spans = _windows([100.0, 150.0, 200.0], total_at=250.0)
        assert spans == [
            (100.0 + _BLOCK_STARTS_AT, 150.0 + _BLOCK_STARTS_AT),
            (150.0 + _BLOCK_STARTS_AT, 200.0 + _BLOCK_STARTS_AT),
            (200.0 + _BLOCK_STARTS_AT, 250.0 + _BLOCK_STARTS_AT),
        ]

    def test_the_last_block_is_extrapolated_when_nothing_bounds_it(self) -> None:
        """A split spread prints its totals on the facing page."""
        spans = _windows([100.0, 150.0, 200.0])
        assert spans[-1][1] > spans[-1][0]
        assert spans[-1][1] == 200.0 + 50.0 + _BLOCK_STARTS_AT + 0.5

    def test_words_pull_a_boundary_clear_of_a_score(self) -> None:
        nominal = _windows([100.0, 150.0], total_at=200.0)
        snapped = _windows(
            [100.0, 150.0], total_at=200.0,
            words=[_word("148", 137.5), _word("Dhiraj", 60.0)],
        )
        assert nominal[1][0] == 138.0
        assert snapped[1][0] == 137.0
        assert snapped[0][1] == 137.0

    def test_a_name_never_moves_a_boundary(self) -> None:
        """Only numbers are columns; a straddling word that is not one is not."""
        spans = _windows(
            [100.0, 150.0], total_at=200.0,
            words=[_word("Bommadevara", 130.0, width=40.0)],
        )
        assert spans[1][0] == 150.0 + _BLOCK_STARTS_AT


class TestEventTwoBlock:
    #: Vishnu Choudhary's summary row, page 24 of the junior Asia Cup trial:
    #: four Event-1 values, then Event-2 opening with his round-robin total.
    VISHNU = [2048, 1, 0.75, 6.75, 1353, 142, 9.5282, 1, 3, 1.5, 11, 15.5, 1]

    #: Goldi Mishra's, which earned no bonus - so the cell is blank and the
    #: Event-2 block starts one column earlier than Vishnu's.
    GOLDI = [1980, 6, 3.5, 1494, 162, 9.2222, 3, 2.5, 0.25, 7, 9.75, 3]

    def test_the_block_is_found_by_score_and_arrows(self) -> None:
        assert _event_two_at(self.VISHNU, 1353, 142) == 4

    def test_a_missing_event_one_value_does_not_shift_the_answer(self) -> None:
        """Counting in from the left would read Goldi's block one place late."""
        assert _event_two_at(self.GOLDI, 1494, 162) == 3

    def test_totals_the_summary_does_not_print_are_not_found(self) -> None:
        """A misread page must fail the join rather than borrow a neighbour's."""
        assert _event_two_at(self.VISHNU, 1221, 127) is None

    def test_the_two_must_be_adjacent(self) -> None:
        assert _event_two_at(self.VISHNU, 1353, 9.5282) is None


class TestSnapReach:
    """How far a boundary may reach is what tells two straddles apart."""

    def test_a_score_a_fraction_left_of_the_edge_is_the_same_column(self) -> None:
        """Page 29 of the senior World Cup trial: 159 starts 0.04pt early."""
        numbers = [_word("159", 152.06, width=9.1)]
        assert _snap(152.1, numbers, floor=float("-inf")) == 152.06 - 0.5

    def test_an_event_one_value_overhanging_the_edge_is_not(self) -> None:
        """Page 23 of the junior trial: 6.75 overhangs from 13.9pt away."""
        numbers = [_word("6.75", 186.5, width=17.0)]
        assert _snap(200.4, numbers, floor=float("-inf")) == 200.4

    def test_the_first_block_is_snapped_like_the_rest(self) -> None:
        spans = _windows(
            [164.1, 224.6], total_at=285.1,
            words=[_word("159", 152.06, width=9.1)],
        )
        assert spans[0][0] == 152.06 - 0.5


class TestRejoinDecimals:
    """One summary page emits every decimal point as its own word."""

    def test_a_lone_point_is_folded_back_into_the_digits(self) -> None:
        assert _rejoin_decimals(["45", ".", "1302"]) == ["4.5", "1302"]

    def test_a_whole_row_of_them(self) -> None:
        """Basanti Mahato's row, page 28 of the senior World Cup trial."""
        raw = ["45", ".", "1302", "140", "93", ".", "3", "25", ".", "0", "7",
               "95", ".", "5(SO9)"]
        assert _rejoin_decimals(raw) == [
            "4.5", "1302", "140", "9.3", "3", "2.5", "0", "7", "9.5", "5(SO9)",
        ]

    def test_the_repaired_row_is_arithmetically_consistent(self) -> None:
        """2.5 + 0 + 7 = 9.5, where 25 + 0 + 7 is nothing."""
        values = [float(t) for t in _rejoin_decimals(
            ["25", ".", "0", "7", "95", "."]
        )]
        assert values[0] + values[1] + values[2] == values[3]

    def test_an_undamaged_row_is_left_alone(self) -> None:
        raw = ["6.5", "1664", "168", "9.9048", "3"]
        assert _rejoin_decimals(raw) == raw


class TestShootOffNotes:
    def test_a_note_is_stripped_from_the_value_it_hangs_off(self) -> None:
        assert _number("6(SO-10)") == 6.0
        assert _number("1(SO-X*)") == 1.0
        assert _number("5(SO9)") == 5.0

    def test_a_plain_value_is_unaffected(self) -> None:
        assert _number("9.5852") == 9.5852
        assert _number("1,394") == 1394.0

    def test_a_bracketed_arrow_is_still_not_a_number(self) -> None:
        """Only an SO note is stripped, so this fails as it should."""
        assert _number("(10)") is None


class TestWho:
    def test_an_id_identifies_an_archer_where_there_is_one(self) -> None:
        assert _who("AAI-1037", "Vishnu Choudhary", "Jharkhand") == "AAI-1037"

    def test_otherwise_the_name_and_unit_do(self) -> None:
        assert _who("", "Atanu Das", "PSPB") == _who("", "AtanuDas", "PSPB")

    def test_spacing_the_text_layer_lost_does_not_break_the_join(self) -> None:
        """The match page and its summary spell her differently."""
        assert (_who("", "Basanti Mahato", "West Bengal")
                == _who("", "BasantiMahato", "WestBengal"))


class TestAaiId:
    def test_an_id_is_read_from_its_own_word(self) -> None:
        words = [_word("AAI-1037", 60.0), _word("Vishnu", 90.0)]
        assert _aai_id(words) == "AAI-1037"

    def test_a_unit_called_aai_is_not_an_id(self) -> None:
        """She competes for AAI itself; 149 is her first match's score."""
        words = [_word("Vennam", 60.0), _word("AAI", 120.0), _word("149", 152.0)]
        assert _aai_id(words) == ""

    def test_a_sheet_that_prints_no_ids_yields_none(self) -> None:
        words = [_word("Atanu", 60.0), _word("Das", 90.0), _word("PSPB", 120.0)]
        assert _aai_id(words) == ""


class TestSplitNameAndUnit:
    """The header is a hint; the column gap is the boundary."""

    @staticmethod
    def _row(*pairs: tuple[str, float]) -> list[Word]:
        return [_word(t, x, width=len(t) * 5.9) for t, x in pairs]

    def test_the_unit_is_taken_off_the_name(self) -> None:
        """Page 27 of the 2026 open trial: the header reads 7pt right of PSPB."""
        head = self._row(("Atanu", 55.2), ("Das", 67.0), ("PSPB", 123.9))
        name, unit = _split_name_and_unit(head, unit_at=130.8)
        assert [w.text for w in name] == ["Atanu", "Das"]
        assert [w.text for w in unit] == ["PSPB"]

    def test_a_two_word_unit_stays_whole(self) -> None:
        """Ordinary spaces inside the unit are not column gaps."""
        head = self._row(("Basanti", 40.0), ("Mahato", 82.0),
                         ("West", 124.0), ("Bengal", 148.0))
        name, unit = _split_name_and_unit(head, unit_at=126.0)
        assert [w.text for w in name] == ["Basanti", "Mahato"]
        assert [w.text for w in unit] == ["West", "Bengal"]

    def test_the_header_chooses_between_two_wide_gaps(self) -> None:
        head = self._row(("Ojas", 40.0), ("Pravin", 90.0), ("Maharashtra", 140.0))
        name, unit = _split_name_and_unit(head, unit_at=141.0)
        assert [w.text for w in name] == ["Ojas", "Pravin"]
        assert [w.text for w in unit] == ["Maharashtra"]

    def test_a_row_with_nothing_to_split_is_left_alone(self) -> None:
        head = self._row(("Rahul", 40.0))
        name, unit = _split_name_and_unit(head, unit_at=120.0)
        assert [w.text for w in name] == ["Rahul"]
        assert unit == []
