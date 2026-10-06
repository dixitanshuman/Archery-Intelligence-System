"""What v2 did to every archer's rating, against what the design predicted.

Reads the v1 baseline and recomputes under v2, then prints the figures the
design spec commits to in section 10. A mismatch means either the
implementation or the spec is wrong - find out which before publishing.

Two measurements are easy to define wrongly, so each is printed under every
definition it could mean, labelled so they cannot be confused:

* "Peak and Consistency identical" is about the SCORES. Peak and Consistency
  convert to points on different anchor rows, so identical scores almost never
  give identical points; identical points would be a coincidence of the anchor
  tables. Both are reported.
* "At exactly 0" is a property of ONE measure among the archers who HAVE that
  measure. An archer with no Consistency cannot be at zero on it. The share of
  all archers with at least one measure at zero is reported separately.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

GOLDEN = Path("tests/golden/rating_v1.json")
MEASURES = ("peak", "consistency", "form")


def _share(part: int, whole: int) -> str:
    return f"{part:>5} of {whole:<5} = {part / whole:6.1%}" if whole else f"{part:>5} of {whole:<5}"


def _raw_metrics(output) -> list:
    """Unrounded metrics, one per archer/category row (same rows as the ratings)."""
    from webapp_publisher.categories import category_key

    out = []
    for book in output.workbooks:
        distance = int(book.group.distance.rstrip("m"))
        for row in book.athletes:
            if category_key(book.group.event, row.gender, distance) is not None:
                out.append(row.metrics)
    return out


def main() -> None:
    os.environ["DOCEX_RATING_MODEL"] = "v2"
    from scripts.capture_rating_golden import AS_AT
    from webapp_publisher.rating import ratings_from_pipeline, run_pipeline

    print(f"as at {AS_AT}, model v2 (run date {date.today()})")
    old = {(r["id"], r["cat"]): r for r in json.loads(GOLDEN.read_text(encoding="utf-8"))}
    output = run_pipeline(AS_AT)
    new = ratings_from_pipeline(output)
    raw = _raw_metrics(output)
    rows = list(new.values())
    total = len(rows)

    def pts(r: dict, m: str):
        return r[m]["points"]

    def score(r: dict, m: str):
        return r[m]["score"]

    print(f"\narcher/category rows        {total}")
    print(f"Consistency absent          {_share(sum(1 for r in rows if pts(r, 'consistency') is None), total)}   spec: 57.7%")
    print(f"Form absent                 {_share(sum(1 for r in rows if pts(r, 'form') is None), total)}   spec: 23.4%")

    # SCORES: the claim in the spec. Population = archers with both scores.
    both_scores = [m for m in raw if m.peak is not None and m.consistency is not None]
    same_score = sum(1 for m in both_scores if m.peak == m.consistency)
    # POINTS: a coincidence of the two anchor tables. Population = both points present
    # (an archer with a score but no benchmark row has a score and no points).
    both_points = [m for m in raw if m.peak_points is not None and m.consistency_points is not None]
    same_points_exact = sum(1 for m in both_points if m.peak_points == m.consistency_points)
    same_points_shown = sum(1 for m in both_points if round(m.peak_points, 1) == round(m.consistency_points, 1))
    print("\nPeak vs Consistency:")
    print(f"   identical SCORES         {_share(same_score, len(both_scores))}   spec: 40%   (archers with both scores)")
    print(f"   identical POINTS, exact  {_share(same_points_exact, len(both_points))}   (anchor coincidence, not the spec's claim)")
    print(f"   identical POINTS, at 1dp {_share(same_points_shown, len(both_points))}   (as the site displays them)")

    print("\nPoints at exactly 0, per measure, among archers who HAVE that measure:")
    for m in MEASURES:
        present = [r for r in rows if pts(r, m) is not None]
        zero = sum(1 for r in present if pts(r, m) == 0)
        print(f"   {m:<12}             {_share(zero, len(present))}   (absent: {total - len(present)})")
    any_zero = sum(1 for r in rows if any(pts(r, m) == 0 for m in MEASURES))
    print(f"at least one measure at 0   {_share(any_zero, total)}   of ALL archers")
    finals = [r for r in rows if r["final_points"] is not None]
    print(f"Final Points exactly 0      {_share(sum(1 for r in finals if r['final_points'] == 0), len(finals))}   of archers with a Final")
    print("   Final Points exactly 0, by category (the old 40.5% for `extend` was 70m only):")
    by_cat: dict[str, list] = {}
    for (_, cat), r in new.items():
        if r["final_points"] is not None:
            by_cat.setdefault(cat, []).append(r)
    for cat in sorted(by_cat, key=lambda c: -sum(1 for r in by_cat[c] if r["final_points"] == 0) / len(by_cat[c])):
        rs = by_cat[cat]
        print(f"      {cat:<6}               {_share(sum(1 for r in rs if r['final_points'] == 0), len(rs))}")
    r70 = [r for (_, cat), r in new.items() if cat.endswith("70") and r["final_points"] is not None]
    print(f"      all 70m             {_share(sum(1 for r in r70 if r['final_points'] == 0), len(r70))}")
    ranked = [r for r in finals if not r["provisional"]]
    prov = [r for r in finals if r["provisional"]]
    print(f"   Final 0, ranked (3+ comps) {_share(sum(1 for r in ranked if r['final_points'] == 0), len(ranked))}")
    print(f"   Final 0, provisional       {_share(sum(1 for r in prov if r['final_points'] == 0), len(prov))}")
    zeros = [r for r in finals if r["final_points"] == 0]
    print(
        f"   of the {len(zeros)} Final zeros: no Consistency {sum(1 for r in zeros if r['consistency']['points'] is None)}, "
        f"Peak alone {sum(1 for r in zeros if r['consistency']['points'] is None and r['form']['points'] is None)}, "
        f"one competition {sum(1 for r in zeros if r['competitions'] == 1)}, "
        f"two or fewer {sum(1 for r in zeros if r['competitions'] <= 2)}"
    )
    print(
        f"   absent by SCORE (not points): Consistency {sum(1 for r in rows if r['consistency']['score'] is None)}, "
        f"Form {sum(1 for r in rows if r['form']['score'] is None)}"
    )

    print("\nWhere points fall, per measure, among archers who have it (spec s5: '50% across 0-50'):")
    for m in MEASURES:
        present = [pts(r, m) for r in rows if pts(r, m) is not None]
        n = len(present)
        zero = sum(1 for p in present if p == 0)
        band = sum(1 for p in present if 0 < p < 50)
        top = sum(1 for p in present if p >= 50)
        print(f"   {m:<12} at 0 {zero / n:6.1%}   in (0,50) {band / n:6.1%}   at/above 50 (world #32) {top / n:6.1%}   n={n}")
    fp = [r["final_points"] for r in finals]
    n = len(fp)
    print(
        f"   {'final':<12} at 0 {sum(1 for p in fp if p == 0) / n:6.1%}   "
        f"in (0,50) {sum(1 for p in fp if 0 < p < 50) / n:6.1%}   "
        f"at/above 50 (world #32) {sum(1 for p in fp if p >= 50) / n:6.1%}   n={n}"
    )

    moved = []
    for key, r in new.items():
        if key in old and old[key]["final"] != r["final_points"]:
            moved.append((key[0], key[1], old[key]["final"], r["final_points"]))
    print(f"\nratings that changed        {len(moved)} of {total}")
    deltas = [n_ - o for _, _, o, n_ in moved if o is not None and n_ is not None]
    if deltas:
        print(f"mean change                 {sum(deltas) / len(deltas):+.1f} points")
        print(f"fell / rose                 {sum(1 for d in deltas if d < 0)} / {sum(1 for d in deltas if d > 0)}")
        print(f"largest rise                {max(deltas):+.1f}")
        print(f"largest fall                {min(deltas):+.1f}")
    print("\nten largest movers:")
    for i, c, o, n_ in sorted(moved, key=lambda m: -abs((m[3] or 0) - (m[2] or 0)))[:10]:
        print(f"   {i:<12} {c:<14} {o} -> {n_}")


if __name__ == "__main__":
    main()
