import { VbfMark } from "../components/VbfMark";
import { Link, useSearchParams } from "react-router";
import { Info } from "../components/Info";
import { useDoc } from "../lib/api";
import { DASH, fmtArrow, fmtWhole } from "../lib/format";
import type { MethodId } from "../lib/method";
import { Move, NewMark, sinceText } from "../components/Move";
import { BoardWorkings } from "../components/BoardWorkings";
import type { LeaderIndex, LeaderRow, LeaderWorkings, Leaderboard, MovementSince } from "../types";

type SortKey = "rank" | "name" | "age" | "rating" | "peak" | "consistency" | "form" | "competitions"
  | "peak_score" | "consistency_score" | "form_score" | "gap" | "win_pct" | "medals";
/** Which way a column runs. Every column has one it opens in, and a second click on it gives the other. */
type Sense = "asc" | "desc";
/** The headings above the columns. A column with no group sits under a blank cell. */
type Group = "rating" | "scores" | "qual" | "h2h";
const GROUP_LABEL: Record<Group, string> = {
  rating: "Rating", scores: "Scores", qual: "Qualify", h2h: "H2H",
};
type Column = {
  /** `label` is what the heading shows. `aria` is what a screen reader hears when the two differ,
   *  which is how "Cons." keeps its full name without costing the width "Consistency" does. */
  key: SortKey; label: string; aria?: string; title?: string; info?: MethodId; group?: Group;
};
const COLUMNS: Column[] = [
  { key: "rank", label: "Rank" },
  { key: "name", label: "Archer" },
  { key: "age", label: "Age", info: "ages" },
  { key: "competitions", label: "Rated rounds", title: "Counted qualification rounds in the rating's 2-year window. Rounds, not tournaments: an event with two ranking rounds contributes two", info: "provisional" },
  { key: "rating", label: "Overall", title: "Final Points: the BullsAi rating", info: "rating", group: "rating" },
  { key: "peak", label: "Peak", title: "Peak points: their best scores against the world benchmark", info: "rating", group: "rating" },
  { key: "consistency", label: "Cons.", aria: "Consistency", title: "Consistency points: how their typical scores compare with the world benchmark; blank with too few rounds", info: "rating", group: "rating" },
  { key: "form", label: "Form", title: "Form points: how their recent scores compare with the world benchmark", info: "rating", group: "rating" },
  { key: "peak_score", label: "Peak", title: "The score behind the Peak points: the mean of their best rounds, 8 for a senior, 6 at under-21, 4 at under-18", info: "rating", group: "scores" },
  { key: "consistency_score", label: "Cons.", aria: "Consistency", title: "The score behind the Consistency points", info: "rating", group: "scores" },
  { key: "form_score", label: "Form", title: "The score behind the Form points", info: "rating", group: "scores" },
  { key: "gap", label: "Gap to leader", title: "Median gap to the field's leader, last 2 years", info: "gap-to-leader", group: "qual" },
  { key: "win_pct", label: "Win %", title: "Elimination and round-robin matches together; a percentage from 6 matches", info: "leaderboards", group: "h2h" },
  { key: "medals", label: "Medals", title: "National medals: gold · silver · bronze", info: "medals" },
];
/** The direction a column opens in: upwards for the three that read as a list, downwards for every column
 *  where more is better, so one click always shows the end of it a reader came for. */
const ASCENDING = new Set<SortKey>(["rank", "name", "age"]);
const natural = (key: SortKey): Sense => (ASCENDING.has(key) ? "asc" : "desc");
const flip = (sense: Sense): Sense => (sense === "asc" ? "desc" : "asc");
/** Headings of more than one word may wrap, so the board fits a laptop screen without squeezing the names. */
const WRAPS = new Set<SortKey>(["competitions", "gap"]);
/** Shading and the rule at a group's left edge. The first column of a group opens it; `gb` alternates
 *  the band so neighbouring groups differ, which is what makes a column traceable up to its heading. */
const GROUP_ORDER: Group[] = ["rating", "scores", "qual", "h2h"];
const band = (group: Group): string => ` g-${group}${GROUP_ORDER.indexOf(group) % 2 ? " gb" : ""}`;
const groupStart = (c: Column, i: number): string =>
  c.group && COLUMNS[i - 1]?.group !== c.group ? " gs" : "";
/** A header cell carries its group's band and the boundary rule, as the body cells do. */
const headClass = (c: Column, i: number): string =>
  (c.group ? band(c.group) : "") + groupStart(c, i);
