"""Talent ID: every rated archer under 21, how good for their age, and how fast they are rising.

Read from the archer documents, so nothing is computed twice. The rating is already
age-adjusted: the pipeline scores an under-21 archer against the world U21 anchors and
an under-18 against U18, so 75 means world youth #8 level at that age group. On top:

* **Top for age** - their best score of the last 12 months placed among every archer of
  the same age (whole years, today) with one in the same category. Needs 5 peers.
* **Rising** - the trend, points a year (Theil-Sen, the site's own), and form against
  their own level (Form points minus Consistency points).

Flags are published so the page only reads them.
"""

from __future__ import annotations

from collections import defaultdict

#: Under 21: the junior age groups the benchmarks recognise.
MAX_AGE = 20
#: Younger than this at a 50/60/70 m event is a roster date-of-birth error, not a prodigy: the
#: 2026-09 roster has archers "born" in 2021-22 (likely a registration date in the wrong field).
#: They are named for the operator and kept off the list, where a false age would mislead.
MIN_AGE = 10
MIN_PEERS = 5
TOP_FOR_AGE = 90.0          # percentile
RISING_PER_YEAR = 10.0      # score points a year
WORLD_LEVEL = 75.0          # rating: world #8 at their age group


def _best(category: dict) -> float | None:
    b = category["stats"].get("all", {}).get("best_12m")
    return b["score"] if b else None


def _percentile(value: float, peers: list[float]) -> float:
    """Share of the peers below, ties counting half: 100 is above them all."""
    below = sum(p < value for p in peers)
    level = sum(p == value for p in peers)
    return round(100 * (below + 0.5 * (level - 1)) / (len(peers) - 1), 1) if len(peers) > 1 else 100.0


def build_talent(archer_docs: list[dict]) -> dict:
    by_age: dict[tuple[str, int], list[float]] = defaultdict(list)
    for d in archer_docs:
        if d["age"] is None:
            continue
        for c in d["categories"]:
            best = _best(c)
            if best is not None:
                by_age[(c["key"], d["age"])].append(best)

    rows, suspect = [], []
    for d in archer_docs:
        if d["age"] is None or d["age"] > MAX_AGE:
            continue
        if d["age"] < MIN_AGE:
            if d["categories"]:
                suspect.append({"id": d["aai_id"], "name": d["name"], "age": d["age"], "dob": d.get("date_of_birth")})
            continue
        for c in d["categories"]:
            rating = c["rating"]
            if not rating or rating["final_points"] is None:
                continue
            stats = c["stats"].get("all", {})
            best = _best(c)
            peers = by_age.get((c["key"], d["age"]), [])
            placed = best is not None and len(peers) >= MIN_PEERS
            pct = _percentile(best, peers) if placed else None
            # Their place among the same-age archers: 1 + those with a better best score.
            age_rank = 1 + sum(p > best for p in peers) if placed else None
            trend = (stats.get("trend") or {}).get("per_year")
            form, consistency = rating["form"]["points"], rating["consistency"]["points"]
            rise = round(form - consistency, 1) if form is not None and consistency is not None else None
            flags = [f for f, on in (("world", rating["final_points"] >= WORLD_LEVEL),
                                     ("top_for_age", pct is not None and pct >= TOP_FOR_AGE),
                                     ("rising", trend is not None and trend >= RISING_PER_YEAR)) if on]
            rows.append({
                "id": d["aai_id"], "name": d["name"], "state": d["state"], "age": d["age"], "vbf": d["vbf"],
                "category": c["key"], "label": c["label"], "rating": rating["final_points"],
                "benchmark": rating.get("benchmark"), "provisional": rating["provisional"],
                "best": best, "age_pct": pct, "age_rank": age_rank, "peers": len(peers), "trend": trend, "rise": rise, "flags": flags,
            })
    rows.sort(key=lambda r: (-r["rating"], r["name"], r["category"]))
    suspect.sort(key=lambda s: (s["age"], s["name"]))
    return {"rows": rows, "max_age": MAX_AGE, "min_age": MIN_AGE, "suspect_dob": suspect, "thresholds": {
        "top_for_age": TOP_FOR_AGE, "top_share": round(100 - TOP_FOR_AGE, 1), "rising": RISING_PER_YEAR,
        "world": WORLD_LEVEL, "min_peers": MIN_PEERS}}
