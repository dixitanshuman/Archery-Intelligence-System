# Rating model v2 — design

**Date** 2026-09-29 · **Status** approved for planning · **Supersedes** the
rating rules recorded on 2026-09-02.

## 1. Why

The rating (Final Points) is the number the whole system hangs off: the archer
page, the leaderboards, the squad, the player cards and the performance
workbooks all read it. The operator has revised the model. Three measures keep
their place in the calculation and two are renamed; each measure changes shape;
the points conversion gains a floor; and the final score stops being an equal
blend.

Every change below was decided by the operator on 2026-09-29. Where a decision
rested on evidence from the corpus, the evidence is recorded with it, so a
future revision can see what was true when the choice was made.

## 2. Decisions

| # | decision |
|---|---|
| D1 | Scores 50 or more below the world #32 score earn **0** points. |
| D2 | `Potential` is renamed **Peak**; `Average` is renamed **Consistency**. `Form` keeps its name. |
| D3 | Peak is the mean of the best **8** scores for seniors, **6** for U-21, **4** for U-18. |
| D4 | Consistency is a **trimmed mean**: drop 10% from each end. NA unless **4** remain (**3** for U-18). |
| D5 | Form is capped at the trailing **12 months** and takes the best **4** scores (**3** for U-18), recomputed daily. |
| D6 | Final Points is **Peak 35 / Consistency 25 / Form 40**, renormalised over the measures present. |
| D7 | Age category follows the **World Archery calendar-year rule**, not the date of birth. |
| D8 | The world benchmark anchors are **not** recomputed. |
| D9 | The previous model is kept and selectable, so the change can be reverted. |

## 3. The model object and the version switch (D9)

Every number this change introduces becomes a field on one frozen value object
in `analysis/scoring.py`:

```python
@dataclass(frozen=True, slots=True)
class RatingModel:
    key: str                                  # "v1" | "v2"
    peak_n: Mapping[str, int]                 # age category -> N
    form_n: Mapping[str, int]
    form_window_days: int | None              # None = no window, count only
    form_selects: str                         # "best" | "latest"
    trim_fraction: float                      # 0.0 = no trim
    consistency_min_kept: Mapping[str, int]
    tail: str                                 # points below the lowest anchor
    zero_below_bottom: float | None           # D1: points reach 0 this far below
    weights: Mapping[str, float]              # peak / consistency / form
```

Two instances are defined beside it. `V1` reproduces today's behaviour exactly
(best 4 for every category, plain mean, latest 4 with no window, `to-zero`
tail, equal weights). `V2` implements D1 and D3–D6. A `RATING_MODEL` setting in
`config.py`, overridable with `DOCEX_RATING_MODEL` and defaulting to `v2`,
selects between them.

Nothing outside `scoring.py` may hard-code a window, an N or a weight. Every
consumer — the workbooks, the publisher, the Method page's constants — reads
them from the selected model. That is what makes the revert a one-line change
plus a rebuild, and what lets the two models be run side by side for
comparison.

Today's commit is also tagged `rating-model-v1` before any change lands.

## 4. Age category (D7)

`analysis/categories.py` currently derives the category from completed years at
the run date. It changes to World Archery's rule (Book 2, §4.2): an athlete is

- **U-18** up to and in the calendar year of their 17th birthday,
- **U-21** up to and in the calendar year of their 20th birthday,
- **21 or above** thereafter.

Implemented as `today.year - dob.year`, so an archer born 15 November 2005 is
Senior from 1 January 2026, four months before their 21st birthday. Categories
change only on 1 January; the existing 05:30 daily publish picks that up with
no intervention.

**The displayed age does not change.** `Age` on the card and in the workbook
stays the true completed age from the date of birth. A card may therefore read
"age 20 · Senior", which is correct and which the Method page will explain.

**With no date of birth**, the level the athlete competed at gives only a
ceiling, because an archer may enter any event at or above their own level:

| level entered | category |
|---|---|
| Sub Junior | U-18 |
| Junior | U-21 |
| Senior | *none* — no benchmark, no rating |

