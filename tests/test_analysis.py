"""Tests for the athlete performance analysis.

Focused on the rules that would fail quietly in production: the shape of the
scoring curve outside its anchors, what counts as one competition, and whether
two spellings are one athlete.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from analysis.categories import (
    DISTANCE_GROUPS,
    SENIOR_CATEGORY,
    U18,
    U21,
    age_category,
    band_year,
    BANDS_ROLLED_FROM,
    BANDS_ROLLED_TO,
    benchmark_category,
    benchmark_label,
    compute_age,
    display_gender,
)
from analysis.identity import same_person, search_roster
from analysis.merge import merge_qualifications
from analysis.records import Competition, CompetitionKey, parse_competition_date
from analysis.scoring import (
    TAIL_EXTEND,
    TAIL_TO_ZERO,
    BenchmarkRow,
    compute_metrics,
    load_benchmark_rows,
    score_to_points,
)

ANCHORS = {100: 699.0, 95: 694.25, 90: 691.75, 50: 671.0}


def _row(tail: str = TAIL_TO_ZERO) -> BenchmarkRow:
    return BenchmarkRow.from_mapping("Recurve Men(21 or above)", ANCHORS, tail)


def _result_row(**overrides):
    base = {
        "record_type": "Results",
        "Comp_Name": "Test Open",
        "Comp_Date": "10-05-2025",
        "AAI_ID": "AAI-1",
        "Name": "Test Archer",
        "Gender": "Male",
        "Event Distance": "70m",
        "Event Level": "Senior",
        "Event Name": "Recurve",
        "Round": 1,
        "Total": 650,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# The scoring curve
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("points,score", sorted(ANCHORS.items()))
def test_every_anchor_returns_its_own_points_exactly(points, score):
    assert score_to_points(score, _row()) == pytest.approx(points)


def test_scores_above_the_top_anchor_are_capped():
    assert score_to_points(720, _row()) == 100
    assert score_to_points(699.0001, _row()) == 100


def test_between_anchors_is_linear():
    """Halfway between the 90 and 95 anchors is worth 92.5."""
    midpoint = (ANCHORS[90] + ANCHORS[95]) / 2
    assert score_to_points(midpoint, _row()) == pytest.approx(92.5)


def test_points_never_fall_as_the_score_rises():
    previous = -1.0
    for score in range(500, 721):
        points = score_to_points(float(score), _row())
        assert points >= previous, f"points dropped at {score}"
        previous = points


def test_to_zero_tail_keeps_the_field_ranked_below_the_lowest_anchor():
    row = _row(TAIL_TO_ZERO)
    low, lower = score_to_points(650, row), score_to_points(600, row)
    assert 0 < lower < low < 50, "should stay above zero and keep decreasing"


def test_extend_tail_continues_the_gradient_and_floors_at_zero():
    row = _row(TAIL_EXTEND)
    # The 50-to-90 gradient is 40 points over 20.75 score, so ~1.93 per point.
    assert score_to_points(666, row) == pytest.approx(50 - 5 * 40 / 20.75, abs=0.01)
    assert score_to_points(400, row) == 0.0


def test_a_zero_score_is_worth_nothing_under_either_tail():
    assert score_to_points(0, _row(TAIL_TO_ZERO)) == 0.0
    assert score_to_points(0, _row(TAIL_EXTEND)) == 0.0


def test_anchors_that_run_backwards_are_rejected():
    with pytest.raises(ValueError, match="monotone"):
        BenchmarkRow.from_mapping("bad", {100: 600.0, 50: 700.0})


def test_benchmark_columns_are_parsed_from_their_headers():
    rows = load_benchmark_rows(
        [
            {
                "Benchmark": "Recurve Men(U-21)",
                "P(100)": 675.5,
                "P(50)": 635.0,
                "A(100)": 673.4,
                "A(50)": 633.4,
            }
        ]
    )
    assert set(rows) == {"Recurve Men(U-21)|P", "Recurve Men(U-21)|A"}
    assert score_to_points(675.5, rows["Recurve Men(U-21)|P"]) == 100
    assert score_to_points(633.4, rows["Recurve Men(U-21)|A"]) == 50


def test_a_measure_with_too_few_anchors_is_skipped_not_fatal():
    """A malformed benchmark file must not take the whole run down."""
    rows = load_benchmark_rows(
        [{"Benchmark": "Recurve Men(U-21)", "P(100)": 675.5, "A(100)": 673.4, "A(50)": 633.4}]
    )
    assert set(rows) == {"Recurve Men(U-21)|A"}, "P had one anchor and was dropped"


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def test_peak_consistency_and_form_use_the_right_scores():
    from analysis.scoring import V1

    # Newest first. Pinned to v1, where every category takes four.
    scores = [640.0, 700.0, 650.0, 660.0, 690.0, 680.0]
    metrics = compute_metrics(scores, None, model=V1)

    assert metrics.peak == pytest.approx((700 + 690 + 680 + 660) / 4)
    assert metrics.consistency == pytest.approx(sum(scores) / 6)
    assert metrics.form == pytest.approx((640 + 700 + 650 + 660) / 4)
    assert metrics.competition_count == 6


def test_fewer_than_four_competitions_uses_every_score():
    from analysis.scoring import V1

    # Pinned to v1: v2 reports Consistency as absent below four scores.
    metrics = compute_metrics([600.0, 700.0], None, model=V1)
    assert metrics.peak == metrics.consistency == metrics.form == pytest.approx(650.0)


def test_final_points_is_the_weighted_blend():
    from analysis.scoring import V2

    metrics = compute_metrics([680.0], _row_map(), category=SENIOR_CATEGORY, model=V2)
    # One score: Consistency is absent below four, so Peak and Form carry it.
    assert metrics.consistency_points is None
    assert metrics.final_points == pytest.approx(
        (metrics.peak_points * 0.35 + metrics.form_points * 0.40) / 0.75
    )


class TestFinalPoints:
    """A weighted blend, renormalised over what could be computed."""

    @staticmethod
    def _metrics(peak, consistency, form):
        from analysis.scoring import V2, PerformanceMetrics

        return PerformanceMetrics(
            peak=None, consistency=None, form=None,
            peak_points=peak, consistency_points=consistency, form_points=form,
            competition_count=5, model=V2,
        )

    def test_all_three_present(self):
        m = self._metrics(80.0, 60.0, 70.0)
        assert m.final_points == pytest.approx(80 * 0.35 + 60 * 0.25 + 70 * 0.40)
        assert m.coverage == pytest.approx(1.0)

    def test_consistency_absent_renormalises_over_the_rest(self):
        m = self._metrics(80.0, None, 70.0)
        assert m.final_points == pytest.approx((80 * 0.35 + 70 * 0.40) / 0.75)
        assert m.coverage == pytest.approx(0.75)

    def test_form_absent_renormalises_over_the_rest(self):
        m = self._metrics(80.0, 60.0, None)
        assert m.final_points == pytest.approx((80 * 0.35 + 60 * 0.25) / 0.60)
        assert m.coverage == pytest.approx(0.60)

    def test_a_missing_measure_is_never_defaulted_to_a_neutral_value(self):
        # Peak alone must read as Peak, not as Peak blended with an invented 50.
        m = self._metrics(80.0, None, None)
        assert m.final_points == pytest.approx(80.0)
        assert m.coverage == pytest.approx(0.35)

    def test_nothing_present_is_none(self):
        m = self._metrics(None, None, None)
        assert m.final_points is None
        assert m.coverage == pytest.approx(0.0)

    def test_v1_is_still_the_equal_weight_mean(self):
        from analysis.scoring import V1, PerformanceMetrics

        m = PerformanceMetrics(
            peak=None, consistency=None, form=None,
            peak_points=90.0, consistency_points=60.0, form_points=30.0,
            competition_count=5, model=V1,
        )
        assert m.final_points == pytest.approx(60.0)

    def test_compute_metrics_stamps_the_model_it_used(self):
        # Without the stamp a later reader falls back to the *selected* model
        # and would weight v1 numbers as v2 if the selection changed in between.
        from analysis.scoring import V1, V2

        assert compute_metrics([680.0], _row(), category=SENIOR_CATEGORY, model=V1).model is V1
        assert compute_metrics([680.0], _row(), category=SENIOR_CATEGORY, model=V2).model is V2
        assert compute_metrics([], None, model=V1).model is V1


def _row_map():
    return _row()


def test_no_scores_yields_no_metrics():
    metrics = compute_metrics([], _row())
    assert metrics.competition_count == 0
    assert metrics.peak is None and metrics.final_points is None


# ---------------------------------------------------------------------------
# Merging
# ---------------------------------------------------------------------------


def test_multiple_rounds_at_one_competition_are_averaged():
    rows = [
        _result_row(Round=1, Total=660),
        _result_row(Round=2, Total=670),
        _result_row(Round=3, Total=680),
    ]
    result = merge_qualifications(rows, [], min_score=0)

    assert len(result.scores) == 1, "three rounds are one competition"
    assert result.scores[0].score == pytest.approx(670.0)
    assert result.scores[0].rounds == 3


def test_the_same_competition_at_two_levels_stays_two_columns():
    rows = [
        _result_row(**{"Event Level": "Senior", "Total": 664}),
        _result_row(**{"Event Level": "Junior", "Total": 658}),
    ]
    result = merge_qualifications(rows, [], min_score=0)

    assert len(result.competitions) == 2
    assert sorted(s.score for s in result.scores) == [658, 664]
    headers = sorted(c.header for c in result.competitions.values())
    assert headers[0].endswith("_10 May 2025") and "(J)" in headers[0]
    assert "(S)" in headers[1]


def test_marker_rows_never_become_competitions():
    marker = _result_row(record_type="(no Indian athletes)", AAI_ID=None, Total=None)
    result = merge_qualifications([], [marker], min_score=0)
    assert not result.competitions and not result.scores


def test_exactly_repeated_rows_are_collapsed():
    row = _result_row()
    result = merge_qualifications([row, dict(row)], [], min_score=0)

    assert result.duplicate_rows_removed == 1
    assert result.scores[0].rounds == 1, "a repeat is not a second round"


def test_scores_below_the_threshold_are_excluded_and_reported():
    rows = [_result_row(Total=3), _result_row(Comp_Date="11-05-2025", Total=660)]
    result = merge_qualifications(rows, [], min_score=400)

    assert len(result.scores) == 1
    assert len(result.dropped) == 1
    assert "threshold" in result.dropped[0].reason


def test_a_state_name_in_the_name_column_is_excluded_and_reported():
    """Some documents put a state heading where the athlete name belongs."""
    rows = [
        _result_row(Name="Haryana", Total=655),
        _result_row(Comp_Date="11-05-2025", Total=660),
    ]
    result = merge_qualifications(rows, [], min_score=0, excluded_names=frozenset({"haryana"}))

    assert len(result.scores) == 1, "the state-named row must not be credited to anyone"
    assert any("not a person" in d.reason for d in result.dropped)


def test_excluding_no_names_leaves_every_row():
    rows = [_result_row(Name="Haryana", Total=655)]
    assert len(merge_qualifications(rows, [], min_score=0).scores) == 1


def test_national_and_international_histories_combine_for_one_athlete():
    national = [_result_row(Comp_Name="Nationals", Total=650)]
    international = [
        _result_row(Comp_Name="World Cup", Comp_Date="01-06-2025", Total=670)
    ]
    result = merge_qualifications(national, international, min_score=0)

    assert len(result.scores) == 2
    assert {s.competition.name for s in result.scores} == {"nationals", "world cup"}


def test_an_id_naming_two_athletes_is_reported_but_kept_by_default():
    rows = [_result_row(Name="Prabal Pratap"), _result_row(Name="Harsh Kumar", Total=690)]
    result = merge_qualifications(rows, [], min_score=0)

    assert result.id_conflicts and not result.id_conflicts[0].resolved
    assert len(result.scores) == 1, "both names group under the one id by default"


def test_splitting_conflicting_ids_keeps_only_the_dominant_athlete():
    rows = [
        _result_row(Name="Prabal Pratap", Round=1, Total=700),
        _result_row(Name="Prabal Pratap", Round=2, Total=706),
        _result_row(Name="Harsh Kumar", Round=1, Comp_Date="01-06-2025", Total=690),
    ]
    result = merge_qualifications(rows, [], min_score=0, split_conflicts=True)

    assert result.id_conflicts[0].resolved
    assert [s.score for s in result.scores] == [pytest.approx(703.0)]
    assert any("also used by" in d.reason for d in result.dropped)


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "left,right",
    [
        ("mayank kumar", "mayankkumar"),
        ("mahendar mawar", "mahendra mawar"),
        ("smaran sarvesh", "l.r. smaran sarvesh"),
        ("padhiyar maitriben arvindbhai", "maitriben arvindbhai padhiyar"),
        ("chinmayi tirunagari", "t. chinmayi"),
        ("shivam rajendra chikhale", "shivam chikhale"),
    ],
)
def test_spelling_variants_are_one_athlete(left, right):
    assert same_person(left, right)


@pytest.mark.parametrize(
    "left,right",
    [
        ("prabal pratap", "harsh kumar"),
        ("parneet kaur", "avneet kaur"),
        ("anjali kumari", "sayan samanta"),
    ],
)
def test_different_archers_are_not_merged(left, right):
    assert not same_person(left, right)


# ---------------------------------------------------------------------------
# Searching a roster
# ---------------------------------------------------------------------------

ROSTER = {
    "AAI-1": "Mihir Nitin Apar",
    "AAI-2": "A.M. ANAND",
    "AAI-3": "PATHAN MAHEK JAKIRKHAN",
    "AAI-4": "DNYANESH BALAJI CHERALE",
    "AAI-5": "Mannat",
    "AAI-6": "Vihaan Khatri",
    "AAI-7": "Ishan",
    "AAI-8": "Amit Kumar",
    "AAI-9": "AMIT KUMAR",
    "AAI-10": "Tamnna Deshwal",
}


def test_a_dropped_middle_name_still_finds_the_athlete():
    tier, hits = search_roster("Mihir Apar", ROSTER)
    assert hits == ["AAI-1"] and tier == "contains-all-parts"


def test_initials_are_not_expanded_when_searching():
    """'A.M. Anand' must not answer to 'Mihir Apar'."""
    _, hits = search_roster("Mihir Apar", ROSTER)
    assert "AAI-2" not in hits


def test_a_reordered_name_is_found():
    _, hits = search_roster("Mahek Pathan", ROSTER)
    assert hits == ["AAI-3"]


def test_a_repeated_single_word_name_matches_the_plain_one():
    """Squad lists write 'Mannat Mannat' where the roster has 'Mannat'."""
    tier, hits = search_roster("Mannat Mannat", ROSTER)
    assert hits == ["AAI-5"] and tier == "exact"


def test_a_near_miss_is_reported_as_no_match_not_guessed():
    """'Ishan Khatri' is neither 'Vihaan Khatri' nor 'Ishan' - ask, do not guess."""
    tier, hits = search_roster("Ishan Khatri", ROSTER)
    assert hits == [] and tier == "no-match"


def test_several_identical_names_are_all_returned():
    _, hits = search_roster("Amit Kumar", ROSTER)
    assert sorted(hits) == ["AAI-8", "AAI-9"], "the caller must be told it is ambiguous"


def test_a_missing_letter_is_matched_on_the_last_tier_only():
    """'Tamanna' for the roster's 'Tamnna' - one inserted letter."""
    tier, hits = search_roster("Tamanna Deshwal", ROSTER)
    assert hits == ["AAI-10"] and tier == "contains-all-parts-fuzzy"