const AGES = [["all", "All ages"], ["u21", "Under 21"], ["u18", "Under 18"], ["21plus", "21 and over"]] as const;

export function inAge(row: LeaderRow, age: string): boolean {
  if (age === "all") return true;
  if (row.age === null) return false;
  if (age === "21plus") return row.age >= 21;
  return age === "u18" ? row.age < 18 : row.age < 21;
}

type Value = string | number | null;
/** What a column sorts on. Medals is the tally read as one number, gold ahead of silver ahead of bronze, which
 *  is how a medal table has always ranked: one gold outranks any number of silvers. Every other column is the
 *  figure it shows. */
const value = (r: LeaderRow, key: SortKey): Value =>
  key === "medals" ? r.medals.gold * 1e6 + r.medals.silver * 1e3 + r.medals.bronze : r[key];

/** One column's own comparison, with no tiebreak: a column puts its missing values last whichever way it
 *  runs -- reversing a column brings the bottom of it up, never the blanks -- and two rows this calls level
 *  are level, which is what lets them share a rank. */
function compare(key: SortKey, x: Value, y: Value, sense: Sense): number {
  if (x === y) return 0;
  if (x === null) return 1;
  if (y === null) return -1;
  const cmp = typeof x === "string" ? x.localeCompare(String(y)) : Number(x) - Number(y);
  return sense === "asc" ? cmp : -cmp;
}

/** The Rank column over the rows actually shown, by the column the table is sorted on: 1..n, rows level on
 *  that column still level, so the next rank skips past them as a tie does. Sorted by Rank -- the board as it
 *  arrives -- the column is the published rank, renumbered where the age or state filter dropped rows above
 *  and would otherwise leave gaps (3, 7, 12); sorted by Age or Win % it counts ages or percentages the same
 *  way. An archer's rank is one more than the number shown ahead of them, and a row with no rank of its own
 *  (a provisional archer) stays without one, counting towards nobody else's. */
export function renumbered(rows: LeaderRow[], key: SortKey = "rank", sense: Sense = natural(key)): LeaderRow[] {
  // Rank itself counts from the published first place whichever way the rows run: reversing that column turns
  // the board upside down to show its tail, it does not make the tail first. Every other column counts as shown,
  // because it has no first place of its own -- the oldest archer heads a board sorted by age downwards.
  const by: Sense = key === "rank" ? "asc" : sense;
  const shown = rows.flatMap((r) => (r.rank === null ? [] : [value(r, key)])).sort((a, b) => compare(key, a, b, by));
  const first = new Map<Value, number>();
  shown.forEach((v, i) => { if (!first.has(v)) first.set(v, i + 1); });
  return rows.map((r) => (r.rank === null ? r : { ...r, rank: first.get(value(r, key)) as number }));
}

/** Display order. Rows level on the sorted column fall back to the published rank, then the name, which is
 *  what keeps a run of level rows together for the rank they share. */
export function ordered(rows: LeaderRow[], key: SortKey, sense: Sense = natural(key)): LeaderRow[] {
  // Rank arrives in the board's own order and no comparison improves on it; reversed, it is that order read
  // from the bottom, which carries the rows level on a rank up with it.
  if (key === "rank") return sense === "asc" ? [...rows] : [...rows].reverse();
  return [...rows].sort((a, b) =>
    compare(key, value(a, key), value(b, key), sense)
    || (a.rank ?? Infinity) - (b.rank ?? Infinity) || a.name.localeCompare(b.name));
}

/** A board number with its movement in a fixed slot to its right, so every number in a column sits at the same
 *  place whether or not it moved. Every mark carries its amount: ▲1.2, ▼0.8 or =. */
function Cell({ v, d, since, label, wide = false, isNew = false, bold = false }: {
  v: number | null; d: number | null | undefined; since?: MovementSince | null; label: string;
  wide?: boolean; isNew?: boolean; bold?: boolean;
}) {
  const text = fmtWhole(v);
  if (!since) return bold ? <b>{text}</b> : <>{text}</>;
  return (
    <span className={"cellmv" + (wide ? " wide" : "")}>
      <span className="v">{bold ? <b>{text}</b> : text}</span>
      <span className="slot">{isNew ? <NewMark since={since} /> : <Move d={d} since={since} label={label} />}</span>
    </span>
  );
}

