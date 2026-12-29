import { Fragment, useState } from "react";
import { Link } from "react-router";
import { VbfMark } from "./VbfMark";
import { DASH, fmtDate, fmtScore, fmtWhole } from "../lib/format";
import type { CountedScore, LeaderRow } from "../types";

/** The three measures, in the order the board shows them, with the rule each is computed by. */
export const MEASURES = [
  { key: "peak", label: "Peak", short: "Peak", rule: "the mean of their best rounds" },
  { key: "consistency", label: "Consistency", short: "Cons.", rule: "the mean once the highest and lowest rounds are trimmed" },
  { key: "form", label: "Form", short: "Form", rule: "the mean of their best rounds in the last 12 months" },
] as const;
type Measure = (typeof MEASURES)[number]["key"];

const pointsOf = (r: LeaderRow, m: Measure) => r[m];
const scoreOf = (r: LeaderRow, m: Measure) => r[`${m}_score`];

/** How many scores fed a measure, and their mean: the number a reader can check against the board. */
export function used(scores: CountedScore[], measure: Measure): { n: number; mean: number | null } {
  const picked = scores.filter((s) => s[measure] && s.score !== null).map((s) => s.score as number);
  return { n: picked.length, mean: picked.length ? picked.reduce((a, b) => a + b, 0) / picked.length : null };
}

/** A share of 100 for a bar or ring, kept inside 0-100 so a stray number never draws past its track. */
const pct = (v: number | null) => (v === null ? 0 : Math.max(0, Math.min(100, v)));

/** The overall rating inside a thin ring that fills to it, out of 100. */
function Ring({ value }: { value: number | null }) {
  const r = 17, c = 2 * Math.PI * r;
  return (
    <span className="wk-ring" aria-label={`Overall ${fmtWhole(value)}`}>
      <svg viewBox="0 0 40 40" aria-hidden="true">
        <circle className="wk-ring-track" cx="20" cy="20" r={r} />
        <circle className="wk-ring-fill" cx="20" cy="20" r={r} strokeDasharray={`${(pct(value) / 100) * c} ${c}`} transform="rotate(-90 20 20)" />
      </svg>
      <b>{fmtWhole(value)}</b>
    </span>
  );
}

/** One measure on the board: its points, a bar of them out of 100, and the score that earned them. */
function Part({ measure, points, score }: { measure: Measure; points: number | null; score: number | null }) {
  return (
    <span className={`wk-part wk-${measure}`}>
      <b className="wk-pts">{fmtWhole(points)}</b>
      <span className="wk-bar" aria-hidden="true"><i style={{ width: `${pct(points)}%` }} /></span>
      <span className="wk-score">{fmtScore(score)}</span>
    </span>
  );
}

/** The scores behind one archer's rating: a summary of each measure, then every score newest first,
 *  each with a bar placing it among their own scores and a chip for every measure it fed. */
