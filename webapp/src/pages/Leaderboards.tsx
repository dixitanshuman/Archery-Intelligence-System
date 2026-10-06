import { VbfMark } from "../components/VbfMark";
import { Link, useSearchParams } from "react-router";
import { FilterBar } from "../components/FilterBar";
import { Info } from "../components/Info";
import { useDoc } from "../lib/api";
import { DASH, fmtArrow, fmtWhole } from "../lib/format";
import type { MethodId } from "../lib/method";
import type { LeaderIndex, LeaderRow, Leaderboard } from "../types";

type SortKey = "rank" | "name" | "age" | "rating" | "peak" | "consistency" | "form" | "best_12m" | "recent_avg" | "competitions" | "win_pct" | "arrow_avg" | "gap";
const COLUMNS: { key: SortKey; label: string; short?: string; title?: string; info?: MethodId }[] = [
  { key: "rank", label: "Rank" },
  { key: "name", label: "Archer" },
  { key: "age", label: "Age", info: "ages" },
  { key: "rating", label: "Rating", title: "Final Points: the BullsAi rating, which ignores the competition filter", info: "rating" },
  { key: "peak", label: "Peak", title: "Peak points of the rating: their best scores against the world benchmark", info: "rating" },
  { key: "consistency", label: "Consistency", short: "Cons.", title: "Consistency points of the rating: how their typical scores compare with the world benchmark; blank with too few rounds", info: "rating" },
  { key: "form", label: "Form", title: "Form points of the rating: how their recent scores compare with the world benchmark", info: "rating" },
  { key: "best_12m", label: "Best · 12 mo", info: "best" },
  { key: "recent_avg", label: "Recent avg", title: "Mean of the latest 4 rounds", info: "recent-average" },
  { key: "competitions", label: "Rated comps", title: "Competitions in the rating's 2-year window", info: "provisional" },
  { key: "win_pct", label: "Win %", title: "Elimination and round-robin matches together; a percentage from 6 matches", info: "leaderboards" },
  { key: "arrow_avg", label: "Arrow avg", title: "Arrow average, last 12 months: qualification and round robin, with elimination for compound", info: "arrow-average" },
  { key: "gap", label: "Gap to leader", title: "Median gap to the field's leader, last 2 years", info: "gap-to-leader" },
];
const ASCENDING = new Set<SortKey>(["rank", "name", "age"]);
/** Headings of more than one word may wrap, so the board fits a laptop screen without squeezing the names. */
const WRAPS = new Set<SortKey>(["best_12m", "recent_avg", "competitions", "arrow_avg", "gap"]);
/** The order columns drop out as the screen narrows (see "table.board .hide-n" in app.css, which holds the widths):
 *  1 goes first. A hidden column is not shown at all, never clipped. Rank, Archer, Rating, Peak, Consistency and Form never drop. */
const DROPS: Partial<Record<SortKey | "medals", number>> = {
  medals: 1, gap: 2, competitions: 3, recent_avg: 4, age: 5, best_12m: 6, arrow_avg: 7, win_pct: 8,
};
const hide = (key: SortKey | "medals") => (DROPS[key] ? ` hide-${DROPS[key]}` : "");
const AGES = [["all", "All ages"], ["u21", "Under 21"], ["u18", "Under 18"], ["21plus", "21 and over"]] as const;

export function inAge(row: LeaderRow, age: string): boolean {
  if (age === "all") return true;
  if (row.age === null) return false;
  if (age === "21plus") return row.age >= 21;
  return age === "u18" ? row.age < 18 : row.age < 21;
}

/** The Rank column over the rows actually shown: 1..n, archers level on the published rank still level.
 *  The published rank is per board, so once the age or state filter drops rows it would show gaps (3, 7, 12).
 *  An archer's rank is one more than the number shown ahead of them, which is the published rank itself when
 *  nothing was filtered out. A row with no rank (a provisional archer) stays without one. */
export function renumbered(rows: LeaderRow[]): LeaderRow[] {
  const shown = rows.flatMap((r) => (r.rank === null ? [] : [r.rank])).sort((a, b) => a - b);
  const first = new Map<number, number>();
  shown.forEach((rank, i) => { if (!first.has(rank)) first.set(rank, i + 1); });
  return rows.map((r) => (r.rank === null ? r : { ...r, rank: first.get(r.rank) as number }));
}

