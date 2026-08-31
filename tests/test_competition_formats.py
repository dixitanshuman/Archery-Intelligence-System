"""Each competition type is run in its own format, and the shape table says so.

The operator's rule: competition name -> type -> format -> interpretation. The
same round name does not mean the same thing across types, so a bracket has to
be judged against the format its event is actually run in. Judging a National
Championship - a straight knockout - by the ranking tournament's shape called
correct brackets wrong and let overfull ones through.
"""

from __future__ import annotations

import pytest

from validate_eliminations import _SERIES_SHAPE, _shape_for


class TestEveryTypeHasAShape:
    @pytest.mark.parametrize(
        "series",
        ["NRT", "Final NRT", "Final Women NRT", "Selection Trial",
         "National Championship", "National Games", "Khelo India Games"],
    )
    def test_the_type_is_on_file(self, series: str) -> None:
        assert _shape_for(series, "") is not None

    def test_an_unknown_type_is_not_guessed_at(self) -> None:
        """Flag it rather than judge it by somebody else's format."""
        assert _shape_for("Something New", "") is None


class TestRankingTournamentsRankEverybody:
    def test_an_nrt_plays_thirty_two_matches(self) -> None:
        """Sixteen archers, four matches each."""
        assert sum(_SERIES_SHAPE["NRT"].values()) == 32

    def test_an_nrt_has_a_lower_bracket(self) -> None:
        assert _SERIES_SHAPE["NRT"]["Lower bracket"] > 0

    def test_the_womens_final_ranks_sixteen_not_eight(self) -> None:
        """The name suggests eight; the draw is the full sixteen."""
        assert _SERIES_SHAPE["Final Women NRT"]["R16"] == 8

    def test_a_final_nrt_opens_at_the_quarters(self) -> None:
        """Eight archers, so there is no round of sixteen."""
        assert "R16" not in _SERIES_SHAPE["Final NRT"]
        assert _SERIES_SHAPE["Final NRT"]["Quarter"] == 4


class TestKnockoutsHaveNoLowerBracket:
    @pytest.mark.parametrize(
        "series", ["National Championship", "National Games", "Khelo India Games"]
    )
    def test_nobody_plays_for_the_places_below(self, series: str) -> None:
        assert "Lower bracket" not in _SERIES_SHAPE[series]

    @pytest.mark.parametrize(
        "series", ["National Championship", "National Games", "Khelo India Games"]
    )
    def test_a_bronze_match_is_played(self, series: str) -> None:
        assert _SERIES_SHAPE[series]["3rd-4th"] == 1

    def test_a_championship_opens_at_sixty_four(self) -> None:
        assert _SERIES_SHAPE["National Championship"]["R64"] == 32


class TestTheTwoKheloIndiaGames:
    """One competition type, two draw sizes - the name has to decide."""

    def test_the_youth_games_run_from_sixteen(self) -> None:
        shape = _shape_for("Khelo India Games", "KHELO INDIA YOUTH GAMES - 2025")
        assert "R32" not in shape
        assert shape["R16"] == 8

    def test_the_university_games_run_from_thirty_two(self) -> None:
        shape = _shape_for("Khelo India Games", "KHELO INDIA UNIVERSITY GAMES")
        assert shape["R32"] == 16

    def test_an_unnamed_khelo_india_gets_the_wider_draw(self) -> None:
        """The wider shape, so a correct University bracket is not called an error."""
        assert "R32" in _shape_for("Khelo India Games", "")


class TestSelectionTrials:
    def test_only_the_top_eight_reach_the_bracket(self) -> None:
        """Two qualifications and a round robin come first, so it opens at QF."""
        shape = _SERIES_SHAPE["Selection Trial"]
        assert "R16" not in shape and "R32" not in shape
        assert shape["Quarter"] == 4

    def test_the_round_robin_is_not_counted_as_a_bracket(self) -> None:
        """It is a separate stage, and is not extracted as match play."""
        assert not any("robin" in r.lower() for r in _SERIES_SHAPE["Selection Trial"])
