# VBF Archery Webapp, Plan 1b: Gap to the Leader on the Archer Page

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The archer page shows how far each score was from the leader of the same field, and from the field's top-8 average, so a 673 in hard conditions reads as the win it was. It appears in two tiles, a chart switch and a results-table column. The rating is untouched.

**Architecture:** `webapp_publisher/facts.py` reads every counting total of every field (national and international, all archers, not only those with an AAI id) into a field table. Each archer's `Round` gets `gap_leader` and `gap_top8`, averaged over rounds 1–3 like the score. `stats.py` adds a `gap` block (2-year medians) to every filter block. The document's result rows carry both gaps. The React page adds two tiles, a `GapHistory` chart behind a Score | Gap to leader | vs top 8 switch, and a "vs leader" column. The browser still computes nothing.

**Tech Stack:** as Plan 1: Python 3.12, psycopg 3, pytest; React 19, TypeScript 5, Vitest, d3-scale.

**Spec:** [Part 1](../specs/2026-09-23-vbf-archery-webapp-design.md), sections *Archer* (headline numbers, charts, tables) and *Gap to the leader*. The leaderboard column and Analytics chart 10 in the same amendment belong to Plans 3 and 5, not this plan.

## Global Constraints

- **Every number is computed in Python.** The browser only picks a precomputed value or hides points outside the filter. Axis extents and label positions are layout, not statistics.
- **The rating is never touched.** No change to `rating.py`, the pipeline, or any rating value in a document. A publish dry run before and after must show the same unrated count (0) and no REFUSED block.
- **Gap rules (spec, *Gap to the leader*):**
  - The field is every counting score (total ≥ 400, not single-distance) in the same event and round, from every archer.
  - A field under 8 gives no gap.
  - `gap_leader` = score − the best score among the *other* archers (ties give 0; the leader gets their margin over 2nd).
  - `gap_top8` = score − the mean of the field's top 8 (the archer included).
  - Per competition, it is the mean of the gaps of the counted rounds 1–3, rounded to 2 decimals.
  - Tiles are medians over the 2-year window (the rating's cutoff), with a minimum of 3 competitions. "Led" means `gap_leader ≥ 0`.
- **A missing value shows "—", never 0.** Signed gaps are shown as "+4", "0" and "−9", with a true minus sign (U+2212).
- **Theme tokens only** in CSS (the existing `var(--…)` tokens). Both themes (night A, light B) and phone width (375 px) must hold.
- **Never write, move or delete anything in `Results/`.** Never modify schema `public`. Never print `.env` or `webapp/.env`.
- **How commands run:**
  - All commands run from the worktree root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`.
  - Python and npm run through PowerShell, using the main checkout's venv: `& "C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.venv\Scripts\python.exe" -m pytest -q`.
  - For npm: `npm --prefix webapp test`, `npm --prefix webapp run typecheck`, `npm --prefix webapp run build`.
  - git runs as plain single commands in Bash, with no `&&` chains.
- **Commit messages** are a plain sentence in the repo's voice, ending with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the authoring model's name).

## File structure

```
webapp_publisher/facts.py            + field table SQL, build_fields, field_gaps; Round.gap_leader/gap_top8
webapp_publisher/documents/archer.py + gap_leader, gap_top8 in each result row
webapp_publisher/stats.py            + window_start, gap block in every filter block
tests/test_webapp_facts.py           + field and gap tests
tests/test_webapp_stats.py           + gap block tests
tests/test_webapp_documents.py       result-row key set grows by two
webapp/src/types.ts                  + ResultRow gaps, Stats.gap
webapp/src/lib/format.ts             + fmtGap
webapp/tests/format.test.ts          + fmtGap tests
webapp/src/charts/GapHistory.tsx     new: the gap chart
webapp/src/components/ResultsTable.tsx + "vs leader" column
webapp/src/pages/Archer.tsx          + two tiles, the chart switch
webapp/src/styles/app.css            kpis 4 columns, .switch, .zl/.zt, .lg-zero
```

---

### Task 1: Field table and per-competition gaps

**Files:**
- Modify: `webapp_publisher/facts.py`
- Modify: `webapp_publisher/documents/archer.py` (`result_row`)
- Test: `tests/test_webapp_facts.py`, `tests/test_webapp_documents.py`

**Interfaces:**
- Produces: `Round.gap_leader: float | None`, `Round.gap_top8: float | None` (defaults None); `FieldTable = dict[tuple[str, int], list[int]]`, keyed by (`"n:<event_id>"` or `"w:<wa_event_id>"`, round_no), totals best first; `build_fields(national_rows, international_rows) -> FieldTable`; `field_gaps(total, field) -> tuple[float, float] | None`; `build_national_rounds(rows, placings, fields=None)`, `build_international_rounds(rows, placings, fields=None)`; result rows gain `"gap_leader"` and `"gap_top8"`.

- [ ] **Step 1: Write the failing tests.** Append to `tests/test_webapp_facts.py`. Extend its import to also take `build_fields, field_gaps`:

```python
FIELD10 = [700, 695, 690, 688, 685, 684, 680, 679, 670, 660]


def test_a_gap_is_against_the_best_other_score_and_the_top_8_mean():
    assert field_gaps(690, FIELD10) == (-10.0, 2.375)      # top-8 mean 687.625
    assert field_gaps(700, FIELD10) == (5.0, 12.375)        # the leader's margin over 2nd
    assert field_gaps(660, FIELD10) == (-40.0, -27.625)


def test_a_tie_for_the_top_is_a_gap_of_zero():
    assert field_gaps(700, [700, 700, 690, 688, 685, 684, 680, 679]) == (0.0, 11.75)


def test_a_field_under_8_or_a_score_outside_it_gives_no_gap():
    assert field_gaps(690, FIELD10[:7]) is None
    assert field_gaps(691, FIELD10) is None
    assert field_gaps(None, FIELD10) is None


def test_fields_hold_every_counting_total_best_first():
    fields = build_fields([{"event_id": 9, "round_no": 1, "total": 650},
                           {"event_id": 9, "round_no": 1, "total": 690},
                           {"event_id": 9, "round_no": 2, "total": 670}],
                          [{"event_id": 3, "total": 640}, {"event_id": 3, "total": 691}])
    assert fields == {("n:9", 1): [690, 650], ("n:9", 2): [670], ("w:3", 1): [691, 640]}


R1 = [690, 688, 686, 684, 682, 680, 678, 676]
R2 = [686, 684, 682, 680, 678, 676, 674, 672]
R3 = [686, 680, 679, 678, 677, 676, 675, 674]
TRIAL_FIELDS = {("n:9", 1): R1, ("n:9", 2): R2, ("n:9", 3): R3, ("n:9", 4): [600] * 8}


def test_a_trial_averages_its_round_gaps_like_its_scores():
    rows = [nat_row(682, 1), nat_row(678, 2), nat_row(686, 3), nat_row(600, 4)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.score == 682.0
    assert r.gap_leader == -3.33 and r.gap_top8 == 1.96   # (-8, -8, +6) and (-1, -1, +7.875)


def test_a_round_below_the_floor_has_no_gap():
    rows = [nat_row(682, 1), nat_row(FLOOR - 1, 2), nat_row(686, 3)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.score == 684.0 and r.gap_leader == -1.0 and r.gap_top8 == 3.44


def test_no_field_means_no_gap_and_single_distance_has_none():
    [r] = build_national_rounds([nat_row(682, 1)], {})
    assert r.gap_leader is None and r.gap_top8 is None
    [s] = build_national_rounds([nat_row(None, distances=1, score_1=331, ctype="NRT")], {}, TRIAL_FIELDS)
    assert s.gap_leader is None


def test_an_international_gap_is_against_the_whole_world_field():
    row = {"aai_id": "AAI-1", "competition_id": 14535, "competition": "Madrid WC", "day": DAY,
           "level": "World Cup", "event_id": 3, "bow_style": "Recurve", "gender": "Male",
           "age_level": "Senior", "distance_m": 70, "total": 691, "score_1": 345,
           "distances_recorded": 2, "rank": 2}
    world = {("w:3", 1): [695, 691, 690, 688, 686, 685, 684, 683, 680]}
    [r] = build_international_rounds([row], {}, world)
    assert r.gap_leader == -4.0 and r.gap_top8 == round(691 - 687.75, 2)
```

In `tests/test_webapp_documents.py`, `test_filters_stats_and_results_newest_first`, add `"gap_leader", "gap_top8"` to the asserted key set.

- [ ] **Step 2: Run them and watch them fail.** Run `& "…python.exe" -m pytest -q tests/test_webapp_facts.py tests/test_webapp_documents.py`. Expect an ImportError for `build_fields`/`field_gaps`, and the documents key-set assertion to fail.

- [ ] **Step 3: Implement in `webapp_publisher/facts.py`.**

  Add to the imports: `from typing import Iterable, Sequence` (Sequence is new).

  After `COMPOUND_MATCH_ARROWS`:

```python
#: A field smaller than this gives no gap: leading a handful of archers says little.
MIN_FIELD = 8
#: The steadier reference: the mean of this many leading scores.
TOP_N = 8

#: (event key "n:29" | "w:3", round_no) -> every counting total in that field, best first.
FieldTable = dict[tuple[str, int], list[int]]
```

  In `Round`, after `below_floor: bool = False`:

```python
    gap_leader: float | None = None  # vs the best other score in the field; positive means they led
    gap_top8: float | None = None    # vs the mean of the field's top 8
```

  After `INTERNATIONAL_PLACINGS_SQL`:

```python
# Every archer in the field counts here, with or without an AAI id: the leader
# at a World Cup is usually not Indian.
NATIONAL_FIELDS_SQL = f"""
    select q.event_id, q.round_no, q.total
    from qualification_results q
    join events e using (event_id)
    join competitions c using (competition_id)
    where c.scope = 'national' and q.total >= {FLOOR}
      and q.distances_recorded is distinct from 1
"""

INTERNATIONAL_FIELDS_SQL = f"""
    select wa_event_id as event_id, total
    from wa_qualification
    where total >= {FLOOR} and distances_recorded is distinct from 1
"""
```

  Add a section before `# -- rounds`:

```python
# -- fields ------------------------------------------------------------------

def build_fields(national: Iterable[dict], international: Iterable[dict]) -> FieldTable:
    """Every counting total in each field, best first."""
    fields: dict[tuple[str, int], list[int]] = defaultdict(list)
    for row in national:
        fields[(f"n:{row['event_id']}", row["round_no"])].append(row["total"])
    for row in international:
        fields[(f"w:{row['event_id']}", 1)].append(row["total"])
    return {key: sorted(totals, reverse=True) for key, totals in fields.items()}


def field_gaps(total: int | None, field: Sequence[int] | None) -> tuple[float, float] | None:
    """(gap to the leader, gap to the top-8 mean) for one counted score in its field.

    The leader is the best of the *other* archers, so the leader's own gap is
    their margin over second place and a tie for the top is 0.
    """
    if total is None or not field or len(field) < MIN_FIELD or total not in field:
        return None
    others = list(field)
    others.remove(total)
    return float(total - others[0]), total - fmean(field[:TOP_N])


def _gap(fields: FieldTable, key: tuple[str, int], total: int | None,
         single: bool) -> tuple[float, float] | None:
    return None if single else field_gaps(total, fields.get(key))
```

  Change `_merge` so that the counted branch also averages the gaps. Keep everything else as it is:

```python
def _merge(*, totals, single, first_distances, ranks, round_nos=None, gaps=None, **fields) -> Round:
    """One event's rounds -> one Round, by the performance-analysis rules."""
    # Filter to only averaged rounds (1-3 for national, all for international)
    if round_nos is None:
        round_nos = [1] * len(totals)  # international rounds: treat as round 1
    filtered_indices = [i for i, rn in enumerate(round_nos) if rn in AVERAGED_ROUNDS]
    full = [(totals[i], ranks[i]) for i in filtered_indices if totals[i] is not None]
    counted = [(t, rk) for t, rk in full if t >= FLOOR]
    if counted:
        final_rank, printed_rank = counted[0][1] if len(counted) == 1 else (None, None)
        measured = [gaps[i] for i in filtered_indices
                    if gaps and gaps[i] is not None and totals[i] is not None and totals[i] >= FLOOR]
        return Round(**fields, score=round(fmean(t for t, _ in counted), 2),
                     rounds=len(counted), rank=final_rank,
                     rank_calculated=final_rank is not None and printed_rank is None,
                     gap_leader=round(fmean(g[0] for g in measured), 2) if measured else None,
                     gap_top8=round(fmean(g[1] for g in measured), 2) if measured else None)
    ...  # the two remaining branches unchanged
```

  In `build_national_rounds`, add the parameter `fields: FieldTable | None = None` and set `fields = fields or {}` at the top. Pass this to `_merge`:

```python
            gaps=[_gap(fields, (f"n:{event_id}", r["round_no"]), r["total"], r["distances_recorded"] == 1)
                  for r in group],
```

  In `build_international_rounds`, add the same parameter and default, and pass:

```python
            gaps=[_gap(fields, (f"w:{row['event_id']}", 1), row["total"], row["distances_recorded"] == 1)],
```

  In `load_facts`, build the table once and pass it to both round builders:

```python
    fields = build_fields(fetch_all(NATIONAL_FIELDS_SQL), fetch_all(INTERNATIONAL_FIELDS_SQL))
```

  (`build_national_rounds(fetch_all(NATIONAL_ROUNDS_SQL), national_placings(national_rows), fields)` and the international call likewise.)

  In `webapp_publisher/documents/archer.py` `result_row`, add `"gap_leader": r.gap_leader, "gap_top8": r.gap_top8` to the returned dict.

- [ ] **Step 4: Run the tests.** Run `& "…python.exe" -m pytest -q tests/test_webapp_facts.py tests/test_webapp_documents.py`, then the full `-m pytest -q`. All must pass.

- [ ] **Step 5: Commit.**

```bash
git add webapp_publisher/facts.py webapp_publisher/documents/archer.py tests/test_webapp_facts.py tests/test_webapp_documents.py
git commit -m "Each result carries its gap to the field's leader and to the top-8 average, measured against every archer in the field ..."
```

---

### Task 2: The gap block in every filter, and a local publish

**Files:**
- Modify: `webapp_publisher/stats.py`
- Test: `tests/test_webapp_stats.py`

**Interfaces:**
- Consumes: `Round.gap_leader`, `Round.gap_top8` (Task 1).
- Produces: `window_start(today, years=2) -> date`, and in each filter block `"gap"`, shaped as `{"leader": float | None, "top8": float | None, "led": int, "n": int}` or `None`. The field is None when no competition in the window has a gap. `leader` and `top8` are None below 3 competitions.

- [ ] **Step 1: Write the failing tests.** Append to `tests/test_webapp_stats.py`, and extend its import with `window_start`:

```python
def gapped(day, leader, top8, filters=NRT):
    return rnd(day, 680.0, filters, gap_leader=leader, gap_top8=top8)


def test_the_gap_block_takes_medians_over_two_years():
    rounds = [gapped("2024-09-01", -30.0, -20.0),      # before the window (2024-09-23)
              gapped("2025-01-10", -9.0, -1.5), gapped("2025-06-12", 0.0, 2.0),
              gapped("2026-01-25", 4.0, 10.0), gapped("2026-05-15", -3.0, -0.4),
              rnd("2026-06-01", 681.0)]                  # no field of 8: no gap
    assert headline(rounds, [], [], today=TODAY)["gap"] == {"leader": -1.5, "top8": 0.8, "led": 2, "n": 4}


def test_below_three_competitions_the_gap_shows_its_count_but_no_median():
    rounds = [gapped("2026-01-25", 4.0, 10.0), gapped("2026-05-15", -3.0, -0.4)]
    assert headline(rounds, [], [], today=TODAY)["gap"] == {"leader": None, "top8": None, "led": 1, "n": 2}


def test_no_gap_at_all_is_none():
    assert headline([rnd("2026-05-15", 682.0)], [], [], today=TODAY)["gap"] is None


def test_the_gap_follows_the_filter():
    rounds = [gapped("2025-06-12", 0.0, 2.0), gapped("2026-01-25", 4.0, 10.0),
              gapped("2026-05-15", -3.0, -0.4), gapped("2026-07-07", -12.0, -6.0, filters=WC)]
    blocks = by_filter(rounds, [], [], today=TODAY, filters=["all", "nrt", "world_cup"])
    assert blocks["nrt"]["gap"]["n"] == 3 and blocks["all"]["gap"]["n"] == 4
    assert blocks["world_cup"]["gap"] == {"leader": None, "top8": None, "led": 0, "n": 1}


def test_the_window_starts_the_same_day_two_years_back():
    assert window_start(date(2026, 9, 23)) == date(2024, 9, 23)
    assert window_start(date(2028, 2, 29)) == date(2026, 2, 28)
```

- [ ] **Step 2: Run them and watch them fail.** Run `& "…python.exe" -m pytest -q tests/test_webapp_stats.py`. Expect an ImportError for `window_start`.

- [ ] **Step 3: Implement in `webapp_publisher/stats.py`.** Change `from statistics import fmean` to `from statistics import fmean, median`. After `MIN_MATCHES_FOR_WIN_PCT`:

```python
#: The gap medians need this many competitions, the rating's own minimum.
MIN_COMPETITIONS_FOR_GAP = 3
#: The gap tiles look back as far as the rating does.
GAP_YEARS = 2


def window_start(today: date, years: int = GAP_YEARS) -> date:
    """The rating window's first day, cut exactly as PerformancePipeline cuts it."""
    try:
        return date(today.year - years, today.month, today.day)
    except ValueError:                      # 29 February, two years back
        return date(today.year - years, today.month, today.day - 1)


def gap(counted: Sequence[Round], *, today: date) -> dict | None:
    start = window_start(today)
    measured = [r for r in counted if r.gap_leader is not None and r.day >= start]
    if not measured:
        return None
    enough = len(measured) >= MIN_COMPETITIONS_FOR_GAP
    return {
        "leader": round(median(r.gap_leader for r in measured), 1) if enough else None,
        "top8": round(median(r.gap_top8 for r in measured), 1) if enough else None,
        "led": sum(r.gap_leader >= 0 for r in measured),
        "n": len(measured),
    }
```

  In `headline`, add `"gap": gap(counted, today=today),` after `"round_robin"`.

- [ ] **Step 4: Run the full suite.** Run `& "…python.exe" -m pytest -q`. All must pass.

- [ ] **Step 5: Publish locally and cross-check against the database.**
  1. Run `& "…python.exe" -m webapp_publisher --dry-run`. Expect no REFUSED block and `unrated: 0`, and paste the notes into the report.
  2. Run `& "…python.exe" -m webapp_publisher` (a local publish into the local `webapp` schema).
  3. Write a scratch script outside the repo that reads Bommadevara Dhiraj's published document (`webapp.documents`, kind `archer`, key `AAI-2416`). It compares every national RM70 result's `gap_leader` with this independent SQL, averaged per competition over rounds 1–3. All must agree to 0.01.

```sql
with f as (
  select q.event_id, q.round_no, q.total, q.athlete_id
  from qualification_results q
  where q.total >= 400 and q.distances_recorded is distinct from 1
)
select c.competition_id, c.comp_date, c.name, me.round_no, me.total,
       me.total - (select max(o.total) from f o where o.event_id = me.event_id
                   and o.round_no = me.round_no and o.athlete_id <> me.athlete_id) as gap_leader,
       (select count(*) from f o where o.event_id = me.event_id and o.round_no = me.round_no) as field
from f me
join events e on e.event_id = me.event_id
join competitions c using (competition_id)
join athletes a on a.athlete_id = me.athlete_id
where a.aai_id = 'AAI-2416' and c.scope = 'national' and me.round_no between 1 and 3
  and e.bow_style = 'Recurve' and e.distance_m = 70
order by c.comp_date, me.round_no;
```

  Rounds with `field < 8` have no gap. Put the comparison table, and the `all` filter's `gap` block for Dhiraj's RM70 category, in the report.

- [ ] **Step 6: Commit.**

```bash
git add webapp_publisher/stats.py tests/test_webapp_stats.py
git commit -m "Every filter block gains the median gap to the leader and to the top 8 over the rating's two-year window ..."
```

---

### Task 3: Tiles, the chart switch, the gap chart and the results column

**Files:**
- Modify: `webapp/src/types.ts`, `webapp/src/lib/format.ts`, `webapp/src/components/ResultsTable.tsx`, `webapp/src/pages/Archer.tsx`, `webapp/src/styles/app.css`
- Create: `webapp/src/charts/GapHistory.tsx`
- Test: `webapp/tests/format.test.ts`

**Interfaces:**
- Consumes: the result-row keys `gap_leader` and `gap_top8`, and the stats key `gap` (Tasks 1–2).
- Produces: `fmtGap(v)`, `GapHistory`, the URL parameter `chart` (`leader` | `top8`; absent means score).

- [ ] **Step 1: Write the failing test.** In `webapp/tests/format.test.ts`, add `fmtGap` to the import and add inside `describe("format")`:

```ts
  it("signs a gap with a true minus and never shows -0", () => {
    expect(fmtGap(-9)).toBe("\u22129");
    expect(fmtGap(4)).toBe("+4");
    expect(fmtGap(0)).toBe("0");
    expect(fmtGap(-0.04)).toBe("0");
    expect(fmtGap(-3.33)).toBe("\u22123.3");
    expect(fmtGap(17.38)).toBe("+17.4");
    expect(fmtGap(null)).toBe(DASH);
  });
```

- [ ] **Step 2: Run it and watch it fail.** Run `npm --prefix webapp test`. It fails because `fmtGap` is not exported.

- [ ] **Step 3: Implement.**

  `webapp/src/lib/format.ts`, after `fmtArrow`:

```ts
/** A signed gap: "+4", "0", "−9" (a true minus sign), one decimal when not whole. */
export function fmtGap(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  const text = fmtScore(Math.abs(v));
  if (text === "0" || text === "0.0") return "0";
  return `${v > 0 ? "+" : "\u2212"}${text}`;
}
```

  `webapp/src/types.ts`: add to `Stats`, after `round_robin`:
  `gap: { leader: number | null; top8: number | null; led: number; n: number } | null;`
  Add to `ResultRow`: `gap_leader: number | null; gap_top8: number | null;`

  `webapp/src/charts/GapHistory.tsx` (new):

```tsx
import { scaleLinear, scaleUtc } from "d3-scale";
import { useEffect, useState } from "react";
import { MONTHS, fmtDate, fmtGap } from "../lib/format";
import type { ResultRow } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 104, t: 16, b: 30 };

export type GapMeasure = "leader" | "top8";
const ZERO: Record<GapMeasure, string> = { leader: "Leader", top8: "Top-8 average" };
const VERSUS: Record<GapMeasure, string> = { leader: "vs leader", top8: "vs top 8" };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

/** Each competition's gap in the filter: the zero line is the reference, above it is ahead of it. */
export function GapHistory({ results, filter, measure, median }: {
  results: ResultRow[]; filter: string; measure: GapMeasure; median: number | null;
}) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, results, measure]);
  const value = (r: ResultRow) => (measure === "leader" ? r.gap_leader : r.gap_top8);
  const points = results.filter((r) => r.filters.includes(filter) && value(r) !== null);
  if (points.length === 0) return <p className="empty">No competition with a field of 8 or more for this filter.</p>;

  // Axis extents and label positions only: layout, not a statistic shown to anyone.
  const values = [...points.map((p) => value(p) as number), 0];
  const lo = Math.floor((Math.min(...values) - 2) / 5) * 5;
  const hi = Math.ceil((Math.max(...values) + 2) / 5) * 5;
  const times = points.map((p) => utc(p.day).getTime());
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const zeroY = y(0);
  const medianY = median === null ? null : y(median);
  const medianLabelY = medianY === null ? 0 : Math.abs(medianY - zeroY) < 14 ? zeroY + (medianY >= zeroY ? 18 : -10) : medianY + 4;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Gap ${VERSUS[measure].replace("vs ", "to the ")} over time: ${points.length} competitions`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{fmtGap(v)}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">
          {MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}
        </text>
      ))}
      <line className="zl" x1={M.l} x2={W - M.r} y1={zeroY} y2={zeroY} />
      <text className="zt" x={W - M.r + 8} y={zeroY + 4}>{ZERO[measure]}</text>
      {medianY !== null && (
        <g>
          <line className="wl" x1={M.l} x2={W - M.r} y1={medianY} y2={medianY} />
          <text className="wt" x={W - M.r + 8} y={medianLabelY}>Median {fmtGap(median)}</text>
        </g>
      )}
      {points.map((p, i) => {
        const label = `${p.competition}, ${fmtDate(p.day)}: ${fmtGap(value(p))} ${VERSUS[measure]}`;
        return (
          <circle key={`${p.competition_id}:${p.day}:${i}`} className={p.archive === "national" ? "pn" : "pi"}
            cx={x(utc(p.day))} cy={y(value(p) as number)} r={4.6} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {(() => {
        const p = active !== null && active < points.length ? points[active] : null;
        if (!p) return null;
        const px = x(utc(p.day));
        const py = y(value(p) as number);
        const tipW = 240;
        const tipH = 46;
        const gap = 10;
        const tipX = Math.min(Math.max(px - tipW / 2, M.l), W - M.r - tipW);
        const above = py - gap - tipH;
        const tipY = above < M.t ? py + gap : above;
        const name = p.competition.length > 40 ? `${p.competition.slice(0, 40)}…` : p.competition;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>{fmtGap(value(p))} {VERSUS[measure]} · {fmtDate(p.day)}</text>
            <text x={tipX + 10} y={tipY + 34}>{name}</text>
          </g>
        );
      })()}
    </svg>
  );
}
```

  `webapp/src/components/ResultsTable.tsx`: import `fmtGap`. Add:

```tsx
function Gap({ r }: { r: ResultRow }) {
  if (r.gap_leader === null) return <>{DASH}</>;
  return <><b>{fmtGap(r.gap_leader)}</b><div className="dt">top 8 {fmtGap(r.gap_top8)}</div></>;
}
```

  Then add the header cell `<th className="n" title="Points from the best other score in the same field; positive means they led">vs leader</th>` after the Score header. Add `<td className="n"><Gap r={r} /></td>` after the Score cell.

  `webapp/src/pages/Archer.tsx`:
  - Import `GapHistory` and `fmtGap`.
  - After `const rr = …` add:

```tsx
  const g = stats?.gap ?? null;
  const gapSub = !g ? "none measured in the last 2 years"
    : g.leader === null ? `${g.n} competition${g.n === 1 ? "" : "s"} in 2 years · needs 3`
    : `led ${g.led} of ${g.n} · last 2 years`;
  const chartParam = params.get("chart");
  const view = chartParam === "leader" || chartParam === "top8" ? chartParam : "score";
```

  - Keep the tiles in this order (the grid becomes 4 columns: scores on the first row, comparisons on the second): Best · 12 months, Best ever, Recent average, Qual. arrow avg, **Gap to leader**, **vs top 8**, Elimination, Round robin. The two new tiles:

```tsx
        <StatTile label="Gap to leader" value={fmtGap(g?.leader)} sub={gapSub} />
        <StatTile label="vs top 8" value={fmtGap(g?.top8)}
          sub={g && g.top8 !== null ? `median of ${g.n} · last 2 years` : gapSub} />
```

  - In the score-history card, keep `<h3>Score history</h3>`. Below it, add the switch. Then show the existing sub, legend and `ScoreHistory` when `view === "score"`, and the gap version otherwise:

```tsx
          <div className="switch" role="group" aria-label="Chart">
            {([["score", "Score"], ["leader", "Gap to leader"], ["top8", "vs top 8"]] as const).map(([key, label]) => (
              <button key={key} type="button" className="pill" aria-pressed={view === key}
                onClick={() => update({ chart: key === "score" ? null : key })}>{label}</button>
            ))}
          </div>
          {view === "score" ? (
            <>
              {/* the existing <p className="sub">, legend and <ScoreHistory …/> unchanged */}
            </>
          ) : (
            <>
              <p className="sub">{view === "leader"
                ? "Points from the best other score in the same field; above 0 means they led"
                : "Points from the mean of the field's top 8 scores; above 0 means ahead of it"}</p>
              <div className="legend">
                <span><i className="lg-dot" />National</span>
                <span><i className="lg-ring" />International</span>
                <span><i className="lg-zero" />{view === "leader" ? "Leader" : "Top-8 average"}</span>
                <span><i className="lg-dash" />Median · last 2 years</span>
              </div>
              <GapHistory results={category.results} filter={filter} measure={view}
                median={(view === "leader" ? g?.leader : g?.top8) ?? null} />
            </>
          )}
```

  `webapp/src/styles/app.css`:
  - `.kpis`: change `repeat(6, 1fr)` to `repeat(4, 1fr)`. The 980 px rule stays at 2 columns.
  - After `.lg-dash`: `.lg-zero { width: 16px; border-top: 2px solid var(--card-ink); opacity: .7; }`
  - After `.wt`:
    `.zl { stroke: var(--card-ink); stroke-width: 1.4; opacity: .7; }`
    `.zt { fill: var(--card-ink); font-size: 11px; font-weight: 700; }`
  - After `.card .sub`: `.switch { display: flex; gap: 6px; flex-wrap: wrap; margin: 2px 0 10px; }`

- [ ] **Step 4: Run the gates.** Run `npm --prefix webapp run typecheck`, `npm --prefix webapp test` and `npm --prefix webapp run build`. All must be clean.

- [ ] **Step 5: Commit.**

```bash
git add webapp/src webapp/tests/format.test.ts
git commit -m "The archer page shows the gap to the leader and to the top 8: two tiles, a chart switch and a results column ..."
```

---

### Task 4 (controller): browser check

Use the running `netlify dev` at http://localhost:8888, signed in.

1. Dhiraj, `/archer/AAI-2416?cat=RM70`:
   - The tiles show "Gap to leader" and "vs top 8" with "led N of M". The values must match the report's `gap` block.
   - The switch redraws the chart, and `?chart=leader` or `?chart=top8` is in the URL.
   - The 3rd NTPC of 1 March 2025 (673) and the 2nd NTPC of 19 February 2025 (695) both sit on or above the zero line.
   - The results column shows signed gaps with the top-8 line under each.
2. The filter changes the tiles and the chart. The rating does not change.
3. An archer with fewer than 3 competitions in the window gets "—" and "needs 3".
4. Both themes, at 1440 px and 375 px: tiles in 4 columns and 2 columns, the switch wraps, and there is no horizontal page scroll.


## Addendum (2026-09-25): the leader-line chart

The operator asked for a chart with the archer's score line and the leader's line over time. They chose option (a): the second line is **the best score of everyone else** in the field. When the archer led, that is the runner-up, so a win shows as the archer's line *above* it by the winning margin, and the distance between the lines is exactly `gap_leader`. A faint dashed line shows the field's top-8 average.

Additional global constraint: `score − best_other = gap_leader` and `score − top8_mean = gap_top8` for every result with a gap, to within 0.02 of rounding.

### Task 5: Publish the lines (best of the others, top-8 mean)

**Files:**
- Modify: `webapp_publisher/facts.py`, `webapp_publisher/documents/archer.py`
- Test: `tests/test_webapp_facts.py`, `tests/test_webapp_documents.py`

**Interfaces:**
- Produces: `field_marks(total, field) -> tuple[float, float] | None`, returning (best other score, top-8 mean); `Round.best_other: float | None`, `Round.top8_mean: float | None` (default None); result rows gain `"best_other"` and `"top8_mean"`.
- Unchanged: `field_gaps` (same values, now built on `field_marks`), `gap_leader`, `gap_top8`.

- [ ] **Step 1: Write the failing tests.** In `tests/test_webapp_facts.py`, add `field_marks` to the import and append:

```python
def test_marks_are_the_best_other_score_and_the_top_8_mean():
    assert field_marks(690, FIELD10) == (700.0, 687.625)
    assert field_marks(700, FIELD10) == (695.0, 687.625)      # the leader's line is the runner-up
    assert field_marks(700, [700, 700, 690, 688, 685, 684, 680, 679]) == (700.0, 688.25)
    assert field_marks(690, FIELD10[:7]) is None


def test_a_trial_averages_its_lines_like_its_scores():
    rows = [nat_row(682, 1), nat_row(678, 2), nat_row(686, 3), nat_row(600, 4)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.best_other == 685.33 and r.top8_mean == 680.04   # (690, 686, 680) and (683, 679, 678.125)
    assert round(r.score - r.best_other, 2) == r.gap_leader and round(r.score - r.top8_mean, 2) == r.gap_top8


def test_lines_skip_the_rounds_the_gaps_skip():
    rows = [nat_row(682, 1), nat_row(FLOOR - 1, 2), nat_row(686, 3)]
    [r] = build_national_rounds(rows, {}, TRIAL_FIELDS)
    assert r.best_other == 685.0 and r.top8_mean == 680.56


def test_no_field_means_no_lines():
    [r] = build_national_rounds([nat_row(682, 1)], {})
    assert r.best_other is None and r.top8_mean is None


def test_an_international_line_is_the_world_field():
    row = {"aai_id": "AAI-1", "competition_id": 14535, "competition": "Madrid WC", "day": DAY,
           "level": "World Cup", "event_id": 3, "bow_style": "Recurve", "gender": "Male",
           "age_level": "Senior", "distance_m": 70, "total": 691, "score_1": 345,
           "distances_recorded": 2, "rank": 2}
    [r] = build_international_rounds([row], {}, {("w:3", 1): [695, 691, 690, 688, 686, 685, 684, 683, 680]})
    assert r.best_other == 695.0 and r.top8_mean == 687.75
```

In `tests/test_webapp_documents.py`, add `"best_other", "top8_mean"` to the asserted result-row key set.

- [ ] **Step 2: Run them and watch them fail.** Run `& "…python.exe" -m pytest -q tests/test_webapp_facts.py tests/test_webapp_documents.py`. Expect an ImportError for `field_marks` and a failing key set.

- [ ] **Step 3: Implement in `webapp_publisher/facts.py`.**

  In `Round`, after `gap_top8`:

```python
    best_other: float | None = None  # the best score among the others in the field, averaged like the score
    top8_mean: float | None = None   # the mean of the field's top 8, averaged like the score
```

  Replace `field_gaps` and `_gap` with:

```python
def field_marks(total: int | None, field: Sequence[int] | None) -> tuple[float, float] | None:
    """(best score among the other archers, mean of the field's top 8) for one counted score.

    When the archer led, the best other score is the runner-up's, so a win
    shows as a margin above it and a tie for the top as no margin at all.
    """
    if total is None or not field or len(field) < MIN_FIELD or total not in field:
        return None
    others = list(field)
    others.remove(total)
    return float(others[0]), fmean(field[:TOP_N])


def field_gaps(total: int | None, field: Sequence[int] | None) -> tuple[float, float] | None:
    """(gap to the leader, gap to the top-8 mean): the score minus each of its field marks."""
    marks = field_marks(total, field)
    return None if marks is None else (total - marks[0], total - marks[1])


def _gap(fields: FieldTable, key: tuple[str, int], total: int | None,
         single: bool) -> tuple[float, float, float, float] | None:
    """(gap to the leader, gap to the top-8 mean, best other score, top-8 mean) for one round."""
    marks = None if single else field_marks(total, fields.get(key))
    if marks is None:
        return None
    best, top8 = marks
    return total - best, total - top8, best, top8
```

  In `_merge`'s counted branch, replace the two `gap_…=` arguments with the four averaged components:

```python
        def mean_of(k: int) -> float | None:
            return round(fmean(g[k] for g in measured), 2) if measured else None
        return Round(**fields, score=round(fmean(t for t, _ in counted), 2),
                     rounds=len(counted), rank=final_rank,
                     rank_calculated=final_rank is not None and printed_rank is None,
                     gap_leader=mean_of(0), gap_top8=mean_of(1),
                     best_other=mean_of(2), top8_mean=mean_of(3))
```

  In `webapp_publisher/documents/archer.py` `result_row`, add `"best_other": r.best_other, "top8_mean": r.top8_mean`.

- [ ] **Step 4: Run the tests.** Run the two files, then the full `-m pytest -q`. All must pass, including every Task 1 gap test unchanged.

- [ ] **Step 5: Publish locally and check the invariant.**
  1. Run `& "…python.exe" -m webapp_publisher --dry-run`. Expect no REFUSED block and `unrated: 0`.
  2. Run `& "…python.exe" -m webapp_publisher`.
  3. Run this read-only query through a scratch script (in the session scratchpad, never committed). Expect `leader_off = 0`, `top8_off = 0` and `with_line = with_gap`:

```sql
select count(*) filter (where r->>'gap_leader' is not null) as with_gap,
       count(*) filter (where r->>'best_other' is not null) as with_line,
       count(*) filter (where r->>'gap_leader' is not null and abs((r->>'score')::numeric
             - (r->>'best_other')::numeric - (r->>'gap_leader')::numeric) > 0.02) as leader_off,
       count(*) filter (where r->>'gap_top8' is not null and abs((r->>'score')::numeric
             - (r->>'top8_mean')::numeric - (r->>'gap_top8')::numeric) > 0.02) as top8_off
from webapp.documents d,
     jsonb_array_elements(d.doc->'categories') c,
     jsonb_array_elements(c->'results') r
where d.kind = 'archer';
```

  Also put Dhiraj's (AAI-2416) RM70 rows for 1 Mar 2025 and 19 Feb 2025 in the report: score, best_other, top8_mean and gap_leader.

- [ ] **Step 6: Commit.** Commit `facts.py`, `documents/archer.py` and the two test files, with a full sentence and the trailer.

---

### Task 6: The "vs leader" chart view

**Files:**
- Create: `webapp/src/charts/LeaderLines.tsx`
- Modify: `webapp/src/types.ts`, `webapp/src/lib/format.ts`, `webapp/src/pages/Archer.tsx`, `webapp/src/styles/tokens.css`, `webapp/src/styles/app.css`
- Test: `webapp/tests/format.test.ts`

**Interfaces:**
- Consumes: the result-row keys `best_other`, `top8_mean` and `gap_leader`.
- Produces: `gapPhrase(v)`, `LeaderLines`, and the `chart=field` URL value.

- [ ] **Step 1: Write the failing test.** Add `gapPhrase` to the import in `webapp/tests/format.test.ts`, and add inside `describe("format")`:

```ts
  it("puts a gap to the leader into words", () => {
    expect(gapPhrase(3)).toBe("led by 3");
    expect(gapPhrase(0)).toBe("tied for the lead");
    expect(gapPhrase(-0.04)).toBe("tied for the lead");
    expect(gapPhrase(-10.33)).toBe("10.3 behind the leader");
    expect(gapPhrase(null)).toBe(DASH);
    expect(gapPhrase(undefined)).toBe(DASH);
  });
```

- [ ] **Step 2: Run it and watch it fail.** Run `npm --prefix webapp test`.

- [ ] **Step 3: Implement.**

  `webapp/src/lib/format.ts`, after `fmtGap`:

```ts
/** A gap to the leader in words: "led by 3", "tied for the lead", "10.3 behind the leader". */
export function gapPhrase(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  const text = fmtScore(Math.abs(v));
  if (text === "0" || text === "0.0") return "tied for the lead";
  return v > 0 ? `led by ${text}` : `${text} behind the leader`;
}
```

  `webapp/src/types.ts`, in `ResultRow`: add `best_other: number | null; top8_mean: number | null;`.

  `webapp/src/charts/LeaderLines.tsx` (new):

```tsx
import { scaleLinear, scaleUtc } from "d3-scale";
import { area, line } from "d3-shape";
import { useEffect, useId, useState } from "react";
import { MONTHS, fmtDate, fmtScore, gapPhrase } from "../lib/format";
import type { ResultRow } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 24, t: 16, b: 30 };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

interface Mark { r: ResultRow; t: number; score: number; best: number; top8: number | null }

/** Their score and the best score of everyone else at each competition, with the gap between shaded. */
export function LeaderLines({ results, filter }: { results: ResultRow[]; filter: string }) {
  const clip = `ll${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, results]);
  // Chronological order is the drawing order, not a statistic.
  const marks: Mark[] = results
    .filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor && !r.single_distance && r.best_other != null)
    .map((r) => ({ r, t: utc(r.day).getTime(), score: r.score as number, best: r.best_other as number, top8: r.top8_mean ?? null }))
    .sort((a, b) => a.t - b.t);
  if (marks.length === 0) return <p className="empty">No competition with a field of 8 or more for this filter.</p>;

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = marks.flatMap((m) => (m.top8 === null ? [m.score, m.best] : [m.score, m.best, m.top8]));
  const lo = Math.floor((Math.min(...values) - 5) / 10) * 10;
  const hi = Math.ceil((Math.max(...values) + 5) / 10) * 10;
  const times = marks.map((m) => m.t);
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const X = (m: Mark) => x(m.t);
  const athlete = line<Mark>().x(X).y((m) => y(m.score))(marks) ?? "";
  const rest = line<Mark>().x(X).y((m) => y(m.best))(marks) ?? "";
  const withTop8 = marks.filter((m) => m.top8 !== null);
  const top8 = line<Mark>().x(X).y((m) => y(m.top8 as number))(withTop8) ?? "";
  const band = area<Mark>().x(X).y0((m) => y(m.best)).y1((m) => y(m.score))(marks) ?? "";
  const above = area<Mark>().x(X).y0(M.t).y1((m) => y(m.best))(marks) ?? "";
  const below = area<Mark>().x(X).y0((m) => y(m.best)).y1(H - M.b)(marks) ?? "";
  const shown = active !== null && active < marks.length ? marks[active] : null;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Score and the leader's score over time: ${marks.length} competitions`}>
      <defs>
        <clipPath id={`${clip}-up`}><path d={above} /></clipPath>
        <clipPath id={`${clip}-down`}><path d={below} /></clipPath>
      </defs>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">
          {MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}
        </text>
      ))}
      <path className="band-led" d={band} clipPath={`url(#${clip}-up)`} />
      <path className="band-behind" d={band} clipPath={`url(#${clip}-down)`} />
      {withTop8.length > 1 && <path className="t8l" d={top8} />}
      <path className="restl" d={rest} />
      <path className="athl" d={athlete} />
      {marks.map((m, i) => {
        const label = `${m.r.competition}, ${fmtDate(m.r.day)}: ${fmtScore(m.score)}, ${gapPhrase(m.r.gap_leader)}`;
        return (
          <circle key={`${m.r.competition_id}:${m.r.day}:${i}`} className={m.r.archive === "national" ? "pn" : "pi"}
            cx={X(m)} cy={y(m.score)} r={4.2} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {shown && (() => {
        const px = X(shown);
        const py = y(shown.score);
        const tipW = 270;
        const tipH = 62;
        const gap = 10;
        const tipX = Math.min(Math.max(px - tipW / 2, M.l), W - M.r - tipW);
        const over = py - gap - tipH;
        const tipY = over < M.t ? py + gap : over;
        const name = shown.r.competition.length > 30 ? `${shown.r.competition.slice(0, 30)}…` : shown.r.competition;
        const other = (shown.r.gap_leader ?? 0) > 0 ? "Runner-up" : "Leader";
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>{fmtScore(shown.score)} · {gapPhrase(shown.r.gap_leader)}</text>
            <text x={tipX + 10} y={tipY + 34}>{other} {fmtScore(shown.best)} · top-8 average {fmtScore(shown.top8)}</text>
            <text x={tipX + 10} y={tipY + 50}>{fmtDate(shown.r.day)} · {name}</text>
          </g>
        );
      })()}
    </svg>
  );
}
```

  `webapp/src/pages/Archer.tsx`:
  - Import `LeaderLines`.
  - `view` also accepts `"field"`:
    `const view = chartParam === "leader" || chartParam === "top8" || chartParam === "field" ? chartParam : "score";`
  - `gapMedian` only for the two gap views:
    `const gapMedian = view === "leader" ? g?.leader ?? null : view === "top8" ? g?.top8 ?? null : null;`
  - Headings: "Score history" / "Score and the leader" / "Gap to the leader" / "Against the top 8", for `score` / `field` / `leader` / `top8`. Use a small const map outside the component, rather than nesting ternaries further.
  - The switch has four entries, in this order: `["score", "Score"], ["field", "vs leader"], ["leader", "Gap to leader"], ["top8", "vs top 8"]`.
  - The render becomes `view === "score" ? (…existing…) : view === "field" ? (…new…) : (…existing gap block…)`, where the new block is:

```tsx
            <>
              <p className="sub">Their score against the best score of everyone else in the same field, shaded where they led or trailed</p>
              <div className="legend">
                <span><i className="lg-line" />{data.name}</span>
                <span><i className="lg-lead" />Leader · the runner-up when they led</span>
                <span><i className="lg-t8" />Top-8 average</span>
                <span><i className="lg-led" />Led</span>
                <span><i className="lg-behind" />Behind</span>
              </div>
              <LeaderLines results={category.results} filter={filter} />
            </>
```

  `webapp/src/styles/tokens.css`: add a `--lead` token to **both** theme blocks. Night uses `--lead: #6CB6FF;`, because the night theme's `--series` (the archer's own colour) is already gold. Light uses `--lead: #A86B00;`, an amber readable on white.
  Compute the WCAG contrast of each against its theme's `--card`, and of the light `--series` against the light `--card`. Every value must be at least 3:1, since these are graphics. Report the numbers. If one misses, darken or lighten it until it passes, and say so.

  `webapp/src/styles/app.css`, after the chart marks:

```css
.athl { fill: none; stroke: var(--series); stroke-width: 2.4; stroke-linejoin: round; stroke-linecap: round; }
.restl { fill: none; stroke: var(--lead); stroke-width: 2.4; stroke-linejoin: round; stroke-linecap: round; }
.t8l { fill: none; stroke: var(--ink2); stroke-width: 1.4; stroke-dasharray: 4 4; }
.band-led { fill: var(--series); opacity: .22; }
.band-behind { fill: var(--lead); opacity: .18; }
```

  After `.lg-zero`:

```css
.lg-lead { width: 16px; height: 3px; background: var(--lead); border-radius: 2px; }
.lg-t8 { width: 16px; border-top: 2px dashed var(--ink2); }
.lg-led, .lg-behind { width: 12px; height: 10px; }
.lg-led { background: var(--series); opacity: .45; }
.lg-behind { background: var(--lead); opacity: .4; }
```

- [ ] **Step 4: Run the gates.** Run `npm --prefix webapp run typecheck`, `npm --prefix webapp test` and `npm --prefix webapp run build`. All must be clean.

- [ ] **Step 5: Commit.** Commit `webapp/src` and `webapp/tests/format.test.ts`, with a full sentence and the trailer.

---

### Task 7 (controller): browser check of the new view

1. Dhiraj, `/archer/AAI-2416?cat=RM70&chart=field`:
   - The four-way switch shows "vs leader" pressed, and the heading reads "Score and the leader".
   - The 1 Mar 2025 point (673) sits above the leader line by 3 (tooltip: "673 · led by 3", "Runner-up 670 …").
   - World Cup points sit below the line.
2. The shading is the archer's colour where they led and the leader's colour where they trailed. The shading swaps cleanly where the lines cross.
3. The filter redraws the chart. "All national" shows only national points. The tooltip clears on filter change.
4. Both themes: the leader line and shading are legible; the athlete line is gold in night and blue in light.
5. At 375 px: the switch wraps, the legend wraps, and there is no horizontal page scroll.