function Row({ r, cat, filter, since }: { r: LeaderRow; cat: string; filter: string; since?: MovementSince | null }) {
  const c = r.change;
  const href = `/archer/${r.id}?cat=${cat}${filter !== "all" ? `&filter=${filter}` : ""}`;
  return (
    <tr>
      <td className="n pin pin1">{r.rank ?? DASH}</td>
      <td className="nm pin pin2">
        <Link to={href}>{r.name}</Link>
        {r.vbf && <VbfMark />}
        {r.prov_id && <span className="tag">not on roster</span>}
        <div className="dt">{r.state ?? DASH}</div>
      </td>
      <td className={"n"}>{r.age ?? DASH}</td>
      <td className={"n"}>{r.competitions}</td>
      <td className={"n" + band("rating")}><Cell v={r.rating} d={c?.final_points} since={since} label="Overall" wide bold isNew={c === null} /></td>
      <td className={"n" + band("rating")}><Cell v={r.peak} d={c?.peak.points} since={since} label="Peak points" /></td>
      <td className={"n" + band("rating")}><Cell v={r.consistency} d={c?.consistency.points} since={since} label="Consistency points" /></td>
      <td className={"n" + band("rating")}><Cell v={r.form} d={c?.form.points} since={since} label="Form points" /></td>
      <td className={"n" + band("scores")}><Cell v={r.peak_score} d={c?.peak.score} since={since} label="Peak score" /></td>
      <td className={"n" + band("scores")}><Cell v={r.consistency_score} d={c?.consistency.score} since={since} label="Consistency score" /></td>
      <td className={"n" + band("scores")}><Cell v={r.form_score} d={c?.form.score} since={since} label="Form score" /></td>
      <td className={"n" + band("qual")}>{fmtWhole(r.gap, true)}</td>
      <td className={"n" + band("h2h")}>{fmtWhole(r.win_pct)}{r.win_pct !== null ? "%" : ""}</td>
      <td className={"n"} title="National medals: gold · silver · bronze">
        {r.medals.gold}<span className="vh"> gold</span> · {r.medals.silver}<span className="vh"> silver</span> · {r.medals.bronze}<span className="vh"> bronze</span>
      </td>
    </tr>
  );
}

/** The group heading row: one cell per run of columns sharing a group, plus a blank for each that has none. */
export function groupRuns(cols: Column[]): { label: string | null; span: number; cls: string }[] {
  const runs: { label: string | null; span: number; group?: Group }[] = [];
  for (const c of cols) {
    const last = runs[runs.length - 1];
    const label = c.group ? GROUP_LABEL[c.group] : null;
    if (last && last.label === label && label !== null) last.span += 1;
    else runs.push({ label, span: 1, group: c.group });
  }
  return runs.map(({ label, span, group }) => ({ label, span, cls: group ? band(group) + " gs" : "" }));
}

/** Rank and Archer stay pinned at the left while the rest of the board scrolls sideways under them. */
const PIN: Partial<Record<SortKey, string>> = { rank: " pin pin1", name: " pin pin2" };

