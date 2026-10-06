# VBF Archery Webapp, Plan 3c: Home

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Under the search box, Home shows:
- the **podiums of the most recently added competition**, one per event;
- the **top 5 rated archers** in each of the six categories;
- the **biggest risers**: ranked archers whose Form points exceed their Average points by the most.

**Architecture:** A new `webapp_publisher/documents/home.py` builds one `page/home` document. It uses:
- the latest competition, where "latest" is the most recently *ingested*: `max(source_documents.extracted_at)`, the rule Rita Reporter uses;
- that competition's medals from `final_ranks`;
- the leaderboard "all" boards (Plan 3b) for the top 5;
- the pipeline ratings for Form and Average points.

The React Home page renders the three sections under the existing search.

**Tech Stack:** as Plan 1.

**Spec:** [Part 1](../specs/2026-09-23-vbf-archery-webapp-design.md), section *Home*.

## Global Constraints

- **Every number is computed in Python.** The browser only renders the home document.
- **Rules:**
  - "Latest" is the national competition whose source document was extracted most recently, never `loaded_at`.
  - A podium shows the event's Gold, Silver and Bronze from `final_ranks.medal`, the medals derived from the bracket.
  - Top rated means the first 5 *ranked* rows of each category's "all" leaderboard.
  - A riser is a *ranked* archer (not provisional), with rise = Form points − Average points. Both parts must be present. Show the top 8 across all six categories, ties broken by name.
  - The rating is never touched.
