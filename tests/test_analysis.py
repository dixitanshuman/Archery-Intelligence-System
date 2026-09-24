"""Tests for the athlete performance analysis.

Focused on the rules that would fail quietly in production: the shape of the
scoring curve outside its anchors, what counts as one competition, and whether
two spellings are one athlete.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest

from analysis.categories import (
    DISTANCE_GROUPS,
    SENIOR_CATEGORY,
    U18,
    U21,
    age_category,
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


def test_potential_average_and_form_use_the_right_scores():
    # Newest first.
    scores = [640.0, 700.0, 650.0, 660.0, 690.0, 680.0]
    metrics = compute_metrics(scores, None)

    assert metrics.potential == pytest.approx((700 + 690 + 680 + 660) / 4)
    assert metrics.average == pytest.approx(sum(scores) / 6)
    assert metrics.form == pytest.approx((640 + 700 + 650 + 660) / 4)
    assert metrics.competition_count == 6


def test_fewer_than_four_competitions_uses_every_score():
    metrics = compute_metrics([600.0, 700.0], None)
    assert metrics.potential == metrics.average == metrics.form == pytest.approx(650.0)


def test_final_points_is_the_equal_weight_mean():
    metrics = compute_metrics([680.0], _row_map())
    assert metrics.final_points == pytest.approx(
        (metrics.potential_points + metrics.average_points + metrics.form_points) / 3
    )


def _row_map():
    return _row()


def test_no_scores_yields_no_metrics():
    metrics = compute_metrics([], _row())
    assert metrics.competition_count == 0
    assert metrics.potential is None and metrics.final_points is None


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


def test_age_category_follows_current_age():
    assert age_category(17) == U18
    assert age_category(20) == U21
    assert age_category(21) == SENIOR_CATEGORY


def test_age_falls_back_to_the_level_competed_at():
    assert age_category(None, "Sub Junior") == U18
    assert age_category(None, None) is None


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
    """Potential, Average and Form describe an archer now, not ever.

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

    def test_a_leap_day_run_does_not_crash(self):
        """29 February two years back is not a date."""
        from analysis.pipeline import PerformancePipeline, PipelineOutput
        from analysis.profiles import ProfileIndex
        pipe = PerformancePipeline(profiles=ProfileIndex([]), benchmarks={},
                                   today=date(2024, 2, 29))
        kept = pipe._recent([self._score(date(2023, 6, 1))], PipelineOutput())
        assert len(kept) == 1


# ---------------------------------------------------------------------------
# Source resolution: directory order beats mtime
# ---------------------------------------------------------------------------


class TestSourceDirectoryPriority:
    """``Results/`` always outranks the project root.

    ``Benchmarks.xlsx`` is the git-tracked blank template that must stay at
    the project root; on a fresh clone or worktree git stamps it with the
    checkout time, which can make it look newer than the real
    ``Results/Benchmarks_Generated.xlsx``. "Newest first" is only meant to
    break ties *within* a directory - it was never meant to let a template
    at the root outrank a real file in ``Results/``.
    """

    @staticmethod
    def _write_benchmark_workbook(path, mtime: float) -> None:
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Sheet1"
        sheet.append(["Benchmark"])
        path.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(path)
        os.utime(path, (mtime, mtime))

    def _spec(self):
        from analysis.sources import SourceSpec
        return SourceSpec(
            key="benchmarks",
            description="Benchmark table",
            must_contain=("benchmark",),
            must_not_contain=("before-", "raw", "50m", "60m", "70m"),
            required_columns=("Benchmark",),
            sheet_hint="Sheet1",
        )

    def test_results_wins_even_when_the_root_template_is_newer(self, tmp_path: Path):
        from analysis.sources import resolve_sources

        root = tmp_path
        results = tmp_path / "Results"
        older, newer = 1_000_000.0, 2_000_000.0

        self._write_benchmark_workbook(results / "Benchmarks_Generated.xlsx", older)
        self._write_benchmark_workbook(root / "Benchmarks.xlsx", newer)

        resolved = resolve_sources((results, root), (self._spec(),))

        assert resolved["benchmarks"].path == results / "Benchmarks_Generated.xlsx"

    def test_the_root_is_used_when_results_has_no_match(self, tmp_path: Path):
        from analysis.sources import resolve_sources

        root = tmp_path
        results = tmp_path / "Results"
        results.mkdir()
        self._write_benchmark_workbook(root / "Benchmarks.xlsx", 1_000_000.0)

        resolved = resolve_sources((results, root), (self._spec(),))

        assert resolved["benchmarks"].path == root / "Benchmarks.xlsx"

    def test_newest_first_still_applies_within_one_directory(self, tmp_path: Path):
        from analysis.sources import resolve_sources

        root = tmp_path
        results = tmp_path / "Results"
        older, newer = 1_000_000.0, 2_000_000.0

        self._write_benchmark_workbook(results / "Benchmarks_Old.xlsx", older)
        self._write_benchmark_workbook(results / "Benchmarks_New.xlsx", newer)

        resolved = resolve_sources((results, root), (self._spec(),))

        assert resolved["benchmarks"].path == results / "Benchmarks_New.xlsx"
