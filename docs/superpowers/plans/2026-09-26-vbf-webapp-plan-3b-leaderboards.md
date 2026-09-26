# VBF Archery Webapp, Plan 3b: Leaderboards

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Leaderboards page with one table per category, ranked by the VBF rating (Final Points). The page:
- has filters for competition type, age (under 18, under 21, all) and state;
- can sort by any column;
- links every archer to their page;
- lists provisional archers (fewer than 3 competitions in 2 years) underneath, without a rank;
- carries the label "the VBF rating, not the AAI ranking".

**Architecture:** A new `webapp_publisher/documents/leaderboard.py` builds one `leaderboard` document per category and filter value from the archer documents already built. Each row's columns come from the archer's own filter block, so no number is computed twice. A `leaderboard/index` document lists the categories, their filters and their counts. The React page fetches the index, then one board. Age, state and sort only select and order rows. The Rank column always shows the published rank.

**Tech Stack:** as Plan 1.

**Spec:** [Part 1](../specs/2026-09-23-vbf-archery-webapp-design.md), section *Leaderboards*. Its table lists the six categories and the counts to compare against. It also uses the *Gap to the leader* column.

## Global Constraints

- **Every number is computed in Python.** The browser picks a board, then filters rows by age and state and orders them. Ordering is display only, and the Rank column always shows the published rank.
- **The rating is never touched.** It is read from the archer documents, which read it from the pipeline. A dry-run publish must show no REFUSED block and `unrated: 0`.
- **Leaderboard rules (spec):**
  - The six categories are RM70, RW70, RM60, RW60, CM50 and CW50.
  - An archer is on a category's board when the pipeline rated them there.
  - Rows are ranked by `final_points`, highest first, and ties share a rank.
  - Archers with fewer than 3 competitions are `provisional` and are listed separately, unranked.
  - A filter value's board holds only archers with a counted result of that type in the rating's 2-year window (`window_start`). Its columns come from the archer's block for that filter.
  - The rating itself ignores the filter.
  - Archers without a birth date appear only under "All ages".
