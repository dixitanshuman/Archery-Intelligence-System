# VBF Archery Webapp, Plan 3e: Squad

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Squad page lists the VBF squad. For each member it shows:
- their main category;
- their rating and rank;
- their Form;
- their last competition and latest result;
- a link to their page.

A second card shows the squad's results together at the latest competition any member shot.

**Architecture:** A new `webapp_publisher/documents/squad.py` builds one `page/squad` document from the archer documents. Squad membership is the `vbf` flag the archer documents already carry, from `load_vbf_ids()`, the same roster as Rita Reporter, matched on AAI id. Ranks come from the Plan 3b "all" leaderboards. The React page renders the document.

**Tech Stack:** as Plan 1.

**Spec:** [Part 1](../specs/2026-09-23-vbf-archery-webapp-design.md), section *Squad*.

## Global Constraints

- **Every number is computed in Python.** The browser renders only.
- **Rules:**
  - A member's main category is the first category of their archer document, which is ordered by rating.
  - The rank is the category's "all" leaderboard rank; it is None when provisional or unranked.
  - Form is the rating's Form score and points.
  - The latest result is the newest row of that category's results.
  - The squad's latest competition is the competition with the newest date among all members' results, across every category. It lists each member with a result there, with their score, qualifying rank, finish and medal.
  - The rating is never touched.
- **Theme tokens only.** Both themes, 1440 px and 375 px.
- **Never write, move or delete anything in `Results/`.** Never modify schema `public`. Never print `.env` files. Sign-in is switched off locally, so leave it.
- **How commands run:**
  - Run from the worktree root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`.
  - Python runs through PowerShell with `& "C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.venv\Scripts\python.exe"`.
  - npm runs through PowerShell as `npm --prefix webapp …`.
  - git runs as plain single commands in Bash, with no `&&`.
- **Commit messages** are a plain sentence in the repo's voice, ending with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the authoring model's name).

---

### Task 1: The squad document

**Files:**
- Create: `webapp_publisher/documents/squad.py`, `tests/test_webapp_squad.py`
- Modify: `webapp_publisher/runner.py`

**Interfaces:**
- Consumes the archer documents (`aai_id`, `name`, `state`, `age`, `vbf`, `last_competed`, `categories[].key/label/rating/results`) and the Plan 3b `boards` list.
- Produces `build_squad(archer_docs, boards) -> dict`, shaped:
  - `{"members": [{"id", "name", "state", "age", "category", "label", "rating", "provisional", "rank", "form": {"score", "points"} | None, "last_competed", "latest": result_row | None, "others": [label]}],`
  - `"latest": {"competition", "competition_id", "day", "rows": [{"id", "name", "label", "category", "score", "rounds", "rank", "finish", "medal"}]} | None}`.
  - Members are ordered by rating (highest first; unrated last), then by name.
  - The document is `page/squad/all`.

- [ ] **Step 1: Write the failing tests.** Create `tests/test_webapp_squad.py`:

```python
"""The squad page: who is in it, their numbers, and their latest competition together."""

from __future__ import annotations

from webapp_publisher.documents.squad import build_squad


def result(day, comp, cid, score=680.0, rank=3, finish=2, medal="Silver"):
    return {"day": day, "competition": comp, "competition_id": cid, "archive": "national",
            "filters": ["all", "national"], "score": score, "rounds": 1, "rank": rank,
            "rank_calculated": False, "finish": finish, "medal": medal, "source": None, "page": None,
            "single_distance": False, "first_distance": None, "below_floor": False}


def cat(key, label, points, results, provisional=False):
    rating = None if points is None else {"final_points": points, "provisional": provisional,
                                          "form": {"score": 683.2, "points": 93.8}}
    return {"key": key, "label": label, "rating": rating, "results": results}


def doc(aai, name, categories, vbf=True):
    return {"aai_id": aai, "name": name, "state": "Delhi", "age": 25, "vbf": vbf,
            "last_competed": categories[0]["results"][0]["day"] if categories and categories[0]["results"] else None,
            "categories": categories}


DOCS = [
    doc("A", "Asha", [cat("RW70", "Recurve Women · 70 m", 80.0, [result("2026-09-12", "3rd NTPC", "n:43")]),
                      cat("RW60", "Recurve Women · 60 m", None, [result("2025-01-10", "Old", "n:1")])]),
    doc("B", "Bala", [cat("RM70", "Recurve Men · 70 m", 86.2, [result("2026-07-07", "Madrid WC", "w:9", medal=None, finish=5)])]),
    doc("C", "Chitra", [cat("CW50", "Compound Women · 50 m", None, [result("2026-09-12", "3rd NTPC", "n:43", finish=1, medal="Gold")])]),
    doc("D", "Dev", [cat("RM70", "Recurve Men · 70 m", 99.0, [result("2026-09-12", "3rd NTPC", "n:43")])], vbf=False),
]
BOARDS = [("RM70", "all", {"ranked": [{"id": "B", "rank": 5}], "provisional": []}),
          ("RW70", "all", {"ranked": [{"id": "A", "rank": 12}], "provisional": []})]


