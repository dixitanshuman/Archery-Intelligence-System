import { Fragment, useState } from "react";
import { Link } from "react-router";
import { VbfMark } from "./VbfMark";
import { DASH, fmtDate, fmtScore, fmtWhole } from "../lib/format";
import type { CountedScore, LeaderRow } from "../types";

/** The three measures, in the order the board shows them. */
export const MEASURES = [
  { key: "peak", label: "Peak", rule: "the mean of their best rounds" },
  { key: "consistency", label: "Consistency", rule: "the mean once the highest and lowest rounds are trimmed" },
  { key: "form", label: "Form", rule: "the mean of their best rounds in the last 12 months" },
] as const;
type Measure = (typeof MEASURES)[number]["key"];

/** How many scores fed a measure, and their mean: the number a reader can check against the board. */
export function used(scores: CountedScore[], measure: Measure): { n: number; mean: number | null } {
  const picked = scores.filter((s) => s[measure] && s.score !== null).map((s) => s.score as number);
  return { n: picked.length, mean: picked.length ? picked.reduce((a, b) => a + b, 0) / picked.length : null };
}

function Part({ points, score }: { points: number | null; score: number | null }) {
  return (
    <span className="wk-part">
      <b>{fmtWhole(points)}</b>
      <span className="wk-score">{fmtScore(score)}</span>
    </span>
  );
}

/** The scores behind one archer's rating, newest first, each marked with the measures it fed. */
export function ScoreList({ scores, row }: { scores: CountedScore[] | undefined; row: LeaderRow }) {
  if (!scores || scores.length === 0) return <p className="empty">No scores were published for this archer.</p>;
  return (
    <table className="wk-scores" aria-label={`Scores behind ${row.name}'s rating`}>
      <thead>
        <tr>
          <th className="dt">Date</th><th className="nm">Competition</th><th className="n">Score</th>
          {MEASURES.map((m) => <th key={m.key} className="n mk">{m.label}</th>)}
        </tr>
      </thead>
      <tbody>
        {scores.map((s, i) => (
          <tr key={i} className={s.peak || s.consistency || s.form ? "" : "wk-unused"}>
            <td className="dt">{fmtDate(s.day)}</td>
            <td className="nm">{s.competition}<span className="wk-level">{s.level}</span></td>
            <td className="n">{fmtScore(s.score)}</td>
            {MEASURES.map((m) => (
              <td key={m.key} className="n mk">
                {s[m.key] ? <span className={`wk-dot wk-${m.key}`} aria-label={`counted in ${m.label}`}>●</span> : <span className="vh">not counted</span>}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <td colSpan={3} className="nm">Mean of the marked scores</td>
          {MEASURES.map((m) => {
            const u = used(scores, m.key);
            return (
              <td key={m.key} className="n mk" title={`${m.label}: ${m.rule}`}>
                {u.mean === null ? DASH : <>{fmtScore(Math.round(u.mean * 10) / 10)}<span className="wk-n"> of {u.n}</span></>}
              </td>
            );
          })}
        </tr>
      </tfoot>
    </table>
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
      <button type="button" className="lg-toggle wk-all" onClick={() => setOpen(allOpen ? new Set() : new Set(rows.map((r) => r.id)))}>
        {allOpen ? "Hide every archer's scores" : "Show every archer's scores"}
      </button>
      <table className="board wk" aria-label={label}>
        <thead>
          <tr>
            <th className="n">Rank</th><th className="nm">Archer</th><th className="n">Overall</th>
            {MEASURES.map((m) => <th key={m.key} className="n" title={`${m.label}: points, and below them the score that earned them, ${m.rule}`}>{m.label}</th>)}
            <th className="n">Rated rounds</th><th className="n"><span className="vh">Scores</span></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const isOpen = open.has(r.id);
            return (
              <Fragment key={r.id}>
                <tr className={isOpen ? "wk-open" : ""}>
                  <td className="n">{r.rank ?? DASH}</td>
                  <td className="nm">
                    <Link to={`/archer/${r.id}?cat=${cat}`}>{r.name}</Link>
                    {r.vbf && <VbfMark />}
                    <div className="dt">{r.state ?? DASH}</div>
                  </td>
                  <td className="n"><b>{fmtWhole(r.rating)}</b></td>
                  <td className="n"><Part points={r.peak} score={r.peak_score} /></td>
                  <td className="n"><Part points={r.consistency} score={r.consistency_score} /></td>
                  <td className="n"><Part points={r.form} score={r.form_score} /></td>
                  <td className="n">{r.competitions}</td>
                  <td className="n">
                    <button type="button" className="lg-toggle" aria-expanded={isOpen} onClick={() => toggle(r.id)}>
                      {isOpen ? "Hide scores" : "Show scores"}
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