export function ScoreList({ scores, row, initial = null }: {
  scores: CountedScore[] | undefined; row: LeaderRow; initial?: Measure | null;
}) {
  // A measure picked on its card narrows the list to the scores it was computed from; picked again, all return.
  const [focus, setFocus] = useState<Measure | null>(initial);
  if (!scores || scores.length === 0) return <p className="empty">No scores were published for this archer.</p>;
  const values = scores.flatMap((s) => (s.score === null ? [] : [s.score]));
  const hi = Math.max(...values), lo = Math.min(...values);
  // The bars start a little below the lowest score, so the lowest still shows as a sliver and not as nothing.
  const floor = lo - Math.max(4, (hi - lo) * 0.25);
  const width = (s: number | null) => (s === null || hi === floor ? 0 : ((s - floor) / (hi - floor)) * 100);
  return (
    <div className="wk-panel">
      <div className={"wk-sum" + (focus ? " wk-focused" : "")}>
        {MEASURES.map((m) => {
          const u = used(scores, m.key);
          return (
            <button key={m.key} type="button" className={`wk-sum-card wk-${m.key}`} aria-pressed={focus === m.key}
              title={focus === m.key ? "Show every score again" : `Show only the scores ${m.label} used: ${m.rule}`}
              onClick={() => setFocus(focus === m.key ? null : m.key)}>
              <span className="wk-sum-l">{m.label}</span>
              <span className="wk-sum-v">{u.mean === null ? DASH : fmtScore(Math.round(u.mean * 10) / 10)}</span>
              <span className="wk-sum-d">
                {u.mean === null ? "not enough scores" : <>mean of <span className="wk-n">{u.n}</span> of {scores.length} scores</>}
                {pointsOf(row, m.key) !== null && <> · <b>{fmtWhole(pointsOf(row, m.key))}</b> pts</>}
              </span>
            </button>
          );
        })}
      </div>
      {focus && (
        <p className="wk-focus">
          Showing only the {used(scores, focus).n} scores {MEASURES.find((m) => m.key === focus)?.label} was computed from.{" "}
          <button type="button" className="wk-link" onClick={() => setFocus(null)}>Show all {scores.length} scores</button>
        </p>
      )}
      <table className="wk-scores" aria-label={`Scores behind ${row.name}'s rating`}>
        <thead>
          <tr>
            <th className="dt">Date</th><th className="nm">Competition</th><th className="sc">Score</th><th className="mk">Counted in</th>
          </tr>
        </thead>
        <tbody>
          {scores.filter((s) => !focus || s[focus]).map((s, i) => {
            const counted = s.peak || s.consistency || s.form;
            return (
              <tr key={i} className={counted ? "" : "wk-unused"}>
                <td className="dt">{fmtDate(s.day)}</td>
                <td className="nm">{s.competition}<span className="wk-level">{s.level}</span></td>
                <td className="sc">
                  <span className="wk-sc">
                    <span className="wk-sbar" aria-hidden="true"><i style={{ width: `${width(s.score)}%` }} /></span>
                    <span className="wk-sv">{fmtScore(s.score)}</span>
                  </span>
                </td>
                <td className="mk">
                  {counted ? MEASURES.map((m) => s[m.key] && (
                    <span key={m.key} className={`wk-chip wk-${m.key}`} aria-label={`counted in ${m.label}`}>{m.short}</span>
                  )) : <span className="wk-none">not counted</span>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The workings view: rank, the overall rating and its three parts, and under each archer the scores that made them. */
export function BoardWorkings({ rows, scores, cat, label }: {
  rows: LeaderRow[]; scores: Record<string, CountedScore[]> | undefined; cat: string; label: string;
}) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  if (rows.length === 0) return <p className="empty">No archer matches these filters.</p>;
  const toggle = (id: string) => setOpen((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });
  const allOpen = rows.every((r) => open.has(r.id));
  return (
    <div className="table-wrap">
      <div className="wk-tools">
        <span className="wk-legend">
          {MEASURES.map((m) => <span key={m.key} className={`wk-key wk-${m.key}`}>{m.label}</span>)}
          <span className="wk-key-note">points out of 100, and the score that earned them</span>
        </span>
        <button type="button" className="wk-all" onClick={() => setOpen(allOpen ? new Set() : new Set(rows.map((r) => r.id)))}>
          {allOpen ? "Hide every archer's scores" : "Show every archer's scores"}
        </button>
      </div>
      <table className="board wk" aria-label={label}>
        <thead>
          <tr>
            <th className="n">Rank</th><th className="nm">Archer</th><th className="n">Overall</th>
            {MEASURES.map((m) => <th key={m.key} className={`n wk-h wk-${m.key}`} title={`${m.label}: points, and below them the score that earned them, ${m.rule}`}>{m.label}</th>)}
            <th className="n">Rated rounds</th><th className="n"><span className="vh">Scores</span></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const isOpen = open.has(r.id);
            return (
              <Fragment key={r.id}>
                <tr className={isOpen ? "wk-row wk-open" : "wk-row"}>
                  <td className="n wk-rank">{r.rank ?? DASH}</td>
                  <td className="nm">
                    <Link to={`/archer/${r.id}?cat=${cat}`}>{r.name}</Link>
                    {r.vbf && <VbfMark />}
                    <div className="dt">{r.state ?? DASH}</div>
                  </td>
                  <td className="n"><Ring value={r.rating} /></td>
                  {MEASURES.map((m) => (
                    <td key={m.key} className="n"><Part measure={m.key} points={pointsOf(r, m.key)} score={scoreOf(r, m.key)} /></td>
                  ))}
                  <td className="n">{r.competitions}</td>
                  <td className="n">
                    <button type="button" className="wk-open-btn" aria-expanded={isOpen} onClick={() => toggle(r.id)}>
                      {isOpen ? "Hide scores" : "Show scores"}<span className="wk-chev" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
                {isOpen && (
                  <tr className="wk-detail">
                    <td colSpan={8}><ScoreList scores={scores?.[r.id]} row={r} /></td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