def test_a_transposition_is_reported_rather_than_guessed():
    """'Cherela' for 'Cherale' scores no better than two unrelated names, so the
    search declines it. Asking is the correct outcome, not a silent guess."""
    assert search_roster("Dnyanesh Cherela", ROSTER)[1] == []


def test_a_tight_tier_is_never_diluted_by_a_loose_one():
    """An exact match wins outright, even when looser rules would add others."""
    tier, hits = search_roster("Ishan", ROSTER)
    assert hits == ["AAI-7"] and tier == "exact"


def test_an_empty_query_matches_nothing():
    assert search_roster("   ", ROSTER) == ("empty-query", [])


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


class TestAgeCategory:
    """World Archery's rule: the category is fixed for a calendar year."""

    TODAY = date(2026, 9, 29)

    def test_an_archer_turning_21_this_year_is_already_senior(self):
        # Born 15 Nov 2005: still 20 today, Senior since 1 January.
        assert age_category(date(2005, 11, 15), self.TODAY) == SENIOR_CATEGORY

    def test_an_archer_turning_21_next_year_is_still_under_21(self):
        assert age_category(date(2006, 11, 15), self.TODAY) == U21

    def test_an_archer_turning_18_this_year_is_under_21_not_under_18(self):
        assert age_category(date(2008, 12, 31), self.TODAY) == U21

    def test_an_archer_turning_17_this_year_is_under_18(self):
        assert age_category(date(2009, 1, 1), self.TODAY) == U18

    def test_a_31_december_birthday_promotes_with_everyone_else(self):
        born = date(2005, 12, 31)
        assert age_category(born, date(2025, 12, 31)) == U21
        assert age_category(born, date(2026, 1, 1)) == SENIOR_CATEGORY

    def test_a_1_january_birthday_promotes_on_the_same_day(self):
        born = date(2006, 1, 1)
        assert age_category(born, date(2025, 12, 31)) == U21
        assert age_category(born, date(2026, 1, 1)) == U21
        assert age_category(born, date(2027, 1, 1)) == SENIOR_CATEGORY

    def test_the_displayed_age_is_untouched(self):
        # The category promotes on 1 January; the age does not.
        assert compute_age(date(2005, 11, 15), self.TODAY) == 20