This is narrower than today's behaviour, which reads a Senior entry as
"21 or above" and so risks benchmarking a 16-year-old against senior world
anchors.

### Evidence, and its limits

Tested against every national qualification entry carrying both a date of birth
and a competition date (15,951), counting entries in a category *younger* than
each rule allows:

| rule | exact matches | illegal entries |
|---|---|---|
| age at the competition date (current code) | 11,233 | 45 |
| World Archery calendar year (adopted) | 11,821 | 431 |
| age as on 1 January of the competition year | 10,525 | 12 |

The 431 figure initially looked like grounds to reject the calendar-year rule.
It is not: playing up is legal, so an entry above an archer's own category is
not evidence against the rule that sets that category. The corpus cannot
distinguish the three rules, and the decision was made on the written rule
instead.

## 5. Points conversion: the zero floor (D1)

A new tail model, `floor-below`, replaces `to-zero` as the default:

- at or below (*S*32 − 50) → **0 points**;
- between (*S*32 − 50) and *S*32 → a straight line from 0 to 50;
- at and above *S*32 → unchanged, the existing piecewise-linear anchors;
- at and above the 100 anchor → capped at 100, unchanged.

*S*32 is the score at the 50-point anchor, which is per category **and per
measure** — each measure has its own anchor row — so the floor is computed per
measure per category, never from a single shared number.

Should (*S*32 − 50) fall at or below zero, which no real benchmark does but a
malformed row could, the floor collapses to the existing `to-zero` line rather
than dividing by a non-positive span.

`to-zero` and `extend` both stay in the code, since `V1` uses `to-zero`.

Measured consequence on the current corpus (v2, run 2026-10-01), among
archers who have each measure:

| | at exactly 0 | in the 0–50 band | at or above world #32 |
|---|---|---|---|
| Peak (n = 2,589) | 23.0% | 48.7% | 28.4% |
| Consistency (n = 1,091) | 4.0% | 45.6% | 50.3% |
| Form (n = 1,984) | 15.0% | 44.1% | 40.9% |
| Final Points (n = 2,589) | 20.0% | 49.1% | 30.9% |

The approved version of this section said "19% of athletes land on exactly 0,
50% spread across the 0–50 band, 31% at or above world #32". That was wrong. It
came from a probe of the old, always-present Average score against the floor,
not from v2, and it is not a figure for any v2 measure: Consistency, which is
absent for the weak, sparse archers the floor would have zeroed, has only 4.0%
at zero. It does resemble the blended Final Points row (20 / 49 / 31), and that
resemblance is structural, not chance: of the 518 Final Points zeros, 489 have
no Consistency, 235 rest on Peak alone, 358 are single-competition archers and
463 have two or fewer. For a single-competition archer Peak, Form and the old
Average are all the same one score, so the old probe was accidentally a proxy
for Final Points at zero while never being valid for any individual measure.

The zeros are overwhelmingly provisional archers whose one round is more than a
year old: among **ranked** archers (three or more competitions) only 4.4% sit at
zero (55 of 1,257), against 34.8% of provisional archers (463 of 1,332).

**The comparison with `extend` was not like-for-like.** The 40.5% quoted for
`extend` was measured at 70m on the old Average. Measured the same way, v2's
Final Points at 70m is **28.0% at zero (246 of 880)**, so the margin over
`extend` is 28 against 40.5, not 20 against 40. (It is still not identical
quantities: the `extend` figure is the old Average, v2's is the blended Final
Points.) The spread by category is wide, and women's recurve is the worst:

| Final Points at exactly 0 | share |
|---|---|
| RW60 | 36.2% (97 of 268) |
| RW70 | 35.2% (121 of 344) |
| RM70 | 23.3% (125 of 536) |
| CW50 | 16.4% (79 of 483) |
| RM60 | 13.6% (41 of 302) |
| CM50 | 8.4% (55 of 656) |
| all 70m | 28.0% (246 of 880) |

The floor is still better than `extend` at 70m, but by about twelve points, not
twenty, and women's recurve at both distances sits at 35–36%, close to
`extend`'s figure. The operator chose the floor partly on the strength of this
comparison and should read it as stated here.