- **Theme tokens only** in CSS. Both themes, 1440 px and 375 px.
- **Never write, move or delete anything in `Results/`.** Never modify schema `public`. Never print `.env` files. Sign-in is switched off locally (the operator's choice), so leave it.
- **How commands run:**
  - Run from the worktree root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`.
  - Python runs through PowerShell with `& "C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.venv\Scripts\python.exe"`.
  - npm runs through PowerShell as `npm --prefix webapp …`.
  - git runs as plain single commands in Bash, with no `&&`.
- **Commit messages** are a plain sentence in the repo's voice, ending with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the authoring model's name).

---

### Task 1: The home document

**Files:**
- Create: `webapp_publisher/documents/home.py`, `tests/test_webapp_home.py`
- Modify: `webapp_publisher/runner.py`

**Interfaces:**
- Consumes:
  - the Plan 3b `boards` list, as `(category, filter, doc)` tuples;
  - the ratings dict `(aai_id, category) -> {"final_points", "form": {"points"}, "average": {"points"}, "provisional", ...}`;
  - `category_key`, `category_label`, `tidy_name` and `LEADERBOARD_CATEGORIES`.
- Produces `build_home(latest, podium_rows, boards, ratings) -> dict`, shaped:
  - `{"latest": {"competition", "day", "type", "events": [{"category", "label", "podium": [{"medal", "id", "name"}]}]} | None,`
  - `"top": [{"key", "label", "rows": [{"rank", "id", "name", "state", "rating"}]}],`
  - `"risers": [{"id", "name", "category", "label", "rating", "form", "average", "rise"}]}`.

  Also produces `load_latest()` and the `page/home` document.

- [ ] **Step 1: Write the failing tests.** Create `tests/test_webapp_home.py`:

```python
"""Home: the latest podiums, the top rated per category, and the biggest risers."""

from __future__ import annotations

from datetime import date

from webapp_publisher.documents.home import build_home

LATEST = {"competition_id": 43, "name": "3rd NTPC National Ranking Archery Tournament",
          "comp_date": date(2026, 9, 12), "competition_type": "NRT"}


def pod(bow, gender, level, distance, medal, aai, name):
    return {"bow": bow, "gender": gender, "age_level": level, "distance_m": distance, "medal": medal,
            "aai_id": aai, "display_name": name, "athlete_name": name}


PODIUM_ROWS = [
    pod("Compound", "Female", "Senior", 50, "Silver", "AAI-2", "KUMUD SAINI"),
    pod("Recurve", "Male", "Junior", 70, "Gold", "AAI-3", "Rudra kumar"),
    pod("Recurve", "Male", "Senior", 70, "Bronze", "AAI-5", "Pawan"),
    pod("Recurve", "Male", "Senior", 70, "Gold", "AAI-1", "PARTH SUSHANT SAUNKHE"),
    pod("Compound", "Female", "Senior", 50, "Gold", "AAI-4", "Vaishnavi Kumar Patil"),
]


def board_row(rank, aai, name, rating, state="Delhi"):
    return {"rank": rank, "id": aai, "name": name, "state": state, "rating": rating}


BOARDS = [
    ("RM70", "all", {"ranked": [board_row(i, f"R{i}", f"Archer {i}", 90.0 - i) for i in range(1, 8)], "provisional": []}),
    ("RM70", "nrt", {"ranked": [board_row(1, "X", "Not all", 99.0)], "provisional": []}),
    ("CW50", "all", {"ranked": [board_row(1, "C1", "Cee One", 95.0)], "provisional": [board_row(None, "P1", "Prov", 70.0)]}),
]


def rating(points, form, average, provisional=False):
    return {"final_points": points, "form": {"score": None, "points": form},
            "average": {"score": None, "points": average}, "provisional": provisional}


RATINGS = {("R1", "RM70"): rating(89.0, 95.0, 85.0), ("R2", "RM70"): rating(88.0, 90.0, 89.5),
           ("R3", "RM70"): rating(87.0, None, 80.0), ("C1", "CW50"): rating(95.0, 99.0, 89.0),
           ("P1", "CW50"): rating(70.0, 90.0, 50.0, provisional=True)}


def test_latest_podiums_by_category_then_age_with_medals_in_order():
    home = build_home(LATEST, PODIUM_ROWS, BOARDS, RATINGS)
    latest = home["latest"]
    assert (latest["competition"], latest["day"], latest["type"]) == (
        "3rd NTPC National Ranking Archery Tournament", "2026-09-12", "NRT")
    assert [e["label"] for e in latest["events"]] == [
        "Recurve Men · 70 m · Senior", "Recurve Men · 70 m · Junior", "Compound Women · 50 m · Senior"]
    assert latest["events"][0]["podium"] == [{"medal": "Gold", "id": "AAI-1", "name": "Parth Sushant Saunkhe"},
                                             {"medal": "Bronze", "id": "AAI-5", "name": "Pawan"}]
    assert latest["events"][2]["category"] == "CW50"
    assert [p["medal"] for p in latest["events"][2]["podium"]] == ["Gold", "Silver"]


def test_top_rated_is_the_first_five_ranked_of_each_all_board_in_category_order():
    top = build_home(LATEST, [], BOARDS, RATINGS)["top"]
    assert [(t["key"], t["label"]) for t in top] == [("RM70", "Recurve Men · 70 m"), ("CW50", "Compound Women · 50 m")]
    assert [r["id"] for r in top[0]["rows"]] == ["R1", "R2", "R3", "R4", "R5"]
    assert top[0]["rows"][0] == {"rank": 1, "id": "R1", "name": "Archer 1", "state": "Delhi", "rating": 89.0}


def test_risers_are_ranked_archers_with_form_over_average_largest_first():
    risers = build_home(LATEST, [], BOARDS, RATINGS)["risers"]
    assert [(r["id"], r["rise"]) for r in risers] == [("R1", 10.0), ("C1", 10.0), ("R2", 0.5)]
    assert risers[1] == {"id": "C1", "name": "Cee One", "category": "CW50", "label": "Compound Women · 50 m",
                         "rating": 95.0, "form": 99.0, "average": 89.0, "rise": 10.0}


def test_no_latest_competition_means_no_podiums():
    assert build_home(None, [], BOARDS, RATINGS)["latest"] is None
```

The riser order is R1 then C1: both rise 10.0, so the tie breaks by name, and "Archer 1" comes before "Cee One". R3 has no Form points, and P1 is provisional, so neither appears. Rows R4–R7 have no rating entry, so they are skipped.

- [ ] **Step 2: Run them and watch them fail.**

- [ ] **Step 3: Implement.** Create `webapp_publisher/documents/home.py`:

```python
"""Home: the latest competition's podiums, the top rated per category, the biggest risers.

"Latest" is the most recently *ingested* national competition, by
max(source_documents.extracted_at), never loaded_at, which a refresh rewrites
for every document. Top rated and risers read the leaderboards and the
pipeline's own ratings; nothing here recomputes a rating.
"""

from __future__ import annotations

from database.connection import fetch_all, fetch_one
from webapp_publisher.categories import category_key, category_label
from webapp_publisher.documents.leaderboard import LEADERBOARD_CATEGORIES
from webapp_publisher.names import tidy_name

TOP_N = 5
RISERS = 8
_AGE_ORDER = {"Senior": 0, "Junior": 1, "Sub Junior": 2}
_MEDAL_ORDER = {"Gold": 0, "Silver": 1, "Bronze": 2}

LATEST_SQL = """
    select c.competition_id, c.name, c.comp_date, c.competition_type
    from competitions c
    join source_documents sd on sd.source_document_id = c.source_document_id
    where c.scope = 'national'
    order by sd.extracted_at desc nulls last, c.comp_date desc
    limit 1
"""

PODIUM_SQL = """
    select e.bow_style::text as bow, e.gender::text as gender, e.age_level, e.distance_m,
           f.medal, a.aai_id, a.display_name, f.athlete_name
    from final_ranks f
    join events e using (event_id)
    left join athletes a using (athlete_id)
    where e.competition_id = %s and f.medal is not null
"""


def load_latest() -> tuple[dict | None, list[dict]]:
    latest = fetch_one(LATEST_SQL)
    rows = fetch_all(PODIUM_SQL, (latest["competition_id"],)) if latest else []
    return (dict(latest) if latest else None), rows


def _category_order(key: str) -> int:
    return LEADERBOARD_CATEGORIES.index(key) if key in LEADERBOARD_CATEGORIES else len(LEADERBOARD_CATEGORIES)


def podiums(rows: list[dict]) -> list[dict]:
    events: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = category_key(row["bow"], row["gender"], row["distance_m"])
        if key is None:
            continue
        event = events.setdefault((key, row["age_level"]), {
            "category": key, "label": f"{category_label(key)} · {row['age_level']}", "podium": []})
        event["podium"].append({"medal": row["medal"], "id": row["aai_id"],
                                "name": tidy_name(row["display_name"] or row["athlete_name"])})
    for event in events.values():
        event["podium"].sort(key=lambda p: _MEDAL_ORDER.get(p["medal"], 9))
    order = sorted(events, key=lambda k: (_category_order(k[0]), k[0], _AGE_ORDER.get(k[1], 9), k[1]))
    return [events[k] for k in order]


def top_rated(boards: list[tuple[str, str, dict]]) -> list[dict]:
    alls = {key: board for key, value, board in boards if value == "all"}
    return [{"key": key, "label": category_label(key),
             "rows": [{"rank": r["rank"], "id": r["id"], "name": r["name"], "state": r["state"],
                       "rating": r["rating"]} for r in alls[key]["ranked"][:TOP_N]]}
            for key in LEADERBOARD_CATEGORIES if key in alls]


def risers(boards: list[tuple[str, str, dict]], ratings: dict) -> list[dict]:
    out = []
    for key, value, board in boards:
        if value != "all":
            continue
        for row in board["ranked"]:
            rating = ratings.get((row["id"], key))
            if not rating or rating["provisional"]:
                continue
            form, average = rating["form"]["points"], rating["average"]["points"]
            if form is None or average is None:
                continue
            out.append({"id": row["id"], "name": row["name"], "category": key, "label": category_label(key),
                        "rating": rating["final_points"], "form": form, "average": average,
                        "rise": round(form - average, 1)})
    out.sort(key=lambda r: (-r["rise"], r["name"]))
    return out[:RISERS]


def build_home(latest: dict | None, podium_rows: list[dict], boards: list[tuple[str, str, dict]],
               ratings: dict) -> dict:
    return {
        "latest": ({"competition": latest["name"], "day": latest["comp_date"].isoformat(),
                    "type": latest["competition_type"], "events": podiums(podium_rows)}
                   if latest else None),
        "top": top_rated(boards),
        "risers": risers(boards, ratings),
    }
```

In `webapp_publisher/runner.py` `build_documents`:
- import `build_home` and `load_latest` from `webapp_publisher.documents.home`;
- after the leaderboard documents, add:

```python
    latest, podium_rows = load_latest()
    documents.append(Document("page", "home", "all", build_home(latest, podium_rows, boards, ratings)))
```

- [ ] **Step 4: Run the new tests, then the full suite.**

- [ ] **Step 5: Publish locally and check it.** Run the dry run (no REFUSED, `unrated: 0`), then publish. Then GET `http://localhost:8888/api/doc/page/home` (sign-in is off locally) and put these in the report:
  - the latest competition's name and date, and how many events it has;
  - the first event's podium;
  - the RM70 top 5;
  - the 8 risers with their rise.

- [ ] **Step 6: Commit** the new module, the test and `runner.py`.

---

### Task 2: The Home page

**Files:**
- Modify: `webapp/src/pages/Home.tsx`, `webapp/src/types.ts`, `webapp/src/styles/app.css`

- [ ] **Step 1: Implement.** It's a presentation page, gated by typecheck and build plus the walk.

`webapp/src/types.ts`:

```ts
export interface HomeDoc {
  latest: { competition: string; day: string; type: string | null;
    events: { category: string; label: string; podium: { medal: string; id: string | null; name: string }[] }[] } | null;
  top: { key: string; label: string; rows: { rank: number; id: string; name: string; state: string | null; rating: number }[] }[];
  risers: { id: string; name: string; category: string; label: string; rating: number; form: number; average: number; rise: number }[];
}
```

`webapp/src/pages/Home.tsx`:

```tsx
import { Link } from "react-router";
import { SearchBox } from "../components/SearchBox";
import { useDoc } from "../lib/api";
import { fmtDate, fmtGap, fmtScore } from "../lib/format";
import type { HomeDoc } from "../types";

export function Home() {
  const { data } = useDoc<HomeDoc>("page", "home");
  return (
    <>
      <section className="home">
        <h1>Find an archer</h1>
        <p>Every Indian archer with a result on record, national and international: their rating, their numbers and every competition.</p>
        <SearchBox big />
      </section>
      {data?.latest && (
        <section className="row1">
          <div className="card">
            <h3>Latest podiums</h3>
            <p className="sub">{data.latest.competition} · {fmtDate(data.latest.day)} · the most recently added competition</p>
            <div className="podiums">
              {data.latest.events.map((ev) => (
                <div className="pod" key={ev.label}>
                  <h4>{ev.label}</h4>
                  <ol>
                    {ev.podium.map((p) => (
                      <li key={`${p.medal}:${p.name}`}>
                        <span className={`md ${p.medal.toLowerCase()}`}>{p.medal}</span>
                        {p.id ? <Link to={`/archer/${p.id}?cat=${ev.category}`}>{p.name}</Link> : p.name}
                      </li>
                    ))}
                  </ol>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}
      {data && data.top.length > 0 && (
        <section className="row1">
          <div className="card">
            <h3>Top rated</h3>
            <p className="sub">The VBF rating (Final Points), top 5 in each category · <Link to="/leaderboards">every leaderboard</Link></p>
            <div className="tops">
              {data.top.map((c) => (
                <div className="top" key={c.key}>
                  <h4><Link to={`/leaderboards?cat=${c.key}`}>{c.label}</Link></h4>
                  <ol>
                    {c.rows.map((r) => (
                      <li key={r.id}>
                        <span className="rk">{r.rank}</span>
                        <Link to={`/archer/${r.id}?cat=${c.key}`}>{r.name}</Link>
                        <b>{fmtScore(r.rating)}</b>
                      </li>
                    ))}
                  </ol>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}
      {data && data.risers.length > 0 && (
        <section className="row1">
          <div className="card">
            <h3>Biggest risers</h3>
            <p className="sub">Ranked archers whose Form points most exceed their Average points</p>
            <div className="table-wrap">
              <table aria-label="Biggest risers">
                <thead><tr><th>Archer</th><th>Category</th><th className="n">Form</th><th className="n">Average</th><th className="n">Rise</th><th className="n">Rating</th></tr></thead>
                <tbody>
                  {data.risers.map((r) => (
                    <tr key={`${r.id}:${r.category}`}>
                      <td><Link to={`/archer/${r.id}?cat=${r.category}`}>{r.name}</Link></td>
                      <td className="muted">{r.label}</td>
                      <td className="n">{fmtScore(r.form)}</td>
                      <td className="n">{fmtScore(r.average)}</td>
                      <td className="n"><b>{fmtGap(r.rise)}</b></td>
                      <td className="n">{fmtScore(r.rating)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}
    </>
  );
}
```

`webapp/src/styles/app.css`. Check each class name first; `.pod`, `.tops`, `.top` and `.rk` may collide, and if one does, rename it and say so.

```css
.podiums { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 14px; }
.pod h4, .top h4 { margin: 0 0 6px; font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--ink2); }
.pod ol, .top ol { list-style: none; margin: 0; padding: 0; display: grid; gap: 5px; font-size: 13.5px; }
.pod li { display: flex; gap: 8px; align-items: center; }
.tops { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 16px; }
.top li { display: grid; grid-template-columns: 22px 1fr auto; gap: 8px; align-items: baseline; }
.top .rk { color: var(--ink2); font-variant-numeric: tabular-nums; }
.top b { font-family: var(--num); font-variant-numeric: tabular-nums; }
.card h4 a { color: inherit; }
```

- [ ] **Step 2: Run the gates.** Typecheck, vitest and build must all be clean.

- [ ] **Step 3: Commit** `webapp/src`.

---

### Task 3 (controller): browser check

At `/`:
1. Search still works.
2. The podiums show the Task 1 report's competition, in category order then Senior → Junior → Sub Junior, with medal chips, and each name links to the archer in that category.
3. Top rated shows six cards, each matching its leaderboard's top 5, and each heading links to its board.
4. The risers table matches the report.
5. Both themes, at 1440 px and 375 px: no page overflow.
