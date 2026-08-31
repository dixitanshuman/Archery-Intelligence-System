"""When the bracket's advance disagrees with the higher score.

The operator's reading of every real case in this corpus is that the *scores*
were printed against the wrong archers, not that the wrong archer advanced, so
``_confirm`` exchanges them and says so on the match.

That deduction rests entirely on which number is higher, which makes it unsafe
the moment one of the numbers is not a score. Page 10 of the April 2026 Khelo
India final prints ``Charuta Mohan Kamalapur 6`` against ``Harpreet Kaur 32``
in a set-point match, where 7 is the maximum. Charuta is the archer the bracket
advances, so the exchange fired on the strength of the 32 and moved the corrupt
number onto the winner while handing her real 6 to the loser.
"""

from __future__ import annotations

from extractors.archery.elimination.bracket import (
    WINNER_SCORE,
    Entry,
    Match,
    Score,
    _confirm,
    _is_a_score,
)
from extractors.archery.elimination.rounds import parse_round_label


def archer(name: str, value: int | None) -> Entry:
    score = (
        None if value is None
        else Score(raw=str(value), value=value, shoot_off=None, starred=False, status="")
    )
    return Entry(
        band=0, top=0.0, bottom=0.0, page=10, name=name, unit="", aai_id="",
        seed=None, target=None, score=score, loser_of=None, name_x0=0.0, raw=name,
    )


def match(a: Entry, b: Entry, advanced: Entry) -> Match:
    played = Match(page=10, band=0, round=parse_round_label("1/8 EL"), a=a, b=b)
    played.winner = advanced
    return played


class TestWhatCountsAsAScore:
    def test_set_points_count(self) -> None:
        assert _is_a_score(Score(raw="6", value=6, shoot_off=None, starred=False, status=""))

    def test_a_cumulative_total_counts(self) -> None:
        assert _is_a_score(Score(raw="144", value=144, shoot_off=None, starred=False, status=""))

    def test_a_value_in_neither_band_does_not(self) -> None:
        assert not _is_a_score(Score(raw="32", value=32, shoot_off=None, starred=False, status=""))

    def test_a_missing_score_is_not_a_wrong_one(self) -> None:
        """One score and one blank is the ordinary case; it must still exchange."""
        assert _is_a_score(None)


class TestTheExchange:
    def test_two_real_scores_are_still_exchanged(self) -> None:
        winner_by_score, advanced = archer("Loser", 6), archer("Advanced", 2)
        played = match(advanced, winner_by_score, advanced)
        _confirm(played, winner_by_score, WINNER_SCORE)
        assert played.a.score is not None and played.a.score.value == 6
        assert played.b.score is not None and played.b.score.value == 2
        assert played.winner is advanced

    def test_an_impossible_score_is_left_where_it_was_printed(self) -> None:
        charuta, harpreet = archer("Charuta Mohan Kamalapur", 6), archer("Harpreet Kaur", 32)
        played = match(charuta, harpreet, charuta)
        _confirm(played, harpreet, WINNER_SCORE)
        assert played.a.score is not None and played.a.score.value == 6
        assert played.b.score is not None and played.b.score.value == 32
        assert played.winner is charuta

    def test_the_refusal_is_recorded_on_the_match(self) -> None:
        charuta, harpreet = archer("Charuta Mohan Kamalapur", 6), archer("Harpreet Kaur", 32)
        played = match(charuta, harpreet, charuta)
        _confirm(played, harpreet, WINNER_SCORE)
        assert any("not a score in any system" in w for w in played.warnings)
