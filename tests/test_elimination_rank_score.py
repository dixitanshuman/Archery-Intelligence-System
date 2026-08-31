"""Splitting a rank from a score when the sheet printed them with no gap.

The layouts that put a rank column beside the score hand both numbers over as
one word whenever they are set tightly - ``136`` is a rank of 13 and a score of
6. Read as a score it puts a finishing position where a recurve match cannot
exceed 7; discarded, the score is lost, and because a match is only written
when both its scores were read, the whole match goes with it.

That is why brackets in this archive held half the matches their format plays.
"""

from __future__ import annotations

import pytest

from extractors.archery.elimination.bracket import Entry, unglue_rank_and_score
from extractors.archery.elimination.tokens import parse_score


def _entry(name: str, *, band: int = 0, seed: int | None = None,
           pending: str = "", top: float = 0.0) -> Entry:
    return Entry(band=band, top=top, bottom=top, page=1, name=name,
                 seed=seed, pending_rank_score=pending)


def _page(*entries: Entry) -> dict[int, list[Entry]]:
    columns: dict[int, list[Entry]] = {}
    for entry in entries:
        columns.setdefault(entry.band, []).append(entry)
    return columns


class TestGluedRankAndScore:
    def test_a_two_figure_rank_leaves_its_score_behind(self):
        # "136" beside an archer seeded 13 is a score of 6.
        seeded = _entry("MAYANK KUMAR", seed=13)
        glued = _entry("MAYANK KUMAR", band=1, pending="136")
        assert unglue_rank_and_score(_page(seeded, glued)) == 1
        assert glued.score is not None and glued.score.value == 6
        assert glued.pending_rank_score == ""

    def test_a_compound_total_survives_the_same_split(self):
        seeded = _entry("Paras Hooda", seed=10)
        glued = _entry("Paras Hooda", band=1, pending="102")
        assert unglue_rank_and_score(_page(seeded, glued)) == 1
        assert glued.score.value == 2

    def test_a_pending_equal_to_the_seed_is_the_rank_alone(self):
        # The score really was not printed. Nothing is invented for them.
        seeded = _entry("Rahul", seed=1)
        bare = _entry("Rahul", band=1, pending="1")
        assert unglue_rank_and_score(_page(seeded, bare)) == 0
        assert bare.score is None

    def test_a_lone_compound_total_is_taken_as_the_score(self):
        # No rank was printed, so the whole number is the score.
        seeded = _entry("Abhishek Verma", seed=2)
        lone = _entry("Abhishek Verma", band=1, pending="149")
        assert unglue_rank_and_score(_page(seeded, lone)) == 1
        assert lone.score.value == 149

    def test_a_three_figure_total_is_read_without_any_seed(self):
        # Nothing to measure against, but no rank in these brackets reaches
        # three figures.
        lone = _entry("Unknown Archer", band=1, pending="148")
        assert unglue_rank_and_score(_page(lone)) == 1
        assert lone.score.value == 148

    def test_a_two_figure_number_is_left_alone_without_a_seed(self):
        # Could be a rank or a score and there is no way to tell, so it is
        # refused rather than guessed.
        lone = _entry("Unknown Archer", band=1, pending="14")
        assert unglue_rank_and_score(_page(lone)) == 0
        assert lone.score is None

    def test_an_implausible_remainder_is_refused(self):
        # Seed 1 with "150": the split would leave "50", which is neither a
        # set-point score nor a compound total. The whole number is the score.
        seeded = _entry("Sahil Rajesh jadhav", seed=1)
        glued = _entry("Sahil Rajesh jadhav", band=1, pending="150")
        assert unglue_rank_and_score(_page(seeded, glued)) == 1
        assert glued.score.value == 150

    def test_an_entry_that_already_has_a_score_is_untouched(self):
        seeded = _entry("Amit kumar", seed=7)
        done = _entry("Amit kumar", band=1, pending="76")
        done.score = parse_score("6")
        assert unglue_rank_and_score(_page(seeded, done)) == 0
        assert done.score.value == 6

    def test_the_seed_is_matched_on_the_name_not_the_position(self):
        # Two archers on the same page, each settled by their own seed.
        a_seed = _entry("MAYANK KUMAR", seed=13)
        b_seed = _entry("Paras Hooda", seed=10, top=10.0)
        a = _entry("MAYANK KUMAR", band=1, pending="136")
        b = _entry("Paras Hooda", band=1, pending="102", top=10.0)
        assert unglue_rank_and_score(_page(a_seed, b_seed, a, b)) == 2
        assert (a.score.value, b.score.value) == (6, 2)

    def test_a_rank_on_a_compound_page_is_not_read_as_a_set_score(self):
        """The regression this check exists to prevent.

        A bare "1" is a good recurve set score and an impossible compound
        total. Without knowing which page it is, the rank column of a compound
        bracket reads as a page full of one-point wins - which is exactly what
        happened, and what the original guard was there to stop.
        """
        scored = _entry("Sahil Rajesh jadhav", seed=9)
        scored.score = parse_score("141")          # says: compound page
        rank_only = _entry("Paramjeet Singh", band=1, seed=3, pending="1")
        assert unglue_rank_and_score(_page(scored, rank_only)) == 0
        assert rank_only.score is None

    def test_the_same_number_is_a_score_on_a_recurve_page(self):
        scored = _entry("Rahul", seed=9)
        scored.score = parse_score("6")            # says: recurve page
        other = _entry("Tarundeep Rai", band=1, seed=3, pending="1")
        assert unglue_rank_and_score(_page(scored, other)) == 1
        assert other.score.value == 1

    def test_the_discipline_is_read_from_the_page_not_the_heading(self):
        from extractors.archery.elimination.bracket import _scores_compound
        recurve = _entry("A", seed=1)
        recurve.score = parse_score("6")
        assert _scores_compound(_page(recurve)) is False
        compound = _entry("B", seed=1)
        compound.score = parse_score("145")
        assert _scores_compound(_page(compound)) is True
        assert _scores_compound(_page(_entry("C", seed=1))) is None

    @pytest.mark.parametrize("value", ["8", "9", "59", "151", "200"])
    def test_numbers_between_the_two_scoring_ranges_are_refused(self, value):
        # Above set points, below a compound total: a rank or a target number.
        lone = _entry("Someone", band=1, pending=value)
        assert unglue_rank_and_score(_page(lone)) == 0
        assert lone.score is None


