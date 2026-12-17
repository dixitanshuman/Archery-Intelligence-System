"""The quarterly rating history: which days it samples and how the points line up."""

from datetime import date

from webapp_publisher import history


def _rating(final, peak, cons, form, n=4):
    return {"final_points": final, "peak": {"score": 650.0, "points": peak},
            "consistency": {"score": 640.0, "points": cons}, "form": {"score": 655.0, "points": form},
            "competitions": n}


def test_quarter_ends_are_before_today_oldest_first():
    days = history.quarter_ends(date(2026, 12, 17), years=1)
    assert days == [date(2025, 12, 31), date(2026, 3, 31), date(2026, 6, 30), date(2026, 9, 30)]


def test_a_quarter_end_that_is_today_is_left_to_todays_rating():
    days = history.quarter_ends(date(2026, 12, 31), years=1)
    assert days[-1] == date(2026, 9, 30)
    assert len(days) == 4


def test_three_years_is_twelve_points_before_today():
    assert len(history.quarter_ends(date(2026, 12, 17))) == 12


def test_todays_rating_closes_the_line_and_matches_the_card():
    today = date(2026, 12, 17)
    key = ("AAI-1", "RM70")
    current = {key: _rating(70.0, 72.0, 68.0, 71.0)}
    past = {date(2026, 9, 30): {key: _rating(60.0, 66.0, 58.0, 57.0)}}
    out = history.build_history(today, current, lambda d: past.get(d, {}), years=1)
    line = out[key]
    assert [p["day"] for p in line] == ["2026-09-30", "2026-12-17"]
    assert line[-1] == {"day": "2026-12-17", "final_points": 70.0, "peak": 72.0,
                        "consistency": 68.0, "form": 71.0, "peak_score": 650.0,
                        "consistency_score": 640.0, "form_score": 655.0, "competitions": 4}


def test_a_quarter_with_nothing_rated_is_left_out_not_drawn_as_zero():
    key = ("AAI-1", "RM70")
    unrated = {"final_points": None, "peak": {"score": None, "points": None},
               "consistency": {"score": None, "points": None}, "form": {"score": None, "points": None}}
    out = history.assemble([(date(2026, 3, 31), {key: unrated}),
                            (date(2026, 6, 30), {key: _rating(None, 55.0, None, None, 1)})])
    assert [p["day"] for p in out[key]] == ["2026-06-30"]
    assert out[key][0]["consistency"] is None


def test_snapshots_in_any_order_come_out_oldest_first():
    key = ("AAI-1", "RM70")
    out = history.assemble([(date(2026, 6, 30), {key: _rating(1, 1, 1, 1)}),
                            (date(2026, 3, 31), {key: _rating(2, 2, 2, 2)})])
    assert [p["day"] for p in out[key]] == ["2026-03-31", "2026-06-30"]


def test_each_point_on_the_archer_page_names_the_age_level_of_that_day():
    from analysis.categories import age_category
    from webapp_publisher.documents.archer import AGE_LABELS
    # Born 2007: Sub Junior through 2024 (17 that year), Junior 2025-2027 by the calendar-year rule.
    assert AGE_LABELS[age_category(date(2007, 6, 1), date(2024, 12, 31))] == "Sub Junior"
    assert AGE_LABELS[age_category(date(2007, 6, 1), date(2025, 3, 31))] == "Junior"