## 6. The three measures

All three are computed over the athlete's scores at one distance, which is
unchanged.

Each measure's *N* and minimum are looked up by the athlete's own age category.
An athlete who has **no** category — no date of birth and only a Senior entry,
per §4 — takes the senior values. Those athletes have no benchmark row and so
no points either way; the fallback exists only so their scores still appear in
the workbook rather than raising.

`RECENT_YEARS = 2` continues to bound Peak and Consistency. Widening
it was tested and rejected: at 3 years, or over all history, the share of
athletes with four or more rounds moves by one percentage point, because the
corpus itself is thin rather than the window being tight.

### Peak (D3) — was Potential

The mean of the best *N* scores in the window, *N* by the athlete's **own age
category**, not the benchmark category:

| category | N |
|---|---|
| 21 or above | 8 |
| U-21 | 6 |
| U-18 | 4 |

Fewer than *N* scores available → the mean of all of them, as today.

### Consistency (D4) — was Average

Sort the scores ascending, drop `floor(0.10 × n)` from **each** end, take the
mean of what remains. If fewer than the category's minimum remain, Consistency
is **NA**:

| category | minimum kept |
|---|---|
| 21 or above | 4 |
| U-21 | 4 |
| U-18 | 3 |

Two properties follow from `floor(0.10 × n)` and are intended, not accidental:
nothing is trimmed until *n* = 10, and below the minimum the measure is NA
rather than computed from a short sample.

NA is a real absence, carried as `None` all the way to the site, and never
substituted with a default. The workbook, the archer page and the leaderboards
show it blank.

### Form (D5)

Scores whose competition day falls within the trailing **365 days** of the run
date, then the mean of the **best** *N* of those:

| category | N |
|---|---|
| 21 or above | 4 |
| U-21 | 4 |
| U-18 | 3 |

No score in the window → Form is **NA**. The measure is recomputed on every
run, so the existing daily publish keeps it current without a scheduled job of
its own.

This introduces a second time window. `PerformancePipeline._recent` keeps the
two-year cut that feeds Peak and Consistency; Form applies its 365-day filter
within that, which is safe because the shorter window sits wholly inside the
longer one. Both cuts are computed from the same run date, so they cannot
disagree about which competitions exist.

Note the change of kind: Form was the mean of the *latest* N and becomes the
mean of the *best* N within a window. It is no longer a recency average; it is
a recent ceiling.

## 7. Final Points (D6)

The weighted mean of the measures that could be computed:

| measure | weight |
|---|---|
| Peak | 0.35 |
| Consistency | 0.25 |
| Form | 0.40 |

Missing measures are **renormalised, never defaulted** — the available weights
are rescaled to sum to one — which is the rule `reporting/rating.py` already
applies to its own components. The share of the model actually used is carried
alongside the number as a `coverage` field on the rating, from 0 to 1, and the
archer page states it whenever it is below 1, so a rating built from Peak and
Form alone says so. This is a new field on the published rating document and a
new line in the rating block; both are part of this change.

When no measure is available, Final Points is `None`, as today.

Measured on the current corpus: Consistency is NA for 57.7% of athletes and
Form for 23.4%, so renormalisation is the common case rather than the
exception. The alternative — NA propagating to Final Points — would unrate
three archers in five and empty most leaderboards.

## 8. The benchmark anchors are not recomputed (D8)

`benchmarks/statistics.py` derives each category's P/A/F anchors from world
archers' scores using best-4 / all / latest-4. Those definitions are **not**
changed to match §6. The operator's decision is that the benchmark is a fixed
scale: what a world rank is worth should not move because the archers' side of
the comparison was redefined.

**The consequence is recorded here so it is never mistaken for a bug.** The
athlete's Form is now the *best* 4 of a window while the benchmark's F anchor
is still the *latest* 4 of its sample. Had the anchors been mirrored, the world
#32 Form anchor would have risen by 6.4 points of score on average, and by 17
for Recurve Women seniors. Leaving them fixed therefore makes Form points run
high relative to a like-for-like comparison, by roughly six points of score,
and Form carries the largest weight. Final Points under v2 will read higher
than under v1 for most archers, and part of that rise is this effect rather
than any change in shooting.