class TestTheEarlyBandRoll:
    """The 2027 bands were brought forward to 10 December 2026.

    The 2026 calendar held no further competition, so an archer who becomes a
    senior on 1 January had no 2026 round left to shoot. The roll is a closed
    window: it lapses when the season arrives and it leaves the past alone.
    """

    def test_inside_the_window_the_next_season_s_bands_apply(self):
        assert band_year(BANDS_ROLLED_FROM) == BANDS_ROLLED_TO.year

    def test_the_day_before_the_roll_is_still_the_old_season(self):
        assert band_year(BANDS_ROLLED_FROM - timedelta(days=1)) == BANDS_ROLLED_FROM.year

    def test_an_archer_turning_21_next_year_is_senior_once_rolled(self):
        # Born November 2006: 20 all through 2026, and 2026 has nothing left to shoot.
        assert age_category(date(2006, 11, 11), BANDS_ROLLED_FROM) == SENIOR_CATEGORY

    def test_the_same_archer_was_under_21_before_the_roll(self):
        assert age_category(date(2006, 11, 11), date(2026, 9, 29)) == U21

    def test_the_roll_lapses_when_the_season_arrives(self):
        """From 1 January the run date says the same thing, so the window ends."""
        assert band_year(BANDS_ROLLED_TO) == BANDS_ROLLED_TO.year
        assert band_year(date(BANDS_ROLLED_TO.year + 1, 3, 1)) == BANDS_ROLLED_TO.year + 1

    def test_a_historical_replay_keeps_its_own_bands(self):
        """``--as-of 2025-06-01`` must rebuild the 2025 workbook, not a rolled one."""
        assert band_year(date(2025, 6, 1)) == 2025
        assert age_category(date(2005, 3, 2), date(2025, 6, 1)) == U21

    def test_the_displayed_age_does_not_move_with_the_band(self):
        """Only the band rolls; a card reading "age 20, Senior" is correct."""
        assert compute_age(date(2006, 11, 11), BANDS_ROLLED_FROM) == 20

    def test_the_roll_reaches_exactly_one_season(self):
        assert BANDS_ROLLED_TO.year == BANDS_ROLLED_FROM.year + 1

    def test_the_validator_reads_the_same_year_as_the_builder(self):
        """Otherwise every rolled archer is reported as a band error."""
        from validate_performance import _category_for

        for dob in (date(2006, 11, 11), date(2009, 1, 13), date(2010, 7, 1)):
            assert _category_for(dob, BANDS_ROLLED_FROM) == age_category(
                dob, BANDS_ROLLED_FROM
            )


