# Cross-benchmark view — design

**Date** 2026-10-05 · **Status** awaiting operator review · **Scope** one section on the
existing archer page. No new page, no change to any published rating.

## 1. Why

The rating measures an archer against exactly one benchmark row, chosen by their age
category and the distance they shot. That is correct for rating them, and it is what
makes the number comparable year to year. But it answers only one question.

The operator wants a second: **how does this archer read once the age allowance is
removed?** A 17-year-old rated 62 against under-18 anchors is not the same archer as a
senior rated 62, and a selector choosing between them needs to see that.

## 2. Decisions

| # | decision |
|---|---|
| D1 | A **section on the archer page**, not a new page. |
| D2 | **One archer against several yardsticks** — not several archers on one yardstick. |
| D3 | **Strictly a what-if.** It never changes the published rating, rank, card or squad. |
| D4 | The yardstick may change; **the distance may not**. |
| D5 | Same bow style and same gender. Only the age band varies. |
| D6 | Computed in Python at publish time, through the existing conversion — never reimplemented. |

## 3. The rule that makes this valid, and its limit (D4)

A benchmark row is tied to a distance, because it is built from the scores that qualify
at that distance:

| | U-18 | U-21 | Senior |
|---|---|---|---|
| Compound | 50m | 50m | 50m |
| Recurve | **60m** | 70m | 70m |

So swapping the *yardstick* compares the same round against a harder standard, which is
meaningful. Swapping the *distance* compares different rounds, which is not — it is the
error `analysis/categories.py` already exists to prevent, and this view must not
reintroduce it by the back door.

The eligible yardsticks for an archer are therefore every benchmark row sharing their
bow style, gender **and distance**, differing only in age band.

**The limit this imposes, stated plainly.** At 60m only the U-18 row exists, because
seniors do not shoot 60m. So a recurve archer at 60m has exactly one yardstick and
nothing to compare against — **570 of 2,588 rated category-rows, 22%**. Those are
largely the under-18 recurve archers, which is the very group the operator's example
named. The section must say so in words rather than render an empty panel.

Measured eligibility:

| category | yardsticks | rated rows |
|---|---|---|
| CM50, CW50 | 3 (U-18, U-21, Senior) | 656, 482 |
| RM70, RW70 | 2 (U-21, Senior) | 536, 344 |
| RM60, RW60 | 1 — nothing to compare | 302, 268 |

## 4. What it shows

For the archer's selected category, one small table:

- **One column of scores.** Peak, Consistency and Form are unchanged by the yardstick —
  only their conversion to points changes. Showing the score once makes that visible and
  stops a reader thinking the archer shot differently.
- **One column of points per eligible yardstick**, the archer's own marked as theirs.
- **A Final Points row** per yardstick, with the world-level band it falls in.

An absent measure stays absent in every column; it is absent because the archer has too
few rounds, which no yardstick changes.

Where only one yardstick exists, the table is replaced by a sentence naming the reason:
no other age band shoots this distance.

## 5. Where it is computed (D6)

In `webapp_publisher`, at publish time, into the archer document. Not in the browser:
the anchors live in the benchmark workbook and the conversion lives in
`analysis.scoring.score_to_points`. Reimplementing either in TypeScript would create a
second implementation of the points model.

That is not a hypothetical concern. This project has already shipped two such
divergences and caught both in review — the VBF dossier computing its own rating
arithmetic, and the publisher pinning its own tail model. The rule stands: **one
computation, reused.**

The section therefore calls the same `score_to_points` and the same model weights and
renormalisation that produced the published rating.

### Published shape

Each archer category gains:

```
cross_benchmark: {
  own: "<the archer's own row label>",
  rows: [ { label, band, peak, consistency, form, final, coverage } ],
}
```
or `null` when fewer than two yardsticks are eligible, with the page writing the reason
from the category's distance.

`coverage` is published because it is computed here, from which measures existed — the
page cannot derive it. The world-level band is **not** published: the site already has
`worldLevel()` and publishing it too would be a second place that decides where the
bands fall, which is the duplication §5 exists to prevent.

## 6. The invariant that proves it (D3, D6)

**The archer's own column must equal their published rating exactly.**

This is the whole correctness argument in one assertion. If the section's own-yardstick
figures ever differ from `rating.final_points`, the view is a second implementation and
the test says so. It is cheap, it is total, and it is the check that would have caught
both of this project's earlier divergences on the day they landed.

## 7. Testing

- **The invariant above**, over every archer in the published run — not a sample.
- A compound archer has three columns; a recurve 70m archer two; a recurve 60m archer
  none, and gets the explanation.
- Swapping the yardstick changes the points but **never** the scores.
- The zero floor applies per row, so an archer may read 0 against senior anchors and
  non-zero against their own. That is the point of the view, not a defect.
- Renormalisation holds per column when Consistency or Form is absent.
- No published rating, rank, card, leaderboard row or squad figure changes. Assert the
  documents are otherwise byte-identical to the run before.

## 8. Out of scope

- **Cross-gender comparison.** Scoring a woman against men's anchors is a different and
  more loaded question than the one asked.
- **Cross-distance comparison**, for the reason in §3.
- **Ranking archers against each other on a shared yardstick.** That was the alternative
  reading of the request and the operator chose against it; it would be a different
  feature, on the leaderboard rather than here.
