# Cross-Benchmark View Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show one archer's Peak, Consistency, Form and Final Points against every benchmark yardstick valid at their distance, as a section on the archer page.

**Architecture:** The scores never change — only their conversion to points. So the whole feature is a second pass of the existing `score_to_points` over the same measures with different anchor rows, computed in the publisher where the rows and the pipeline output already live, and published as one extra field per archer category. Nothing recomputes the rating; nothing in TypeScript reimplements the points model.

**Tech Stack:** Python 3.12, pytest, psycopg 3, PostgreSQL 18; React 18 + TypeScript + Vite, vitest.

**Spec:** [docs/superpowers/specs/2026-10-05-cross-benchmark-view-design.md](../specs/2026-10-05-cross-benchmark-view-design.md)

## Global Constraints

- Work in this worktree only: `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`, branch `webapp`. The main checkout is shared with another session — never `cd` to it.
- Run Python as `PYTHONIOENCODING=utf-8 PYTHONPATH=. python ...` from the worktree root.
- Python suite: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q --ignore=tests/test_drive_sync.py`. It must also pass under `DOCEX_RATING_MODEL=v1`. Six failures in `test_archery_intel.py` / `test_national_hero.py` are pre-existing and environmental (missing `google`/`fastapi`) — not yours.
- Site gates, all of which work: `cd webapp && npx vitest run`, `npm run build`, `npx tsc --noEmit`.
- **A dev server runs on port 8888.** Never start, stop or restart it; Vite hot-reloads.
- **This view never changes a published rating, rank, card, leaderboard row or squad figure.** It is strictly additive.
- **The yardstick may change; the distance may not.** Eligible bands come from `analysis.categories.DISTANCE_GROUPS[...].supported_categories` — do not hard-code them.
- Same bow style and same gender. Only the age band varies.
- Never reimplement the points model. Use `analysis.scoring.score_to_points` and `analysis.scoring.current_model().weights`.
- Eight tests in this project have been found that could not fail. Mutation-check every test you write and report the evidence.
- Never use bare `git stash` — the stash stack is shared across worktrees.
- Each commit ends with `Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>`.

---

### Task 1: Load the benchmark rows once, and let callers pass them in

A pure refactor. `run_pipeline` loads the benchmark rows internally and discards them; Task 2 needs the same rows. Expose them without reading the workbook twice and without breaking existing callers.

**Files:**
- Modify: `webapp_publisher/rating.py`
- Test: `tests/test_webapp_rating.py`

**Interfaces:**
- Produces: `benchmark_rows() -> dict[str, BenchmarkRow]`, and `run_pipeline(today: date, *, rows: dict[str, BenchmarkRow] | None = None) -> PipelineOutput`. When `rows` is `None`, `run_pipeline` loads them itself, so `run_pipeline(today)` keeps working unchanged — `scripts/capture_rating_golden.py` calls it that way and must not be touched.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_webapp_rating.py`:

```python
def test_benchmark_rows_are_loadable_on_their_own_and_reusable_by_the_pipeline():
    """Task 2 needs the same anchor rows the rating used; reading the workbook
    twice would risk the two drifting if the file changed between reads."""
    from webapp_publisher.rating import benchmark_rows

    rows = benchmark_rows()
    assert rows, "no benchmark rows loaded"
    # Every label is "<Event> <Gender>(<band>)|<measure code>".
    assert all("|" in key for key in rows)
    assert {key.rsplit("|", 1)[1] for key in rows} == {"P", "A", "F"}


def test_run_pipeline_accepts_rows_and_gives_the_same_result_as_loading_them_itself():
    from datetime import date
    from webapp_publisher.rating import benchmark_rows, ratings_from_pipeline, run_pipeline

    today = date(2026, 10, 5)
    rows = benchmark_rows()
    assert ratings_from_pipeline(run_pipeline(today, rows=rows)) == \
           ratings_from_pipeline(run_pipeline(today))
```