class TestAgeCategoryWithoutADateOfBirth:
    """The level entered is a ceiling, because playing up is legal."""

    TODAY = date(2026, 9, 29)

    def test_a_sub_junior_entry_means_under_18(self):
        assert age_category(None, self.TODAY, "Sub Junior") == U18

    def test_a_junior_entry_means_under_21(self):
        assert age_category(None, self.TODAY, "Junior") == U21

    def test_a_senior_entry_means_nothing(self):
        # Any archer may enter Senior, so the entry carries no information.
        assert age_category(None, self.TODAY, "Senior") is None

    def test_no_level_at_all_means_nothing(self):
        assert age_category(None, self.TODAY, None) is None


def test_compute_age_counts_completed_years():
    assert compute_age(date(2005, 8, 26), date(2026, 8, 4)) == 20
    assert compute_age(date(2005, 8, 26), date(2026, 8, 26)) == 21


def test_benchmark_category_is_constrained_to_the_distance():
    seventy, sixty, fifty = DISTANCE_GROUPS
    # A U-18 archer shooting 70m is measured against the U-21 70m benchmark,
    # because the U-18 recurve benchmark is a 60m one.
    assert benchmark_category(U18, seventy) == U21
    assert benchmark_category(U21, seventy) == U21
    # 60m only has a U-18 row.
    assert benchmark_category(SENIOR_CATEGORY, sixty) == U18
    # All compound is 50m, so the age category stands.
    assert benchmark_category(U18, fifty) == U18


def test_benchmark_labels_match_the_benchmark_file():
    assert benchmark_label("Recurve", "Male", U21) == "Recurve Men(U-21)"
    assert benchmark_label("Compound", "Female", SENIOR_CATEGORY) == "Compound Women(21 or above)"


def test_gender_is_written_as_the_sample_writes_it():
    assert display_gender("Male") == "Men"
    assert display_gender("Female") == "Women"
    assert display_gender("") == ""


# ---------------------------------------------------------------------------
# Competition identity
# ---------------------------------------------------------------------------


def test_competition_dates_parse_from_both_stored_forms():
    assert parse_competition_date("27-10-2025") == date(2025, 10, 27)
    assert parse_competition_date(date(2025, 10, 27)) == date(2025, 10, 27)
    assert parse_competition_date("not a date") is None


def test_competition_header_carries_name_level_and_date():
    key = CompetitionKey("nationals", date(2025, 2, 19), "Senior")
    header = Competition(key, "2nd NTPC National Ranking", "National").header
    assert header == "2nd NTPC National Ranking(S)_19 Feb 2025"


# ---------------------------------------------------------------------------
# The two-year analysis window
# ---------------------------------------------------------------------------


class TestRecentYearsWindow:
    """Peak, Consistency and Form describe an archer now, not ever.

    The cut is applied once, to the merged scores, so all three measures are
    computed over the same competitions and cannot disagree about which count.
    """

    @staticmethod
    def _score(day, distance="70m"):
        from analysis.records import AthleteScore, CompetitionKey
        return AthleteScore(
            aai_id="AAI-0001", name="A", gender="Male", distance=distance,
            event="Recurve", level="Senior",
            competition=CompetitionKey(name="c", day=day, level="Senior"),
            score=650.0, rounds=1,
        )

    def _pipeline(self, **kw):
        from analysis.pipeline import PerformancePipeline
        from analysis.profiles import ProfileIndex
        return PerformancePipeline(profiles=ProfileIndex([]), benchmarks={},
                                   today=date(2026, 9, 2), **kw)

    def test_a_score_inside_the_window_is_kept(self):
        from analysis.pipeline import PipelineOutput
        pipe = self._pipeline()
        kept = pipe._recent([self._score(date(2025, 1, 1))], PipelineOutput())
        assert len(kept) == 1

    def test_a_score_older_than_two_years_is_set_aside(self):
        from analysis.pipeline import PipelineOutput
        pipe = self._pipeline()
        kept = pipe._recent([self._score(date(2024, 9, 1))], PipelineOutput())
        assert kept == []

    def test_the_boundary_day_itself_counts(self):
        from analysis.pipeline import PipelineOutput
        pipe = self._pipeline()
        kept = pipe._recent([self._score(date(2024, 9, 2))], PipelineOutput())
        assert len(kept) == 1, "the cutoff is inclusive"

    def test_the_run_says_what_it_set_aside(self):
        from analysis.pipeline import PipelineOutput
        output = PipelineOutput()
        pipe = self._pipeline()
        pipe._recent([self._score(date(2020, 1, 1)),
                      self._score(date(2026, 1, 1))], output)
        assert output.notes and "set aside" in output.notes[0]

    def test_nothing_is_said_when_nothing_was_dropped(self):
        from analysis.pipeline import PipelineOutput
        output = PipelineOutput()
        self._pipeline()._recent([self._score(date(2026, 1, 1))], output)
        assert output.notes == ()

    def test_the_window_can_be_switched_off(self):
        from analysis.pipeline import PipelineOutput
        pipe = self._pipeline(recent_years=None)
        kept = pipe._recent([self._score(date(2015, 1, 1))], PipelineOutput())
        assert len(kept) == 1

    def test_before_leaves_out_that_day_and_everything_after(self):
        from analysis.pipeline import PipelineOutput
        pipe = self._pipeline(before=date(2026, 8, 1))
        kept = pipe._recent([self._score(date(2026, 7, 31)), self._score(date(2026, 8, 1)),
                             self._score(date(2026, 8, 20))], PipelineOutput())
        assert [s.competition.day for s in kept] == [date(2026, 7, 31)]

    def test_a_leap_day_run_does_not_crash(self):
        """29 February two years back is not a date."""
        from analysis.pipeline import PerformancePipeline, PipelineOutput
        from analysis.profiles import ProfileIndex
        pipe = PerformancePipeline(profiles=ProfileIndex([]), benchmarks={},
                                   today=date(2024, 2, 29))
        kept = pipe._recent([self._score(date(2023, 6, 1))], PipelineOutput())
        assert len(kept) == 1