class TestDistanceFollowsTheEvent:
    """A heading's distance is derived, so a correction must recompute it.

    A compound sub junior bracket sat at 70m because the page inherited a
    recurve heading, its own scores corrected the bow style, and the distance
    the recurve reading implied stayed behind. In the database that became a
    second event holding all the matches and none of the qualifiers.
    """

    @staticmethod
    def _heading(bow="Recurve", level="Senior", gender="Male"):
        from extractors.archery.headings import EventHeading
        from extractors.archery.headings import _distance
        return EventHeading(raw="", gender=gender, event_name=bow,
                            event_level=level,
                            event_distance=_distance(bow, level))

    def test_correcting_the_bow_style_recomputes_the_distance(self):
        from extractors.archery.headings import with_event
        inherited = self._heading("Recurve", "Sub Junior")
        assert inherited.event_distance == "60m"
        corrected = with_event(inherited, event_name="Compound")
        assert corrected.event_distance == "50m"

    def test_correcting_the_level_recomputes_the_distance(self):
        from extractors.archery.headings import with_event
        corrected = with_event(self._heading("Recurve", "Senior"),
                               event_level="Sub Junior")
        assert corrected.event_distance == "60m"

    def test_the_shorthand_path_sets_all_three_together(self):
        from extractors.archery.headings import with_event
        corrected = with_event(self._heading("Recurve", "Senior", "Male"),
                               event_name="Compound", gender="Female",
                               event_level="Sub Junior")
        assert (corrected.event_name, corrected.gender,
                corrected.event_level, corrected.event_distance) == (
            "Compound", "Female", "Sub Junior", "50m")

    def test_gender_alone_leaves_the_distance_alone(self):
        from extractors.archery.headings import with_event
        inherited = self._heading("Recurve", "Sub Junior")
        assert with_event(inherited, gender="Female").event_distance == "60m"

    def test_compound_is_50m_at_every_age(self):
        from extractors.archery.headings import with_event
        for level in ("Senior", "Junior", "Sub Junior"):
            corrected = with_event(self._heading("Recurve", level),
                                   event_name="Compound")
            assert corrected.event_distance == "50m", level


