# VBF Archery Webapp, Plan 3d: Compare

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Compare page puts two archers in the same category side by side:
- their headline numbers;
- both score histories on one chart;
- their head-to-head record, national and international, with the matches listed.

It has a competition-type filter. It is reached from a nav link and from a "Compare" link on every archer page.

**Architecture:** The only new data is the head-to-head tally. Each archer document's category gains `h2h`: for every opponent with an AAI id, the matches won and lost, national and international, with walkovers excluded. The tally is computed in Python, so the browser never counts. Everything else comes from the two archer documents already published. `SearchBox` gains an `onPick` mode so it can choose an archer instead of navigating.

**Tech Stack:** as Plan 1.

**Spec:** [Part 1](../specs/2026-09-23-vbf-archery-webapp-design.md), section *Compare*.

## Global Constraints

- **Every number is computed in Python.** The browser picks values from the two documents, and selects the matches between the pair from archer A's `matches` list. The head-to-head win–loss comes from `h2h`.
- **Rules:**
  - Compare only within one category; the categories offered are those both archers have.
  - Walkovers never count.
  - The rating ignores the filter; every other number follows it. The filters offered are those both archers' categories have.
  - A missing value shows "—".
- **Theme tokens only.** Both themes, 1440 px and 375 px.
- **Never write, move or delete anything in `Results/`.** Never modify schema `public`. Never print `.env` files. Sign-in is switched off locally (the operator's choice), so leave it.
- **How commands run:**
  - Run from the worktree root, `C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.claude\worktrees\webapp`.
  - Python runs through PowerShell with `& "C:\Users\ASUS-I71\PycharmProjects\Archery Result Analysis\.venv\Scripts\python.exe"`.
  - npm runs through PowerShell as `npm --prefix webapp …`.
  - git runs as plain single commands in Bash, with no `&&`.
- **Commit messages** are a plain sentence in the repo's voice, ending with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the authoring model's name).

---

### Task 1: Head-to-head tallies in the archer document

**Files:**
- Modify: `webapp_publisher/documents/archer.py`, `tests/test_webapp_documents.py`

**Interfaces:**
- Produces a new key on every category, after `matches`:
  `"h2h": {opponent_aai_id: {"national": [wins, losses], "international": [wins, losses]}}`.
  It covers only opponents with an AAI id and excludes walkovers. Both archives are always present, as `[0, 0]` when there are no matches there.
- Produces `head_to_head(matches) -> dict`.

- [ ] **Step 1: Write the failing test.** Append to `tests/test_webapp_documents.py`:

```python
def test_head_to_head_counts_each_opponent_by_archive_without_walkovers():
    def bout(opp, won, archive="national", walkover=False):
        return Match("AAI-2416", archive, "n:1", date(2026, 1, 25), "RM70", ("all", archive),
                     "R16", won, False, walkover, None, None, competition="C",
                     opponent=opp or "Unknown", opponent_id=opp, score_for=6, score_against=4, sets=True)
    matches = [bout("AAI-9", True), bout("AAI-9", False), bout("AAI-9", True, "international"),
               bout("AAI-9", True, walkover=True), bout("AAI-7", False), bout(None, True)]
    doc = build(rounds=[rnd("2026-05-15", 682.0)], matches=matches)
    rm = doc["categories"][0]
    assert rm["h2h"] == {"AAI-9": {"national": [1, 1], "international": [1, 0]},
                         "AAI-7": {"national": [0, 1], "international": [0, 0]}}
```

The `bout(None, True)` row has no opponent id, so it does not appear.

- [ ] **Step 2: Run it and watch it fail.**

- [ ] **Step 3: Implement** in `webapp_publisher/documents/archer.py`:

```python
def head_to_head(matches: Sequence[Match]) -> dict:
    """Won and lost against every opponent with an AAI id, national and international; walkovers never count."""
    out: dict[str, dict[str, list[int]]] = {}
    for m in matches:
        if m.walkover or not m.opponent_id:
            continue
        cell = out.setdefault(m.opponent_id, {"national": [0, 0], "international": [0, 0]})
        cell[m.archive][0 if m.won else 1] += 1
    return out
```

Add `"h2h": head_to_head(own_matches),` to the category dict, after `"matches"`.

- [ ] **Step 4: Run the tests, then the full suite.**

- [ ] **Step 5: Publish locally.** Dry run (no REFUSED, unrated 0), then the real publish. Report:
  - Dhiraj's (AAI-2416) RM70 `h2h` entry for Tarundeep Rai (AAI-7464);
  - the total archer-document size before and after.