class TestRatingModel:
    """Every tunable number lives on one object, so the change is revertible."""

    def test_v1_reproduces_todays_constants(self):
        from analysis.scoring import V1
        assert V1.peak_for(SENIOR_CATEGORY) == 4
        assert V1.peak_for(U18) == 4
        assert V1.form_for(SENIOR_CATEGORY) == 4
        assert V1.form_window_days is None
        assert V1.form_selects == "latest"
        assert V1.trim_fraction == 0.0
        assert V1.zero_below_bottom is None
        assert all(w == pytest.approx(1 / 3) for w in V1.weights.values())
        assert set(V1.weights) == {"peak", "consistency", "form"}

    def test_v2_carries_the_new_rules(self):
        from analysis.scoring import V2
        assert (V2.peak_for(SENIOR_CATEGORY), V2.peak_for(U21), V2.peak_for(U18)) == (8, 6, 4)
        assert (V2.form_for(SENIOR_CATEGORY), V2.form_for(U21), V2.form_for(U18)) == (4, 4, 3)
        assert V2.form_window_days == 365
        assert V2.form_selects == "best"
        assert V2.trim_fraction == pytest.approx(0.10)
        assert (V2.min_kept_for(SENIOR_CATEGORY), V2.min_kept_for(U18)) == (4, 3)
        assert V2.zero_below_bottom == 50
        assert V2.weights == {"peak": 0.35, "consistency": 0.25, "form": 0.40}

    def test_an_unknown_category_takes_the_senior_numbers(self):
        from analysis.scoring import V2
        assert V2.peak_for(None) == V2.peak_for(SENIOR_CATEGORY)
        assert V2.min_kept_for("Nonsense") == V2.min_kept_for(SENIOR_CATEGORY)

    def test_weights_must_sum_to_one(self):
        from analysis.scoring import RatingModel, V2
        from dataclasses import replace
        with pytest.raises(ValueError, match="sum to 1"):
            replace(V2, weights={"peak": 0.5, "consistency": 0.5, "form": 0.5})

    def test_the_selected_model_defaults_to_v2(self, monkeypatch):
        from analysis.scoring import current_model
        monkeypatch.delenv("DOCEX_RATING_MODEL", raising=False)
        assert current_model().key == "v2"

    def test_the_model_can_be_switched_back(self, monkeypatch):
        from analysis.scoring import current_model
        monkeypatch.setenv("DOCEX_RATING_MODEL", "v1")
        assert current_model().key == "v1"


class TestZeroFloor:
    """Below the world #32 score points fall to zero over a fixed 50-point span."""

    @staticmethod
    def _floored():
        from analysis.scoring import TAIL_FLOOR_BELOW, BenchmarkRow
        return BenchmarkRow.from_mapping(
            "Recurve Men(21 or above)", ANCHORS, TAIL_FLOOR_BELOW, zero_below=50
        )

    def test_the_anchor_itself_is_unchanged(self):
        assert score_to_points(671.0, self._floored()) == pytest.approx(50.0)

    def test_fifty_below_the_anchor_is_zero(self):
        assert score_to_points(621.0, self._floored()) == pytest.approx(0.0)

    def test_further_below_stays_zero(self):
        assert score_to_points(500.0, self._floored()) == pytest.approx(0.0)
        assert score_to_points(0.0, self._floored()) == pytest.approx(0.0)

    def test_the_midpoint_earns_half(self):
        assert score_to_points(646.0, self._floored()) == pytest.approx(25.0)

    def test_just_above_the_floor_is_above_zero(self):
        assert score_to_points(622.0, self._floored()) > 0.0

    def test_above_the_anchor_is_untouched(self):
        floored = self._floored()
        for score in (680.0, 691.75, 699.0, 710.0):
            assert score_to_points(score, floored) == pytest.approx(
                score_to_points(score, _row())
            )

    def test_a_floor_below_zero_falls_back_to_the_straight_line(self):
        from analysis.scoring import TAIL_FLOOR_BELOW, BenchmarkRow
        row = BenchmarkRow.from_mapping(
            "Silly", {100: 40.0, 50: 30.0}, TAIL_FLOOR_BELOW, zero_below=50
        )
        # 30 - 50 is negative, so the floor is meaningless; the to-zero line stands.
        assert score_to_points(15.0, row) == pytest.approx(25.0)


def test_the_selected_model_supplies_the_tail_to_the_loader(monkeypatch):
    """The floor is worthless if every caller keeps hard-coding to-zero."""
    monkeypatch.setenv("DOCEX_RATING_MODEL", "v2")
    from analysis.scoring import TAIL_FLOOR_BELOW, load_benchmark_rows

    rows = load_benchmark_rows([{"Benchmark": "Recurve Men(21 or above)",
                                 "A(100)": 699.0, "A(90)": 691.75,
                                 "A(75)": 680.0, "A(50)": 671.0}])
    row = rows["Recurve Men(21 or above)|A"]
    assert row.tail == TAIL_FLOOR_BELOW and row.zero_below == 50
    assert score_to_points(621.0, row) == pytest.approx(0.0)


def test_an_explicit_floor_tail_gets_a_span_even_under_a_model_without_one(monkeypatch):
    """--tail-model floor-below under v1 must not silently behave as to-zero."""
    monkeypatch.setenv("DOCEX_RATING_MODEL", "v1")
    from analysis.scoring import TAIL_FLOOR_BELOW, load_benchmark_rows

    rows = load_benchmark_rows(
        [{"Benchmark": "Recurve Men(21 or above)", "A(100)": 699.0, "A(50)": 671.0}],
        tail=TAIL_FLOOR_BELOW,
    )
    assert rows["Recurve Men(21 or above)|A"].zero_below == 50


class TestDossierBenchmarkRows:
    """The dossier builds rows from the database, not through the workbook loader."""

    @staticmethod
    def _rows(monkeypatch, model_key):
        import vbf_dossier.data as data
        monkeypatch.setenv("DOCEX_RATING_MODEL", model_key)
        table = [
            {"category_code": "RM21", "measure": "A", "anchor": a, "score": s}
            for a, s in ANCHORS.items()
        ]
        monkeypatch.setattr(data, "fetch_all", lambda *_a, **_k: table)
        return data._benchmark_rows()["RM21|A"]

    def test_v2_rows_carry_the_floor(self, monkeypatch):
        from analysis.scoring import TAIL_FLOOR_BELOW
        row = self._rows(monkeypatch, "v2")
        assert row.tail == TAIL_FLOOR_BELOW and row.zero_below == 50
        assert score_to_points(621.0, row) == pytest.approx(0.0)

    def test_v1_rows_stay_on_the_straight_line(self, monkeypatch):
        row = self._rows(monkeypatch, "v1")
        assert row.tail == TAIL_TO_ZERO and row.zero_below is None
        assert score_to_points(621.0, row) > 0.0