- **Filter values:** exactly `all, national, nrt, trial, nationals, final_nrt, khelo, national_games, international, olympics, world_ch, world_cup, continental, other_intl`.
- **Theme tokens only** in CSS. Both themes, 1440 px and 375 px.
- **Never write, move or delete anything in `Results/`.** Never modify schema `public`. Never print `.env` or `webapp/.env`. Sign-in is switched off locally (`AUTH_MODE=off`, the operator's choice), so leave it alone.
- **How commands run:**
  - Run from the worktree root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`.
  - Python runs through PowerShell with `& "C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.venv\Scripts\python.exe"`.
  - npm runs through PowerShell as `npm --prefix webapp …`.
  - git runs as plain single commands in Bash, with no `&&`.
- **Commit messages** are a plain sentence in the repo's voice, ending with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the authoring model's name).

---

### Task 1: The leaderboard documents

**Files:**
- Create: `webapp_publisher/documents/leaderboard.py`, `tests/test_webapp_leaderboard.py`
- Modify: `webapp_publisher/runner.py`

**Interfaces:**
- Consumes the archer documents built in `runner.build_documents`:
  - `doc["aai_id"|"name"|"state"|"age"|"vbf"|"provisional_id"|"medals"|"categories"]`;
  - each category's `key`, `filters`, `rating` (`final_points`, `competitions`, `provisional`) and `stats[value]` (`best_12m`, `recent_avg`, `elimination`, `qual_arrow_avg`, `gap`);
  - `Round` facts and `stats.window_start`.
- Produces:
  - `LEADERBOARD_CATEGORIES`, `active_filters`, `leaderboard_row`, `build_leaderboards` and `leaderboard_index`;
  - documents of kind `leaderboard`, key = category and filter = value, shaped `{"category", "label", "filter", "ranked": [row], "provisional": [row], "states": [str]}`;
  - `leaderboard/index/all`, shaped `{"categories": [{"key", "label", "filters", "ranked", "provisional"}]}`.
  - A row is `{"id", "name", "state", "age", "vbf", "prov_id", "rating", "competitions", "provisional", "rank", "best_12m", "recent_avg", "medals", "win_pct", "arrow_avg", "gap"}`.

- [ ] **Step 1: Write the failing tests.** Create `tests/test_webapp_leaderboard.py`:

```python
"""The leaderboards: who is on a board, in what order, and what each column shows."""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.leaderboard import (active_filters, build_leaderboards,
                                                     leaderboard_index)
from webapp_publisher.facts import Round

TODAY = date(2026, 9, 23)
NRT = ("all", "national", "nrt")


def block(best=None, recent=None, win=None, arrow=None, gap=None):
    return {"best_12m": {"score": best, "day": "2026-05-15", "competition": "C"} if best else None,
            "recent_avg": {"value": recent, "n": 4} if recent else None,
            "elimination": {"win_pct": win} if win is not None else None,
            "qual_arrow_avg": {"value": arrow, "rounds": 4} if arrow else None,
            "gap": {"leader": gap, "top8": 1.0, "led": 1, "n": 3} if gap is not None else None}


def doc(aai, name, points, comps, *, key="RM70", filters=NRT, state="Delhi", age=25, **blk):
    return {"aai_id": aai, "name": name, "state": state, "age": age, "vbf": aai == "A",
            "provisional_id": False, "medals": {"gold": 1, "silver": 0, "bronze": 2},
            "categories": [{"key": key, "filters": list(filters),
                            "rating": ({"final_points": points, "competitions": comps, "provisional": comps < 3}
                                       if points is not None else None),
                            "stats": {v: block(**blk) for v in filters}}]}


DOCS = [doc("A", "Asha", 80.0, 5, best=680.0, recent=675.5, win=60.0, arrow=9.38, gap=-4.0),
        doc("B", "Bala", 85.0, 4), doc("C", "Chitra", 80.0, 3, state="Goa", age=17),
        doc("D", "Dev", 90.0, 2, age=None)]
ACTIVE = {(x, "RM70", v) for x in "ABCD" for v in NRT}


def boards(docs=DOCS, active=ACTIVE):
    return {(k, v): d for k, v, d in build_leaderboards(docs, active)}


def test_ranked_by_rating_ties_share_a_rank_and_provisional_sits_apart():
    b = boards()[("RM70", "all")]
    assert [(r["id"], r["rank"]) for r in b["ranked"]] == [("B", 1), ("A", 2), ("C", 2)]
    assert [(r["id"], r["rank"], r["provisional"]) for r in b["provisional"]] == [("D", None, True)]
    assert b["label"] == "Recurve Men · 70 m" and b["filter"] == "all" and b["states"] == ["Delhi", "Goa"]


def test_a_row_carries_the_archers_numbers_for_that_filter():
    [asha] = [r for r in boards()[("RM70", "nrt")]["ranked"] if r["id"] == "A"]
    assert asha == {"id": "A", "name": "Asha", "state": "Delhi", "age": 25, "vbf": True, "prov_id": False,
                    "rating": 80.0, "competitions": 5, "provisional": False, "rank": 2,
                    "best_12m": 680.0, "recent_avg": 675.5, "medals": {"gold": 1, "silver": 0, "bronze": 2},
                    "win_pct": 60.0, "arrow_avg": 9.38, "gap": -4.0}


def test_a_filter_board_holds_only_archers_active_in_it():
    active = ACTIVE - {("A", "RM70", "nrt")}
    b = boards(active=active)
    assert "A" not in {r["id"] for r in b[("RM70", "nrt")]["ranked"]}
    assert "A" in {r["id"] for r in b[("RM70", "all")]["ranked"]}


def test_unrated_archers_and_other_categories_have_no_board():
    b = boards([doc("E", "Esha", None, 0), doc("F", "Farah", 70.0, 4, key="RM30")],
               {("E", "RM70", "all"), ("F", "RM30", "all")})
    assert b == {}


def test_the_index_lists_each_category_with_its_filters_and_counts():
    assert leaderboard_index(build_leaderboards(DOCS, ACTIVE)) == {"categories": [
        {"key": "RM70", "label": "Recurve Men · 70 m", "filters": ["all", "national", "nrt"],
         "ranked": 3, "provisional": 1}]}


def test_active_means_a_counted_result_in_the_rating_window():
    def r(day, score=680.0, **kw):
        return Round(aai_id="A", archive="national", event_id=f"n:{day}", competition_id=f"n:{day}",
                     competition="C", day=date.fromisoformat(day), category="RM70", filters=NRT,
                     score=score, rounds=1, rank=None, **kw)
    assert active_filters([r("2026-01-10")], today=TODAY) == {("A", "RM70", v) for v in NRT}
    assert active_filters([r("2024-01-10")], today=TODAY) == set()
    assert active_filters([r("2026-01-10", 350.0, below_floor=True)], today=TODAY) == set()
```

- [ ] **Step 2: Run them and watch them fail.** Run `& "…python.exe" -m pytest -q tests/test_webapp_leaderboard.py`.

- [ ] **Step 3: Implement.** Create `webapp_publisher/documents/leaderboard.py`:

```python
"""The leaderboards: one document per category and filter value, plus an index.

Every archer the rating pipeline rated in a category, placed by Final Points,
which ignores the filter (spec). A filter value's board holds only the archers
with a counted result of that type in the rating's 2-year window, and each
column comes from that archer's own block for the filter, so nothing is
computed twice. Ranked from 3 competitions; below that an archer is listed as
provisional, without a rank. Ties share a rank.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Iterable

from webapp_publisher.categories import category_label
from webapp_publisher.facts import Round
from webapp_publisher.filters import FILTERS
from webapp_publisher.stats import window_start

#: The six categories the spec ranks.
LEADERBOARD_CATEGORIES = ("RM70", "RW70", "RM60", "RW60", "CM50", "CW50")


def active_filters(rounds: Iterable[Round], *, today: date) -> set[tuple[str, str, str]]:
    """(AAI id, category, filter value) for every counted result in the rating window."""
    start = window_start(today)
    return {(r.aai_id, r.category, value)
            for r in rounds if r.counts and r.day >= start for value in r.filters}


def _value(block: dict | None, field: str):
    return block[field] if block else None


def leaderboard_row(doc: dict, category: dict, value: str) -> dict:
    stats = category["stats"][value]
    rating = category["rating"]
    return {
        "id": doc["aai_id"], "name": doc["name"], "state": doc["state"], "age": doc["age"],
        "vbf": doc["vbf"], "prov_id": doc["provisional_id"],
        "rating": rating["final_points"], "competitions": rating["competitions"],
        "provisional": rating["provisional"], "rank": None,
        "best_12m": _value(stats["best_12m"], "score"),
        "recent_avg": _value(stats["recent_avg"], "value"),
        "medals": doc["medals"],
        "win_pct": _value(stats["elimination"], "win_pct"),
        "arrow_avg": _value(stats["qual_arrow_avg"], "value"),
        "gap": _value(stats["gap"], "leader"),
    }


def _ranked(rows: list[dict]) -> list[dict]:
    ordered = sorted(rows, key=lambda r: (-r["rating"], r["name"]))
    rank, previous = 0, None
    for position, row in enumerate(ordered, 1):
        if row["rating"] != previous:
            rank, previous = position, row["rating"]
        row["rank"] = rank
    return ordered


def build_leaderboards(archer_docs: Iterable[dict], active: set[tuple[str, str, str]],
                       categories: tuple[str, ...] = LEADERBOARD_CATEGORIES) -> list[tuple[str, str, dict]]:
    """(category, filter value, document) for every board with at least one archer."""
    rows: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for doc in archer_docs:
        for category in doc["categories"]:
            key, rating = category["key"], category["rating"]
            if key not in categories or not rating or rating["final_points"] is None:
                continue
            for value in category["filters"]:
                if (doc["aai_id"], key, value) in active:
                    rows[(key, value)].append(leaderboard_row(doc, category, value))
    out = []
    for (key, value), board in sorted(rows.items()):
        out.append((key, value, {
            "category": key, "label": category_label(key), "filter": value,
            "ranked": _ranked([r for r in board if not r["provisional"]]),
            "provisional": sorted((r for r in board if r["provisional"]), key=lambda r: (-r["rating"], r["name"])),
            "states": sorted({r["state"] for r in board if r["state"]}),
        }))
    return out


def leaderboard_index(boards: list[tuple[str, str, dict]],
                      categories: tuple[str, ...] = LEADERBOARD_CATEGORIES) -> dict:
    """Each category that has an "all" board, its filter values in FILTERS order, and its counts."""
    by_key: dict[str, dict[str, dict]] = defaultdict(dict)
    for key, value, board in boards:
        by_key[key][value] = board
    return {"categories": [
        {"key": key, "label": category_label(key),
         "filters": [v for v in FILTERS if v in by_key[key]],
         "ranked": len(by_key[key]["all"]["ranked"]), "provisional": len(by_key[key]["all"]["provisional"])}
        for key in categories if "all" in by_key.get(key, {})
    ]}
```

In `webapp_publisher/runner.py`, `build_documents`:
- import `active_filters`, `build_leaderboards` and `leaderboard_index` from `webapp_publisher.documents.leaderboard`;
- after the search-index `documents.append(...)`, add:

```python
    boards = build_leaderboards(archer_docs, active_filters(facts.rounds, today=today))
    documents.extend(Document("leaderboard", key, value, board) for key, value, board in boards)
    documents.append(Document("leaderboard", "index", "all", leaderboard_index(boards)))
```

- add `"leaderboards": len(boards),` to `notes`.

- [ ] **Step 4: Run the new tests, then the full suite.** All must pass.

- [ ] **Step 5: Publish locally and compare with the spec's table.**
  1. Run `& "…python.exe" -m webapp_publisher --dry-run`. Expect no REFUSED block, `unrated: 0` and a `leaderboards` count.
  2. Run `& "…python.exe" -m webapp_publisher`.
  3. With a scratch script (session scratchpad, never committed), print for each category:
     - the index's ranked and provisional counts, next to the spec's national-only table (RM70 545/258, RW70 363/198, RM60 309/96, RW60 269/101, CM50 663/329, CW50 507/263, as archers/ranked);
     - the top 5 ranked rows of RM70 `all` (id, name, rating, rank);
     - the largest leaderboard document's size.

     International results add to the counts, so they may be higher. Explain any category more than 10% below the spec.

- [ ] **Step 6: Commit** the new module, the test and `runner.py`.

---

### Task 2: The Leaderboards page

**Files:**
- Create: `webapp/src/pages/Leaderboards.tsx`
- Modify: `webapp/src/types.ts`, `webapp/src/App.tsx`, `webapp/src/components/AppBar.tsx`, `webapp/src/styles/app.css`

**Interfaces:**
- Consumes the Task 1 documents through `useDoc("leaderboard", "index")` and `useDoc("leaderboard", cat, filter)`.
- Produces the route `/leaderboards?cat=&filter=&age=&state=&sort=`.

- [ ] **Step 1: Implement.** There is no new unit test: this is a presentation page, gated by typecheck and build plus the controller's walk.

`webapp/src/types.ts`, add:

```ts
export interface LeaderRow {
  id: string; name: string; state: string | null; age: number | null; vbf: boolean; prov_id: boolean;
  rating: number; competitions: number; provisional: boolean; rank: number | null;
  best_12m: number | null; recent_avg: number | null; medals: { gold: number; silver: number; bronze: number };
  win_pct: number | null; arrow_avg: number | null; gap: number | null;
}
export interface Leaderboard { category: string; label: string; filter: string; ranked: LeaderRow[]; provisional: LeaderRow[]; states: string[] }
export interface LeaderIndex { categories: { key: string; label: string; filters: string[]; ranked: number; provisional: number }[] }
```

`webapp/src/pages/Leaderboards.tsx`:

```tsx
import { Link, useSearchParams } from "react-router";
import { FilterBar } from "../components/FilterBar";
import { useDoc } from "../lib/api";
import { DASH, fmtArrow, fmtGap, fmtPct, fmtScore } from "../lib/format";
import type { LeaderIndex, LeaderRow, Leaderboard } from "../types";

type SortKey = "rank" | "name" | "age" | "rating" | "best_12m" | "recent_avg" | "competitions" | "win_pct" | "arrow_avg" | "gap";
const COLUMNS: { key: SortKey; label: string; title?: string }[] = [
  { key: "rank", label: "Rank" },
  { key: "name", label: "Archer" },
  { key: "age", label: "Age" },
  { key: "rating", label: "Rating", title: "Final Points: the VBF rating, which ignores the competition filter" },
  { key: "best_12m", label: "Best · 12 mo" },
  { key: "recent_avg", label: "Recent avg", title: "Mean of the latest 4 rounds" },
  { key: "competitions", label: "Comps", title: "Competitions in the rating's 2-year window" },
  { key: "win_pct", label: "Win %", title: "Elimination matches, from 6" },
  { key: "arrow_avg", label: "Arrow avg", title: "Qualification arrow average, last 12 months" },
  { key: "gap", label: "Gap to leader", title: "Median gap to the field's leader, last 2 years" },
];
const ASCENDING = new Set<SortKey>(["rank", "name", "age"]);
const AGES = [["all", "All ages"], ["u21", "Under 21"], ["u18", "Under 18"]] as const;

function inAge(row: LeaderRow, age: string): boolean {
  if (age === "all") return true;
  if (row.age === null) return false;
  return age === "u18" ? row.age < 18 : row.age < 21;
}

/** Display order only: the Rank column always shows the published rank. */
function ordered(rows: LeaderRow[], key: SortKey): LeaderRow[] {
  const up = ASCENDING.has(key);
  return [...rows].sort((a, b) => {
    const x = a[key];
    const y = b[key];
    if (x === y) return (a.rank ?? Infinity) - (b.rank ?? Infinity) || a.name.localeCompare(b.name);
    if (x === null) return 1;
    if (y === null) return -1;
    const cmp = typeof x === "string" ? x.localeCompare(String(y)) : Number(x) - Number(y);
    return up ? cmp : -cmp;
  });
}

function Row({ r, cat }: { r: LeaderRow; cat: string }) {
  return (
    <tr>
      <td className="n">{r.rank ?? DASH}</td>
      <td>
        <Link to={`/archer/${r.id}?cat=${cat}`}>{r.name}</Link>
        {r.vbf && <span className="tag vbf">VBF</span>}
        {r.prov_id && <span className="tag">not on roster</span>}
        <div className="dt">{r.state ?? DASH}</div>
      </td>
      <td className="n">{r.age ?? DASH}</td>
      <td className="n"><b>{fmtScore(r.rating)}</b></td>
      <td className="n">{fmtScore(r.best_12m)}</td>
      <td className="n">{fmtScore(r.recent_avg)}</td>
      <td className="n">{r.competitions}</td>
      <td className="n">{fmtPct(r.win_pct)}{r.win_pct !== null ? "%" : ""}</td>
      <td className="n">{fmtArrow(r.arrow_avg)}</td>
      <td className="n">{fmtGap(r.gap)}</td>
      <td className="n" title="National medals: gold · silver · bronze">{r.medals.gold} · {r.medals.silver} · {r.medals.bronze}</td>
    </tr>
  );
}

function BoardTable({ rows, cat, sort, onSort }: { rows: LeaderRow[]; cat: string; sort: SortKey; onSort: (key: SortKey) => void }) {
  if (rows.length === 0) return <p className="empty">No archer matches these filters.</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {COLUMNS.map((c) => (
              <th key={c.key} className={c.key === "name" ? "" : "n"} title={c.title}
                aria-sort={sort === c.key ? (ASCENDING.has(c.key) ? "ascending" : "descending") : "none"}>
                <button type="button" className="sort" onClick={() => onSort(c.key)}>{c.label}</button>
              </th>
            ))}
            <th className="n" title="National medals: gold · silver · bronze">Medals</th>
          </tr>
        </thead>
        <tbody>{rows.map((r) => <Row key={r.id} r={r} cat={cat} />)}</tbody>
      </table>
    </div>
  );
}

export function Leaderboards() {
  const [params, setParams] = useSearchParams();
  const index = useDoc<LeaderIndex>("leaderboard", "index");
  const cats = index.data?.categories ?? [];
  const cat = cats.find((c) => c.key === params.get("cat")) ?? cats[0];
  const requested = params.get("filter") ?? "all";
  const filter = cat && cat.filters.includes(requested) ? requested : "all";
  const board = useDoc<Leaderboard>("leaderboard", cat?.key, filter);
  const age = AGES.find(([k]) => k === params.get("age"))?.[0] ?? "all";
  const state = params.get("state") ?? "";
  const sort = COLUMNS.find((c) => c.key === params.get("sort"))?.key ?? "rank";

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v === null) next.delete(k); else next.set(k, v);
    }
    setParams(next, { replace: true });
  };

  if (index.loading) return <div className="loading">Loading the leaderboards…</div>;
  if (index.error || !cat) return <div className="problem">The leaderboards couldn't be loaded. Try again in a minute.</div>;

  const keep = (r: LeaderRow) => inAge(r, age) && (!state || r.state === state);
  const ranked = board.data ? ordered(board.data.ranked.filter(keep), sort) : [];
  const provisional = board.data ? ordered(board.data.provisional.filter(keep), sort) : [];
  const onSort = (key: SortKey) => update({ sort: key === "rank" ? null : key });

  return (
    <>
      <section className="board-head">
        <h1>Leaderboards</h1>
        <p>The VBF rating (Final Points), not the AAI ranking. The rating ignores the competition filter; every other column follows it.</p>
      </section>
      <div className="tabs" role="group" aria-label="Categories">
        {cats.map((c) => (
          <button key={c.key} type="button" className="pill" aria-pressed={c.key === cat.key}
            onClick={() => update({ cat: c.key, filter: null, state: null })}>{c.label}</button>
        ))}
      </div>
      <FilterBar available={cat.filters} value={filter} onChange={(f) => update({ filter: f === "all" ? null : f })} />
      <div className="filters">
        <label htmlFor="lb-age">Age</label>
        <select id="lb-age" value={age} onChange={(e) => update({ age: e.target.value === "all" ? null : e.target.value })}>
          {AGES.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
        <label htmlFor="lb-state">State</label>
        <select id="lb-state" value={state} onChange={(e) => update({ state: e.target.value || null })}>
          <option value="">All states</option>
          {(board.data?.states ?? []).map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>
      <section className="row1">
        <div className="card">
          {board.loading ? <p className="empty">Loading…</p>
            : board.error ? <p className="empty">No archer has a result of this type in the last 2 years.</p>
            : (
              <>
                <p className="sub">
                  {ranked.length} ranked · {provisional.length} provisional
                  {age !== "all" ? " · archers without a birth date appear only under All ages" : ""}
                </p>
                <BoardTable rows={ranked} cat={cat.key} sort={sort} onSort={onSort} />
                {provisional.length > 0 && (
                  <>
                    <h3 className="board-h">Provisional · fewer than 3 competitions in 2 years</h3>
                    <BoardTable rows={provisional} cat={cat.key} sort={sort} onSort={onSort} />
                  </>
                )}
              </>
            )}
        </div>
      </section>
    </>
  );
}
```

`webapp/src/App.tsx`: import `Leaderboards` and add `<Route path="leaderboards" element={<Leaderboards />} />` inside the Shell routes, before the `*` route.

`webapp/src/components/AppBar.tsx`: after the Home `NavLink`, add `<NavLink to="/leaderboards">Leaderboards</NavLink>`.

`webapp/src/styles/app.css`:

```css
.board-head { padding: 24px 24px 10px; }
.board-head h1 { font-family: var(--disp); text-transform: uppercase; font-size: 40px; margin: 0 0 4px; color: var(--ink); }
.board-head p { color: var(--on-bg2); margin: 0; font-size: 13px; max-width: 760px; }
.filters select { font: inherit; font-size: 13px; padding: 5px 8px; border-radius: 6px; border: 1px solid var(--chip-line); background: var(--field); color: var(--card-ink); }
.sort { background: none; border: 0; padding: 0; font: inherit; color: inherit; letter-spacing: inherit; text-transform: inherit; cursor: pointer; }
th[aria-sort="ascending"] .sort::after { content: " ▲"; }
th[aria-sort="descending"] .sort::after { content: " ▼"; }
.board-h { font-family: var(--disp); text-transform: uppercase; font-size: 16px; margin: 18px 0 6px; }
.tag { font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 4px; margin-left: 6px; border: 1px solid var(--line); color: var(--ink2); }
.tag.vbf { background: var(--vbf-bg); color: var(--vbf-ink); border-color: transparent; }
```

Inside the `@media (max-width: 980px)` block, add `.board-head { padding-left: 16px; padding-right: 16px; }` and `.board-head h1 { font-size: 30px; }`.

- [ ] **Step 2: Run the gates.** `npm --prefix webapp run typecheck`, `npm --prefix webapp test` and `npm --prefix webapp run build` must all be clean.

- [ ] **Step 3: Commit** `webapp/src`.

---

### Task 3 (controller): browser check

Use http://localhost:8888/leaderboards, with sign-in off.
1. The nav has Leaderboards. The six category tabs come from the index. RM70 "All" ranks the Task 1 report's top 5 in the same order. Ties show equal ranks. Provisional archers are listed underneath, with "—" as their rank.
2. The competition filter changes the board and the columns, but not the ratings. Age under 18 and under 21 narrow the list, and archers without a birth date leave it. State narrows it. Sorting by Rating, Gap and Name reorders the rows while the Rank column keeps its values. The URL carries every choice.
3. Each archer link opens their page in the same category.
4. Both themes, at 1440 px and 375 px: the table scrolls inside its card, and there is no page overflow.
