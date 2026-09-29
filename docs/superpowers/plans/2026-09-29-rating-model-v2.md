# Rating Model v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the athlete rating model — rename two measures, reshape all three, floor the points curve, weight the final score, and adopt the calendar-year age rule — while keeping the old model selectable.

**Architecture:** One frozen `RatingModel` value object in `analysis/scoring.py` holds every tunable number. Two instances, `V1` (today's behaviour, exactly) and `V2` (the new rules), are selected by a single `config.py` setting. No consumer hard-codes a window, an N or a weight; they all read the selected model. A golden file of today's ratings, captured before anything changes, is the regression test that `V1` still reproduces them.

**Tech Stack:** Python 3.12, pytest, openpyxl, psycopg 3, PostgreSQL 18; React 18 + TypeScript + Vite for the site.

**Spec:** [docs/superpowers/specs/2026-09-29-rating-model-v2-design.md](../specs/2026-09-29-rating-model-v2-design.md)

## Global Constraints

- Work in this worktree only: `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`, branch `webapp`. Never `cd` to the main checkout — another session shares it.
- Run Python with the worktree on the path: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python ...`. Without `PYTHONIOENCODING` a non-ASCII log line raises `UnicodeEncodeError` on this Windows console.
- Never use bare `git stash` — the stash stack is shared across worktrees.
- Peak N by age category: `21 or above` 8, `U-21` 6, `U-18` 4.
- Form N by age category: `21 or above` 4, `U-21` 4, `U-18` 3. Window 365 days. Selects the **best** N, not the latest.
- Consistency: trim `floor(0.10 * n)` from each end. Minimum kept: `21 or above` 4, `U-21` 4, `U-18` 3. Below that → `None`.
- Final Points weights: peak `0.35`, consistency `0.25`, form `0.40`. Renormalise over present measures; never substitute a default.
- Zero floor: 50 points of score below the lowest (50-point) anchor.
- An athlete with no age category takes the `21 or above` values.
- The measure codes `"P"`, `"A"`, `"F"` do **not** change — not in `Benchmarks.xlsx` column names, not in the `benchmark_measure` Postgres enum, not as dict keys. Only their human labels change.
- The world benchmark anchors are not recomputed. `benchmarks/statistics.py` keeps best-4 / all / latest-4.
- Every commit message ends with `Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>`.

---

### Task 1: Capture the v1 golden file

Nothing else can be trusted until there is a record of what the system produces today. This task changes no production code.

**Files:**
- Create: `tests/golden/rating_v1.json`
- Create: `scripts/capture_rating_golden.py`
- Test: `tests/test_rating_golden.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `tests/golden/rating_v1.json`, a JSON list of objects with **neutral** keys `{"id": str, "cat": str, "final": float|None, "peak": float|None, "consistency": float|None, "form": float|None}`, sorted by `(id, cat)`. The keys are deliberately the *new* names even though the code still uses the old ones, so the file survives Task 2's rename unchanged.

- [ ] **Step 1: Write the capture script**

Create `scripts/capture_rating_golden.py`:

```python
"""Record every archer's rating, so a later model change can prove what moved.

Run before any change to the rating model, and again under RATING_MODEL=v1
afterwards: the two must agree exactly. The keys are the new measure names even
though this runs against the old code, so the file survives the rename.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from webapp_publisher.rating import ratings_from_pipeline, run_pipeline

#: Fixed so the file is reproducible: a moving "today" would move the two-year
#: window and make every rerun disagree with the last for no reason.
AS_AT = date(2026, 9, 29)
OUT = Path("tests/golden/rating_v1.json")


def capture(today: date = AS_AT) -> list[dict]:
    ratings = ratings_from_pipeline(run_pipeline(today))
    rows = [
        {
            "id": aai_id,
            "cat": key,
            "final": value["final_points"],
            "peak": value["potential"]["points"],
            "consistency": value["average"]["points"],
            "form": value["form"]["points"],
        }
        for (aai_id, key), value in ratings.items()
    ]
    rows.sort(key=lambda r: (r["id"], r["cat"]))
    return rows


if __name__ == "__main__":
    rows = capture()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"wrote {len(rows)} ratings to {OUT}")
```

- [ ] **Step 2: Run it and inspect the output**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python scripts/capture_rating_golden.py`

Expected: `wrote 2596 ratings to tests\golden\rating_v1.json` (the count may differ if the corpus has changed since 2026-09-29; any count above 2,500 is fine — record the actual number, it is the baseline). If it writes 0 rows, stop: the source workbooks are not being found, and nothing downstream will be meaningful.

- [ ] **Step 3: Write the regression test**

Create `tests/test_rating_golden.py`:

```python
"""The rating model has a recorded baseline, and v1 must still reproduce it.

This is the safety net for the whole v2 change: the rename must not move a
number, and selecting v1 afterwards must give back exactly what the system gave
before v2 existed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

GOLDEN = Path("tests/golden/rating_v1.json")

pytestmark = pytest.mark.skipif(
    not GOLDEN.exists(), reason="golden file not captured; run scripts/capture_rating_golden.py"
)


def _load() -> list[dict]:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


@pytest.mark.slow
def test_v1_reproduces_the_recorded_ratings():
    from scripts.capture_rating_golden import capture

    assert capture() == _load()


def test_the_golden_file_is_not_empty():
    rows = _load()
    assert len(rows) > 2500, "a baseline this small means the sources were not found"
    assert all(set(r) == {"id", "cat", "final", "peak", "consistency", "form"} for r in rows)
```

- [ ] **Step 4: Run the tests**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_rating_golden.py -v`

Expected: both PASS. The slow one takes a minute or two — it runs the whole pipeline.

- [ ] **Step 5: Tag today's code and commit**

```bash
git tag rating-model-v1
git add scripts/capture_rating_golden.py tests/test_rating_golden.py tests/golden/rating_v1.json
git commit -m "A recorded baseline for the rating, before the model changes

Every archer's four numbers as the system produces them today, with the
measure names the change is about to introduce so the file survives the
rename. The test that reads it is the safety net for everything that
follows: v1 must keep reproducing this exactly.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 2: Rename Potential to Peak and Average to Consistency

A pure rename. No number may move — Task 1's golden test is the proof.

**Files:**
- Modify: `analysis/scoring.py`, `analysis/pipeline.py`, `analysis/workbook.py`, `analysis/__init__.py`, `analysis/merge.py`
- Modify: `reporting/metrics.py`, `reporting/rating.py`, `reporting/rules.py`, `reporting/insights.py`, `reporting/render.py`, `reporting/charts.py`, `reporting/i18n.py`
- Modify: `vbf_dossier/data.py`, `vbf_dossier/render.py`, `build_vbf_performance.py`, `validate_performance.py`
- Modify: `webapp_publisher/rating.py`, `webapp_publisher/documents/cards.py`
- Modify: `webapp/src/types.ts`, `webapp/src/components/RatingBlock.tsx`, `webapp/src/components/PlayerCard.tsx`, `webapp/src/pages/Method.tsx`
- Modify: `benchmarks/statistics.py`, `benchmarks/rules.py` (labels and comments only)
- Test: `tests/test_analysis.py`, `tests/test_reporting.py`, `tests/test_benchmarks.py`, `tests/test_webapp_rating.py`, `tests/test_webapp_cards.py`, `tests/test_webapp_documents.py`, `tests/test_webapp_lineup.py`, `tests/test_webapp_squad.py`

**Interfaces:**
- Consumes: the golden file from Task 1.
- Produces: `PerformanceMetrics(peak, consistency, form, peak_points, consistency_points, form_points, competition_count)`. The published rating JSON becomes `{"final_points", "peak": {"score","points"}, "consistency": {...}, "form": {...}, "competitions", "provisional", "benchmark"}`. `PLAYER_COLUMNS` becomes `(..., "Final Points", "Peak Points", "Form Points", "Consistency Points", "Consistency Score", "Peak Score", "Form Score")`.

- [ ] **Step 1: Rename the dataclass fields**

In `analysis/scoring.py`, change `PerformanceMetrics`:

```python
@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    """One athlete's three scores and the points they earn."""

    peak: float | None
    consistency: float | None
    form: float | None
    peak_points: float | None
    consistency_points: float | None
    form_points: float | None
    competition_count: int

    @property
    def final_points(self) -> float | None:
        """Equal-weight mean of the three point scores.

        Every available measure counts once. All three are present whenever the
        athlete has at least one score, so in practice this is the mean of three.
        """
        available = [
            p
            for p in (self.peak_points, self.consistency_points, self.form_points)
            if p is not None
        ]
        return fmean(available) if available else None
```

and `MEASURES`:

```python
#: Measure code -> readable name, in the order the output columns use. The codes
#: are a storage contract - the benchmark workbook's columns and the Postgres
#: enum both use them - so only the names changed when Potential became Peak and
#: Average became Consistency.
MEASURES: tuple[tuple[str, str], ...] = (
    ("P", "Peak"),
    ("A", "Consistency"),
    ("F", "Form"),
)
```

In `compute_metrics`, rename the local `potential`/`average` to `peak`/`consistency` and the constructor keywords to match.

- [ ] **Step 2: Rewrite the module docstring**

The first paragraph of `analysis/scoring.py` still describes the old measures. Replace it:

```python
"""Performance metrics, and converting a score into benchmark points.

Metrics
-------
``Peak`` mean of the best scores, ``Consistency`` a trimmed mean of them all,
``Form`` mean of the best scores inside a recent window. How many scores each
takes, and how wide the window is, come from the selected
:class:`RatingModel` rather than from constants here.
"""
```

Leave the rest of the docstring — the scoring-model discussion — in place; Task 4 revises it.

- [ ] **Step 3: Propagate through Python**

Rename every use. The compiler will not help, so work file by file from the list above and check each with `grep`. The mechanical substitutions are:

| old | new |
|---|---|
| `metrics.potential` | `metrics.peak` |
| `metrics.potential_points` | `metrics.peak_points` |
| `metrics.average` | `metrics.consistency` |
| `metrics.average_points` | `metrics.consistency_points` |
| `"Potential Points"` | `"Peak Points"` |
| `"Average Points"` | `"Consistency Points"` |
| `"Average Score"` | `"Consistency Score"` |
| `"Potential Score"` | `"Peak Score"` |
| `"potential"` (JSON key) | `"peak"` |
| `"average"` (JSON key) | `"consistency"` |

Three traps:

1. `reporting/rules.py` has `RATING_WEIGHTS` with a `"potential"` component and a `FORM_BELOW_POTENTIAL` constant. These belong to the *per-entry* competition rating, a different model from the one being changed. Rename the key to `"peak"` and the constant to `FORM_BELOW_PEAK` for consistency, and update `reporting/rating.py`'s component `key="potential"` and label `"Against own potential"` → `key="peak"`, `"Against own peak"`. Do **not** change the weights.
2. `reporting/metrics.py` has `potential_comparison` and a `Comparison("Potential score", ...)`. Rename to `peak_comparison` and `"Peak score"`.
3. Do **not** touch `arrow average`, `moving average`, or any `average` that is not the rating measure. Check each hit before changing it.

- [ ] **Step 4: Propagate through the site**

`webapp/src/types.ts`:

```ts
export interface RatingPart { score: number | null; points: number | null }
export interface Rating {
  final_points: number | null;
  peak: RatingPart;
  consistency: RatingPart;
  form: RatingPart;
  competitions: number;
  provisional: boolean;
  benchmark: string | null;
}
```

and in `PlayerCardRow`, `potential: number | null; average: number | null;` becomes `peak: number | null; consistency: number | null;`.

`webapp/src/components/RatingBlock.tsx`, line 17:

```tsx
  const parts: [string, RatingPart][] = [["Peak", rating.peak], ["Consistency", rating.consistency], ["Form", rating.form]];
```

`webapp/src/components/PlayerCard.tsx`, the stats array:

```tsx
  const stats: [string, string, string][] = [
    [fmtScore(c.peak), "PEK", "Peak points: their best scores against the world benchmark"],
    [fmtScore(c.best), "BST", "Best score, last 12 months"],
    [fmtScore(c.consistency), "CON", "Consistency points: a trimmed average of their scores"],
    [fmtArrow(c.arrow), "ARW", "Qualification arrow average, last 12 months"],
    [fmtScore(c.form), "FRM", "Form points: their best recent scores"],
    [c.win !== null ? `${fmtPct(c.win)}%` : DASH, "WIN", "Elimination matches won"],
  ];
```

`webapp/src/pages/Method.tsx` lines 72–74 and 88: replace the three bullets and the anchor sentence with the new names. Task 12 rewrites the prose properly; here just make the names right so the page is not self-contradictory.

- [ ] **Step 5: Update the tests**

In `tests/test_analysis.py`, rename `test_potential_average_and_form_use_the_right_scores` to `test_peak_consistency_and_form_use_the_right_scores` and its assertions to `metrics.peak` / `metrics.consistency`. Do the same in the other test files. The assertions' *values* must not change.

- [ ] **Step 6: Run the whole suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS, including `test_v1_reproduces_the_recorded_ratings`. If that one fails, the rename changed a number — find it before going on. A `KeyError: 'potential'` there means `capture_rating_golden.py` was not updated: its `value["potential"]["points"]` must become `value["peak"]["points"]` and `value["average"]` must become `value["consistency"]`, while the *output* keys stay `"peak"` and `"consistency"`.

- [ ] **Step 7: Typecheck and build the site**

Run: `cd webapp && npx tsc --noEmit && npm run build`

Expected: no errors. A missed `potential` in a `.tsx` shows up here.

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "Potential becomes Peak, Average becomes Consistency

A rename and nothing else: the recorded baseline still matches to the
decimal. The measure codes P, A and F stay as they are - the benchmark
workbook's columns and the Postgres enum both read them, so they are a
storage contract rather than a label.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 3: The RatingModel object and the config switch

Introduces the model with both instances, and wires selection. Still no behaviour change: `compute_metrics` keeps its current arithmetic, now reading `V1`'s numbers.

**Files:**
- Modify: `analysis/scoring.py`, `config.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: `PerformanceMetrics` from Task 2.
- Produces: `RatingModel`, `V1`, `V2`, `MODELS: dict[str, RatingModel]`, `current_model() -> RatingModel`, and `Settings.rating.model_key`. `RatingModel.peak_for(category) -> int`, `form_for(category) -> int`, `min_kept_for(category) -> int` resolve a category to its number, falling back to `SENIOR_CATEGORY` when the category is `None` or unknown.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_analysis.py`:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestRatingModel -v`

Expected: FAIL with `ImportError: cannot import name 'V1' from 'analysis.scoring'`.

- [ ] **Step 3: Add the model to `analysis/scoring.py`**

```python
from types import MappingProxyType
from typing import Mapping

from analysis.categories import SENIOR_CATEGORY, U18, U21


def _frozen(mapping: dict) -> Mapping:
    return MappingProxyType(dict(mapping))


@dataclass(frozen=True, slots=True)
class RatingModel:
    """Every number the rating model can be tuned by, in one place.

    Held as data rather than as module constants so that the whole model can be
    swapped - which is what makes the 2026-09-29 revision revertible without a
    code change, and what lets the two be run side by side.
    """

    key: str
    peak_n: Mapping[str, int]
    form_n: Mapping[str, int]
    #: None means no time window: Form is a count only, as it was before v2.
    form_window_days: int | None
    #: "best" takes the highest scores in the window, "latest" the most recent.
    form_selects: str
    #: Fraction dropped from each end of the sorted scores. 0.0 disables it.
    trim_fraction: float
    consistency_min_kept: Mapping[str, int]
    tail: str
    #: Points of score below the lowest anchor at which points reach zero.
    zero_below_bottom: float | None
    weights: Mapping[str, float]

    def __post_init__(self) -> None:
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"{self.key} weights must sum to 1, got {total}")
        if self.form_selects not in ("best", "latest"):
            raise ValueError(f"{self.key} form_selects must be 'best' or 'latest'")
        if self.tail not in TAIL_MODELS:
            raise ValueError(f"{self.key} tail must be one of {TAIL_MODELS}")

    def peak_for(self, category: str | None) -> int:
        return self.peak_n.get(category or "", self.peak_n[SENIOR_CATEGORY])

    def form_for(self, category: str | None) -> int:
        return self.form_n.get(category or "", self.form_n[SENIOR_CATEGORY])

    def min_kept_for(self, category: str | None) -> int:
        return self.consistency_min_kept.get(
            category or "", self.consistency_min_kept[SENIOR_CATEGORY]
        )


_EQUAL = _frozen({"peak": 1 / 3, "consistency": 1 / 3, "form": 1 / 3})

#: The model in force until 2026-09-29. Kept so the revision can be reverted.
V1 = RatingModel(
    key="v1",
    peak_n=_frozen({U18: 4, U21: 4, SENIOR_CATEGORY: 4}),
    form_n=_frozen({U18: 4, U21: 4, SENIOR_CATEGORY: 4}),
    form_window_days=None,
    form_selects="latest",
    trim_fraction=0.0,
    consistency_min_kept=_frozen({U18: 1, U21: 1, SENIOR_CATEGORY: 1}),
    tail=TAIL_TO_ZERO,
    zero_below_bottom=None,
    weights=_EQUAL,
)

#: The model the operator approved on 2026-09-29. See the design spec.
V2 = RatingModel(
    key="v2",
    peak_n=_frozen({U18: 4, U21: 6, SENIOR_CATEGORY: 8}),
    form_n=_frozen({U18: 3, U21: 4, SENIOR_CATEGORY: 4}),
    form_window_days=365,
    form_selects="best",
    trim_fraction=0.10,
    consistency_min_kept=_frozen({U18: 3, U21: 4, SENIOR_CATEGORY: 4}),
    tail=TAIL_FLOOR_BELOW,
    zero_below_bottom=50,
    weights=_frozen({"peak": 0.35, "consistency": 0.25, "form": 0.40}),
)

MODELS: dict[str, RatingModel] = {V1.key: V1, V2.key: V2}


def current_model() -> RatingModel:
    """The model the configuration selects, ``V2`` unless told otherwise."""
    from config import Settings

    key = Settings.from_env().rating.model_key
    try:
        return MODELS[key]
    except KeyError:
        raise ValueError(f"Unknown rating model {key!r}; expected one of {sorted(MODELS)}") from None
```

`TAIL_FLOOR_BELOW` does not exist yet. Add it beside the other tail names so `V2` can be constructed — Task 4 gives it behaviour:

```python
TAIL_FLOOR_BELOW = "floor-below"
TAIL_MODELS = (TAIL_TO_ZERO, TAIL_EXTEND, TAIL_FLOOR_BELOW)
```

Add `RatingModel`, `V1`, `V2`, `MODELS`, `current_model` and `TAIL_FLOOR_BELOW` to `__all__`.

> **Import cycle warning:** `analysis/categories.py` must not import from `analysis/scoring.py`. Check with `grep -n "import" analysis/categories.py` before adding the import in the other direction. It currently imports only from the standard library, so this is safe.

- [ ] **Step 4: Add the setting to `config.py`**

Beside `BehaviourConfig`:

```python
@dataclass(frozen=True, slots=True)
class RatingConfig:
    """Which rating model the analysis uses.

    ``v2`` is the model approved on 2026-09-29; ``v1`` is the one before it,
    kept so the revision can be reverted without a code change. See
    `analysis.scoring.MODELS`.
    """

    model_key: str = "v2"
```

Add `rating: RatingConfig = field(default_factory=RatingConfig)` to `Settings`, and in `Settings.from_env` read the override:

```python
        rating = RatingConfig(model_key=_env_str("RATING_MODEL", base.rating.model_key))
```

then pass `rating=rating` into the returned `cls(...)`.

- [ ] **Step 5: Run the tests**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestRatingModel -v`

Expected: all PASS.

- [ ] **Step 6: Run the whole suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS. `compute_metrics` has not been touched, so the golden test still holds.

- [ ] **Step 7: Commit**

```bash
git add analysis/scoring.py config.py tests/test_analysis.py
git commit -m "Every tunable number of the rating moves onto one object

Two models: v1 is the behaviour in force until today, v2 the revision the
operator approved. One setting picks between them, so reverting is a
line rather than a rewrite, and the two can be run side by side.

Nothing reads v2 yet - this commit only defines it.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 4: The zero floor

**Files:**
- Modify: `analysis/scoring.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: `RatingModel`, `TAIL_FLOOR_BELOW` from Task 3.
- Produces: `BenchmarkRow` gains `zero_below: float | None = None`; `BenchmarkRow.from_mapping(label, points_to_score, tail=..., zero_below=None)`; `load_benchmark_rows(rows, *, tail=..., zero_below=None)`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_analysis.py`. `ANCHORS` has its 50-point anchor at 671.0, so the floor sits at 621.0:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestZeroFloor -v`

Expected: FAIL with `TypeError: from_mapping() got an unexpected keyword argument 'zero_below'`.

- [ ] **Step 3: Add the field and the branch**

In `BenchmarkRow`, add after `tail`:

```python
    #: Points of score below the lowest anchor at which points reach zero. Only
    #: meaningful when *tail* is ``floor-below``.
    zero_below: float | None = None
```

and give `from_mapping` the matching keyword:

```python
    @classmethod
    def from_mapping(
        cls,
        label: str,
        points_to_score: dict[float, float],
        tail: str = TAIL_TO_ZERO,
        zero_below: float | None = None,
    ) -> "BenchmarkRow":
```

returning `cls(label, anchors, tail, zero_below)`.

In `score_to_points`, inside the `if score < bottom_score:` branch, before the `TAIL_EXTEND` check:

```python
        if row.tail == TAIL_FLOOR_BELOW and row.zero_below:
            floor = bottom_score - row.zero_below
            # A floor at or below zero cannot describe a span, which only a
            # malformed anchor row produces; the straight line to the origin
            # still ranks the field, so fall back to it rather than raising.
            if floor > 0:
                if score <= floor:
                    return 0.0
                return bottom_points * (score - floor) / (bottom_score - floor)
```

- [ ] **Step 4: Thread `zero_below` through the loader**

```python
def load_benchmark_rows(
    rows: Iterable[dict], *, tail: str = TAIL_TO_ZERO, zero_below: float | None = None
) -> dict[str, BenchmarkRow]:
```

and pass it to `BenchmarkRow.from_mapping(f"{label} {code}", anchors, tail, zero_below)`.

- [ ] **Step 5: Make the loader take its tail from the model**

Without this the floor is defined and never reached: four call sites pass a tail
explicitly, three of them hard-coding `TAIL_TO_ZERO`. Change the signature so
the selected model supplies both values by default:

```python
def load_benchmark_rows(
    rows: Iterable[dict],
    *,
    tail: str | None = None,
    zero_below: float | None = None,
    model: RatingModel | None = None,
) -> dict[str, BenchmarkRow]:
    """Read the benchmark workbook into one :class:`BenchmarkRow` per category.

    *tail* and *zero_below* default to the selected model's, so a caller that
    does not care about the shape of the curve below the lowest anchor gets the
    configured one rather than a hard-coded default that silently outlives the
    model it belonged to.
    """
    model = model or current_model()
    tail = tail if tail is not None else model.tail
    zero_below = zero_below if zero_below is not None else model.zero_below_bottom
```

Then fix the call sites:

- `webapp_publisher/rating.py:37` — drop `tail=TAIL_TO_ZERO` and the now-unused
  `TAIL_TO_ZERO` import, leaving `load_benchmark_rows(read_sheet(sources["benchmarks"]))`.
- `rita_reporter/runner.py:214` — already passes no tail; nothing to do.
- `build_performance_analysis.py:149` — the `--tail-model` CLI flag must stop
  defaulting to `TAIL_TO_ZERO`. Change its default to `None` and pass it
  through: `load_benchmark_rows(read_sheet(sources["benchmarks"]), tail=args.tail_model)`
  now means "the model's tail unless the operator overrode it". Update the
  flag's help text to say so, and add `TAIL_FLOOR_BELOW` to its choices — it
  reads `TAIL_MODELS`, so this follows automatically; confirm with
  `grep -n "tail.model\|TAIL_MODELS" build_performance_analysis.py`.
- `build_competition_report.py:256` — same change as
  `build_performance_analysis.py`; check its flag with
  `grep -n -A4 "tail" build_competition_report.py`.

- [ ] **Step 6: Prove the floor actually reaches an athlete**

Add to `tests/test_analysis.py`:

```python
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
```

- [ ] **Step 7: Run the tests**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py -v`

Expected: all PASS. The existing `to-zero` and `extend` tests must be untouched —
they construct their rows explicitly, so the new default does not reach them.

- [ ] **Step 8: Run the whole suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS **except** the v1 golden test, which now fails — v2 is the
default and the floor has taken effect. Confirm it still holds under v1:

Run: `DOCEX_RATING_MODEL=v1 PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_rating_golden.py -v`

Expected: PASS. Then pin the golden test to v1 exactly as Task 5's Step 7
describes, bringing that step forward to here:

```python
@pytest.mark.slow
def test_v1_reproduces_the_recorded_ratings(monkeypatch):
    monkeypatch.setenv("DOCEX_RATING_MODEL", "v1")
    from scripts.capture_rating_golden import capture

    assert capture() == _load()
```

Re-run the suite; expected: all PASS.

- [ ] **Step 9: Revise the module docstring**

The `Below the 50 anchor` section of `analysis/scoring.py`'s docstring describes two models. Add the third and say which is now the default:

```
``floor-below`` (default since 2026-09-29)
    points reach zero 50 points of score below the 50 anchor, and rise in a
    straight line from there to the anchor. Chosen by the operator over
    ``to-zero``: a score fifty below a world top-32 round is not a rating of
    thirty-something, it is nothing. On the current data this puts 19% of
    athletes on exactly zero and leaves 50% spread across the 0-50 band, so
    the sub-benchmark field stays ranked where it is meaningful to rank it.
```

- [ ] **Step 10: Commit**

```bash
git add -A
git commit -m "Points reach zero fifty below the world #32 score

A third tail model, and v2's default. A score fifty below a top-32 round
is not worth thirty-something points; it is worth nothing. Nineteen per
cent of the field lands on zero and half of it still spreads across the
0-50 band, so the ranking survives where ranking means something.

The loader now takes the shape of that curve from the selected model
rather than a hard-coded default, because three callers were pinning
to-zero and would have gone on ignoring the floor entirely.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 5: Peak takes its N from the age category

This task changes `compute_metrics`'s signature. Both callers are updated here so nothing is left broken.

**Files:**
- Modify: `analysis/scoring.py`, `analysis/pipeline.py`, `reporting/metrics.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: `RatingModel` from Task 3.
- Produces:

```python
def compute_metrics(
    scores_newest_first: Sequence[float],
    row: BenchmarkRow | None = None,
    *,
    days_newest_first: Sequence[date] | None = None,
    category: str | None = None,
    today: date | None = None,
    model: RatingModel | None = None,
) -> PerformanceMetrics
```

`days_newest_first`, when given, must be the same length as `scores_newest_first` and in the same order. `model` defaults to `current_model()`.

- [ ] **Step 1: Write the failing tests**

```python
class TestPeakN:
    """How many of an archer's best scores Peak averages depends on their category."""

    #: Ten distinct scores, newest first, so a best-N is unambiguous.
    TEN = [600.0, 610.0, 620.0, 630.0, 640.0, 650.0, 660.0, 670.0, 680.0, 690.0]

    def _peak(self, category):
        from analysis.scoring import V2, compute_metrics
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
        from analysis.scoring import V2, compute_metrics
        metrics = compute_metrics([660.0, 640.0], None, category=SENIOR_CATEGORY, model=V2)
        assert metrics.peak == pytest.approx(650.0)

    def test_v1_still_takes_the_best_four_for_everyone(self):
        from analysis.scoring import V1, compute_metrics
        for category in (U18, U21, SENIOR_CATEGORY):
            assert compute_metrics(self.TEN, None, category=category, model=V1).peak == (
                pytest.approx(sum([690, 680, 670, 660]) / 4)
            )
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestPeakN -v`

Expected: FAIL with `TypeError: compute_metrics() got an unexpected keyword argument 'category'`.

- [ ] **Step 3: Change the signature and the peak arithmetic**

```python
def compute_metrics(
    scores_newest_first: Sequence[float],
    row: BenchmarkRow | None = None,
    *,
    days_newest_first: Sequence[date] | None = None,
    category: str | None = None,
    today: date | None = None,
    model: RatingModel | None = None,
) -> PerformanceMetrics:
    """Metrics for one athlete, given their scores ordered newest competition first.

    *row* may be ``None`` when no benchmark category could be determined; the
    scores are still reported and only the points are left blank.

    *days_newest_first* carries each score's competition day, in the same order,
    and is what Form's window is measured against. Without it Form falls back to
    a count, as it did before v2.

    *category* is the athlete's own age category, which decides how many scores
    each measure takes. An athlete without one is treated as a senior.
    """
    model = model or current_model()
    if not scores_newest_first:
        return PerformanceMetrics(None, None, None, None, None, None, 0)

    peak_n = model.peak_for(category)
    peak = fmean(sorted(scores_newest_first, reverse=True)[:peak_n])
    consistency = fmean(scores_newest_first)
    form = fmean(list(scores_newest_first)[: model.form_for(category)])
    ...
```

Leave `consistency` and `form` alone for now; Tasks 6 and 7 replace them. Delete the module-level `BEST_N` and `LATEST_N` and fix the one import of them in `webapp_publisher/documents/method.py` by reading the model instead — Task 11 finishes that page, so here just make it import and run:

```python
from analysis.scoring import RECENT_YEARS, current_model
...
    model = current_model()
    "best_n": model.peak_for(SENIOR_CATEGORY), "latest_n": model.form_for(SENIOR_CATEGORY),
```

- [ ] **Step 4: Pass the category from both callers**

In `analysis/pipeline.py`, `_metrics_for` gains the arguments and `_build_athlete` passes them:

```python
def _metrics_for(
    ordered: Sequence[AthleteScore],
    rows: dict[str, BenchmarkRow] | None,
    *,
    category: str | None,
    today: date,
) -> PerformanceMetrics:
    """Metrics using each measure's own benchmark row.

    Peak, Consistency and Form each have their own anchors in the benchmark
    table, so each is converted against its own row rather than a shared one.
    """
    values = [s.score for s in ordered]
    days = [s.competition.day for s in ordered]
    base = compute_metrics(values, None, days_newest_first=days, category=category, today=today)
    if not rows:
        return base

    return PerformanceMetrics(
        peak=base.peak,
        consistency=base.consistency,
        form=base.form,
        peak_points=score_to_points(base.peak, rows["P"]) if "P" in rows else None,
        consistency_points=score_to_points(base.consistency, rows["A"]) if "A" in rows else None,
        form_points=score_to_points(base.form, rows["F"]) if "F" in rows else None,
        competition_count=base.competition_count,
    )
```

and at the call site in `_build_athlete`:

```python
        metrics = _metrics_for(ordered, row, category=category, today=self._today)
```

Note this uses the athlete's **own** `category`, not `bench_category`. That is the point of the task: a U-18 archer shooting 70m is benchmarked as U-21 but takes peak N = 4.

In `reporting/metrics.py`, `_metrics` takes the same two arguments and `analyse_entry` passes them:

```python
def _metrics(
    scores_newest_first: Sequence[float],
    rows: dict[str, BenchmarkRow],
    *,
    days_newest_first: Sequence[date],
    category: str | None,
    today: date,
) -> PerformanceMetrics:
```

with the body mirroring `analysis.pipeline._metrics_for`, and:

```python
    analysis.metrics = _metrics(
        scores_newest_first,
        rows,
        days_newest_first=[s.competition.day for s in ordered],
        category=category,
        today=today,
    )
```

- [ ] **Step 5: Add the discriminating pipeline test**

```python
def test_peak_n_follows_the_athletes_own_category_not_the_benchmark_row():
    """A U-18 archer at 70m is benchmarked as U-21 but still takes the best four."""
    from analysis.scoring import V2, compute_metrics
    ten = TestPeakN.TEN
    # benchmark_category would say U-21 here; the measure must not.
    assert compute_metrics(ten, None, category=U18, model=V2).peak == pytest.approx(
        sum([690, 680, 670, 660]) / 4
    )
```

- [ ] **Step 6: Run the suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS, `TestPeakN` included. The golden test was pinned to v1 in Task 4, and `V1.peak_for` returns 4 for every category, so it still holds exactly. If it fails, the v1 path has drifted — fix that before going on, because it is the only proof the revert works.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "Peak averages more of an archer's best the older they are

Eight for a senior, six at U-21, four at U-18 - a senior has more rounds
behind them, so a ceiling drawn from four of them is noise. The count
follows the archer's own category, not the benchmark row they are scored
against, so a U-18 shooting 70m still takes four.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 6: Consistency becomes a trimmed mean that can be absent

**Files:**
- Modify: `analysis/scoring.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: `compute_metrics`'s signature from Task 5.
- Produces: `PerformanceMetrics.consistency` may be `None`; `consistency_points` is then `None` too.

- [ ] **Step 1: Write the failing tests**

```python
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
        ten = [600.0 + 10 * i for i in range(10)]        # 600..690
        assert self._consistency(ten) == pytest.approx(sum(ten[1:-1]) / 8)

    def test_twenty_scores_lose_two_from_each_end(self):
        twenty = [600.0 + i for i in range(20)]
        assert self._consistency(twenty) == pytest.approx(sum(sorted(twenty)[2:-2]) / 16)

    def test_the_trim_takes_the_extremes_not_the_ends_of_the_list(self):
        # Newest-first order puts the highest score first; the trim must still
        # remove it as an extreme, not keep it as "recent".
        scores = [700.0, 640.0, 641.0, 642.0, 643.0, 644.0, 645.0, 646.0, 647.0, 500.0]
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestConsistency -v`

Expected: several FAIL — `test_ten_scores_lose_one_from_each_end` with an assertion error, `test_a_senior_with_three_scores_has_none` with `assert 650.0 is None`.

- [ ] **Step 3: Implement the trimmed mean**

Add to `analysis/scoring.py`:

```python
def _trimmed(
    scores: Sequence[float], model: RatingModel, category: str | None
) -> float | None:
    """The mean of *scores* with the extremes removed, or ``None`` if too few remain.

    The trim is a fraction of the sample taken from each end of the *sorted*
    scores, so it removes an archer's best and worst rounds rather than their
    newest and oldest. Below the category's minimum the measure is reported
    absent rather than computed from a handful of rounds: a "consistency" drawn
    from three results describes nothing, and a number that describes nothing is
    worse than a blank in a document used for selection.
    """
    n = len(scores)
    cut = int(n * model.trim_fraction)
    kept = sorted(scores)[cut : n - cut] if cut else sorted(scores)
    if len(kept) < model.min_kept_for(category):
        return None
    return fmean(kept)
```

In `compute_metrics`, replace `consistency = fmean(scores_newest_first)` with:

```python
    consistency = _trimmed(scores_newest_first, model, category)
```

and guard the points conversion, which already handles `None` via `score_to_points`'s first line — confirm it does, and leave it.

- [ ] **Step 4: Run the tests**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestConsistency -v`

Expected: all PASS.

- [ ] **Step 5: Run the suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS, including the v1 golden test. `V1.min_kept_for` is 1 and `V1.trim_fraction` is 0.0, so v1's consistency is still the plain mean of everything.

- [ ] **Step 6: Commit**

```bash
git add analysis/scoring.py tests/test_analysis.py
git commit -m "Consistency is a trimmed mean, or nothing at all

A tenth off each end of the sorted scores, so an archer's best and worst
rounds stop deciding how consistent they look. Below four surviving
rounds - three at U-18 - the measure is absent rather than computed: a
consistency drawn from three results describes nothing, and in a document
used for selection a blank is safer than a number that means nothing.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 7: Form is the best of a rolling twelve months

**Files:**
- Modify: `analysis/scoring.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: `days_newest_first` and `today` from Task 5's signature.
- Produces: `PerformanceMetrics.form` may be `None` when the window holds no score.

- [ ] **Step 1: Write the failing tests**

```python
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
        # The 700 is out of the window, so it must not become the form score.
        scores = [640.0, 650.0, 700.0]
        days = [
            self.TODAY - timedelta(days=10),
            self.TODAY - timedelta(days=20),
            self.TODAY - timedelta(days=500),
        ]
        assert self._form(scores, days) == pytest.approx(645.0)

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
```

Add `from datetime import date, timedelta` to the test file's imports if `timedelta` is not already there.

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestForm -v`

Expected: FAIL — `test_a_score_366_days_old_does_not` returns 650.0, and `test_the_best_four_are_taken_not_the_latest_four` returns the latest four.

- [ ] **Step 3: Implement the window and the selection**

Add to `analysis/scoring.py`:

```python
def _form_scores(
    scores_newest_first: Sequence[float],
    days_newest_first: Sequence[date] | None,
    model: RatingModel,
    today: date | None,
) -> list[float]:
    """The scores Form is allowed to see.

    v2 caps Form at a rolling window, so the measure answers "how good are they
    now" without a coach having to ask how old the numbers are. The window needs
    both the competition days and a run date; given neither, the measure falls
    back to a count, which is what it was before v2 and what v1 still asks for.
    """
    if model.form_window_days is None or days_newest_first is None or today is None:
        return list(scores_newest_first)
    cutoff = today - timedelta(days=model.form_window_days)
    return [s for s, day in zip(scores_newest_first, days_newest_first) if day >= cutoff]
```

and in `compute_metrics` replace the form line:

```python
    window = _form_scores(scores_newest_first, days_newest_first, model, today)
    form_n = model.form_for(category)
    if not window:
        form = None
    elif model.form_selects == "best":
        form = fmean(sorted(window, reverse=True)[:form_n])
    else:
        form = fmean(window[:form_n])
```

Add `from datetime import date, timedelta` to the module imports.

- [ ] **Step 4: Run the tests**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestForm -v`

Expected: all PASS.

- [ ] **Step 5: Run the suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add analysis/scoring.py tests/test_analysis.py
git commit -m "Form is the best few rounds of the last twelve months

Two changes at once, because either alone would mislead: the window makes
Form answer "how good are they now" without a reader having to ask how old
the numbers are, and taking the best rather than the latest stops one bad
day at a windy venue reading as a decline. Nothing in the window means no
Form, not a Form built from older rounds.

The window moves with the run date, so the daily publish keeps it current.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 8: Final Points becomes a weighted, renormalised blend

**Files:**
- Modify: `analysis/scoring.py`, `analysis/pipeline.py`, `reporting/metrics.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: the three measures from Tasks 5–7.
- Produces: `PerformanceMetrics` gains a trailing field `model: RatingModel | None = None` and a `coverage: float` property returning the share of weight that could be computed, 0 to 1. `final_points` becomes the weighted mean.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestFinalPoints -v`

Expected: FAIL with `TypeError: PerformanceMetrics.__init__() got an unexpected keyword argument 'model'`.

- [ ] **Step 3: Implement**

```python
@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    """One athlete's three scores and the points they earn."""

    peak: float | None
    consistency: float | None
    form: float | None
    peak_points: float | None
    consistency_points: float | None
    form_points: float | None
    competition_count: int
    #: The model these were computed under. ``None`` means the selected one.
    model: RatingModel | None = None

    def _present(self) -> list[tuple[str, float]]:
        pairs = (
            ("peak", self.peak_points),
            ("consistency", self.consistency_points),
            ("form", self.form_points),
        )
        return [(name, value) for name, value in pairs if value is not None]

    @property
    def coverage(self) -> float:
        """Share of the model's weight that could actually be computed, 0-1."""
        weights = (self.model or current_model()).weights
        return sum(weights[name] for name, _ in self._present())

    @property
    def final_points(self) -> float | None:
        """The weighted blend of the measures that exist.

        Missing measures are renormalised, never defaulted. Substituting a
        neutral value for an absent Consistency would rate an archer with four
        rounds as averagely reliable, which is an opinion the data does not
        support - and on this corpus it would be an opinion held about three
        archers in five.
        """
        present = self._present()
        if not present:
            return None
        weights = (self.model or current_model()).weights
        total = sum(weights[name] for name, _ in present)
        return sum(value * weights[name] for name, value in present) / total
```

In `compute_metrics`, pass `model=model` when constructing the returned `PerformanceMetrics`, and do the same in `analysis/pipeline.py::_metrics_for` and `reporting/metrics.py::_metrics`, which both rebuild the object:

```python
        competition_count=base.competition_count,
        model=base.model,
    )
```

- [ ] **Step 4: Update the two obsolete tests**

`test_final_points_is_the_equal_weight_mean` in `tests/test_analysis.py` asserts the old rule. Replace it:

```python
def test_final_points_is_the_weighted_blend():
    from analysis.scoring import V2
    metrics = compute_metrics([680.0], _row_map(), category=SENIOR_CATEGORY, model=V2)
    # One score: Consistency is absent below four, so Peak and Form carry it.
    assert metrics.consistency_points is None
    assert metrics.final_points == pytest.approx(
        (metrics.peak_points * 0.35 + metrics.form_points * 0.40) / 0.75
    )
```

- [ ] **Step 5: Run the suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS, v1 golden included.

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "Final Points is a weighted blend, renormalised over what exists

Form 40, Peak 35, Consistency 25: Form is the only measure tied to the
last twelve months so it carries the recency, and Consistency carries
least because it is absent for most of the roster. Where a measure is
missing the remaining weights are rescaled rather than a neutral value
invented, and the share of the model actually used travels with the
number.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 9: The calendar-year age rule

**Files:**
- Modify: `analysis/categories.py`, `analysis/pipeline.py`, `reporting/metrics.py`, `webapp_publisher/documents/archer.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `age_category(dob: date | None, today: date, fallback_level: str | None = None) -> str | None`. The old `(age, fallback_level)` signature is gone; all three callers are updated here.

- [ ] **Step 1: Write the failing tests**

Replace the existing `age_category` assertions (around line 392 of `tests/test_analysis.py`) with:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::TestAgeCategory tests/test_analysis.py::TestAgeCategoryWithoutADateOfBirth -v`

Expected: FAIL — `age_category` still takes an age, so `age_category(date(2005, 11, 15), ...)` compares a date with an int and raises `TypeError`.

- [ ] **Step 3: Rewrite `age_category`**

In `analysis/categories.py`:

```python
#: Age category implied by each competition level, used only when an athlete has
#: no date of birth on file. These are **ceilings, not equalities**: an archer
#: may enter any event at or above their own level, so a Sub Junior entry proves
#: the archer is U-18 while a Senior entry proves nothing at all. Reading a
#: Senior entry as "21 or above" is how a sixteen-year-old ends up measured
#: against senior world anchors.
LEVEL_TO_CATEGORY: Final[dict[str, str]] = {
    "Sub Junior": U18,
    "Junior": U21,
}


def age_category(
    dob: date | None, today: date, fallback_level: str | None = None
) -> str | None:
    """The athlete's own age category, by World Archery's calendar-year rule.

    An archer may shoot U-18 "up to and in the year of their 17th birthday" and
    U-21 "up to and in the year of their 20th" (Book 2, article 4.2), so the
    category is fixed for a whole calendar year and changes on 1 January rather
    than on a birthday. An archer born in November 2005 is therefore a senior
    from 1 January 2026, four months before turning 21.

    The *age* reported elsewhere is unaffected: it stays the true completed age,
    so a card reading "age 20, Senior" is correct rather than inconsistent.

    Where no date of birth is on file the level the athlete entered stands in,
    but only as a ceiling - see :data:`LEVEL_TO_CATEGORY`.
    """
    if dob is None:
        return LEVEL_TO_CATEGORY.get(fallback_level or "")
    reached = today.year - dob.year
    if reached <= 17:
        return U18
    if reached <= 20:
        return U21
    return SENIOR_CATEGORY
```

- [ ] **Step 4: Update the three callers**

`analysis/pipeline.py` around line 226:

```python
        category = age_category(dob, self._today, level_fallback)
        if dob is None and category is not None:
            notes.append(f"no date of birth; category inferred from {level_fallback} entries")
        elif dob is None:
            notes.append(
                f"no date of birth, and a {level_fallback or 'Senior'} entry places no "
                "ceiling on age; no category and so no rating"
            )
```

`reporting/metrics.py` around line 377:

```python
    category = age_category(member.profile.dob, today, entry.level)
```

`webapp_publisher/documents/archer.py` around line 124:

```python
        "age_category": AGE_LABELS.get(age_category(person.date_of_birth, today) or ""),
```

Both attribute names are verified: `PlayerProfile.dob` is defined at `analysis/profiles.py:56` and reached through `member.profile`, and `person.date_of_birth` is already used at `webapp_publisher/documents/archer.py:115`.

- [ ] **Step 5: Run the suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS **except** the v1 golden test, which now fails: the age rule is not model-versioned, so it changes under v1 too. This is deliberate and agreed — the rule is a correction, not a preference. Re-capture the baseline under v1 so it records the corrected categories:

Run: `DOCEX_RATING_MODEL=v1 PYTHONIOENCODING=utf-8 PYTHONPATH=. python scripts/capture_rating_golden.py`

then re-run the suite and expect all PASS. Record in the commit how many rows changed:

Run: `git diff --stat tests/golden/rating_v1.json`

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "An archer's category follows the calendar year, not their birthday

World Archery Book 2 article 4.2: U-18 up to and in the year of the 17th
birthday, U-21 to the year of the 20th. So the category is fixed for a
year and changes on 1 January - an archer born in November 2005 has been
a senior since 1 January 2026. The age on the card is untouched, so "age
20, Senior" is correct rather than a contradiction, and the Method page
says why.

Without a date of birth the level entered is now read as a ceiling rather
than an equality, because playing up is legal: a Sub Junior entry proves
the archer is U-18, a Senior entry proves nothing, and an archer it proves
nothing about gets no rating instead of senior world anchors.

The baseline is re-recorded: this is a correction, so it applies under v1
too.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 10: The workbook and its validator

**Files:**
- Modify: `analysis/workbook.py`, `validate_performance.py`
- Test: `tests/test_analysis.py`

**Interfaces:**
- Consumes: `PerformanceMetrics` from Task 8.
- Produces: workbook columns as listed in Task 2's Interfaces; a blank cell wherever a measure is `None`.

- [ ] **Step 1: Write the failing test**

```python
def test_an_absent_consistency_is_written_blank_not_zero(tmp_path):
    """A blank says "not measured"; a zero says "measured, and terrible"."""
    from openpyxl import load_workbook
    from analysis.scoring import V2, PerformanceMetrics, compute_metrics
    from analysis.workbook import PLAYER_COLUMNS, write_workbook
    from analysis.pipeline import AthleteRow, WorkbookData
    from analysis.categories import DISTANCE_GROUPS

    metrics = compute_metrics([660.0, 650.0], None, category=SENIOR_CATEGORY, model=V2)
    assert metrics.consistency is None, "two scores is below the minimum"

    row = AthleteRow(
        aai_id="AAI-1", name="A", profile=None, dob=None, age=None,
        category=SENIOR_CATEGORY, gender="Male", state="", event="Recurve",
        metrics=metrics, benchmark_label=None, scores_by_competition={},
    )
    path = tmp_path / "out.xlsx"
    write_workbook(WorkbookData(DISTANCE_GROUPS[0], [], [row]), path)

    sheet = load_workbook(path).worksheets[0]
    headers = [c.value for c in sheet[1]]
    consistency = sheet.cell(row=2, column=headers.index("Consistency Score") + 1)
    assert consistency.value is None
    assert "Peak Points" in headers and "Consistency Points" in headers
```

`write_workbook(data, path, dropped=(), conflicts=(), run_notes=())` — the two-argument call above is correct.

- [ ] **Step 2: Run it to verify it fails**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_analysis.py::test_an_absent_consistency_is_written_blank_not_zero -v`

Expected: FAIL with `ValueError: 'Consistency Score' is not in list` if Task 2's rename missed the workbook, otherwise PASS — in which case confirm `_round` returns `None` for `None` (it does) and move to Step 4.

- [ ] **Step 3: Fix the columns**

In `analysis/workbook.py`:

```python
PLAYER_COLUMNS: tuple[str, ...] = (
    "PlayerName",
    "AAI ID",
    "DOB",
    "Age",
    "Category",
    "Gender",
    "State/Unit",
    "Event",
    "Compcount",
    "Final Points",
    "Peak Points",
    "Form Points",
    "Consistency Points",
    "Consistency Score",
    "Peak Score",
    "Form Score",
)
```

and `_player_values` reads `metrics.peak_points`, `metrics.form_points`, `metrics.consistency_points`, `metrics.consistency`, `metrics.peak`, `metrics.form` in that order.

- [ ] **Step 4: Update the validator**

`validate_performance.py` checks the workbook it is given. Update its column names to match, and relax any check that requires a value in every metric cell — a blank Consistency is now valid. Find them with:

Run: `grep -n "Potential\|Average\|Points" validate_performance.py`

- [ ] **Step 5: Run the suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS.

- [ ] **Step 6: Build the workbooks for real and look at one**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python build_performance_analysis.py`

then open `Results/70m Performance Analysis.xlsx` and confirm: the four new column names, blank Consistency cells for archers with fewer than four rounds, and Final Points still populated for those archers.

- [ ] **Step 7: Commit**

```bash
git add analysis/workbook.py validate_performance.py tests/test_analysis.py
git commit -m "The workbook carries Peak and Consistency, and leaves a blank a blank

An archer with too few rounds gets an empty Consistency cell, not a zero:
a zero in a column of scores reads as a terrible round rather than as an
absent measure, and the validator no longer insists every cell is filled.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 11: The published documents

**Files:**
- Modify: `webapp_publisher/rating.py`, `webapp_publisher/documents/cards.py`, `webapp_publisher/documents/method.py`
- Test: `tests/test_webapp_rating.py`, `tests/test_webapp_cards.py`

**Interfaces:**
- Consumes: `PerformanceMetrics.coverage` from Task 8, `current_model()` from Task 3.
- Produces: the rating document gains `"coverage": float`; `constants()` gains `peak_n`, `form_n`, `form_window_days`, `trim_pct`, `min_kept`, `zero_below`, `weights`, each keyed by category where the model is.

- [ ] **Step 1: Write the failing tests**

In `tests/test_webapp_rating.py`:

```python
def test_a_rating_without_consistency_covers_three_quarters_of_the_model():
    from analysis.scoring import V2, compute_metrics

    metrics = compute_metrics([660.0, 650.0], None, category="21 or above", model=V2)
    assert metrics.consistency is None, "two rounds is below the senior minimum"
    assert metrics.coverage == pytest.approx(0.75)


def test_an_absent_consistency_is_published_as_null():
    from analysis.scoring import V2, compute_metrics
    metrics = compute_metrics([660.0, 650.0], None, category="21 or above", model=V2)
    published = {"score": metrics.consistency, "points": metrics.consistency_points}
    assert published == {"score": None, "points": None}
```

- [ ] **Step 2: Run them**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_webapp_rating.py -v`

Expected: PASS for the second, PASS for the first once Task 8 landed. If either fails, the earlier task is incomplete — go back.

- [ ] **Step 3: Publish the coverage**

In `webapp_publisher/rating.py`:

```python
            out[(row.aai_id, key)] = {
                "final_points": _r(m.final_points),
                "peak": {"score": _r(m.peak), "points": _r(m.peak_points)},
                "consistency": {"score": _r(m.consistency), "points": _r(m.consistency_points)},
                "form": {"score": _r(m.form), "points": _r(m.form_points)},
                # Below 1 when a measure could not be computed, so the page can
                # say how much of the model the number actually rests on.
                "coverage": round(m.coverage, 2),
                "competitions": m.competition_count,
                "provisional": m.competition_count < MIN_COMPETITIONS_RANKED,
                "benchmark": row.benchmark_label,
            }
```

- [ ] **Step 4: Guard the card against a missing measure**

`_card` in `documents/cards.py` reads the three point values straight. They may now be `None`, which `fmtScore` already renders as a dash — no change needed there — but confirm nothing does arithmetic on them:

Run: `grep -n "potential\|average\|peak\|consistency" webapp_publisher/documents/cards.py`

Update the keys to `"peak"` and `"consistency"` if Task 2 missed them, and the docstring's "Potential, Average and Form points" to "Peak, Consistency and Form points".

- [ ] **Step 5: Publish the model's numbers to the Method page**

Replace the rating block of `constants()` in `documents/method.py`:

```python
from analysis.categories import SENIOR_CATEGORY, U18, U21
from analysis.scoring import RECENT_YEARS, current_model
...
def constants() -> dict:
    model = current_model()
    return {
        # the rating
        "rating_model": model.key,
        "peak_n": {"senior": model.peak_for(SENIOR_CATEGORY), "u21": model.peak_for(U21),
                   "u18": model.peak_for(U18)},
        "form_n": {"senior": model.form_for(SENIOR_CATEGORY), "u21": model.form_for(U21),
                   "u18": model.form_for(U18)},
        "form_window_days": model.form_window_days,
        "trim_pct": int(model.trim_fraction * 100),
        "min_kept": {"senior": model.min_kept_for(SENIOR_CATEGORY),
                     "u18": model.min_kept_for(U18)},
        "zero_below": model.zero_below_bottom,
        "weights": dict(model.weights),
        "rating_years": RECENT_YEARS,
        "min_competitions_ranked": MIN_COMPETITIONS_RANKED,
        ...
```

Remove `best_n` and `latest_n`; Task 12 stops the page reading them.

- [ ] **Step 6: Run the suite**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "The published rating says how much of the model it rests on

A rating built from Peak and Form alone now travels with the fact, so the
page can say so rather than presenting three-quarters of a model as if it
were all of it. The Method page reads every threshold from the model
object, so the explanation cannot drift from the computation.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 12: The site

**Files:**
- Modify: `webapp/src/types.ts`, `webapp/src/components/RatingBlock.tsx`, `webapp/src/pages/Method.tsx`
- Test: `webapp/tests/` — follow the existing pattern there

**Interfaces:**
- Consumes: the published `coverage` field and the `constants()` keys from Task 11.
- Produces: no new exports.

- [ ] **Step 1: Add coverage to the type**

```ts
export interface Rating {
  final_points: number | null;
  peak: RatingPart;
  consistency: RatingPart;
  form: RatingPart;
  /** Share of the model that could be computed, 0-1. Below 1 when a measure is absent. */
  coverage: number;
  competitions: number;
  provisional: boolean;
  benchmark: string | null;
}
```

- [ ] **Step 2: Show it in the rating block**

In `RatingBlock.tsx`, after the provisional note:

```tsx
      {rating.coverage < 1 && (
        <div className="note">
          Built from {Math.round(rating.coverage * 100)}% of the model: {
            [!rating.consistency.points && "no Consistency (too few rounds)",
             !rating.form.points && "no Form (nothing in 12 months)"].filter(Boolean).join(", ")
          }.
        </div>
      )}
```

- [ ] **Step 3: Rewrite the Method page's rating section**

Replace the three bullets and the paragraph after them (`Method.tsx` lines 68–80) with:

```tsx
            <p>
              The rating, Final Points, is BullsAi's own measure of how an archer's recent qualification scores compare
              with the scores that qualify at world events. It is not the AAI ranking. It is calculated from three
              measures, taken over the counted scores of the last {c.rating_years} years, national and international
              together:
            </p>
            <ul>
              <li>
                <b>Peak</b>: the mean of their best scores — {c.peak_n.senior} for a senior, {c.peak_n.u21} at
                under-21, {c.peak_n.u18} at under-18. A senior has more rounds behind them, so a ceiling drawn from
                only four of them would be noise.
              </li>
              <li>
                <b>Consistency</b>: the mean of their scores with the best and worst {c.trim_pct}% set aside, so one
                exceptional day and one disaster stop deciding how reliable they look. It needs {c.min_kept.senior}
                rounds to survive the trim ({c.min_kept.u18} at under-18); below that it is left blank rather than
                guessed at.
              </li>
              <li>
                <b>Form</b>: the mean of their best {c.form_n.senior} scores of the last 12 months
                ({c.form_n.u18} at under-18). Nothing in 12 months means no Form.
              </li>
            </ul>
            <p>
              Each measure is converted into <See id="points">benchmark points</See>, and Final Points is a weighted
              blend: Form {Math.round(c.weights.form * 100)}%, Peak {Math.round(c.weights.peak * 100)}%,
              Consistency {Math.round(c.weights.consistency * 100)}%. Form carries most because it is the only measure
              tied to the last year. Where a measure is missing the remaining weights are rescaled — the archer's
              rating says how much of the model it rests on — rather than a neutral value being invented for it.
            </p>
```

- [ ] **Step 4: Rewrite the points section's tail bullet**

Replace the "Below the 50 anchor" bullet (`Method.tsx` around line 94):

```tsx
              <li>
                Below the 50 anchor, points fall in a straight line and reach 0 at {c.zero_below} points of score
                below it. A round {c.zero_below} short of a world top-32 score is not a partial rating; it is none.
              </li>
```

- [ ] **Step 5: Add the age-category explanation**

In the same section, replace the paragraph beginning "The benchmark row matches the archer's age group":

```tsx
            <p>
              The benchmark row matches the archer's age group at that distance: under 18, under 21 or senior, as in
              "Recurve Men(U-21)". Age groups follow World Archery's rule, so an archer shoots under-21 up to and
              including the calendar year of their 20th birthday and moves up on 1 January, not on their birthday.
              An archer who turns 21 in November has therefore been a senior since that January — which is why a card
              can read "age 20" and "Senior" at once. Without a date of birth, the level they entered is read as a
              ceiling: a Sub Junior entry means under-18, while a Senior entry could be anyone, so those archers are
              not rated. If a distance has no row for their age group, the row it does have is used.
            </p>
```

- [ ] **Step 6: Typecheck, build and look at it**

Run: `cd webapp && npx tsc --noEmit && npm run build`

Expected: no errors.

Then start the preview and check the archer page of an archer with fewer than four rounds: the Consistency bar should be blank and the coverage note should read "Built from 75% of the model: no Consistency (too few rounds)".

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "The site shows Peak and Consistency, and says what it could not measure

A rating built from two measures rather than three now says so on the
card instead of passing for a whole one. How we measure explains the new
shapes, the floor fifty below world #32, and why an archer can be twenty
and a senior at the same time.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 13: Benchmark labels and the database comment

The benchmark *arithmetic* does not change. Only what the measures are called.

**Files:**
- Modify: `benchmarks/statistics.py`, `benchmarks/rules.py`
- Create: `db/migrations/0026_measure_names.sql`
- Test: `tests/test_benchmarks.py`

**Interfaces:**
- Consumes: nothing.
- Produces: nothing. `Benchmark.potential` / `.average` become `.peak` / `.consistency`; `value(measure)` still keys on `"P"`, `"A"`, `"F"`.

- [ ] **Step 1: Rename the dataclass fields**

In `benchmarks/statistics.py`, `Benchmark.potential` → `peak`, `Benchmark.average` → `consistency`, `MEASURES` names to `"Peak"` and `"Consistency"`, and `value()`:

```python
    def value(self, measure: str) -> float | None:
        return {"P": self.peak, "A": self.consistency, "F": self.form}[measure]
```

Update the module docstring to name the measures correctly **and** to record that their definitions deliberately did not follow the athletes':

```python
``Peak (P)``
    the mean of the best :data:`~benchmarks.rules.BEST_N` scores - what the
    position is worth when the field is at its strongest.
``Consistency (A)``
    the mean of every collected score.
``Form (F)``
    the mean of the most recent :data:`~benchmarks.rules.LATEST_N` scores by
    competition date - what the position is worth now.

**These definitions did not change when the athletes' did on 2026-09-29**, and
that is the operator's decision, not an oversight: a benchmark is the standard a
rank is worth, and it should not move because the other side of the comparison
was redefined. The cost is recorded in the design spec - the athletes' Form is
now the *best* of a window while this is still the *latest* of a sample, so Form
points run about six points of score high.
```

Update `benchmarks/rules.py`'s `BEST_N` / `LATEST_N` comment to say "Peak averages the best N" without renaming the constants — they are this module's own, not the athletes'.

- [ ] **Step 2: Update the benchmark tests**

`tests/test_benchmarks.py` has four references. Rename the attributes; the asserted values must not change.

- [ ] **Step 3: Run them**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_benchmarks.py -v`

Expected: all PASS.

- [ ] **Step 4: Write the migration**

Create `db/migrations/0026_measure_names.sql`:

```sql
-- 0026_measure_names.sql
--
-- Potential became Peak and Average became Consistency on 2026-09-29. The enum
-- values are a storage contract - the benchmark workbook's columns use the same
-- letters - so only the comment changes.

comment on type benchmark_measure is
    'P = Peak (the mean of an archer''s best rounds, how many depending on age '
    'category), A = Consistency (a trimmed mean of their rounds), F = Form (the '
    'best rounds of the last 12 months). A single competition score is converted '
    'on the A anchors, because those are the like-for-like comparison for one '
    'observation. The benchmark side still computes its own anchors as best-4, '
    'all and latest-4: the scale a world rank sets does not move because the '
    'archers'' side was redefined.';
```

- [ ] **Step 5: Apply it**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m database.migrate`

(`database/migrate.py` defines `main(argv)` with an `if __name__ == "__main__"` guard, so this is the entry point.)

Expected: `0026_measure_names` applied. Verify:

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -c "from database import fetch_one; print(fetch_one(\"select obj_description('benchmark_measure'::regtype) d\"))"`

Expected: the new text.

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "The benchmark calls its measures Peak and Consistency too

Names only. The anchors are still best-4, all and latest-4, and the
docstring now says that is a decision rather than an oversight, with what
it costs: the athletes' Form is the best of a window against an anchor
that is still the latest of a sample.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 14: Publish, and prove what moved

**Files:**
- Create: `scripts/compare_rating_models.py`
- Test: manual verification against the spec's §10

**Interfaces:**
- Consumes: everything above.
- Produces: a printed comparison; no importable API.

- [ ] **Step 1: Write the comparison script**

Create `scripts/compare_rating_models.py`:

```python
"""What v2 did to every archer's rating, against what the design predicted.

Reads the v1 baseline and recomputes under v2, then prints the five figures the
design spec commits to in section 10. A mismatch means either the
implementation or the spec is wrong - find out which before publishing.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

GOLDEN = Path("tests/golden/rating_v1.json")


def main() -> None:
    os.environ["DOCEX_RATING_MODEL"] = "v2"
    from scripts.capture_rating_golden import capture

    old = {(r["id"], r["cat"]): r for r in json.loads(GOLDEN.read_text(encoding="utf-8"))}
    new = capture()

    total = len(new)
    na_consistency = sum(1 for r in new if r["consistency"] is None)
    na_form = sum(1 for r in new if r["form"] is None)
    at_zero = sum(1 for r in new if 0 in (r["peak"], r["consistency"], r["form"]))
    rated = [r for r in new if r["consistency"] is not None and r["peak"] is not None]
    identical = sum(1 for r in rated if r["peak"] == r["consistency"])

    print(f"archer/category rows        {total}")
    print(f"Consistency NA              {na_consistency:>5}  {na_consistency/total:6.1%}   spec: 57.7%")
    print(f"Form NA                     {na_form:>5}  {na_form/total:6.1%}   spec: 23.4%")
    print(f"a measure at exactly 0      {at_zero:>5}  {at_zero/total:6.1%}   spec: 19%")
    print(f"Peak == Consistency         {identical:>5}  {identical/len(rated):6.1%} of rated   spec: 40%")

    moved = [
        (r["id"], r["cat"], old[(r["id"], r["cat"])]["final"], r["final"])
        for r in new
        if (r["id"], r["cat"]) in old and old[(r["id"], r["cat"])]["final"] != r["final"]
    ]
    print(f"\nratings that changed        {len(moved)}")
    rises = [n - o for _, _, o, n in moved if o is not None and n is not None]
    if rises:
        print(f"mean change                 {sum(rises)/len(rises):+.1f} points")
        print(f"largest rise                {max(rises):+.1f}")
        print(f"largest fall                {min(rises):+.1f}")
    print("\nten largest movers:")
    for i, c, o, n in sorted(
        moved, key=lambda m: -abs((m[3] or 0) - (m[2] or 0))
    )[:10]:
        print(f"   {i:<12} {c:<14} {o} -> {n}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run it**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python scripts/compare_rating_models.py`

Expected: the four percentages within about two points of the spec's figures. If any is far off, stop and find out why before publishing — the spec's numbers came from a probe of the same corpus, so a large gap means the implementation differs from what was designed.

- [ ] **Step 3: Run the whole suite one more time**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q`

Expected: all PASS.

- [ ] **Step 4: Rebuild everything**

```bash
PYTHONIOENCODING=utf-8 PYTHONPATH=. python build_performance_analysis.py
PYTHONIOENCODING=utf-8 PYTHONPATH=. python build_database.py
PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m webapp_publisher
```

Expected: each completes. The publisher's `guard` refuses a run whose archer count has collapsed — if it trips, read what it says rather than overriding it.

- [ ] **Step 5: Check the site by hand**

Start the preview. Check three archers: one with ten or more rounds (all three measures present, coverage absent from the card), one with two rounds (Consistency blank, coverage note at 75%), and one who has not shot in a year (Form blank). Check the Method page reads correctly and that its numbers match the model.

- [ ] **Step 6: Commit**

```bash
git add scripts/compare_rating_models.py
git commit -m "A script that says what v2 did to every rating

Prints the five figures the design commits to, so the claim that the
model behaves as designed is checkable rather than asserted, and lists
the largest movers for a human to sanity-check.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

- [ ] **Step 7: Report to the operator**

Give them the comparison script's output, the count of ratings that changed, and the ten largest movers. Flag explicitly that part of any upward shift is the fixed Form anchor described in the spec's §8, not improved shooting.