class TestPeakN:
    """How many of an archer's best scores Peak averages depends on their category."""

    #: Ten distinct scores, newest first, so a best-N is unambiguous.
    TEN = [600.0, 610.0, 620.0, 630.0, 640.0, 650.0, 660.0, 670.0, 680.0, 690.0]

    def _peak(self, category):
        from analysis.scoring import V2

        return compute_metrics(self.TEN, None, category=category, model=V2).peak

    def test_a_senior_averages_their_best_eight(self):
        assert self._peak(SENIOR_CATEGORY) == pytest.approx(
            sum([690, 680, 670, 660, 650, 640, 630, 620]) / 8
        )

    def test_an_under_21_averages_their_best_six(self):
        assert self._peak(U21) == pytest.approx(sum([690, 680, 670, 660, 650, 640]) / 6)

    def test_an_under_18_averages_their_best_four(self):
        assert self._peak(U18) == pytest.approx(sum([690, 680, 670, 660]) / 4)

    def test_no_category_is_treated_as_senior(self):
        assert self._peak(None) == self._peak(SENIOR_CATEGORY)

    def test_fewer_scores_than_n_uses_all_of_them(self):
        from analysis.scoring import V2

        metrics = compute_metrics([660.0, 640.0], None, category=SENIOR_CATEGORY, model=V2)
        assert metrics.peak == pytest.approx(650.0)

    def test_v1_still_takes_the_best_four_for_everyone(self):
        from analysis.scoring import V1

        for category in (U18, U21, SENIOR_CATEGORY):
            assert compute_metrics(self.TEN, None, category=category, model=V1).peak == (
                pytest.approx(sum([690, 680, 670, 660]) / 4)
            )


def test_peak_n_follows_the_athletes_own_category_not_the_benchmark_row():
    """A U-18 archer at 70m is benchmarked as U-21 but still takes the best four.

    The benchmark category is the one thing that must not steer Peak's N, so the
    test fixes the two apart and checks the athlete's own category wins.
    """
    from analysis.categories import DISTANCE_GROUPS, benchmark_category
    from analysis.scoring import V2

    group_70m = next(g for g in DISTANCE_GROUPS if g.distance == "70m")
    assert benchmark_category(U18, group_70m) != U18  # the premise: they differ

    ten = TestPeakN.TEN
    own = compute_metrics(ten, None, category=U18, model=V2).peak
    benched = compute_metrics(ten, None, category=benchmark_category(U18, group_70m), model=V2).peak
    assert own == pytest.approx(sum([690, 680, 670, 660]) / 4)
    assert own != pytest.approx(benched)


class TestConsistency:
    """A trimmed mean, and nothing at all when too little survives the trim."""

    @staticmethod
    def _consistency(scores, category=SENIOR_CATEGORY):
        from analysis.scoring import V2, compute_metrics

        return compute_metrics(scores, None, category=category, model=V2).consistency

    def test_nothing_is_trimmed_below_ten_scores(self):
        nine = [600.0 + 10 * i for i in range(9)]
        assert self._consistency(nine) == pytest.approx(sum(nine) / 9)

    def test_ten_scores_lose_one_from_each_end(self):
        ten = [600.0 + 10 * i for i in range(10)]  # 600..690
        assert self._consistency(ten) == pytest.approx(sum(ten[1:-1]) / 8)

    def test_twenty_scores_lose_two_from_each_end(self):
        twenty = [600.0 + i for i in range(20)]
        assert self._consistency(twenty) == pytest.approx(sum(sorted(twenty)[2:-2]) / 16)

    def test_the_trim_takes_the_extremes_not_the_ends_of_the_list(self):
        # The extremes sit in the middle of the newest-first list, so a trim of
        # the list's own ends (newest and oldest) would drop 640 and 647 and keep
        # both outliers - a wildly different answer.
        scores = [640.0, 641.0, 700.0, 642.0, 643.0, 644.0, 500.0, 645.0, 646.0, 647.0]
        assert self._consistency(scores) == pytest.approx(
            sum([640, 641, 642, 643, 644, 645, 646, 647]) / 8
        )

    def test_a_senior_with_three_scores_has_none(self):
        assert self._consistency([660.0, 650.0, 640.0]) is None

    def test_a_senior_with_four_scores_has_one(self):
        assert self._consistency([660.0, 650.0, 640.0, 630.0]) == pytest.approx(645.0)

    def test_an_under_18_with_three_scores_has_one(self):
        assert self._consistency([660.0, 650.0, 640.0], U18) == pytest.approx(650.0)

    def test_an_under_18_with_two_scores_has_none(self):
        assert self._consistency([660.0, 650.0], U18) is None

    def test_absent_consistency_earns_no_points(self):
        from analysis.scoring import V2, TAIL_FLOOR_BELOW, BenchmarkRow, compute_metrics

        row = BenchmarkRow.from_mapping("R", ANCHORS, TAIL_FLOOR_BELOW, zero_below=50)
        metrics = compute_metrics([660.0], row, category=SENIOR_CATEGORY, model=V2)
        assert metrics.consistency is None and metrics.consistency_points is None

    def test_v1_keeps_the_plain_mean_of_everything(self):
        from analysis.scoring import V1, compute_metrics

        ten = [600.0 + 10 * i for i in range(10)]
        assert compute_metrics(ten, None, category=SENIOR_CATEGORY, model=V1).consistency == (
            pytest.approx(sum(ten) / 10)
        )


