"""What happens to a match nobody shot depends on the bow.

The operator's rule, given 2026-08-19: *recurve bye matches should not be taken
in data, and compound bye matches should be taken with the absentee score being
0.* A recurve record is read as wins and losses, so a win awarded for turning up
distorts it; a compound record is read as totals, so the match belongs in the
table with a zero saying plainly that nobody shot on that target.

The case that prompted it is page 54 of the February 2025 ranking tournament,
where Samiksha Manaktala is marked ``AB`` in two matches and given ``0`` in the
third - the chart itself writes the absence both ways.
"""

from __future__ import annotations

from extractors.archery.elimination.bracket import Entry, Match, Score
from extractors.archery.elimination.records import _score_the_absentee
from extractors.archery.elimination.rounds import parse_round_label
from extractors.archery.elimination.suspect import ABSENTEE_SCORE
from extractors.archery.elimination.tokens import STATUS_BYE, STATUS_DNS


def archer(name: str, score: Score | None = None) -> Entry:
    return Entry(
        band=0, top=0.0, bottom=0.0, page=54, name=name, unit="Delhi",
        aai_id="", seed=None, target=None, score=score, loser_of=None,
        name_x0=0.0, raw=name,
    )


def total(value: int) -> Score:
    return Score(raw=str(value), value=value, shoot_off=None, starred=False, status="")


def absent(status: str = STATUS_DNS) -> Score:
    """What an ``AB`` cell leaves behind: a status and no number."""
    return Score(raw="AB", value=None, shoot_off=None, starred=False, status=status)


def match(a: Entry, b: Entry) -> Match:
    return Match(page=54, band=0, round=parse_round_label("1/8 EL"), a=a, b=b)


class TestTheAbsenteeIsScored:
    def test_an_absent_archer_beside_a_total_takes_a_zero(self) -> None:
        played = match(archer("Kumud Saini", total(144)), archer("Samiksha Manaktala"))
        assert _score_the_absentee(played) is True
        assert played.b.score is not None
        assert played.b.score.value == ABSENTEE_SCORE
        assert played.a.score is not None and played.a.score.value == 144

    def test_an_AB_cell_is_scored_even_though_it_carries_a_score(self) -> None:
        """The test is on the value, not on whether a Score object exists."""
        played = match(archer("Kumud Saini", total(146)),
                       archer("Samiksha Manaktala", absent()))
        assert _score_the_absentee(played) is True
        assert played.b.score is not None
        assert played.b.score.value == ABSENTEE_SCORE

    def test_the_absentee_keeps_the_status_that_named_the_absence(self) -> None:
        played = match(archer("Saloni Kirar", total(146)),
                       archer("Samiksha Manaktala", absent()))
        _score_the_absentee(played)
        assert played.b.score is not None
        assert played.b.score.status == STATUS_DNS

    def test_the_archer_who_shot_is_left_alone(self) -> None:
        played = match(archer("Kumud Saini", total(144)), archer("Samiksha Manaktala"))
        _score_the_absentee(played)
        assert played.a.score is not None and played.a.score.raw == "144"


class TestWhatIsStillRefused:
    def test_a_line_with_nobody_in_it_is_refused(self) -> None:
        """A literal BYE is not a person, so writing the row invents one."""
        empty = archer("BYE", Score(raw="BYE", value=None, shoot_off=None,
                                    starred=False, status=STATUS_BYE))
        played = match(archer("Kumud Saini", total(144)), empty)
        assert _score_the_absentee(played) is False

    def test_a_match_where_neither_side_shot_is_refused(self) -> None:
        """With no total anywhere the zero has nothing to anchor it."""
        played = match(archer("Kumud Saini"), archer("Samiksha Manaktala", absent()))
        assert _score_the_absentee(played) is False
        assert played.a.score is None