function BoardTable({ rows, cat, filter, sort, sense, onSort, label, since }: {
  rows: LeaderRow[]; cat: string; filter: string; sort: SortKey; sense: Sense;
  onSort: (key: SortKey) => void; label: string; since?: MovementSince | null;
}) {
  if (rows.length === 0) return <p className="empty">No archer matches these filters.</p>;
  const cols = COLUMNS;
  const runs = groupRuns(cols);
  return (
    <div className="table-wrap">
      <table className="board" aria-label={label}>
        <thead>
          <tr className="groups">
            {runs.map((g, i) => (
              <th key={i} className={(g.label ? "g" : "") + g.cls + (i < 2 && !g.label ? ` pin pin${i + 1}` : "")} colSpan={g.span} scope="colgroup">{g.label}</th>
            ))}
          </tr>
          <tr>
            {cols.map((c, i) => (
              <th key={c.key} className={(c.key === "name" ? "nm" : WRAPS.has(c.key) ? "n wrap" : "n") + headClass(c, i) + (PIN[c.key] ?? "")} title={c.title}
                data-col={c.key}
                aria-sort={sort === c.key ? (sense === "asc" ? "ascending" : "descending") : "none"}>
                <button type="button" className="sort" aria-label={c.aria} onClick={() => onSort(c.key)}>{c.label}</button>{c.info && <Info id={c.info} />}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{rows.map((r) => <Row key={r.id} r={r} cat={cat} filter={filter} since={since} />)}</tbody>
      </table>
    </div>
  );
}

export function Leaderboards() {
  const [params, setParams] = useSearchParams();
  const index = useDoc<LeaderIndex>("leaderboard", "index");
  const cats = index.data?.categories ?? [];
  const cat = cats.find((c) => c.key === params.get("cat")) ?? cats[0];
  // The competition filter was taken off this page on 2026-10-06. The publisher still writes a board
  // per filter value and other pages still read them; the leaderboard simply always shows the whole field.
  const filter = "all";
  const board = useDoc<Leaderboard>("leaderboard", cat?.key, filter);
  // The workings view: the rating and its three parts, with the scores behind them. Its document is
  // fetched only once someone opens the view, so the ordinary board costs nothing more.
  const workingsView = params.get("view") === "workings";
  const workings = useDoc<LeaderWorkings>("leaderboard", workingsView && cat ? `workings-${cat.key}` : undefined);
  const age = AGES.find(([k]) => k === params.get("age"))?.[0] ?? "all";
  const rawState = params.get("state") ?? "";
  const state = board.data && rawState && board.data.states.includes(rawState) ? rawState : "";
  const sort = COLUMNS.find((c) => c.key === params.get("sort"))?.key ?? "rank";
  // A column away from its own direction says so in the URL, so a board shared by its link opens as it was read.
  const dir = params.get("dir");
  const sense: Sense = dir === "asc" || dir === "desc" ? dir : natural(sort);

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
  // Ordered before renumbered: the order's tiebreak reads the published rank, which renumbering overwrites.
  const ranked = current ? renumbered(ordered(current.ranked.filter(keep), sort, sense), sort, sense) : [];
  const provisional = current ? ordered(current.provisional.filter(keep), sort, sense) : [];
  // A second click on the column already sorted turns it round; a click on any other opens it its own way.
  const onSort = (key: SortKey) => {
    const next = key === sort ? flip(sense) : natural(key);
    update({ sort: key === "rank" ? null : key, dir: next === natural(key) ? null : next });
  };

  return (
    <>
      <section className="board-head">
        <h1>Leaderboards</h1>
        <p>
          The BullsAi rating (Final Points), not the AAI ranking. Overall, Peak, Consistency and Form are the rating's
          points; the Scores beside them are what earned those points. H2H counts elimination and round-robin matches,
          Qualification counts ranking rounds, and medals are national, across all categories.<Info id="leaderboards" />
        </p>
      </section>
      <div className="tabs" role="group" aria-label="Categories">
        {cats.map((c) => (
          <button key={c.key} type="button" className="pill" aria-pressed={c.key === cat.key}
            onClick={() => update({ cat: c.key, filter: null, state: null })}>{c.label}</button>
        ))}
      </div>
      <div className="filters">
        <div className="switch" role="group" aria-label="View">
          {([["board", "Full board"], ["workings", "Rating workings"]] as const).map(([key, label]) => (
            <button key={key} type="button" className="pill" aria-pressed={(key === "workings") === workingsView}
              onClick={() => update({ view: key === "board" ? null : key })}>{label}</button>
          ))}
        </div>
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
                {current?.movement_since && (
                  <p className="sub mv-key">
                    <span className="mv up">▲</span> <span className="mv down">▼</span> <span className="mv eq">=</span>{" "}
                    how each number moved {sinceText(current.movement_since)}
                  </p>
                )}
                {workingsView ? (
                  <>
                    <p className="sub wk-intro">
                      Each part shows its points and, below them, the score that earned them. Open an archer to see every
                      score in their 2-year window and which ones Peak, Consistency and Form were computed from.
                      {workings.loading ? " Loading the scores…"
                        : workings.error === "not_found" ? " The scores appear here after the next data publish."
                        : workings.error ? " The scores couldn't be loaded. Try again in a minute." : ""}
                    </p>
                    <BoardWorkings rows={ranked} scores={workings.data?.archers} cat={cat.key} label="Ranked" />
                    {provisional.length > 0 && (
                      <>
                        <h3 className="board-h">Provisional · fewer than 3 competitions in 2 years<Info id="provisional" /></h3>
                        <BoardWorkings rows={provisional} scores={workings.data?.archers} cat={cat.key} label="Provisional" />
                      </>
                    )}
                  </>
                ) : (
                  <>
                    <BoardTable rows={ranked} cat={cat.key} filter={filter} sort={sort} sense={sense} onSort={onSort} label="Ranked" since={current?.movement_since} />
                    {provisional.length > 0 && (
                      <>
                        <h3 className="board-h">Provisional · fewer than 3 competitions in 2 years<Info id="provisional" /></h3>
                        <BoardTable rows={provisional} cat={cat.key} filter={filter} sort={sort} sense={sense} onSort={onSort} label="Provisional" since={current?.movement_since} />
                      </>
                    )}
                  </>
                )}
              </>
            )}
        </div>
      </section>
    </>
  );
}