- [ ] **Step 2: Run it to verify it fails**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_webapp_rating.py -q -k benchmark_rows`
Expected: FAIL with `ImportError: cannot import name 'benchmark_rows'`.

- [ ] **Step 3: Implement**

In `webapp_publisher/rating.py`, factor the source resolution and row loading out of `run_pipeline`:

```python
def benchmark_rows() -> dict[str, BenchmarkRow]:
    """The benchmark anchor rows, loaded the way the rating itself loads them.

    Exposed so a caller that also needs the rows - the cross-benchmark view -
    uses the very rows the rating was computed against, rather than a second
    read that could differ if the workbook changed underneath.
    """
    settings = Settings.from_env()
    results_dir = settings.paths.master_excel_path.parent
    wanted = tuple(s for s in SOURCE_SPECS if s.key == "benchmarks")
    sources = resolve_sources((results_dir, settings.paths.project_root), wanted)
    return load_benchmark_rows(read_sheet(sources["benchmarks"]))
```

Then change `run_pipeline`'s signature to `def run_pipeline(today: date, *, rows: dict[str, BenchmarkRow] | None = None) -> PipelineOutput:` and inside it use `benchmarks=rows if rows is not None else benchmark_rows()`. Leave everything else in that function alone.

Add `BenchmarkRow` to the imports from `analysis.scoring`.

- [ ] **Step 4: Run the tests**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q --ignore=tests/test_drive_sync.py`
Expected: the 6 known failures only. **`tests/test_rating_golden.py` must still pass** — it calls `run_pipeline(today)` through the capture script, which proves the default path is unchanged.

- [ ] **Step 5: Commit**

```bash
git add webapp_publisher/rating.py tests/test_webapp_rating.py
git commit -m "The benchmark rows the rating used can be handed to another reader

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 2: Score each archer against every yardstick their distance allows

The computation. Nothing is wired to it yet.

**Files:**
- Modify: `webapp_publisher/rating.py`
- Test: `tests/test_webapp_rating.py`

**Interfaces:**
- Consumes: `benchmark_rows()` from Task 1.
- Produces: `cross_benchmarks(output: PipelineOutput, rows: dict[str, BenchmarkRow]) -> dict[tuple[str, str], dict]`, keyed `(aai_id, category_key)` exactly as `ratings_from_pipeline` is. Each value is `{"own": str, "rows": [{"label": str, "band": str, "peak": float|None, "consistency": float|None, "form": float|None, "final": float|None, "coverage": float}]}`, or the key is absent when fewer than two bands are eligible.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_webapp_rating.py`:

