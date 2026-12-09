"""The two rules the bracket reader got wrong first time.

Both failures were silent. Reading shoot-off arrows as digits only left three
tied compound matches at Shillong with no winner at all, because the arrow that
settled them was printed ``X``. Testing a column's left edge exactly dropped
the first word of every third column - the finals column starts at 403.94, not
the 404 it was measured as - which cost the final, the match for third and the
whole of the round of 16, and left a bracket that still looked plausible.
"""

from __future__ import annotations

from extractors.archery.ianseo import (
    _BRACKET_COLUMNS,
    _SHOOT_OFF_ARROW,
    _Slot,
    _arrow_value,
    _column_span,
    _winner,
)


def _slot(score: str, shoot_off: str = "", name: str = "A") -> _Slot:
    return _Slot(top=0.0, name=name, noc="XX", score=score, shoot_off=shoot_off)


class TestTheShootOffArrow:
    def test_an_x_is_read_as_an_arrow(self):
        """``144 (T. X)``: the whole match turns on this one character."""
        found = _SHOOT_OFF_ARROW.search("(T. X)")
        assert found and found.group("arrow") == "X"

    def test_an_arrow_at_the_end_of_a_set_list_is_read(self):
        found = _SHOOT_OFF_ARROW.search("(27,29,30,29,28-T. 9)")
        assert found and found.group("arrow") == "9"

    def test_the_closest_marker_is_kept(self):
        found = _SHOOT_OFF_ARROW.search("(27,28,27,28,29-T. 9+)")
        assert found and found.group("closest") == "+"

    def test_a_plain_set_list_holds_no_arrow(self):
        assert _SHOOT_OFF_ARROW.search("(26,28,29,27,28)") is None

    def test_an_x_outranks_a_ten_and_a_miss_counts_for_nothing(self):
        assert _arrow_value("X") > _arrow_value("10") > _arrow_value("9")
        assert _arrow_value("M") < _arrow_value("1")

    def test_the_closest_marker_does_not_change_an_arrow_s_value(self):
        assert _arrow_value("9+") == _arrow_value("9")


class TestWhoWon:
    def test_the_higher_score_wins(self):
        assert _winner(_slot("6", name="Dhruv"), _slot("5", name="Dhiraj")) == "Dhruv"
        assert _winner(_slot("142", name="A"), _slot("149", name="B")) == "B"

    def test_a_tied_compound_match_is_settled_by_the_arrow(self):
        """G.R.Sriraam's X against Ajay Singh Shekhawat's 9, both on 144."""
        sriraam = _slot("144", "X", "G.R.SRIRAAM")
        shekhawat = _slot("144", "9", "AJAY SINGH SHEKHAWAT")
        assert _winner(sriraam, shekhawat) == "G.R.SRIRAAM"
        assert _winner(shekhawat, sriraam) == "G.R.SRIRAAM"

    def test_equal_arrows_are_settled_by_the_closest_marker(self):
        assert _winner(_slot("5", "9", "A"), _slot("5", "9+", "B")) == "B"

    def test_a_tie_with_nothing_to_separate_it_names_nobody(self):
        """Better no winner than a guessed one; the run reports it instead."""
        assert _winner(_slot("5", "9", "A"), _slot("5", "9", "B")) == ""


class TestColumnSpans:
    def test_a_column_reaches_slightly_left_of_where_it_was_measured(self):
        start, _ = _column_span(2)
        assert start < _BRACKET_COLUMNS[2]
        assert start <= 403.94, "the finals column's first word sits at 403.94"

    def test_the_spans_meet_without_gaps_or_overlap(self):
        spans = [_column_span(index) for index in range(len(_BRACKET_COLUMNS))]
        for (_, end), (start, _) in zip(spans, spans[1:]):
            assert end == start

    def test_every_column_holds_the_position_it_was_measured_at(self):
        for index, column in enumerate(_BRACKET_COLUMNS):
            start, end = _column_span(index)
            assert start <= column < end