def test_members_are_the_vbf_archers_ordered_by_rating():
    squad = build_squad(DOCS, BOARDS)
    assert [m["id"] for m in squad["members"]] == ["B", "A", "C"]
    b = squad["members"][0]
    assert (b["category"], b["rating"], b["rank"], b["provisional"]) == ("RM70", 86.2, 5, False)
    assert b["form"] == {"score": 683.2, "points": 93.8}
    assert b["latest"]["competition"] == "Madrid WC" and b["last_competed"] == "2026-07-07"


def test_other_categories_are_named_and_unrated_members_have_no_rank():
    squad = build_squad(DOCS, BOARDS)
    a = next(m for m in squad["members"] if m["id"] == "A")
    assert a["others"] == ["Recurve Women · 60 m"] and a["rank"] == 12
    c = next(m for m in squad["members"] if m["id"] == "C")
    assert (c["rating"], c["rank"], c["form"], c["provisional"]) == (None, None, None, False)


def test_the_latest_squad_competition_lists_every_member_who_shot_it():
    latest = build_squad(DOCS, BOARDS)["latest"]
    assert (latest["competition"], latest["competition_id"], latest["day"]) == ("3rd NTPC", "n:43", "2026-09-12")
    assert [(r["id"], r["category"], r["medal"]) for r in latest["rows"]] == [("C", "CW50", "Gold"), ("A", "RW70", "Silver")]


def test_an_empty_squad_is_empty():
    assert build_squad([DOCS[3]], BOARDS) == {"members": [], "latest": None}
```

The latest competition's rows are ordered by finish (a missing finish last), then by name. Here that gives C (1st), then A (2nd). Dev is not in the squad, so he is excluded.

- [ ] **Step 2: Run them and watch them fail.**

- [ ] **Step 3: Implement.** Create `webapp_publisher/documents/squad.py`:

```python
"""The squad page: every VBF squad member's numbers, and their latest competition together.

Membership is the archer documents' own `vbf` flag, set from the same roster as
Rita Reporter (load_vbf_ids), matched on AAI id. A member's main category is the
first in their document, which is ordered by rating. Ranks are the "all"
leaderboards'. Nothing here recomputes a number.
"""

from __future__ import annotations

from typing import Iterable


def _ranks(boards: list[tuple[str, str, dict]]) -> dict[tuple[str, str], int]:
    return {(row["id"], key): row["rank"]
            for key, value, board in boards if value == "all" for row in board["ranked"]}


def _member(doc: dict, ranks: dict[tuple[str, str], int]) -> dict:
    main = doc["categories"][0]
    rating = main["rating"]
    return {
        "id": doc["aai_id"], "name": doc["name"], "state": doc["state"], "age": doc["age"],
        "category": main["key"], "label": main["label"],
        "rating": rating["final_points"] if rating else None,
        "provisional": bool(rating and rating["provisional"]),
        "rank": ranks.get((doc["aai_id"], main["key"])),
        "form": ({"score": rating["form"]["score"], "points": rating["form"]["points"]} if rating else None),
        "last_competed": doc["last_competed"],
        "latest": main["results"][0] if main["results"] else None,
        "others": [c["label"] for c in doc["categories"][1:]],
    }


def _latest(members: list[dict]) -> dict | None:
    rows = [(d, c, r) for d in members for c in d["categories"] for r in c["results"]]
    if not rows:
        return None
    day, cid = max((r["day"], r["competition_id"]) for _, _, r in rows)
    here = [(d, c, r) for d, c, r in rows if r["competition_id"] == cid]
    ordered = sorted(here, key=lambda t: (t[2]["finish"] is None, t[2]["finish"] or 0, t[0]["name"]))
    return {"competition": here[0][2]["competition"], "competition_id": cid, "day": day,
            "rows": [{"id": d["aai_id"], "name": d["name"], "label": c["label"], "category": c["key"],
                      "score": r["score"], "rounds": r["rounds"], "rank": r["rank"],
                      "finish": r["finish"], "medal": r["medal"]} for d, c, r in ordered]}


def build_squad(archer_docs: Iterable[dict], boards: list[tuple[str, str, dict]]) -> dict:
    squad = [d for d in archer_docs if d["vbf"] and d["categories"]]
    ranks = _ranks(boards)
    members = sorted((_member(d, ranks) for d in squad),
                     key=lambda m: (m["rating"] is None, -(m["rating"] or 0), m["name"]))
    return {"members": members, "latest": _latest(squad)}
```

In `webapp_publisher/runner.py`, import `build_squad`. After the home document, add:
`documents.append(Document("page", "squad", "all", build_squad(archer_docs, boards)))`

- [ ] **Step 4: Run the new tests, then the full suite.**

- [ ] **Step 5: Publish locally** (dry run, then publish). GET `http://localhost:8888/api/doc/page/squad` and report:
  - the member count, next to `vbf` in the publish notes;
  - the top 5 members with their category, rating and rank;
  - the latest squad competition and its rows.

- [ ] **Step 6: Commit.**

---

### Task 2: The Squad page