- [ ] **Step 6: Commit.**

---

### Task 2: The Compare page

**Files:**
- Create: `webapp/src/pages/Compare.tsx`, `webapp/src/charts/CompareHistory.tsx`
- Modify: `webapp/src/components/SearchBox.tsx`, `webapp/src/types.ts`, `webapp/src/App.tsx`, `webapp/src/components/AppBar.tsx`, `webapp/src/pages/Archer.tsx`, `webapp/src/styles/app.css`

**Interfaces:**
- Consumes `ArcherCategory.h2h` (Task 1).
- Produces the route `/compare?a=&b=&cat=&filter=`.

- [ ] **Step 1: Implement.** It's a presentation page, gated by typecheck and build plus the walk.

`webapp/src/types.ts`: add `h2h: Record<string, { national: [number, number]; international: [number, number] }>;` to `ArcherCategory`.

`webapp/src/components/SearchBox.tsx`:
- Add the optional props `onPick?: (id: string) => void` and `placeholder?: string`.
- `go` becomes: `const go = (id: string) => { setQuery(""); if (onPick) onPick(id); else navigate(`/archer/${encodeURIComponent(id)}`); };`
- The input's placeholder is `placeholder ?? "Find an archer: name or AAI id"`.
- Nothing else changes.

`webapp/src/charts/CompareHistory.tsx`:

```tsx
import { scaleLinear, scaleUtc } from "d3-scale";
import { line } from "d3-shape";
import { useEffect, useState } from "react";
import { MONTHS, fmtDate, fmtScore } from "../lib/format";
import type { ResultRow } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 24, t: 16, b: 30 };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

interface Pt { r: ResultRow; t: number; s: number; who: 0 | 1 }

/** Both archers' counted 720 rounds in the filter, one line each. */
export function CompareHistory({ a, b, names, filter }: { a: ResultRow[]; b: ResultRow[]; names: [string, string]; filter: string }) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, a, b]);
  // Drawing order is chronological: layout, not a statistic.
  const pick = (rows: ResultRow[], who: 0 | 1): Pt[] => rows
    .filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor && !r.single_distance)
    .map((r) => ({ r, t: utc(r.day).getTime(), s: r.score as number, who }))
    .sort((x, y) => x.t - y.t);
  const pa = pick(a, 0);
  const pb = pick(b, 1);
  const pts = [...pa, ...pb];
  if (pts.length === 0) return <p className="empty">Neither archer has a full 720 round for this filter.</p>;

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = pts.map((p) => p.s);
  const lo = Math.floor((Math.min(...values) - 5) / 10) * 10;
  const hi = Math.ceil((Math.max(...values) + 5) / 10) * 10;
  const times = pts.map((p) => p.t);
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const path = (series: Pt[]) => line<Pt>().x((p) => x(p.t)).y((p) => y(p.s))(series) ?? "";
  const shown = active !== null && active < pts.length ? pts[active] : null;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Scores over time: ${names[0]} ${pa.length} rounds, ${names[1]} ${pb.length} rounds`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">{MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}</text>
      ))}
      {pa.length > 1 && <path className="athl" d={path(pa)} />}
      {pb.length > 1 && <path className="restl" d={path(pb)} />}
      {pts.map((p, i) => {
        const label = `${names[p.who]}, ${p.r.competition}, ${fmtDate(p.r.day)}: ${fmtScore(p.s)}`;
        return (
          <circle key={`${p.who}:${p.r.competition_id}:${p.r.day}:${i}`} className={p.who === 0 ? "ca" : "cb"}
            cx={x(p.t)} cy={y(p.s)} r={4.2} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {shown && (() => {
        const tipW = 270;
        const tipH = 46;
        const px = x(shown.t);
        const py = y(shown.s);
        const tipX = Math.min(Math.max(px - tipW / 2, M.l), W - M.r - tipW);
        const over = py - 10 - tipH;
        const tipY = over < M.t ? py + 10 : over;
        const name = shown.r.competition.length > 28 ? `${shown.r.competition.slice(0, 28)}…` : shown.r.competition;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>{names[shown.who]} · {fmtScore(shown.s)}</text>
            <text x={tipX + 10} y={tipY + 34}>{fmtDate(shown.r.day)} · {name}</text>
          </g>
        );
      })()}
    </svg>
  );
}
```

`webapp/src/pages/Compare.tsx`:

```tsx
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import { CompareHistory } from "../charts/CompareHistory";
import { FilterBar } from "../components/FilterBar";
import { MatchesTable } from "../components/MatchesTable";
import { SearchBox } from "../components/SearchBox";
import { useDoc } from "../lib/api";
import { DASH, fmtArrow, fmtGap, fmtPct, fmtScore } from "../lib/format";
import type { ArcherCategory, ArcherDoc, Stats } from "../types";

type Cell = (c: ArcherCategory, s: Stats | undefined) => string;
const ROWS: [string, Cell][] = [
  ["Rating · Final Points", (c) => fmtScore(c.rating?.final_points)],
  ["Best · 12 months", (_c, s) => fmtScore(s?.best_12m?.score)],
  ["Best ever", (_c, s) => fmtScore(s?.best_all?.score)],
  ["Recent average", (_c, s) => fmtScore(s?.recent_avg?.value)],
  ["Trend", (_c, s) => (s?.trend ? `${fmtGap(s.trend.per_year ?? s.trend.observed)}${s.trend.per_year !== null ? "/yr" : ""}` : DASH)],
  ["Consistency", (_c, s) => (s?.consistency ? `±${fmtScore(s.consistency.sd)}` : DASH)],
  ["Qual. arrow avg", (_c, s) => fmtArrow(s?.qual_arrow_avg?.value)],
  ["Gap to leader", (_c, s) => fmtGap(s?.gap?.leader)],
  ["vs top 8", (_c, s) => fmtGap(s?.gap?.top8)],
  ["Elimination win %", (_c, s) => (s?.elimination?.win_pct != null ? `${fmtPct(s.elimination.win_pct)}%` : DASH)],
  ["Round robin win %", (_c, s) => (s?.round_robin?.win_pct != null ? `${fmtPct(s.round_robin.win_pct)}%` : DASH)],
  ["Competitions", (_c, s) => (s ? String(s.competitions) : DASH)],
];

function Picker({ label, doc, onPick, onClear }: { label: string; doc: ArcherDoc | undefined; onPick: (id: string) => void; onClear: () => void }) {
  return (
    <div className="picker">
      <div className="k">{label}</div>
      {doc ? (
        <div className="picked">
          <Link to={`/archer/${doc.aai_id}`}>{doc.name}</Link>
          <span className="muted">{doc.aai_id}{doc.state ? ` · ${doc.state}` : ""}</span>
          <button type="button" className="link" onClick={onClear}>Change</button>
        </div>
      ) : <SearchBox onPick={onPick} placeholder="Choose an archer: name or AAI id" />}
    </div>
  );
}

export function Compare() {
  const [params, setParams] = useSearchParams();
  const a = params.get("a") ?? undefined;
  const b = params.get("b") ?? undefined;
  const docA = useDoc<ArcherDoc>("archer", a);
  const docB = useDoc<ArcherDoc>("archer", b);
  const A = a ? docA.data : undefined;
  const B = b ? docB.data : undefined;

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v === null) next.delete(k); else next.set(k, v);
    }
    setParams(next, { replace: true });
  };

  const common = A && B ? A.categories.filter((c) => B.categories.some((d) => d.key === c.key)) : [];
  const catA = common.find((c) => c.key === params.get("cat")) ?? common[0];
  const catB = catA && B ? B.categories.find((c) => c.key === catA.key) : undefined;
  const filters = catA && catB ? catA.filters.filter((f) => catB.filters.includes(f)) : [];
  const requested = params.get("filter") ?? "all";
  const filter = filters.includes(requested) ? requested : "all";
  const between = useMemo(
    () => (catA && B ? catA.matches.filter((m) => m.opponent_id === B.aai_id) : []),
    [catA, B],
  );
  const record = catA && B ? catA.h2h?.[B.aai_id] : undefined;

  return (
    <>
      <section className="board-head">
        <h1>Compare</h1>
        <p>Two archers in the same category, side by side. The rating ignores the competition filter; every other number follows it.</p>
      </section>
      <section className="row2 even">
        <div className="card"><Picker label="Archer A" doc={A} onPick={(id) => update({ a: id, cat: null, filter: null })} onClear={() => update({ a: null, cat: null, filter: null })} /></div>
        <div className="card"><Picker label="Archer B" doc={B} onPick={(id) => update({ b: id, cat: null, filter: null })} onClear={() => update({ b: null, cat: null, filter: null })} /></div>
      </section>
      {(docA.error || docB.error) && <p className="problem">One of these archers couldn't be loaded.</p>}
      {A && B && A.aai_id === B.aai_id && <p className="problem">Choose two different archers.</p>}
      {A && B && A.aai_id !== B.aai_id && !catA && <p className="problem">{A.name} and {B.name} have no category in common.</p>}
      {A && B && catA && catB && A.aai_id !== B.aai_id && (
        <>
          {common.length > 1 && (
            <div className="tabs" role="group" aria-label="Categories">
              {common.map((c) => (
                <button key={c.key} type="button" className="pill" aria-pressed={c.key === catA.key}
                  onClick={() => update({ cat: c.key, filter: null })}>{c.label}</button>
              ))}
            </div>
          )}
          <FilterBar available={filters} value={filter} onChange={(f) => update({ filter: f === "all" ? null : f })} />
          <section className="row2 even">
            <div className="card">
              <h3>Headline numbers</h3>
              <p className="sub">{catA.label}</p>
              <div className="table-wrap">
                <table aria-label="Headline numbers">
                  <thead><tr><th /><th className="n">{A.name}</th><th className="n">{B.name}</th></tr></thead>
                  <tbody>
                    {ROWS.map(([label, cell]) => (
                      <tr key={label}><td>{label}</td><td className="n">{cell(catA, catA.stats[filter])}</td><td className="n">{cell(catB, catB.stats[filter])}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <h3>Head to head</h3>
              <p className="sub">{A.name}'s record against {B.name} · walkovers not counted</p>
              {record ? (
                <div className="facts3">
                  <div><strong>{record.national[0]}–{record.national[1]}</strong><span>national</span></div>
                  <div><strong>{record.international[0]}–{record.international[1]}</strong><span>international</span></div>
                </div>
              ) : <p className="empty">They have not met in a match on record.</p>}
            </div>
          </section>
          <section className="row1">
            <div className="card">
              <h3>Score history</h3>
              <div className="legend">
                <span><i className="lg-line" />{A.name}</span>
                <span><i className="lg-lead" />{B.name}</span>
              </div>
              <CompareHistory a={catA.results} b={catB.results} names={[A.name, B.name]} filter={filter} />
            </div>
          </section>
          {between.length > 0 && (
            <section className="row1">
              <div className="card">
                <h3>Their matches</h3>
                <p className="sub">Newest first, from {A.name}'s side</p>
                <MatchesTable key={`${catA.key}:${filter}:${B.aai_id}`} matches={between} filter={filter} cat={catA.key} />
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
```

`webapp/src/App.tsx`: add `<Route path="compare" element={<Compare />} />` before the `*` route.
`webapp/src/components/AppBar.tsx`: add `<NavLink to="/compare">Compare</NavLink>` after Leaderboards.
`webapp/src/pages/Archer.tsx`: in the hero chips, after the last chip, add `<Link className="chip-link" to={`/compare?a=${data.aai_id}&cat=${category.key}`}>Compare…</Link>`. Import `Link` from react-router if it isn't imported already.

`webapp/src/styles/app.css`. Check for collisions first.

```css
.ca { fill: var(--series); }
.cb { fill: var(--lead); }
.picker .k { font-size: 11px; text-transform: uppercase; letter-spacing: .1em; color: var(--ink2); font-weight: 700; margin-bottom: 6px; }
.picked { display: flex; flex-wrap: wrap; gap: 8px; align-items: baseline; font-size: 16px; }
.picked .link { margin-top: 0; }
.chips .chip-link { font-size: 12.5px; padding: 4px 11px; border-radius: 999px; border: 1px dashed var(--chip-line); color: var(--chip-ink); text-decoration: none; }
```

- [ ] **Step 2: Run the gates.** Typecheck, vitest and build must all be clean. The existing SearchBox behaviour (navigating) must not change.

- [ ] **Step 3: Commit.**

---

### Task 3 (controller): browser check

1. From Dhiraj's page, "Compare…" opens `/compare?a=AAI-2416&cat=RM70`. Pick Tarundeep Rai (AAI-7464) as B.
2. The headline numbers match each archer's own page for RM70. The head-to-head matches the Task 1 report. The chart shows two series. The matches list shows only their meetings.
3. The filter and category switches work. Choosing the same archer twice, or two archers with no common category, shows its message. "Change" clears a side.
4. Search in the top bar still navigates to the archer page.
5. Both themes, at 1440 px and 375 px: no page overflow.