Mirroring the anchors later is a change to `benchmarks/rules.py` and
`benchmarks/statistics.py` plus a benchmark rebuild. It is out of scope here.

## 9. The rename (D2)

`Potential → Peak` and `Average → Consistency` throughout: the Python API
(`metrics.peak`, `peak_points`, `consistency`, `consistency_points`), the
published JSON keys, `webapp/src/types.ts`, the rating block, the player card
stat (`POT` → `PEK`), the workbook column headers, the Method page and the
prose documentation.

**Three names deliberately do not change**, because they are a storage contract
rather than a label:

- the benchmark workbook's column codes `P(100)`, `A(75)`, `F(50)` — the
  supplied `Benchmarks.xlsx` uses them and the parser reads them by prefix;
- the Postgres enum `benchmark_measure`, with values `'P'`, `'A'`, `'F'`;
- the measure codes `"P"`, `"A"`, `"F"` used as dictionary keys between
  `load_benchmark_rows` and the pipeline.

Their *comments and display labels* are updated, so migration 0003's comment
and `MEASURES` both read "Peak" and "Consistency". A migration is needed for
the comment only; no rating is stored in Postgres, so there is no data
migration.

## 10. What this changes, measured

Recorded here as the acceptance expectations for the before/after diff, with
what `scripts/compare_rating_models.py` then measured under v2 (run 2026-10-01,
as at 2026-09-29, 2,596 archer/category rows). The "predicted" column is what
was believed before implementation; it is kept as it was written, and the rows
that were wrong are marked.

| observation | predicted before implementation | measured under v2 |
|---|---|---|
| athlete rows across the three workbooks | 2,596 | 2,596 |
| Consistency NA | 57.7% (U-18 57%, U-21 59%, Senior 57%) | 58.0% (1,505 of 2,596 by points; 1,504 by score; one archer has a score but no benchmark row) |
| Form NA — no round in 12 months | 23.4% | 23.4% by score (608 of 2,596, i.e. no round in 12 months); 23.6% by points (612), because four archers have a Form score but no benchmark row |
| points at exactly 0 under the new floor | **19% — wrong, see below** | Consistency **4.0%** (44 of 1,091 that have it); Peak 23.0% (595 of 2,589); Form 15.0% (297 of 1,984); at least one measure at 0: 23.5% of all archers (611 of 2,596); Final Points 20.0% (518 of 2,589) |
| Peak and Consistency identical — **by score** | 40% of rated athletes | 40.9% (447 of 1,092 with both scores) |
| Peak and Consistency identical — by points (not the claim) | not predicted | 5.4% exact (59 of 1,091); 5.8% at the one decimal the site displays (63) |
| ratings changed against the v1 baseline | not predicted | 2,562 of 2,596; mean −18.4 points; 2,032 fell, 530 rose; largest fall −46.9, largest rise +21.3 |

**Correction to the "19%" row.** The figure was wrong, and it was wrong about
the thing it claimed to measure. The pre-design probe applied the new floor to
the *old, always-present* Average score. Under v2 the sparse, weaker archers
who would have landed on zero have **no Consistency at all** (it is absent for
58% of rows), so they cannot score zero on it: among archers who have a
Consistency, 4.0% sit at exactly 0, not 19%. The share at zero depends on which
measure is meant — Peak 23.0%, Form 15.0%, Consistency 4.0% — and "a measure at
zero" across all archers is a fourth, different quantity (23.5%). The 19% was
neither of these. The blended Final Points sit at exactly 0 for 20.0% of rated
archers, close to 19%, and that is structural rather than chance (see section
5): the zeros are mostly single-competition archers, for whom Peak, Form and
the old Average are one and the same score. Among ranked archers (three or more
competitions) only 4.4% sit at zero. The section 5 distribution is reported per
measure because the 19% was never valid for any individual measure.

