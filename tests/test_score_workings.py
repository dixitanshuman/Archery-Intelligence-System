"""The scores behind a rating: which competitions fed Peak, Consistency and Form."""

from __future__ import annotations

import random
from datetime import date, timedelta
from statistics import fmean

import pytest

from analysis.categories import SENIOR_CATEGORY, U18, U21
from analysis.scoring import V1, V2, compute_metrics, select_scores
from webapp_publisher.documents.leaderboard import build_workings, workings_key

TODAY = date(2026, 12, 25)


def _mean(scores, picked):
    return fmean(scores[i] for i in picked) if picked else None


@pytest.mark.parametrize("model", [V1, V2], ids=["v1", "v2"])
@pytest.mark.parametrize("category", [SENIOR_CATEGORY, U21, U18])
@pytest.mark.parametrize("seed", range(40))
def test_the_selected_scores_give_exactly_the_published_means(model, category, seed):
    rng = random.Random(seed)
    n = rng.randint(1, 16)
    # Whole scores, so ties are common and the tiebreak is exercised.
    scores = [float(rng.randint(600, 690)) for _ in range(n)]
    days = sorted((TODAY - timedelta(days=rng.randint(0, 700)) for _ in range(n)), reverse=True)
    kw = dict(days_newest_first=days, category=category, today=TODAY, model=model)
    metrics = compute_metrics(scores, **kw)
    picked = select_scores(scores, **kw)
    for name in ("peak", "consistency", "form"):
        expected, got = getattr(metrics, name), _mean(scores, getattr(picked, name))
        assert (expected is None) == (got is None), name
        if expected is not None:
            assert got == pytest.approx(expected), name


def test_peak_takes_the_best_and_a_level_score_goes_to_the_newer_one():
    scores = [650.0, 670.0, 660.0, 670.0, 640.0]
    picked = select_scores(scores, category=U18, model=V2)   # U18 peak is 4
    assert picked.peak == {1, 3, 2, 0}
    picked = select_scores([670.0, 670.0], category=U18, model=V2)
    assert picked.peak == {0, 1}


def test_form_only_sees_its_window():
    scores = [600.0, 690.0]
    days = [TODAY - timedelta(days=10), TODAY - timedelta(days=500)]
    picked = select_scores(scores, days_newest_first=days, today=TODAY, model=V2)
    assert picked.form == {0}
    assert 1 in picked.peak


def test_consistency_is_empty_when_too_few_scores_survive_the_trim():
    picked = select_scores([650.0, 660.0], model=V2)
    assert picked.consistency == frozenset()


def test_no_scores_select_nothing():
    picked = select_scores([], model=V2)
    assert picked.peak == picked.consistency == picked.form == frozenset()


def test_days_must_match_the_scores():
    with pytest.raises(ValueError):
        select_scores([650.0, 660.0], days_newest_first=[TODAY], today=TODAY, model=V2)


def _score(name, score, *, peak=False, consistency=False, form=False):
    return {"competition": name, "day": "2026-11-01", "level": "Senior", "score": score,
            "peak": peak, "consistency": consistency, "form": form}


def test_workings_cover_every_archer_on_the_whole_field_board_and_nothing_else():
    board = {"label": "Recurve Men · 70 m", "ranked": [{"id": "A"}], "provisional": [{"id": "D"}]}
    other = {"label": "Recurve Men · 70 m", "ranked": [{"id": "Z"}], "provisional": []}
    workings = {("A", "RM70"): [_score("Nationals", 671.0, peak=True)],
                ("D", "RM70"): [_score("Trials", 640.0)],
                ("A", "RW70"): [_score("Elsewhere", 1.0)],
                ("Z", "RM70"): [_score("Filter only", 2.0)]}
    [(key, doc)] = build_workings([("RM70", "all", board), ("RM70", "nrt", other)], workings)
    assert key == workings_key("RM70") == "workings-RM70"
    assert doc["category"] == "RM70" and doc["label"] == "Recurve Men · 70 m"
    assert set(doc["archers"]) == {"A", "D"}
    assert doc["archers"]["A"][0]["peak"] is True