```python
class TestCrossBenchmarks:
    """One archer against every yardstick valid at their distance."""

    @staticmethod
    def _built():
        from datetime import date
        from webapp_publisher.rating import benchmark_rows, cross_benchmarks, ratings_from_pipeline, run_pipeline
        rows = benchmark_rows()
        out = run_pipeline(date(2026, 10, 5), rows=rows)
        return cross_benchmarks(out, rows), ratings_from_pipeline(out)

    def test_the_archers_own_column_reproduces_their_published_rating(self):
        """The whole correctness argument. If this ever differs, the view has
        become a second implementation of the points model."""
        cross, ratings = self._built()
        checked = 0
        for key, block in cross.items():
            own = next(r for r in block["rows"] if r["label"] == block["own"])
            published = ratings[key]
            assert own["final"] == published["final_points"], f"{key}: {own['final']} != {published['final_points']}"
            assert own["peak"] == published["peak"]["points"]
            assert own["consistency"] == published["consistency"]["points"]
            assert own["form"] == published["form"]["points"]
            checked += 1
        assert checked > 1500, f"only {checked} archers checked; expected the whole corpus"

    def test_a_compound_archer_has_three_yardsticks_and_a_recurve_70m_archer_two(self):
        cross, _ = self._built()
        c = [b for (_, key), b in cross.items() if key == "CM50"]
        r = [b for (_, key), b in cross.items() if key == "RM70"]
        assert c and all(len(b["rows"]) == 3 for b in c)
        assert r and all(len(b["rows"]) == 2 for b in r)

    def test_a_60m_archer_has_no_block_at_all(self):
        """Only the U-18 row exists at 60m, so there is nothing to compare."""
        cross, _ = self._built()
        assert not [b for (_, key), b in cross.items() if key in ("RM60", "RW60")]

    def test_the_scores_are_identical_across_yardsticks_only_the_points_move(self):
        """Swapping the yardstick must not look like the archer shot differently."""
        from datetime import date
        from webapp_publisher.rating import benchmark_rows, cross_benchmarks, run_pipeline
        rows = benchmark_rows()
        out = run_pipeline(date(2026, 10, 5), rows=rows)
        cross = cross_benchmarks(out, rows)
        block = next(b for b in cross.values() if len(b["rows"]) == 3)
        finals = {r["final"] for r in block["rows"] if r["final"] is not None}
        assert len(finals) > 1, "three yardsticks produced one number; the swap did nothing"

    def test_an_absent_measure_stays_absent_under_every_yardstick(self):
        cross, ratings = self._built()
        key, block = next((k, b) for k, b in cross.items()
                          if ratings[k]["consistency"]["points"] is None)
        assert all(r["consistency"] is None for r in block["rows"])
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_webapp_rating.py::TestCrossBenchmarks -q`
Expected: FAIL with `ImportError: cannot import name 'cross_benchmarks'`.

- [ ] **Step 3: Implement**

In `webapp_publisher/rating.py`:

```python
def _eligible_bands(group) -> tuple[str, ...]:
    """The age bands with a benchmark row at this group's distance.

    Read from the distance group rather than listed here, because the rule that
    a yardstick may change but a distance may not is already encoded there: at
    60m only U-18 exists, because seniors do not shoot 60m.
    """
    return group.supported_categories


def _points_against(scores: dict[str, float | None], label: str,
                    rows: dict[str, BenchmarkRow], weights) -> dict:
    """One archer's measures converted on one yardstick's anchors."""
    out: dict[str, float | None] = {}
    present: list[tuple[str, float]] = []
    for name, code in (("peak", "P"), ("consistency", "A"), ("form", "F")):
        row = rows.get(f"{label}|{code}")
        value = scores[name]
        points = score_to_points(value, row) if (value is not None and row) else None
        out[name] = _r(points)
        if points is not None:
            present.append((name, points))
    coverage = sum(weights[name] for name, _ in present)
    out["final"] = (_r(sum(p * weights[n] for n, p in present) / coverage) if present else None)
    out["coverage"] = round(coverage, 2)
    return out


def cross_benchmarks(output: PipelineOutput,
                     rows: dict[str, BenchmarkRow]) -> dict[tuple[str, str], dict]:
    """Each archer's measures scored against every yardstick their distance allows.

    A what-if only: the published rating is untouched. The scores do not change -
    only which anchors they are read against - so this is the same conversion the
    rating used, run again with a different row.
    """
    weights = current_model().weights
    out: dict[tuple[str, str], dict] = {}
    for book in output.workbooks:
        bands = _eligible_bands(book.group)
        if len(bands) < 2:
            continue                      # 60m: only U-18 exists, nothing to compare
        distance = int(book.group.distance.rstrip("m"))
        for row in book.athletes:
            key = category_key(book.group.event, row.gender, distance)
            if key is None or row.benchmark_label is None:
                continue
            m = row.metrics
            scores = {"peak": m.peak, "consistency": m.consistency, "form": m.form}
            built = []
            for band in bands:
                label = benchmark_label(book.group.event, row.gender, band)
                if f"{label}|P" not in rows:
                    continue
                built.append({"label": label, "band": band,
                              **_points_against(scores, label, rows, weights)})
            if len(built) < 2:
                continue
            out[(row.aai_id, key)] = {"own": row.benchmark_label, "rows": built}
    return out
```