class TestWrappedUnits:
    """A unit that wrapped onto its own line is not an archer.

    Where a sheet sets a name on one line and the unit and score on the next,
    and the gap is a shade wider than the wrap limit, the second line stands
    alone and reads as a competitor called "Delhi" with a score of 144. Its
    column then holds an odd number of archers and pairs into nothing, so the
    whole column is lost.

    The narrowing matters more than the rule. Applied to every column this
    costs 12 matches on the tightly-spaced scanned document to gain 4 on the
    wrapping one; applied only to columns that cannot pair as they stand, it
    gains 32 across the archive and loses nothing anywhere.
    """

    @staticmethod
    def _e(name, unit="", band=0, top=0.0, score="144"):
        return Entry(band=band, top=top, bottom=top, page=1, name=name,
                     unit=unit,
                     score=parse_score(score) if score is not None else None)

    def test_an_odd_column_loses_its_wrapped_unit(self):
        from extractors.archery.elimination.bracket import drop_wrapped_units
        column = [self._e("DRISHTI", "Delhi"), self._e("Minal", "Delhi"),
                  self._e("Delhi")]
        entries = {0: column}
        assert drop_wrapped_units(entries) == 1
        assert [e.name for e in entries[0]] == ["DRISHTI", "Minal"]

    def test_an_even_column_is_left_alone(self):
        # It already pairs, so removing anything can only do harm. This is the
        # narrowing that turned a net loss into a net gain.
        from extractors.archery.elimination.bracket import drop_wrapped_units
        column = [self._e("DRISHTI", "Delhi"), self._e("Delhi")]
        entries = {0: column}
        assert drop_wrapped_units(entries) == 0
        assert len(entries[0]) == 2

    def test_an_archer_with_a_unit_is_never_dropped(self):
        from extractors.archery.elimination.bracket import drop_wrapped_units
        # "Delhi" here is a real entrant: they carry a unit of their own.
        column = [self._e("A", "Delhi"), self._e("B", "Delhi"),
                  self._e("Delhi", "Haryana")]
        entries = {0: column}
        assert drop_wrapped_units(entries) == 0

    def test_a_name_matching_no_unit_on_the_page_survives(self):
        from extractors.archery.elimination.bracket import drop_wrapped_units
        column = [self._e("A", "Delhi"), self._e("B", "Delhi"),
                  self._e("Kavya")]
        entries = {0: column}
        assert drop_wrapped_units(entries) == 0

    def test_only_enough_are_dropped_to_make_the_column_pair(self):
        from extractors.archery.elimination.bracket import drop_wrapped_units
        column = [self._e("A", "Delhi"), self._e("Delhi"), self._e("Delhi")]
        entries = {0: column}
        assert drop_wrapped_units(entries) == 1
        assert len(entries[0]) == 2

    def test_a_stray_with_no_score_is_left_alone(self):
        """The guard that keeps the rule from inventing matches.

        A fragment carrying a score is the tail of a real entry. One without
        is a loose stray, and removing it leaves the two archers on either
        side to pair with each other - which invented a scoreless
        lower-bracket match and pushed its bracket past the 32 its format
        plays.
        """
        from extractors.archery.elimination.bracket import drop_wrapped_units
        column = [self._e("A", "Delhi"), self._e("B", "Delhi"),
                  self._e("Delhi", score=None)]
        entries = {0: column}
        assert drop_wrapped_units(entries) == 0
        assert len(entries[0]) == 3

    def test_a_page_with_no_units_at_all_is_untouched(self):
        from extractors.archery.elimination.bracket import drop_wrapped_units
        entries = {0: [self._e("A"), self._e("B"), self._e("C")]}
        assert drop_wrapped_units(entries) == 0