class TestForm:
    """The best few rounds of the last twelve months, and nothing older."""

    TODAY = date(2026, 9, 29)

    @staticmethod
    def _form(scores, days, category=SENIOR_CATEGORY):
        from analysis.scoring import V2, compute_metrics

        return compute_metrics(
            scores, None, days_newest_first=days, category=category,
            today=TestForm.TODAY, model=V2,
        ).form

    def test_a_score_364_days_old_counts(self):
        day = self.TODAY - timedelta(days=364)
        assert self._form([650.0], [day]) == pytest.approx(650.0)

    def test_a_score_366_days_old_does_not(self):
        day = self.TODAY - timedelta(days=366)
        assert self._form([650.0], [day]) is None

    def test_exactly_365_days_old_counts(self):
        day = self.TODAY - timedelta(days=365)
        assert self._form([650.0], [day]) == pytest.approx(650.0)

    def test_the_best_four_are_taken_not_the_latest_four(self):
        scores = [600.0, 610.0, 690.0, 680.0, 670.0, 660.0]
        days = [self.TODAY - timedelta(days=30 * i) for i in range(6)]
        assert self._form(scores, days) == pytest.approx((690 + 680 + 670 + 660) / 4)

    def test_an_under_18_takes_their_best_three(self):
        scores = [600.0, 690.0, 680.0, 670.0]
        days = [self.TODAY - timedelta(days=30 * i) for i in range(4)]
        assert self._form(scores, days, U18) == pytest.approx((690 + 680 + 670) / 3)

    def test_older_scores_are_excluded_before_the_best_are_chosen(self):
        # Five scores are in the window, more than Form's four, so the order of
        # the two steps matters: the out-of-window 700 must never be a candidate.
        # Taking the best four first and filtering afterwards keeps 680, 670 and
        # 660 and averages them to 670.0; filtering first gives 665.0.
        scores = [640.0, 650.0, 660.0, 670.0, 680.0, 700.0]
        offsets = [10, 20, 30, 40, 50, 500]
        days = [self.TODAY - timedelta(days=d) for d in offsets]
        assert self._form(scores, days) == pytest.approx((650 + 660 + 670 + 680) / 4)

    def test_nothing_in_the_window_is_none(self):
        days = [self.TODAY - timedelta(days=400), self.TODAY - timedelta(days=500)]
        assert self._form([650.0, 660.0], days) is None

    def test_without_days_it_falls_back_to_a_count(self):
        from analysis.scoring import V2, compute_metrics

        scores = [600.0, 690.0, 680.0, 670.0, 660.0]
        metrics = compute_metrics(scores, None, category=SENIOR_CATEGORY, model=V2)
        assert metrics.form == pytest.approx((690 + 680 + 670 + 660) / 4)

    def test_v1_takes_the_latest_four_with_no_window(self):
        from analysis.scoring import V1, compute_metrics

        scores = [600.0, 610.0, 690.0, 680.0, 670.0, 660.0]
        days = [self.TODAY - timedelta(days=200 * i) for i in range(6)]
        metrics = compute_metrics(
            scores, None, days_newest_first=days, category=SENIOR_CATEGORY,
            today=self.TODAY, model=V1,
        )
        assert metrics.form == pytest.approx((600 + 610 + 690 + 680) / 4)

    def test_days_and_scores_of_different_lengths_are_refused(self):
        from analysis.scoring import V2, compute_metrics

        with pytest.raises(ValueError):
            compute_metrics(
                [650.0, 640.0], None, days_newest_first=[self.TODAY],
                category=SENIOR_CATEGORY, today=self.TODAY, model=V2,
            )


class TestDossierRating:
    """The VBF dossier rates an archer with the same computation as everything else."""

    TODAY = date(2026, 9, 29)
    CODE = "RM"

    @pytest.fixture(autouse=True)
    def _v2(self, monkeypatch):
        monkeypatch.setenv("DOCEX_RATING_MODEL", "v2")

    def _bench(self):
        from analysis.scoring import resolve_tail

        tail, zero_below = resolve_tail()
        return {
            f"{self.CODE}|{m}": BenchmarkRow.from_mapping(f"{self.CODE}|{m}", ANCHORS, tail, zero_below)
            for m in "PAF"
        }

    def _rounds(self, scores, spacing_days=30, archive="national"):
        """Rounds newest first, *spacing_days* apart, the newest a week ago."""
        from archery_intel.analytics.metrics import Round

        return [
            Round(day=self.TODAY - timedelta(days=7 + i * spacing_days), total=int(s),
                  archive=archive, competition=f"C{i}", competition_class="National")
            for i, s in enumerate(scores)
        ]

    def test_it_agrees_with_the_pipeline_on_the_same_scores(self):
        from types import SimpleNamespace as NS

        import vbf_dossier.data as data
        from analysis.pipeline import _metrics_for

        # Ten senior scores, the older half outside Form's twelve-month window.
        scores = [640, 690, 650, 680, 660, 670, 655, 685, 645, 675]
        rounds = self._rounds(scores, spacing_days=60)
        bench = self._bench()

        mine = data._metrics(
            [float(r.total) for r in rounds], [r.day for r in rounds],
            self.CODE, bench, category=SENIOR_CATEGORY, today=self.TODAY)
        theirs = _metrics_for(
            [NS(score=float(r.total), competition=NS(day=r.day)) for r in rounds],
            {m: bench[f"{self.CODE}|{m}"] for m in "PAF"},
            category=SENIOR_CATEGORY, today=self.TODAY)

        assert mine.final_points == pytest.approx(theirs.final_points)
        assert mine.coverage == pytest.approx(theirs.coverage) == pytest.approx(1.0)
        for name in ("peak_points", "consistency_points", "form_points"):
            assert getattr(mine, name) == pytest.approx(getattr(theirs, name))
        # And it is v2's arithmetic, not the dossier's old best-four: a senior's
        # Peak is the mean of the best EIGHT.
        assert mine.peak == pytest.approx(sum(sorted(scores, reverse=True)[:8]) / 8)

    def test_peak_counts_the_athletes_own_category(self):
        import vbf_dossier.data as data

        rounds = self._rounds([690, 680, 670, 660, 650, 640, 630, 620, 610, 600])
        bench = self._bench()
        senior, _, _, _ = data._measure(rounds, self.CODE, bench, category=SENIOR_CATEGORY, today=self.TODAY)
        under18, _, _, _ = data._measure(rounds, self.CODE, bench, category=U18, today=self.TODAY)
        assert senior.score == pytest.approx((690 + 680 + 670 + 660 + 650 + 640 + 630 + 620) / 8)
        assert under18.score == pytest.approx((690 + 680 + 670 + 660) / 4)

    def test_an_absent_consistency_is_none_and_final_renormalises_over_the_rest(self):
        import vbf_dossier.data as data

        peak, consistency, form, final = data._measure(
            self._rounds([690, 680, 670]), self.CODE, self._bench(),
            category=SENIOR_CATEGORY, today=self.TODAY)
        # Three scores: below a senior's Consistency minimum of four kept.
        assert consistency.score is None and consistency.points is None
        assert peak.points is not None and form.points is not None
        assert final == pytest.approx((peak.points * 0.35 + form.points * 0.40) / 0.75)
        # Not the weights left unscaled, which would treat the absence as a 0.
        assert final != pytest.approx((peak.points * 0.35 + form.points * 0.40))
        assert final != pytest.approx((peak.points + form.points) / 3)

    def test_form_ignores_rounds_outside_the_window(self):
        import vbf_dossier.data as data

        old = self._rounds([690, 680, 670, 660, 650, 640], spacing_days=100)
        # Push every round beyond twelve months.
        from dataclasses import replace
        old = [replace(r, day=r.day - timedelta(days=400)) for r in old]
        peak, consistency, form, final = data._measure(
            old, self.CODE, self._bench(), category=SENIOR_CATEGORY, today=self.TODAY)
        assert form.score is None and form.points is None
        assert peak.points is not None and consistency.points is not None
        assert final == pytest.approx(
            (peak.points * 0.35 + consistency.points * 0.25) / 0.60)

    def test_the_category_is_the_athletes_own_not_the_section_shot(self):
        import vbf_dossier.data as data

        # 26 years old, and this section is Sub Junior: still a senior.
        assert data._rating_category(date(2000, 1, 1), 16, "Sub Junior", self.TODAY) == SENIOR_CATEGORY
        # A date of birth beats the roster's age...
        assert data._rating_category(date(2010, 1, 1), 30, "Senior", self.TODAY) == U18
        # ...the roster's age beats the section...
        assert data._rating_category(None, 19, "Senior", self.TODAY) == U21
        # ...and a late-year birthday is already a senior, though still 20.
        assert data._rating_category(date(2005, 11, 15), None, "Junior", self.TODAY) == SENIOR_CATEGORY
        # A Senior entry alone proves nothing about the age, so there is no category.
        assert data._rating_category(None, None, "Senior", self.TODAY) is None
        # ...and the section is used only when nothing else is known.
        assert data._rating_category(None, None, "Junior", self.TODAY) == U21

    def test_a_segment_is_rated_with_the_archers_own_category_counts(self):
        import vbf_dossier.data as data

        # Ten national rounds, best first by score. An archer born in 2007 is 19
        # on TODAY, so an under-21: Peak takes the best SIX, not a senior's eight.
        scores = [690, 680, 670, 660, 650, 640, 630, 620, 610, 600]
        rounds = self._rounds(scores)

        def peak(dob):
            national, _, _ = data._segment_blocks(
                rounds, self.CODE, self._bench(), dob=dob, roster_age=None,
                age_level="Junior", today=self.TODAY)
            return national.peak.score

        assert peak(date(2007, 3, 1)) == pytest.approx(sum(scores[:6]) / 6)   # 665.0
        assert peak(date(2000, 3, 1)) == pytest.approx(sum(scores[:8]) / 8)   # 655.0
        assert peak(date(2012, 3, 1)) == pytest.approx(sum(scores[:4]) / 4)   # 675.0

    def test_an_absent_measure_renders_as_a_dash_not_a_zero(self):
        import vbf_dossier.data as data
        from vbf_dossier.render import points_table
        from types import SimpleNamespace as NS

        block = data._block(
            "national", self._rounds([690, 680, 670]), self.CODE, self._bench(),
            category=SENIOR_CATEGORY, today=self.TODAY)
        assert block.consistency.points is None
        segment = NS(national=block, international=data.ArchiveBlock(archive="international"),
                     category_code=self.CODE, distance_m=70)
        html = points_table(segment)
        row = next(r for r in html.split("<tr") if "Consistency" in r)
        assert "&mdash;" in row and "<b>0</b>" not in row

    def test_the_method_page_describes_the_model_in_force(self, monkeypatch):
        from reporting.branding import Brand
        from vbf_dossier.render import method_page

        v2 = method_page(Brand())
        assert "{FINAL_RULE}" not in v2 and "{PEAK_RULE}" not in v2
        assert "Form 40%, Peak 35%, Consistency 25%" in v2
        assert "equal-weight" not in v2
        monkeypatch.setenv("DOCEX_RATING_MODEL", "v1")
        v1 = method_page(Brand())
        assert "equal-weight" in v1 and "35%" not in v1


