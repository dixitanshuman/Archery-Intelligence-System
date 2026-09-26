"""How we measure: the page's numbers are the code's own constants, never copies."""

from __future__ import annotations

from webapp_publisher import facts, stats
from webapp_publisher.context import world_lines
from webapp_publisher.documents.method import build_method

LINES = world_lines([
    {"label": "Recurve Men(Senior)", "category_code": "RM", "anchor": 100, "score": 686.0},
    {"label": "Recurve Men(Senior)", "category_code": "RM", "anchor": 50, "score": 650.25},
    {"label": "Compound Women(Senior)", "category_code": "CW", "anchor": 90, "score": 700.0},
])


def test_the_thresholds_are_the_ones_the_computation_uses():
    c = build_method(LINES)["constants"]
    assert (c["floor"], c["min_field"], c["top_n"]) == (facts.FLOOR, facts.MIN_FIELD, facts.TOP_N)
    assert (c["recent_n"], c["consistency_window"], c["min_matches_win_pct"]) == (
        stats.RECENT_N, stats.CONSISTENCY_WINDOW, stats.MIN_MATCHES_FOR_WIN_PCT)
    assert c["averaged_rounds"] == 3 and c["min_competitions_ranked"] == 3


def test_every_threshold_is_a_plain_number():
    assert all(isinstance(v, (int, float)) and not isinstance(v, bool)
               for v in build_method(LINES)["constants"].values())


def test_world_lines_are_listed_per_benchmark_row_best_first():
    anchors = build_method(LINES)["anchors"]
    assert [a["label"] for a in anchors] == ["Compound Women(Senior)", "Recurve Men(Senior)"]
    assert anchors[1]["lines"] == [{"label": "World #1", "score": 686.0}, {"label": "#32", "score": 650.2}]
