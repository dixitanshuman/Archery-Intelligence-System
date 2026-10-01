"""How we measure: the page's numbers are the code's own constants, never copies."""

from __future__ import annotations

import re
from pathlib import Path

from analysis.categories import SENIOR_CATEGORY, U18, U21
from analysis.scoring import V1, V2, current_model
from webapp_publisher import facts, stats
from webapp_publisher.context import world_lines
from webapp_publisher.documents import method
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


def _leaves(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _leaves(v)
    else:
        yield value


def test_every_threshold_is_a_plain_number():
    # the model's own name is the one string; a threshold the model switches off
    # (v1 has no form window and no zero span) is published as null
    constants = {k: v for k, v in build_method(LINES)["constants"].items() if k != "rating_model"}
    assert all(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool))
               for v in _leaves(constants))


def test_the_rating_numbers_are_the_models_own_per_category():
    c = build_method(LINES)["constants"]
    model = current_model()
    assert c["rating_model"] == model.key
    assert c["peak_n"] == {"senior": model.peak_for(SENIOR_CATEGORY), "u21": model.peak_for(U21),
                           "u18": model.peak_for(U18)}
    assert c["form_n"] == {"senior": model.form_for(SENIOR_CATEGORY), "u21": model.form_for(U21),
                           "u18": model.form_for(U18)}
    assert c["min_kept"] == {"senior": model.min_kept_for(SENIOR_CATEGORY), "u21": model.min_kept_for(U21),
                             "u18": model.min_kept_for(U18)}
    assert c["weights"] == dict(model.weights)
    assert (c["form_window_days"], c["zero_below"]) == (model.form_window_days, model.zero_below_bottom)


def test_the_numbers_published_are_the_v2_ones_and_follow_the_model_in_force(monkeypatch):
    # Pinned independently of current_model(), so the test above cannot pass by
    # echoing whatever the model says, and the switch to v1 must change the output.
    monkeypatch.setattr(method, "current_model", lambda: V2)
    c = build_method(LINES)["constants"]
    assert c["peak_n"] == {"senior": 8, "u21": 6, "u18": 4}
    assert c["form_n"] == {"senior": 4, "u21": 4, "u18": 3}
    assert c["min_kept"] == {"senior": 4, "u21": 4, "u18": 3}
    assert (c["form_window_days"], c["trim_pct"], c["zero_below"]) == (365, 10, 50)
    assert c["weights"] == {"peak": 0.35, "consistency": 0.25, "form": 0.40}
    monkeypatch.setattr(method, "current_model", lambda: V1)
    c = build_method(LINES)["constants"]
    assert c["peak_n"] == {"senior": 4, "u21": 4, "u18": 4}
    assert (c["form_window_days"], c["trim_pct"], c["zero_below"]) == (None, 0, None)


def test_the_single_best_n_and_latest_n_are_gone():
    # They were senior-only and would have misdescribed every other category.
    c = build_method(LINES)["constants"]
    assert "best_n" not in c and "latest_n" not in c


METHOD_PAGE = Path(__file__).resolve().parent.parent / "webapp" / "src" / "pages" / "Method.tsx"


def test_every_constant_the_method_page_reads_is_published():
    # The page reads `c.<key>` (flat numbers) and `rm.<key>` (the rating model's own). The typecheck cannot
    # see a key the document stopped publishing - it renders "undefined" - so this reads the page's source.
    source = METHOD_PAGE.read_text(encoding="utf-8")
    read = set(re.findall(r"(?<![\w.])(?:c|rm)\.([a-z][a-z0-9_]*)", source))
    assert {"rating_years", "peak_n", "form_window_days", "zero_below"} <= read, "the pattern lost the page's reads"
    published = set(build_method(LINES)["constants"])
    assert read - published == set(), f"the page reads keys the document does not publish: {sorted(read - published)}"


def test_world_lines_are_listed_per_benchmark_row_best_first():
    anchors = build_method(LINES)["anchors"]
    assert [a["label"] for a in anchors] == ["Compound Women(Senior)", "Recurve Men(Senior)"]
    assert anchors[1]["lines"] == [{"label": "World #1", "score": 686.0}, {"label": "#32", "score": 650.2}]