/** Display order only: the Rank column is the rating's order, whatever the table is sorted by. */
export function ordered(rows: LeaderRow[], key: SortKey): LeaderRow[] {
  if (key === "rank") return [...rows];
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

function Row({ r, cat, filter }: { r: LeaderRow; cat: string; filter: string }) {
  const href = `/archer/${r.id}?cat=${cat}${filter !== "all" ? `&filter=${filter}` : ""}`;
  return (
    <tr>
      <td className="n">{r.rank ?? DASH}</td>
      <td className="nm">
        <Link to={href}>{r.name}</Link>
        {r.vbf && <VbfMark />}
        {r.prov_id && <span className="tag">not on roster</span>}
        <div className="dt">{r.state ?? DASH}</div>
      </td>
      <td className={"n" + hide("age")}>{r.age ?? DASH}</td>
      <td className="n"><b>{fmtWhole(r.rating)}</b></td>
      <td className="n">{fmtWhole(r.peak)}</td>
      <td className="n">{fmtWhole(r.consistency)}</td>
      <td className="n">{fmtWhole(r.form)}</td>
      <td className={"n" + hide("best_12m")}>{fmtWhole(r.best_12m)}</td>
      <td className={"n" + hide("recent_avg")}>{fmtWhole(r.recent_avg)}</td>
      <td className={"n" + hide("competitions")}>{r.competitions}</td>
      <td className={"n" + hide("win_pct")}>{fmtWhole(r.win_pct)}{r.win_pct !== null ? "%" : ""}</td>
      <td className={"n" + hide("arrow_avg")}>{fmtArrow(r.arrow_avg)}</td>
      <td className={"n" + hide("gap")}>{fmtWhole(r.gap, true)}</td>
      <td className={"n" + hide("medals")} title="National medals: gold · silver · bronze">
        {r.medals.gold}<span className="vh"> gold</span> · {r.medals.silver}<span className="vh"> silver</span> · {r.medals.bronze}<span className="vh"> bronze</span>
      </td>
    </tr>
  );
}

function BoardTable({ rows, cat, filter, sort, onSort, label }: {
  rows: LeaderRow[]; cat: string; filter: string; sort: SortKey; onSort: (key: SortKey) => void; label: string;
}) {
  if (rows.length === 0) return <p className="empty">No archer matches these filters.</p>;
  return (
    <div className="table-wrap">
      <table className="board" aria-label={label}>
        <thead>
          <tr>
            {COLUMNS.map((c) => (
              <th key={c.key} className={(c.key === "name" ? "nm" : WRAPS.has(c.key) ? "n wrap" : "n") + hide(c.key)} title={c.title}
                aria-sort={sort === c.key ? (ASCENDING.has(c.key) ? "ascending" : "descending") : "none"}>
                <button type="button" className="sort" aria-label={c.short ? c.label : undefined} onClick={() => onSort(c.key)}>
                  {c.short ? <><span className="full">{c.label}</span><span className="short" aria-hidden="true">{c.short}</span></> : c.label}
                </button>{c.info && <Info id={c.info} />}
              </th>
            ))}
            <th className={"n" + hide("medals")} title="National medals: gold · silver · bronze">Medals<Info id="medals" /></th>
          </tr>
        </thead>
        <tbody>{rows.map((r) => <Row key={r.id} r={r} cat={cat} filter={filter} />)}</tbody>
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
  const rawState = params.get("state") ?? "";
  const state = board.data && rawState && board.data.states.includes(rawState) ? rawState : "";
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

  // A board only counts once it matches the requested cat/filter, so a switch never renders the old board's rows.
  const matches = board.data?.category === cat.key && board.data?.filter === filter;
  const current = matches ? board.data : undefined;
  const boardLoading = board.loading || (!board.error && !matches);
  const keep = (r: LeaderRow) => inAge(r, age) && (!state || r.state === state);
  const ranked = current ? ordered(renumbered(current.ranked.filter(keep)), sort) : [];
  const provisional = current ? ordered(current.provisional.filter(keep), sort) : [];
  const onSort = (key: SortKey) => update({ sort: key === "rank" ? null : key });

  return (
    <>
      <section className="board-head">
        <h1>Leaderboards</h1>
        <p>
          The BullsAi rating (Final Points), not the AAI ranking. The rating, its Peak, Consistency and Form points, its
          competition count and the ranked or provisional split ignore the competition filter, and medals are national, all
          categories; every other column follows the filter.<Info id="leaderboards" />
        </p>
      </section>
      <div className="tabs" role="group" aria-label="Categories">
        {cats.map((c) => (
          <button key={c.key} type="button" className="pill" aria-pressed={c.key === cat.key}
            onClick={() => update({ cat: c.key, filter: null, state: null })}>{c.label}</button>
        ))}
      </div>
      <FilterBar available={cat.filters} value={filter} onChange={(f) => update({ filter: f === "all" ? null : f })} />
      <div className="filters">
        <label htmlFor="lb-age">Age<Info id="ages" /></label>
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
        <div className="card board-card">
          {boardLoading ? <p className="empty">Loading…</p>
            : board.error === "not_found" ? <p className="empty">No archer has a result of this type in the last 2 years.</p>
            : board.error ? <p className="empty">This board couldn't be loaded. Try again in a minute.</p>
            : (
              <>
                <p className="sub">
                  {ranked.length} ranked · {provisional.length} provisional
                  {age !== "all" ? " · archers without a birth date appear only under All ages" : ""}
                </p>
                <BoardTable rows={ranked} cat={cat.key} filter={filter} sort={sort} onSort={onSort} label="Ranked" />
                {provisional.length > 0 && (
                  <>
                    <h3 className="board-h">Provisional · fewer than 3 competitions in 2 years<Info id="provisional" /></h3>
                    <BoardTable rows={provisional} cat={cat.key} filter={filter} sort={sort} onSort={onSort} label="Provisional" />
                  </>
                )}
              </>
            )}
        </div>
      </section>
    </>
  );
}