**Files:**
- Create: `webapp/src/pages/Squad.tsx`
- Modify: `webapp/src/types.ts`, `webapp/src/App.tsx`, `webapp/src/components/AppBar.tsx`

- [ ] **Step 1: Implement.**

`webapp/src/types.ts`:

```ts
export interface SquadMember {
  id: string; name: string; state: string | null; age: number | null; category: string; label: string;
  rating: number | null; provisional: boolean; rank: number | null;
  form: { score: number | null; points: number | null } | null;
  last_competed: string | null; latest: ResultRow | null; others: string[];
}
export interface SquadDoc {
  members: SquadMember[];
  latest: { competition: string; competition_id: string; day: string;
    rows: { id: string; name: string; label: string; category: string; score: number | null; rounds: number;
      rank: number | null; finish: number | null; medal: string | null }[] } | null;
}
```

`webapp/src/pages/Squad.tsx`:

```tsx
import { Link } from "react-router";
import { useDoc } from "../lib/api";
import { DASH, fmtDate, fmtScore, ordinal } from "../lib/format";
import type { SquadDoc } from "../types";

function Finish({ finish, medal }: { finish: number | null; medal: string | null }) {
  if (medal) return <span className={`md ${medal.toLowerCase()}`}>{medal}</span>;
  return finish ? <>{ordinal(finish)}</> : <>{DASH}</>;
}

export function Squad() {
  const { data, error, loading } = useDoc<SquadDoc>("page", "squad");
  if (loading) return <div className="loading">Loading the squad…</div>;
  if (error || !data) return <div className="problem">The squad couldn't be loaded. Try again in a minute.</div>;
  return (
    <>
      <section className="board-head">
        <h1>VBF squad</h1>
        <p>{data.members.length} members, from the VBF profile workbook that Rita Reporter uses, matched on AAI id. Ratings are the VBF rating (Final Points).</p>
      </section>
      {data.latest && (
        <section className="row1">
          <div className="card">
            <h3>Latest squad competition</h3>
            <p className="sub">{data.latest.competition} · {fmtDate(data.latest.day)}</p>
            <div className="table-wrap">
              <table aria-label="Latest squad competition">
                <thead><tr><th>Archer</th><th>Category</th><th className="n">Score</th><th>Rank → Finish</th></tr></thead>
                <tbody>
                  {data.latest.rows.map((r) => (
                    <tr key={`${r.id}:${r.category}`}>
                      <td><Link to={`/archer/${r.id}?cat=${r.category}`}>{r.name}</Link></td>
                      <td className="muted">{r.label}</td>
                      <td className="n">{fmtScore(r.score)}{r.rounds > 1 && <span className="calc">avg of {r.rounds}</span>}</td>
                      <td>{r.rank ? `Q${r.rank}` : DASH} → <Finish finish={r.finish} medal={r.medal} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}
      <section className="row1">
        <div className="card">
          <h3>Members</h3>
          <p className="sub">Main category first; rank is the category's leaderboard rank</p>
          {data.members.length === 0 ? <p className="empty">No squad member has a result on record.</p> : (
            <div className="table-wrap">
              <table aria-label="Squad members">
                <thead><tr><th>Archer</th><th>Category</th><th className="n">Rating</th><th className="n">Rank</th><th className="n">Form</th><th>Latest result</th></tr></thead>
                <tbody>
                  {data.members.map((m) => (
                    <tr key={m.id}>
                      <td>
                        <Link to={`/archer/${m.id}?cat=${m.category}`}>{m.name}</Link>
                        <div className="dt">{[m.state, m.age !== null ? `age ${m.age}` : null].filter(Boolean).join(" · ") || DASH}</div>
                      </td>
                      <td>{m.label}{m.others.length > 0 && <div className="dt">also {m.others.join(", ")}</div>}</td>
                      <td className="n"><b>{fmtScore(m.rating)}</b>{m.provisional && <div className="dt">provisional</div>}</td>
                      <td className="n">{m.rank ?? DASH}</td>
                      <td className="n">{fmtScore(m.form?.score)}{m.form?.points != null && <div className="dt">{fmtScore(m.form.points)} pts</div>}</td>
                      <td>
                        {m.latest ? (
                          <>
                            <div className="cn">{m.latest.competition}</div>
                            <div className="dt">{fmtDate(m.latest.day)} · {m.latest.score !== null ? fmtScore(m.latest.score) : "one distance"} · <Finish finish={m.latest.finish} medal={m.latest.medal} /></div>
                          </>
                        ) : DASH}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </>
  );
}
```

`webapp/src/App.tsx`: add `<Route path="squad" element={<Squad />} />` before `*`.
`webapp/src/components/AppBar.tsx`: add `<NavLink to="/squad">Squad</NavLink>` after Compare.

- [ ] **Step 2: Run the gates.** Typecheck, vitest and build must all be clean.

- [ ] **Step 3: Commit.**

---

### Task 3 (controller): browser check

1. `/squad` lists the members in rating order, each linked to their page in their main category, and the counts match the report.
2. The latest squad competition shows its rows with medals.
3. Both themes, at 1440 px and 375 px: tables scroll inside their cards, with no page overflow.