class TestWorkbookColumns:
    """The performance workbook: the columns, and what an absent measure looks like."""

    TODAY = date(2026, 9, 29)

    def _athlete(self, aai_id: str, scores: list[float]):
        from analysis.pipeline import AthleteRow
        from analysis.scoring import V2

        days = [self.TODAY - timedelta(days=30 * i) for i in range(len(scores))]
        metrics = compute_metrics(
            scores, _row(), days_newest_first=days, category=SENIOR_CATEGORY,
            today=self.TODAY, model=V2)
        return AthleteRow(
            aai_id=aai_id, name=aai_id, profile=None, dob=None, age=None,
            category=SENIOR_CATEGORY, gender="Male", state="", event="Recurve",
            metrics=metrics, benchmark_label=None, scores_by_competition={},
        )

    def _sheet(self, tmp_path, *athletes):
        from openpyxl import load_workbook
        from analysis.pipeline import WorkbookData
        from analysis.workbook import write_workbook

        path = tmp_path / "out.xlsx"
        write_workbook(WorkbookData(DISTANCE_GROUPS[0], [], list(athletes)), path)
        sheet = load_workbook(path).worksheets[0]
        headers = [c.value for c in sheet[1]]
        return headers, [dict(zip(headers, (c.value for c in row))) for row in sheet.iter_rows(min_row=2)]

    def test_an_absent_consistency_is_written_blank_not_zero(self, tmp_path):
        """A blank says "not measured"; a zero says "measured, and terrible"."""
        short = self._athlete("AAI-SHORT", [660.0, 650.0])
        full = self._athlete(
            "AAI-FULL", [700.0, 690.0, 680.0, 670.0, 660.0, 650.0, 640.0, 630.0, 500.0])
        assert short.metrics.consistency is None, "two scores is below the minimum"
        assert full.metrics.consistency is not None

        _, rows = self._sheet(tmp_path, short, full)
        by_id = {r["AAI ID"]: r for r in rows}

        # Blank, and specifically not the zero that would read as a terrible round.
        assert by_id["AAI-SHORT"]["Consistency Score"] is None
        assert by_id["AAI-SHORT"]["Consistency Points"] is None
        # Blank is for the absent measure only: the athlete who has one gets a number,
        # and the athlete without one keeps the rating the other measures earn.
        # Three different numbers, so a column written from the wrong measure shows.
        assert by_id["AAI-FULL"]["Peak Score"] == 665          # best 8 of 9
        assert by_id["AAI-FULL"]["Consistency Score"] == 647   # all 9, nothing trimmed
        assert by_id["AAI-FULL"]["Form Score"] == 685          # best 4 in the window
        assert by_id["AAI-FULL"]["Consistency Points"] is not None
        # The points columns are told apart by value too: Peak 665 is under the 671
        # anchor (50 * 665 / 671 = 49.55), Form 685 is inside the 50-90 segment
        # (50 + 14 * 40 / 20.75 = 76.99), so a swap of the two columns fails.
        assert by_id["AAI-FULL"]["Peak Points"] == pytest.approx(49.55, abs=0.01)
        assert by_id["AAI-FULL"]["Form Points"] == pytest.approx(76.99, abs=0.01)
        assert by_id["AAI-SHORT"]["Peak Score"] is not None
        assert by_id["AAI-SHORT"]["Final Points"] is not None

    def test_the_columns_are_the_v2_names_in_order(self, tmp_path):
        from analysis.workbook import PLAYER_COLUMNS

        headers, _ = self._sheet(tmp_path, self._athlete("AAI-1", [680.0]))
        assert list(PLAYER_COLUMNS[-7:]) == [
            "Final Points", "Peak Points", "Form Points", "Consistency Points",
            "Consistency Score", "Peak Score", "Form Score"]
        assert headers[: len(PLAYER_COLUMNS)] == list(PLAYER_COLUMNS)
        assert not {"Potential", "Average"} & {h for h in headers if h}
