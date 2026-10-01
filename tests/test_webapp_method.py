"""How we measure: the page's numbers are the code's own constants, never copies."""

from __future__ import annotations

import json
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
    # the model's own name and the two words that say which rule it applies are the strings; a threshold
    # the model switches off (v1 has no form window and no zero span) is published as null
    words = {"rating_model", "form_selects", "tail"}
    constants = {k: v for k, v in build_method(LINES)["constants"].items() if k not in words}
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


SRC = Path(__file__).resolve().parent.parent / "webapp" / "src"
FIXTURE = Path(__file__).resolve().parent.parent / "webapp" / "tests" / "fixtures" / "rating-constants.json"

#: How the site's source reads a published constant. Every spelling that reaches the document is covered:
#: the page's `c.` (flat numbers) and `rm.` (the rating model's), the prose module's `rm.`, and any
#: `constants.<key>` or `constants["<key>"]` anywhere under webapp/src, which is how `data.constants.best_n` gets in.
READS = (
    (("pages/Method.tsx",), re.compile(r"(?<![\w.])(?:c|rm)\.([a-z][a-z0-9_]*)")),
    (("pages/Method.tsx", "lib/ratingProse.ts"), re.compile(r"(?<![\w.])rm\.([a-z][a-z0-9_]*)")),
    ((), re.compile(r"\bconstants\.([a-z][a-z0-9_]*)")),
    ((), re.compile(r"\bconstants\[\s*[\"']([a-z][a-z0-9_]*)[\"']\s*\]")),
)


def _keys_read(path_to_text: dict[str, str]) -> set[str]:
    found: set[str] = set()
    for files, pattern in READS:
        for name, text in path_to_text.items():
            if not files or name in files:
                found |= set(pattern.findall(text))
    return found


def _site_sources() -> dict[str, str]:
    return {p.relative_to(SRC).as_posix(): p.read_text(encoding="utf-8")
            for p in SRC.rglob("*") if p.suffix in (".ts", ".tsx")}


def test_every_constant_the_site_reads_is_published():
    # The typecheck cannot see a key the document stopped publishing: it renders "undefined" (or nothing).
    read = _keys_read(_site_sources())
    assert {"rating_years", "peak_n", "form_window_days", "zero_below"} <= read, "the patterns lost the site's reads"
    published = set(build_method(LINES)["constants"])
    assert read - published == set(), f"the site reads keys the document does not publish: {sorted(read - published)}"


def test_the_guard_sees_every_way_of_reading_a_removed_key():
    # The guard is only as good as its patterns, so each spelling is checked to be caught.
    for spelling, where in (("c.best_n", "pages/Method.tsx"), ("rm.latest_n", "pages/Method.tsx"),
                            ("rm.latest_n", "lib/ratingProse.ts"), ("data.constants.best_n", "pages/Other.tsx"),
                            ('data.constants["best_n"]', "lib/anything.ts"), ("const { best_n } = 1; constants.best_n", "x.ts")):
        assert _keys_read({where: f"const x = {{{spelling}}};"}) & {"best_n", "latest_n"}, spelling
    # and a read that is not of the constants is left alone
    assert _keys_read({"pages/Archer.tsx": "c.key, rm.x, rating.constants_note"}) == set()


def _published_rating_keys(model) -> dict:
    keys = ("rating_model", "peak_n", "form_n", "form_selects", "form_window_days", "trim_pct", "min_kept", "tail",
            "zero_below", "weights")
    old = method.current_model
    method.current_model = lambda: model
    try:
        c = method.constants()
    finally:
        method.current_model = old
    return {k: c[k] for k in keys}


def test_the_prose_fixture_is_what_each_model_publishes():
    # webapp/tests/ratingProse.test.ts and methodPage.test.ts pin the Method page's sentences against this file
    # for v1 and v2. The rating's own numbers must equal what the model publishes, or the tests would be
    # pinning an invented model; every other key need only exist, so an unrelated threshold change does not
    # force a fixture edit but an added or removed key does (the page would render "undefined").
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for model in (V1, V2):
        published = _published_rating_keys(model)
        assert {k: fixture[model.key][k] for k in published} == published
        old = method.current_model
        method.current_model = lambda m=model: m
        try:
            assert set(fixture[model.key]) == set(method.constants())
        finally:
            method.current_model = old


def test_the_rating_prose_reads_every_rule_a_model_can_switch_off():
    # v1 publishes null for these. They may be read only through lib/ratingProse (which has a branch for the
    # null), never printed by a page, where JSX would render the null as nothing.
    nullable = [k for k, v in _published_rating_keys(V1).items() if v is None]
    assert sorted(nullable) == ["form_window_days", "zero_below"]
    for name, text in _site_sources().items():
        if name in ("lib/ratingProse.ts", "types.ts"):
            continue
        for key in nullable:
            assert not re.search(rf"\.{key}\b", text), f"{name} reads {key}, which is null under v1, outside ratingProse"
    prose = (SRC / "lib" / "ratingProse.ts").read_text(encoding="utf-8")
    for key in nullable:
        assert re.search(rf"rm\.{key} (?:===|!==) null", prose), f"ratingProse reads {key} without a null branch"


def test_world_lines_are_listed_per_benchmark_row_best_first():
    anchors = build_method(LINES)["anchors"]
    assert [a["label"] for a in anchors] == ["Compound Women(Senior)", "Recurve Men(Senior)"]
    assert anchors[1]["lines"] == [{"label": "World #1", "score": 686.0}, {"label": "#32", "score": 650.2}]