Add the imports it needs at the top of the file: `from analysis.categories import benchmark_label` and `from analysis.scoring import current_model, score_to_points` (keep the existing imports).

- [ ] **Step 4: Run the tests**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_webapp_rating.py::TestCrossBenchmarks -q`
Expected: all PASS.

- [ ] **Step 5: Mutation-check the invariant**

The own-column test is the one that matters. Prove it can fail: in `_points_against`, change `coverage` to a hard-coded `1.0`, re-run `test_the_archers_own_column_reproduces_their_published_rating`, and confirm it fails for archers with a missing measure. Restore. Then change `score_to_points(value, row)` to `score_to_points(value, rows[f"{label}|P"])` for every measure (so all three use the Peak anchors), re-run, confirm failure, restore. Report both failures. Confirm `git status --short` is clean afterwards.

- [ ] **Step 6: Run the whole suite, both models**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q --ignore=tests/test_drive_sync.py`
Then: `DOCEX_RATING_MODEL=v1 PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q --ignore=tests/test_drive_sync.py`
Expected: the 6 known failures in both.

- [ ] **Step 7: Commit**

```bash
git add webapp_publisher/rating.py tests/test_webapp_rating.py
git commit -m "An archer's measures read against every yardstick their distance allows

The scores do not move; only the anchors they are read against. The
archer's own column is asserted equal to their published rating, which is
what stops this becoming a second implementation of the points model.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 3: Publish it on each archer category

**Files:**
- Modify: `webapp_publisher/runner.py:123`, `webapp_publisher/documents/archer.py:93-107`
- Test: `tests/test_webapp_documents.py`

**Interfaces:**
- Consumes: `cross_benchmarks(...)` from Task 2.
- Produces: each archer category dict gains `"cross_benchmark": {...} | None`, the value being the Task 2 block for that `(aai_id, key)` or `None`.

- [ ] **Step 1: Write the failing test**

`tests/test_webapp_documents.py` already has a `build(**kw)` helper that forwards keyword arguments into `build_archer_document` for the archer `AAI-2416`, who has an `RM70` category. Use it — do not write a new fixture. Add:

```python
CROSS = {
    "own": "Recurve Men(21 or above)",
    "rows": [
        {"label": "Recurve Men(U-21)", "band": "U-21",
         "peak": 88.0, "consistency": None, "form": 71.2, "final": 79.3, "coverage": 0.75},
        {"label": "Recurve Men(21 or above)", "band": "21 or above",
         "peak": 61.0, "consistency": None, "form": 44.6, "final": 52.2, "coverage": 0.75},
    ],
}


def test_a_category_carries_its_cross_benchmark_block():
    doc = build(cross={("AAI-2416", "RM70"): CROSS})
    cat = next(c for c in doc["categories"] if c["key"] == "RM70")
    assert cat["cross_benchmark"]["own"] == "Recurve Men(21 or above)"
    assert [r["band"] for r in cat["cross_benchmark"]["rows"]] == ["U-21", "21 or above"]


def test_a_category_with_no_second_yardstick_carries_an_explicit_none():
    """The page must tell "nothing to compare at this distance" from "not
    computed", so the key is always present."""
    doc = build()
    assert next(c for c in doc["categories"] if c["key"] == "RM70")["cross_benchmark"] is None
```

- [ ] **Step 2: Run it to verify it fails**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/test_webapp_documents.py -q -k cross_benchmark`
Expected: FAIL — `build_archer_document()` has no `cross` argument.

- [ ] **Step 3: Implement**

In `webapp_publisher/documents/archer.py`, add `cross: dict | None = None` to `build_archer_document`'s keyword arguments, and inside the category loop add to the appended dict:

```python
            "cross_benchmark": (cross or {}).get((person.aai_id, key)),
```

In `webapp_publisher/runner.py`, around line 123:

