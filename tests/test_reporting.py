"""Tests for the competition report generator.

These pin the rules that would otherwise fail silently: an athlete credited with
somebody else's scores, a result compared against a baseline containing itself,
two age sections collapsed into one, or a rating that quietly treats a missing
component as average. Each of those produces a plausible-looking report that is
wrong, which is the failure mode worth testing for.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from analysis.categories import SENIOR_CATEGORY, U18
from analysis.merge import merge_qualifications
from analysis.records import AthleteScore, CompetitionKey
from analysis.scoring import BenchmarkRow
from processors.clarification import (
    ClarificationService,
    ClarificationStore,
    DeferredProvider,
)
from reporting import rules
from reporting.history import build_history
from reporting.metrics import Comparison, Season, analyse_entry, season_of
from reporting.render import _cell_delta
from reporting.ranking import RankKey, rank_competitions
from reporting.squad import MatchOutcome, find_squad_entries, load_squad


# ---------------------------------------------------------------------------
# The rating model is pinned, never inherited from the environment
# ---------------------------------------------------------------------------
#
# Report prose and the metrics it describes both read `current_model()`. A test
# that pins a model's strings without pinning the model passes or fails by
# whatever DOCEX_RATING_MODEL happens to be, so each such test takes one of
# these fixtures.


@pytest.fixture
def v2(monkeypatch):
    import analysis.scoring as scoring

    monkeypatch.setattr(scoring, "current_model", lambda: scoring.V2)
    return scoring.V2


@pytest.fixture
def v1(monkeypatch):
    import analysis.scoring as scoring

    monkeypatch.setattr(scoring, "current_model", lambda: scoring.V1)
    return scoring.V1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _score(aai_id, name, day, score, *, level="Senior", distance="70m",
           event="Recurve", gender="Male", competition="Trial", rounds=1,
           printed_rank=None):
    key = CompetitionKey(competition, day, level)
    return AthleteScore(
        aai_id=aai_id, name=name, gender=gender, distance=distance, event=event,
        level=level, competition=key, score=score, rounds=rounds,
        printed_rank=printed_rank,
    )


def _master_row(aai_id, name, day, total, *, level="Senior", distance="70m",
                event="Recurve", competition="Trial", gender="Male", rnd=1,
                rank=None):
    return {
        "record_type": "Results",
        "AAI_ID": aai_id,
        "Name": name,
        "Gender": gender,
        "Comp_Name": competition,
        "Comp_Date": day.strftime("%d-%m-%Y"),
        "Event Level": level,
        "Event Name": event,
        "Event Distance": distance,
        "Round": rnd,
        "Total": total,
        "Rank": rank,
    }


def _squad_rows():
    return [
        {"aai_member_id": "AAI-1387", "player_name": "SAHIL", "dob": "2004-01-01",
         "gender": "Male", "state_association": "Haryana"},
        {"aai_member_id": "AAI-0300", "player_name": "Akshita", "dob": "2003-12-23",
         "gender": "Female", "state_association": "Delhi"},
    ]


def _service(tmp_path):
    return ClarificationService(
        ClarificationStore(tmp_path / "answers.json"), DeferredProvider()
    )


def _benchmarks():
    anchors = {100: 689.2, 95: 685.5, 90: 682.9, 50: 661.45}
    return {
        f"Recurve Men(21 or above)|{code}": BenchmarkRow.from_mapping(
            f"Recurve Men(21 or above) {code}", anchors
        )
        for code in ("P", "A", "F")
    }


# ---------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------


def test_rank_is_by_total_score_descending():
    day = date(2026, 7, 23)
    scores = [
        _score("A", "A", day, 660.0),
        _score("B", "B", day, 675.0),
        _score("C", "C", day, 668.0),
    ]
    table = rank_competitions(scores)
    key = scores[0].competition
    assert table[RankKey("B", key, "70m")].rank == 1
    assert table[RankKey("C", key, "70m")].rank == 2
    assert table[RankKey("A", key, "70m")].rank == 3
    assert table[RankKey("B", key, "70m")].field_size == 3


def test_ties_share_a_position_and_consume_the_ones_below():
    """675, 671, 671, 668 ranks 1, =2, =2, 4 - never 1, 2, 2, 3."""
    day = date(2026, 7, 23)
    scores = [
        _score("A", "A", day, 675.0),
        _score("B", "B", day, 671.0),
        _score("C", "C", day, 671.0),
        _score("D", "D", day, 668.0),
    ]
    table = rank_competitions(scores)
    key = scores[0].competition
    assert table[RankKey("B", key, "70m")].rank == 2
    assert table[RankKey("C", key, "70m")].rank == 2
    assert table[RankKey("B", key, "70m")].shared is True
    assert table[RankKey("D", key, "70m")].rank == 4
    assert table[RankKey("A", key, "70m")].shared is False


def test_a_printed_rank_is_used_in_place_of_the_derived_one():
    """The page broke the tie on X counts; the totals cannot.

    Five archers on 706 derive as five equal 15ths. The result sheet ranked
    them 15 to 19, and that is the rank the report must show - deriving one
    would move four archers to a place they did not finish in.
    """
    day = date(2026, 8, 18)
    scores = [
        _score("A", "A", day, 710.0, printed_rank=1),
        _score("B", "B", day, 706.0, printed_rank=2),
        _score("C", "C", day, 706.0, printed_rank=3),
        _score("D", "D", day, 706.0, printed_rank=4),
    ]
    table = rank_competitions(scores)
    key = scores[0].competition
    assert table[RankKey("C", key, "70m")].rank == 3
    assert table[RankKey("D", key, "70m")].rank == 4
    # Level on score but not tied: the page said which came first.
    assert table[RankKey("C", key, "70m")].shared is False
    assert table[RankKey("C", key, "70m")].describe() == "3 of 4"
    assert table[RankKey("C", key, "70m")].printed is True


def test_an_unprinted_rank_is_still_derived():
    """Most tables print a rank only down to the bracket cut."""
    day = date(2026, 8, 18)
    scores = [
        _score("A", "A", day, 710.0, printed_rank=1),
        _score("B", "B", day, 706.0, printed_rank=2),
        _score("C", "C", day, 700.0),
        _score("D", "D", day, 700.0),
    ]
    table = rank_competitions(scores)
    key = scores[0].competition
    assert table[RankKey("C", key, "70m")].rank == 3
    assert table[RankKey("D", key, "70m")].rank == 3
    assert table[RankKey("C", key, "70m")].shared is True
    assert table[RankKey("C", key, "70m")].printed is False


def test_an_averaged_multi_round_entry_carries_no_printed_rank():
    """A selection trial's rounds each have their own standing.

    The merged score is their mean, and no printed rank belongs to a mean, so
    the rank is derived from the merged field instead.
    """
    day = date(2026, 1, 4)
    rows = [
        _master_row("A", "A", day, 660, rnd=1, rank=1),
        _master_row("A", "A", day, 640, rnd=2, rank=9),
        _master_row("B", "B", day, 655, rnd=1, rank=2),
        _master_row("B", "B", day, 655, rnd=2, rank=2),
    ]
    merged = merge_qualifications(rows, [])
    by_id = {s.aai_id: s for s in merged.scores}
    assert by_id["A"].printed_rank is None
    assert by_id["B"].printed_rank is None
    table = rank_competitions(merged.scores)
    key = by_id["A"].competition
    # A averages 650, B averages 655, so B leads on the merged field.
    assert table[RankKey("B", key, "70m")].rank == 1
    assert table[RankKey("A", key, "70m")].rank == 2


def test_a_single_round_entry_keeps_the_rank_the_page_printed():
    day = date(2026, 8, 18)
    rows = [
        _master_row("A", "A", day, 706, rank=18),
        _master_row("B", "B", day, 706, rank=15),
    ]
    merged = merge_qualifications(rows, [])
    by_id = {s.aai_id: s for s in merged.scores}
    assert by_id["A"].printed_rank == 18
    table = rank_competitions(merged.scores)
    key = by_id["A"].competition
    assert table[RankKey("A", key, "70m")].rank == 18
    assert table[RankKey("B", key, "70m")].rank == 15


def test_men_and_women_are_ranked_separately():
    day = date(2026, 7, 23)
    scores = [
        _score("M1", "M1", day, 660.0, gender="Male"),
        _score("W1", "W1", day, 640.0, gender="Female"),
    ]
    table = rank_competitions(scores)
    key = scores[0].competition
    # Each is first in their own field of one... which carries no information,
    # so the field size must reflect the gendered field, not the combined one.
    assert table[RankKey("M1", key, "70m")].field_size == 1
    assert table[RankKey("W1", key, "70m")].field_size == 1


def test_the_same_athlete_is_ranked_once_per_age_section():
    """An archer entering Senior and Junior is ranked in each, not against self."""
    day = date(2026, 7, 23)
    scores = [
        _score("A", "A", day, 660.0, level="Senior"),
        _score("A", "A", day, 655.0, level="Junior"),
        _score("B", "B", day, 670.0, level="Senior"),
    ]
    table = rank_competitions(scores)
    senior = CompetitionKey("Trial", day, "Senior")
    junior = CompetitionKey("Trial", day, "Junior")
    assert table[RankKey("A", senior, "70m")].rank == 2
    assert table[RankKey("A", junior, "70m")].rank == 1
    assert table[RankKey("A", junior, "70m")].field_size == 1


# ---------------------------------------------------------------------------
# Squad identification
# ---------------------------------------------------------------------------


def test_squad_member_is_matched_on_aai_id(tmp_path):
    roster = load_squad(_squad_rows())
    day = date(2026, 7, 23)
    scores = [_score("AAI-0300", "Akshita", day, 685.0, gender="Female")]

    matches = find_squad_entries(
        roster, scores, clarifications=_service(tmp_path),
        source_file="c.pdf", source_sha256="hash",
    )
    akshita = next(m for m in matches if m.member.aai_id == "AAI-0300")
    assert akshita.outcome == MatchOutcome.BY_ID
    assert akshita.competed is True


def test_a_name_match_under_a_different_id_never_auto_resolves(tmp_path):
    """The real SAHIL case.

    The squad holds SAHIL (AAI-1387). The competition holds a different archer
    also called Sahil, carrying AAI-9677. Accepting that on the shared name put
    another athlete's scores into a squad member's report for someone who did not
    shoot the competition at all.
    """
    roster = load_squad(_squad_rows())
    day = date(2026, 7, 23)
    scores = [_score("AAI-9677", "Sahil", day, 683.0)]

    matches = find_squad_entries(
        roster, scores, clarifications=_service(tmp_path),
        source_file="c.pdf", source_sha256="hash",
    )
    sahil = next(m for m in matches if m.member.aai_id == "AAI-1387")
    assert sahil.outcome == MatchOutcome.AMBIGUOUS
    assert sahil.competed is False, "an unanswered identity clash must not count as competing"
    assert not sahil.scores


def test_a_squad_member_who_did_not_enter_is_absent_not_ambiguous(tmp_path):
    roster = load_squad(_squad_rows())
    day = date(2026, 7, 23)
    scores = [_score("AAI-7777", "Someone Else Entirely", day, 660.0)]

    matches = find_squad_entries(
        roster, scores, clarifications=_service(tmp_path),
        source_file="c.pdf", source_sha256="hash",
    )
    assert all(m.outcome == MatchOutcome.ABSENT for m in matches)


def test_squad_rows_without_an_id_are_skipped():
    roster = load_squad([{"aai_member_id": "", "player_name": "Nobody"}])
    assert len(roster) == 0


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------


def test_the_reported_competition_is_excluded_from_its_own_history():
    """Without this every result is compared against a baseline containing itself."""
    current_day = date(2026, 7, 23)
    rows = [
        _master_row("AAI-1", "A", current_day, 670, competition="Trial"),
        _master_row("AAI-1", "A", date(2026, 1, 5), 650, competition="Older"),
    ]
    current_key = CompetitionKey("trial", current_day, "Senior")

    history = build_history(rows, [], exclude=[current_key])
    prior = history.for_athlete("AAI-1", "70m")
    assert len(prior) == 1
    assert prior[0].competition.day == date(2026, 1, 5)


def test_history_is_matched_on_distance_but_not_on_age_section():
    """A 70m round is the same round whether shot as a Senior or a Junior."""
    rows = [
        _master_row("AAI-1", "A", date(2026, 1, 5), 650, level="Senior", distance="70m"),
        _master_row("AAI-1", "A", date(2025, 9, 5), 645, level="Junior", distance="70m"),
        _master_row("AAI-1", "A", date(2025, 6, 5), 600, level="Sub Junior", distance="60m"),
    ]
    history = build_history(rows, [], exclude=[])
    assert len(history.for_athlete("AAI-1", "70m")) == 2, "both 70m rounds count"
    assert len(history.for_athlete("AAI-1", "60m")) == 1, "the 60m round is separate"


# ---------------------------------------------------------------------------
# Seasons
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2026, 4, 1), 2026),
        (date(2026, 7, 23), 2026),
        (date(2026, 3, 31), 2025),
        (date(2026, 1, 15), 2025),
        (date(2025, 12, 31), 2025),
    ],
)
def test_season_runs_april_to_march(day, expected):
    assert season_of(day).start_year == expected


def test_season_label_and_previous():
    season = Season(2026)
    assert season.label == "2026-27"
    assert season.previous().label == "2025-26"
    assert season.contains(date(2027, 3, 31))
    assert not season.contains(date(2027, 4, 1))


# ---------------------------------------------------------------------------
# Metrics and the rating
# ---------------------------------------------------------------------------


def _analyse(prior_scores, current=670.0, today=date(2026, 8, 6), rivals=(), dob="1998-01-01"):
    """Analyse one synthetic entry.

    *rivals* are other athletes in the same current competition. Without at least
    one, the athlete stands alone in the derived field and has no usable
    finishing position - which is correct behaviour, but not what most of these
    tests are about.
    """
    member = load_squad(
        [{"aai_member_id": "AAI-1", "player_name": "A", "dob": dob,
          "gender": "Male", "state_association": "X"}]
    ).members[0]
    entry = _score("AAI-1", "A", date(2026, 7, 23), current)
    history = [
        _score("AAI-1", "A", day, value, competition=f"C{i}")
        for i, (day, value) in enumerate(prior_scores)
    ]
    field = [
        _score(f"AAI-R{i}", f"R{i}", date(2026, 7, 23), value)
        for i, value in enumerate(rivals)
    ]
    ranks = rank_competitions([entry] + history + field)
    from analysis.categories import DISTANCE_GROUPS

    return analyse_entry(
        member, entry, history,
        group=DISTANCE_GROUPS[0], benchmarks=_benchmarks(), ranks=ranks, today=today,
    )


def test_peak_form_and_consistency_match_the_project_definitions(v2):
    prior = [
        (date(2026, 6, 1), 660.0),
        (date(2026, 5, 1), 650.0),
        (date(2026, 4, 1), 640.0),
        (date(2026, 3, 1), 630.0),
        (date(2026, 2, 1), 620.0),
    ]
    analysis = _analyse(prior)
    metrics = analysis.metrics
    # A senior's Peak takes up to their best eight; five scores means all five.
    assert metrics.peak == pytest.approx((660 + 650 + 640 + 630 + 620) / 5)
    assert metrics.form == pytest.approx((660 + 650 + 640 + 630) / 4)
    assert metrics.consistency == pytest.approx(640.0)
    assert metrics.competition_count == 5


# -- the prose says how many scores, for the athlete it is about -----------

_TEN_PRIOR = [(date(2026, 6, 1) - timedelta(days=30 * i), 600.0 + 10 * i) for i in range(10)]


def test_a_junior_report_tile_states_their_own_peak_count_not_the_seniors(v2):
    from reporting.render import _entry_section

    senior = _analyse(_TEN_PRIOR)
    under_18 = _analyse(_TEN_PRIOR, dob="2011-01-01")
    assert senior.category == SENIOR_CATEGORY and under_18.category == U18

    assert ">best 8<" in _entry_section(senior)
    html = _entry_section(under_18)
    assert ">best 4<" in html
    assert ">best 8<" not in html


def test_the_measures_chart_caption_follows_the_athletes_category(v2):
    from reporting.charts import measures_chart

    assert "Peak = best 8" in measures_chart(_analyse(_TEN_PRIOR))
    junior = measures_chart(_analyse(_TEN_PRIOR, dob="2011-01-01"))
    assert "Peak = best 4" in junior
    assert "best 8" not in junior


def test_the_squad_wide_definitions_state_the_rule_not_one_number(v2):
    from reporting.charts import rule_by_category

    assert rule_by_category("peak") == "8 for a senior, 6 for under-21, 4 for under-18"


def test_the_rule_wording_is_read_from_the_model(monkeypatch):
    import analysis.scoring as scoring
    from reporting.charts import rule_by_category

    monkeypatch.setattr(scoring, "current_model", lambda: scoring.V1)
    assert rule_by_category("peak") == "4"  # v1: one count for everybody


def test_the_form_wording_follows_the_model(v2, monkeypatch):
    import analysis.scoring as scoring
    from reporting.charts import form_rule, form_rule_by_category

    assert form_rule() == "best 4 in the last 12 months"
    assert form_rule(U18) == "best 3 in the last 12 months"
    assert form_rule_by_category() == (
        "best 4 for a senior and under-21, 3 for under-18 in the last 12 months"
    )

    monkeypatch.setattr(scoring, "current_model", lambda: scoring.V1)
    assert form_rule() == "latest 4"  # v1: no window, and the most recent scores
    assert form_rule_by_category() == "latest 4"


def test_the_consistency_wording_follows_the_model(v2, monkeypatch):
    import analysis.scoring as scoring
    from reporting.charts import (
        consistency_caption,
        consistency_rule,
        consistency_rule_by_category,
    )

    trimmed = "the scores left after the highest and lowest 10% are dropped"
    assert consistency_rule() == f"{trimmed}, and not reported below 4 scores"
    assert consistency_rule(U18) == f"{trimmed}, and not reported below 3 scores"
    assert consistency_rule_by_category() == (
        f"{trimmed}, and not reported without enough scores: "
        "4 for a senior and under-21, 3 for under-18"
    )
    assert consistency_caption(SENIOR_CATEGORY, 12) == (
        "mean without the highest and lowest 10%, blank below 4"
    )

    monkeypatch.setattr(scoring, "current_model", lambda: scoring.V1)
    assert consistency_rule() == "every score"  # v1: no trim, never absent
    assert consistency_rule_by_category() == "every score"
    assert consistency_caption(SENIOR_CATEGORY, 12) == "all 12 prior result(s)"


def test_the_method_note_states_the_trim_and_the_form_window_under_v2(v2, monkeypatch):
    import analysis.scoring as scoring
    from datetime import datetime
    from types import SimpleNamespace

    from reporting.render import _athlete_method

    document = SimpleNamespace(display_name="d.pdf", page_count=1)
    html = _athlete_method(document, datetime(2026, 9, 29))
    assert "highest and lowest 10% are dropped" in html
    assert "best 4 for a senior and under-21, 3 for under-18 in the last 12 months" in html
    assert "and all of them" not in html

    monkeypatch.setattr(scoring, "current_model", lambda: scoring.V1)
    v1 = _athlete_method(document, datetime(2026, 9, 29))
    assert "highest and lowest" not in v1
    assert "every score" in v1 and "latest 4" in v1


def test_the_v1_report_prose_states_the_v1_rules(v1):
    """Under v1 every phrase is the old rule, whatever the environment says.

    The v2 wording is pinned test by test above; this is the same defence for
    the model a revert would bring back, so the prose cannot drift from v1's
    arithmetic without a test going red.
    """
    from reporting.charts import (
        consistency_caption,
        consistency_minimum,
        consistency_rule,
        form_absent_note,
        form_rule,
        form_rule_by_category,
        rule_by_category,
    )

    assert form_rule() == "latest 4"
    assert form_rule(U18) == "latest 4"  # v1 has one count for every age category
    assert form_rule_by_category() == "latest 4"
    assert consistency_rule() == "every score"
    assert consistency_caption(SENIOR_CATEGORY, 12) == "all 12 prior result(s)"
    assert rule_by_category("peak") == "4"
    assert form_absent_note() == "no prior results"
    assert consistency_minimum() == 1
    assert consistency_minimum(U18) == 1


def test_an_absent_consistency_reads_as_a_dash_not_a_zero(v2):
    """Two prior scores: too few for Consistency, so it is blank everywhere."""
    from reporting.charts import measures_chart
    from reporting.render import _entry_section

    entry = _analyse([(date(2026, 6, 1), 660.0), (date(2026, 5, 1), 650.0)])
    assert entry.metrics.consistency is None and entry.metrics.consistency_points is None

    html = _entry_section(entry)
    assert (
        '<div class="label">Consistency</div><div class="value">&ndash;</div>'
        '<div class="sub">needs 4 scores</div>'
    ) in html
    assert "too few results to report" in html

    # The bar is left out rather than drawn at zero; only the caption names it.
    chart = measures_chart(entry)
    assert chart.count("Consistency") == 1
    assert "blank below 4" in chart


def test_the_form_phrase_is_not_half_translated_in_the_korean_edition(v2):
    """`best N of` is a catalogue pattern; the Form phrase must not match it.

    A half-translated phrase ("top 4 the last 12 months") is worse than plain
    English, so the wording says "in", which the pattern does not touch.
    """
    from reporting.charts import form_rule
    from reporting.i18n import localise

    html = f'<html lang="en"><body><div class="sub">{form_rule()}</div></body></html>'
    assert f'<div class="sub">{form_rule()}</div>' in localise(html, "ko")


def test_an_absent_form_says_why_on_its_tile(v2):
    """Nothing in the last twelve months: Form is blank and the tile says so."""
    from reporting.render import _entry_section

    old = [(date(2024, 6, 1), 660.0), (date(2024, 5, 1), 650.0),
           (date(2024, 4, 1), 640.0), (date(2024, 3, 1), 630.0)]
    entry = _analyse(old)
    assert entry.metrics.form is None
    html = _entry_section(entry)
    assert (
        '<div class="label">Form</div><div class="value">&ndash;</div>'
        '<div class="sub">no result in 12 months</div>'
    ) in html
    assert ">best 4 in the last 12 months<" not in html


def test_the_insight_text_names_the_measures_as_they_are_computed(v2):
    from reporting.insights import _rule_below_average, _rule_versus_form

    entry = _analyse(_TEN_PRIOR, current=560.0)
    text = " ".join(
        f"{i.observation} {i.evidence}"
        for i in (_rule_versus_form(entry), _rule_below_average(entry))
        if i
    )
    assert "best 4 in the last 12 months" in text
    assert "four most recent" not in text
    assert "career average" not in text and "historical average" not in text
    assert "Consistency score" in text


def test_personal_best_is_detected_and_excludes_the_current_result():
    analysis = _analyse([(date(2026, 6, 1), 660.0)], current=670.0)
    assert analysis.personal_best == 660.0
    assert analysis.is_personal_best is True

    analysis = _analyse([(date(2026, 6, 1), 680.0)], current=670.0)
    assert analysis.personal_best == 680.0
    assert analysis.is_personal_best is False


def test_one_year_window_is_anchored_on_the_competition_not_today():
    """Anchoring on today would change the number every time it is regenerated."""
    prior = [
        (date(2026, 6, 1), 660.0),   # inside the year before 23 Jul 2026
        (date(2024, 6, 1), 600.0),   # outside it
    ]
    analysis = _analyse(prior, today=date(2030, 1, 1))
    assert analysis.one_year.count == 1
    assert analysis.one_year.mean == pytest.approx(660.0)


def test_trend_needs_both_a_slope_and_a_correlation():
    """A steep line through scattered scores is not a trend."""
    rising = [
        (date(2025, 8, 1), 600.0),
        (date(2025, 11, 1), 620.0),
        (date(2026, 2, 1), 640.0),
        (date(2026, 5, 1), 660.0),
    ]
    assert _analyse(rising).trend.verdict == rules.TREND_IMPROVING

    flat = [
        (date(2025, 8, 1), 650.0),
        (date(2025, 11, 1), 651.0),
        (date(2026, 2, 1), 649.0),
        (date(2026, 5, 1), 650.0),
    ]
    assert _analyse(flat).trend.verdict == rules.TREND_STABLE


def test_trend_is_not_claimed_on_too_few_competitions():
    analysis = _analyse([(date(2026, 6, 1), 660.0), (date(2026, 5, 1), 600.0)])
    assert analysis.trend.verdict == rules.TREND_UNKNOWN
    assert analysis.trend.decided is False


def test_rating_renormalises_rather_than_defaulting_a_missing_component():
    """A first-timer has no form, peak or season; they must not score 50 there.

    Alone in the analysed field they also have no usable finishing position, so
    only the benchmark component survives - and the rating says so through
    ``coverage`` rather than quietly presenting a whole-model number.
    """
    analysis = _analyse([], current=670.0)
    rating = analysis.rating
    assert rating.available
    assert rating.partial is True
    assert rating.coverage == pytest.approx(rules.RATING_WEIGHTS["benchmark"])

    unavailable = {c.key for c in rating.components if not c.available}
    assert unavailable == {"peak", "form", "season", "rank"}


def test_a_field_of_one_is_not_a_finishing_position():
    """Ranking first out of one says nothing, so it must not score a free 100."""
    from reporting.rating import _rank_percentile

    assert _rank_percentile(1, 1) is None
    assert _rank_percentile(1, 2) == pytest.approx(100.0)
    assert _rank_percentile(2, 2) == pytest.approx(0.0)


def test_rating_uses_the_whole_model_when_every_component_is_present():
    prior = [
        (date(2026, 6, 1), 660.0),
        (date(2026, 5, 1), 650.0),
        (date(2025, 6, 1), 640.0),   # previous season, so the season component exists
        (date(2025, 5, 1), 630.0),
    ]
    rating = _analyse(prior, current=670.0, rivals=(680.0, 650.0)).rating
    assert rating.coverage == pytest.approx(1.0)
    assert rating.partial is False
    assert all(c.available for c in rating.components)


def test_rating_weights_form_a_distribution():
    assert sum(rules.RATING_WEIGHTS.values()) == pytest.approx(1.0)


def test_rating_rises_when_the_same_score_beats_a_weaker_record():
    """The rating is a performance measure, not just a score measure."""
    strong_record = [(date(2026, 5, 1), 685.0), (date(2026, 4, 1), 683.0),
                     (date(2026, 3, 1), 684.0), (date(2026, 2, 1), 686.0)]
    weak_record = [(date(2026, 5, 1), 640.0), (date(2026, 4, 1), 638.0),
                   (date(2026, 3, 1), 642.0), (date(2026, 2, 1), 639.0)]
    beating = _analyse(weak_record, current=670.0).rating.value
    falling_short = _analyse(strong_record, current=670.0).rating.value
    assert beating > falling_short


def test_entry_title_always_states_the_age_section():
    analysis = _analyse([(date(2026, 6, 1), 660.0)])
    assert "Senior" in analysis.entry_title
    assert "70m" in analysis.entry_title


# ---------------------------------------------------------------------------
# The table cell and the count that summarises it
# ---------------------------------------------------------------------------


class TestDeltaAgreesWithTheCounts:
    """A cell that claims an improvement the tile above it does not count.

    This is what the report actually did: five entries with green up-arrows
    against their one-year average, under an overview tile reading "Improved 0".
    The arrow was sign-based and the count threshold-based, so both were right
    and the page contradicted itself. One rule now - above the reference or
    below it, no middle band - tested at the seam.
    """

    @staticmethod
    def _comparison(difference: float) -> Comparison:
        return Comparison(label="One-year average", reference=660.0,
                          current=660.0 + difference, sample=4)

    @pytest.mark.parametrize("difference", [0.1, 2.0, 7.9, 8.0, 40.0])
    def test_any_gain_is_an_improvement(self, difference):
        """No materiality band: a gain of 2 points is an improvement."""
        assert 'class="up"' in _cell_delta(self._comparison(difference))

    @pytest.mark.parametrize("difference", [-0.1, -2.0, -7.9, -8.0, -40.0])
    def test_any_shortfall_is_a_decline(self, difference):
        assert 'class="down"' in _cell_delta(self._comparison(difference))

    def test_matching_the_average_exactly_is_not_below_it(self):
        """Two bands leave nowhere else for a difference of zero to go."""
        assert self._comparison(0.0).direction == "up"
        assert 'class="up"' in _cell_delta(self._comparison(0.0))

    def test_nothing_is_ever_in_line(self):
        for tenths in range(-400, 401):
            assert self._comparison(tenths / 10).direction in {"up", "down"}

    def test_the_arrow_never_disagrees_with_the_direction_that_is_counted(self):
        """However the rule is set, the cell and the tally must not diverge."""
        for tenths in range(-400, 401):
            comparison = self._comparison(tenths / 10)
            cell = _cell_delta(comparison)
            expected = {"up": 'class="up"', "down": 'class="down"'}[comparison.direction]
            assert expected in cell, comparison.difference

    def test_the_counts_add_up_to_the_entries_that_have_a_baseline(self):
        """No third bucket means improved + declined is the whole rated field."""
        from reporting.summary import _direction

        class _Entry:
            def __init__(self, difference):
                self.one_year_comparison = TestDeltaAgreesWithTheCounts._comparison(
                    difference)

        entries = [_Entry(d) for d in (-9.0, -1.0, 0.0, 1.0, 9.0)]
        directions = [_direction(e) for e in entries]
        assert directions.count("up") + directions.count("down") == len(entries)

    def test_no_baseline_shows_a_dash(self):
        assert "&ndash;" in _cell_delta(
            Comparison(label="One-year average", reference=None, current=660.0))
        assert "&ndash;" in _cell_delta(None)


class TestReportReadsWithStoredAnswers:
    """A question the operator has answered must not stop a report.

    `read_competition` passed ``answers={}`` to the extractor, so a document
    whose ingestion needed one answer - a half-absent row to be ignored - could
    be ingested but never reported on. The error it raised told the operator to
    answer the question once, and then asked it again every time.
    """

    class _Extractor:
        def __init__(self):
            self.seen = None

        def extract(self, document, *, config, answers=None):
            from core.models import ExtractionResult, ExtractionStatus
            self.seen = dict(answers or {})
            return ExtractionResult(status=ExtractionStatus.NEEDS_CLARIFICATION,
                                    extractor_name="fake")

    class _Document:
        page_count = 1

        def close(self):
            pass

    def test_stored_answers_reach_the_extractor(self, monkeypatch, tmp_path):
        from core.errors import ExtractionError
        from reporting import extraction

        extractor = self._Extractor()
        monkeypatch.setattr(extraction, "read_document",
                            lambda path, config: self._Document())
        monkeypatch.setattr(extraction, "select_extractor",
                            lambda document, fallback: extractor)

        with pytest.raises(ExtractionError):
            extraction.read_competition(tmp_path / "x.pdf", config=None,
                                        answers={"0c429adc38fdcfa0": "yes"})
        assert extractor.seen == {"0c429adc38fdcfa0": "yes"}

    def test_the_pipeline_hands_over_what_the_store_holds(self, monkeypatch, tmp_path):
        from types import SimpleNamespace

        from reporting import pipeline

        store = ClarificationStore(tmp_path / "answers.json")
        service = ClarificationService(store, DeferredProvider())
        monkeypatch.setattr(service, "known_answers", lambda: {"abc": "yes"})

        captured = {}

        class _Stop(Exception):
            pass

        def _read(path, config, *, answers=None):
            captured.update(answers or {})
            raise _Stop

        monkeypatch.setattr(pipeline, "read_competition", _read)
        report = object.__new__(pipeline.ReportPipeline)
        report._settings = SimpleNamespace(extraction=None)
        report._clarifications = service

        with pytest.raises(_Stop):
            report._process(tmp_path / "x.pdf", result=None)
        assert captured == {"abc": "yes"}
