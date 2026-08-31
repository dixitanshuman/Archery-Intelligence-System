"""Telling the main draw from the placement draw without match numbers.

A ranking tournament keeps its losers playing, and prints both halves of the
draw in the same column: the "1/4 Elimination" column of an NRT holds four real
quarter-finals and four placement matches, one under the other. Which is which
normally comes from the match numbers, and on a scanned document those are half
read - ``M4`` for ``M#4``, ``Jan-00`` for ``M#10`` - so no numbering plan can be
formed and every placement match keeps the column's heading. Six brackets of
the February 2025 ranking tournament then report four semi-finals and eight
quarter-finals.

The draw says which is which on its own: **a main-draw match is between two
archers who have not yet lost.** Anybody carrying a defeat is in the placement
half, whatever column they were drawn in.
"""

from __future__ import annotations

from extractors.archery.elimination.bracket import Entry, Match, Score
from extractors.archery.elimination.reader import CategoryBracket
from extractors.archery.elimination.records import mark_lower_bracket_by_defeat
from extractors.archery.elimination.rounds import parse_round_label


def archer(name: str, value: int) -> Entry:
    return Entry(
        band=0, top=0.0, bottom=0.0, page=1, name=name, unit="", aai_id="",
        seed=None, target=None,
        score=Score(raw=str(value), value=value, shoot_off=None, starred=False, status=""),
        loser_of=None, name_x0=0.0, raw=name,
    )


def match(label: str, winner_name: str, winner_score: int,
          loser_name: str, loser_score: int) -> Match:
    a, b = archer(winner_name, winner_score), archer(loser_name, loser_score)
    played = Match(page=1, band=0, round=parse_round_label(label), a=a, b=b)
    played.winner = a
    return played


def bracket(*matches: Match) -> CategoryBracket:
    made = CategoryBracket.__new__(CategoryBracket)
    made.matches = list(matches)
    return made


def labelled(played: Match) -> Match:
    """A match the document itself marked as placement.

    Stands for a ``Loser of M#9`` label, which is how a ranking tournament
    names the archers in its lower bracket. Its presence outside the final
    round is the evidence the rule requires before it will mark anything.
    """
    played.classification = True
    return played


class TestAnArcherWhoHasLostIsOutOfTheMainDraw:
    def test_a_quarter_between_two_first_round_losers_is_a_placement_match(self) -> None:
        drawn = bracket(
            match("1/8 EL", "Alpha", 6, "Bravo", 2),
            match("1/8 EL", "Charlie", 6, "Delta", 4),
            match("1/4 EL", "Alpha", 6, "Charlie", 0),   # both undefeated
            match("1/4 EL", "Bravo", 6, "Delta", 5),     # both already beaten
            labelled(match("1/4 EL", "Echo", 6, "Foxtrot", 2)),
        )
        assert mark_lower_bracket_by_defeat(drawn) == 1
        assert drawn.matches[2].classification is False
        assert drawn.matches[3].classification is True

    def test_one_beaten_archer_is_enough(self) -> None:
        drawn = bracket(
            match("1/8 EL", "Alpha", 6, "Bravo", 2),
            match("1/4 EL", "Alpha", 6, "Bravo", 1),
            labelled(match("1/4 EL", "Echo", 6, "Foxtrot", 2)),
        )
        assert mark_lower_bracket_by_defeat(drawn) == 1
        assert drawn.matches[1].classification is True

    def test_the_reason_is_recorded_on_the_match(self) -> None:
        drawn = bracket(
            match("1/8 EL", "Alpha", 6, "Bravo", 2),
            match("1/4 EL", "Bravo", 6, "Alpha", 1),
            labelled(match("1/4 EL", "Echo", 6, "Foxtrot", 2)),
        )
        mark_lower_bracket_by_defeat(drawn)
        assert any("already lost" in w for w in drawn.matches[1].warnings)


class TestWhatIsLeftAlone:
    def test_a_straight_knockout_marks_nothing(self) -> None:
        """A championship sends its losers home, so nobody in a later round lost."""
        drawn = bracket(
            match("1/8 EL", "Alpha", 6, "Bravo", 2),
            match("1/8 EL", "Charlie", 6, "Delta", 4),
            match("1/4 EL", "Alpha", 6, "Charlie", 0),
        )
        assert mark_lower_bracket_by_defeat(drawn) == 0
        assert all(m.classification is False for m in drawn.matches)

    def test_a_match_already_marked_by_the_numbering_is_not_recounted(self) -> None:
        drawn = bracket(
            match("1/8 EL", "Alpha", 6, "Bravo", 2),
            labelled(match("1/4 EL", "Bravo", 6, "Alpha", 1)),
        )
        assert mark_lower_bracket_by_defeat(drawn) == 0

    def test_a_draw_with_no_placement_half_is_never_touched(self) -> None:
        """A straight knockout sends its losers home.

        An archer who lost turning up in a later round is a misreading, and
        marking it as placement would hide the fault as a format feature. Two
        national championship brackets were relabelled that way.
        """
        drawn = bracket(
            match("1/8 EL", "Alpha", 6, "Bravo", 2),
            match("1/4 EL", "Bravo", 6, "Alpha", 1),   # a misread, not placement
        )
        assert mark_lower_bracket_by_defeat(drawn) == 0
        assert drawn.matches[1].classification is False

    def test_a_round_with_no_winner_read_leaves_the_next_unjudged(self) -> None:
        """Without knowing who lost, nothing later can be decided."""
        first = match("1/8 EL", "Alpha", 6, "Bravo", 2)
        first.winner = None
        drawn = bracket(
            first,
            match("1/4 EL", "Bravo", 6, "Alpha", 1),
            labelled(match("1/4 EL", "Echo", 6, "Foxtrot", 2)),
        )
        assert mark_lower_bracket_by_defeat(drawn) == 0

    def test_the_first_round_is_never_marked(self) -> None:
        drawn = bracket(
            match("1/8 EL", "Alpha", 6, "Bravo", 2),
            match("1/8 EL", "Charlie", 6, "Delta", 4),
            labelled(match("1/4 EL", "Echo", 6, "Foxtrot", 2)),
        )
        assert mark_lower_bracket_by_defeat(drawn) == 0