```python
    rows = benchmark_rows()
    output = run_pipeline(today, rows=rows)
    ratings = ratings_from_pipeline(output)
    cross = cross_benchmarks(output, rows)
```

and pass `cross=cross` into the `build_archer_document(...)` call at line 139. Update the import on line 36 to bring in `benchmark_rows` and `cross_benchmarks`.

- [ ] **Step 4: Run the tests and publish**

Run: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m pytest tests/ -q --ignore=tests/test_drive_sync.py` — the 6 known failures only.
Then: `PYTHONIOENCODING=utf-8 PYTHONPATH=. python -m webapp_publisher`
Expected: it completes and the guard does not trip. **If the guard trips, report it — do not override.**

- [ ] **Step 5: Prove nothing else moved**

The spec requires this to be strictly additive. Compare the new publish against the previous run: every archer document must be identical except for the added `cross_benchmark` key, and every other document kind must be byte-identical. Query both runs from `webapp.documents` and diff them in Python. Report the counts: documents compared, documents differing, and the set of JSON paths that differ (which must be exactly `categories[*].cross_benchmark`).

- [ ] **Step 6: Commit**

```bash
git add webapp_publisher/runner.py webapp_publisher/documents/archer.py tests/test_webapp_documents.py
git commit -m "Each archer category carries its cross-benchmark block

Strictly additive: every other field of every document is unchanged, which
the publish diff asserts.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 4: The section on the archer page

**Files:**
- Modify: `webapp/src/types.ts`, `webapp/src/pages/Archer.tsx`
- Test: `webapp/tests/crossBenchmark.test.ts` (create)

**Interfaces:**
- Consumes: the published `cross_benchmark` from Task 3.

**Before you start:** another agent recently changed `Archer.tsx` and `types.ts` for a separate batch of leaderboard and archer-page work. Pull the current state and read it before editing; do not assume the shapes described here are the only recent change.

- [ ] **Step 1: Add the type**

In `webapp/src/types.ts`:

```ts
export interface CrossBenchmarkRow {
  label: string; band: string;
  peak: number | null; consistency: number | null; form: number | null;
  final: number | null; coverage: number;
}
export interface CrossBenchmark { own: string; rows: CrossBenchmarkRow[] }
```

and add `cross_benchmark: CrossBenchmark | null;` to `ArcherCategory`.

- [ ] **Step 2: Write the failing test**

Create `webapp/tests/crossBenchmark.test.ts` testing a pure helper you will write in `webapp/src/lib/crossBenchmark.ts`:

```ts
import { describe, expect, it } from "vitest";
import { yardsticks } from "../src/lib/crossBenchmark";

const block = {
  own: "Compound Men(U-18)",
  rows: [
    { label: "Compound Men(U-18)", band: "U-18", peak: 70, consistency: null, form: 60, final: 65.3, coverage: 0.75 },
    { label: "Compound Men(U-21)", band: "U-21", peak: 52, consistency: null, form: 41, final: 46.1, coverage: 0.75 },
    { label: "Compound Men(21 or above)", band: "21 or above", peak: 18, consistency: null, form: 4, final: 10.5, coverage: 0.75 },
  ],
};

describe("the cross-benchmark yardsticks", () => {
  it("marks exactly one row as the archer's own", () => {
    const got = yardsticks(block);
    expect(got.filter((r) => r.isOwn)).toHaveLength(1);
    expect(got.find((r) => r.isOwn)!.band).toBe("U-18");
  });

  it("keeps the published order rather than sorting by points", () => {
    expect(yardsticks(block).map((r) => r.band)).toEqual(["U-18", "U-21", "21 or above"]);
  });

  it("is empty for a null block, so the page can say why instead", () => {
    expect(yardsticks(null)).toEqual([]);
  });
});
```

- [ ] **Step 3: Run it to verify it fails**

Run: `cd webapp && npx vitest run crossBenchmark`
Expected: FAIL — the module does not exist.