**Clarification of the "identical" row.** The claim is about the *scores*: for
40.9% of archers with both measures, Peak and Consistency are computed from the
very same mean, so one observation carries two measures' weight. It is not a
claim about points. Peak and Consistency convert score to points on *different
anchor rows* (each measure has its own), so identical scores almost never give
identical points; the 5.4% of archers whose points coincide is a coincidence of
the two anchor tables, and reading the row as "points identical" would
understate the problem roughly sevenfold.

The identical-scores row is a known weakness of the model as specified, not a defect in the
implementation. Below *n* = 10 nothing is trimmed, and a senior with eight or
fewer rounds has a best-8 equal to all of them, so both measures reduce to the
same mean — carrying 60% of that archer's Final Points on one number. It is
most acute for U-18 archers with exactly three rounds, where peak N (4) exceeds
the minimum kept (3), so the two measures coincide by construction. Two cheap
remedies exist should the operator want one later, each a single field on the
model object: trim at least one from each end once *n* ≥ 6, or lower U-18's
peak N below its consistency minimum. Neither is implemented now.

`Risers`, `Talent` and the `Watchlist` derive "rise = Form − Consistency". All
three already skip archers missing either measure, so those lists narrow to
archers with enough rounds to have a Consistency. No code change is required
for them to behave correctly, and the narrowing is an improvement: a
one-competition archer has no trend to report.

## 11. Components affected

| area | files |
|---|---|
| the model | `analysis/scoring.py`, `config.py` |
| category | `analysis/categories.py` |
| wiring | `analysis/pipeline.py` |
| workbook | `analysis/workbook.py`, `validate_performance.py` |
| publisher | `webapp_publisher/rating.py`, `documents/cards.py`, `documents/method.py` |
| site | `types.ts`, `RatingBlock.tsx`, `PlayerCard.tsx`, `Method.tsx` |
| reports | `reporting/rating.py`, `rules.py`, `metrics.py`, `insights.py`, `render.py`, `charts.py`, `i18n.py` |
| dossier | `vbf_dossier/data.py`, `vbf_dossier/render.py`, `build_vbf_performance.py` |
| labels only | `benchmarks/statistics.py`, `benchmarks/rules.py`, a new comment migration |
| tests | `test_analysis.py`, `test_benchmarks.py`, `test_reporting.py`, `test_webapp_*.py` |

## 12. Testing

Test-driven, in `tests/test_analysis.py` unless noted.

**Points conversion** — a score exactly at (*S*32 − 50) earns 0; one point above
earns more than 0; at *S*32 earns exactly 50; the midpoint earns 25; behaviour
at and above the anchors is unchanged from v1.

**Peak** — per-category N at 8/6/4; a category with fewer than N scores averages
all of them; N comes from the athlete's own category, not the benchmark
category. The discriminating case is a U-18 archer shooting 70m, who is
benchmarked as U-21 but must take peak N = 4.

**Consistency** — the trim count at *n* = 3, 4, 9, 10, 11, 20; NA below the
category minimum; a U-18 with exactly 3 scores returns a number while a senior
with 3 returns NA; the trim removes from both ends.

**Form** — a score 364 days old counts and one 366 days old does not; the best
N are taken, not the latest; NA when the window is empty; the window moves with
the run date.

**Final Points** — the weighted mean with all three present; renormalisation
with Consistency absent; with Form absent; `None` when all are absent; the
coverage figure reported alongside.

**Category** — a 31 December birthday and a 1 January birthday either side of
the promotion; the archer born 15 November 2005 is Senior on 29 September 2026;
no date of birth with a Sub Junior, a Junior and a Senior entry respectively.

**The switch** — selecting `v1` reproduces the current numbers exactly. This is
the regression test for the whole change: a golden file of today's ratings,
asserted to still hold under `v1`. It must be captured from the unmodified code
as the **first** step of implementation, before any other change lands;
captured afterwards it would prove nothing.

**End to end** — a full publish, then a before/after diff of every archer's
rating against §10's expectations.