- [ ] **Step 4: Implement the helper and the section**

Create `webapp/src/lib/crossBenchmark.ts`:

```ts
import type { CrossBenchmark, CrossBenchmarkRow } from "../types";

export interface Yardstick extends CrossBenchmarkRow { isOwn: boolean }

/** The published rows in published order, the archer's own marked.
 *  Order is the benchmark's own age order, not a ranking: sorting by points
 *  would imply the yardsticks compete, when only the archer is being read. */
export function yardsticks(block: CrossBenchmark | null): Yardstick[] {
  if (!block) return [];
  return block.rows.map((r) => ({ ...r, isOwn: r.label === block.own }));
}
```

In `Archer.tsx`, render a section beneath the rating block: one row per measure (Peak, Consistency, Form, Final Points), one column per yardstick, the archer's own column marked. Show each measure's **score once**, outside the per-yardstick columns, so a reader sees the archer shot the same rounds either way. Use the existing dash for a null. Give Final Points its world-level band per column, reusing `worldLevel` from `lib/format`.

When `cross_benchmark` is `null`, render a sentence instead of a table, naming the reason from the category's distance: at 60m no other age band shoots this distance, so there is no second yardstick.

- [ ] **Step 5: Run the gates**

Run: `cd webapp && npx vitest run && npx tsc --noEmit && npm run build`
Expected: all clean.

- [ ] **Step 6: Look at it**

Open `http://localhost:8888/archer/<id>` on the running server for three archers and report what you saw:
- a compound archer (three columns),
- a recurve 70m archer (two columns),
- a recurve 60m archer (the sentence, no table).

Pick real ids from the published documents. Confirm the archer's own column shows the same Final Points as the rating block directly above it — that is the invariant made visible, and if it disagrees on screen, stop and report it.

- [ ] **Step 7: Commit**

```bash
git add webapp/src/types.ts webapp/src/lib/crossBenchmark.ts webapp/src/pages/Archer.tsx webapp/tests/crossBenchmark.test.ts
git commit -m "The archer page reads an archer against every yardstick their distance allows

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 5: Explain it on the Method page

**Files:**
- Modify: `webapp/src/pages/Method.tsx`, `webapp/src/lib/method.ts`
- Test: `webapp/tests/methodPage.test.ts`

**Interfaces:**
- Consumes: nothing. This is the explanation, and this project's most repeated defect has been prose describing a computation the code no longer performs — eight instances. Do not skip it.

- [ ] **Step 1: Add the section id**

In `webapp/src/lib/method.ts`, add `{ id: "cross-benchmark", title: "Against another age group" }` to the rating group's section list, following the existing entries' shape.

- [ ] **Step 2: Write the section**

In `Method.tsx`, add a `Section` with that id covering:
- what it is: the archer's own Peak, Consistency and Form read against a different age group's anchors;
- that **the scores do not change** — only what they are measured against;
- that it is a what-if and **changes no published rating, rank or card**;
- that the distance never changes, because a benchmark row is built from the scores that qualify **at that distance**, so comparing a 60m score against 70m anchors would compare different rounds;
- that at 60m there is only one age group, so those archers have nothing to compare against.

Read any model-dependent number from the published constants, as the neighbouring sections do. Do not hard-code counts.

- [ ] **Step 3: Extend the render test**

`webapp/tests/methodPage.test.ts` renders the real page under both model fixtures. Add assertions that the new section appears and that it states the distance rule. Mutation-check: delete the distance sentence, confirm the test fails, restore.

- [ ] **Step 4: Run the gates**

Run: `cd webapp && npx vitest run && npx tsc --noEmit && npm run build`
Expected: all clean.

- [ ] **Step 5: Commit**

```bash
git add webapp/src/pages/Method.tsx webapp/src/lib/method.ts webapp/tests/methodPage.test.ts
git commit -m "How we measure explains reading an archer against another age group

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```
