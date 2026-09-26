import { useEffect, useState } from "react";
import { Link } from "react-router";
import { DASH, fmtDate, roundLabel } from "../lib/format";
import type { MatchRow } from "../types";

const FIRST = 20;

/** Every match in the filter, newest first; the latest 20 until asked for all. */
export function MatchesTable({ matches, filter, cat }: { matches: MatchRow[]; filter: string; cat: string }) {
  const [all, setAll] = useState(false);
  useEffect(() => { setAll(false); }, [filter, matches]);
  const rows = matches.filter((m) => m.filters.includes(filter));
  if (rows.length === 0) return <p className="empty">No matches for this filter.</p>;
  const shown = all ? rows : rows.slice(0, FIRST);
  return (
    <>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Competition</th><th>Round</th><th>Opponent</th><th className="n">Score</th><th>Result</th></tr></thead>
          <tbody>
            {shown.map((m, i) => (
              <tr key={`${m.competition_id}:${m.round}:${i}`}>
                <td>
                  <div className="cn">{m.competition}</div>
                  <div className="dt">{fmtDate(m.day)} · {m.archive === "national" ? "National" : "International"}</div>
                </td>
                <td>{roundLabel(m.round)}</td>
                <td>
                  {m.opponent_id ? <Link to={`/archer/${m.opponent_id}?cat=${cat}`}>{m.opponent ?? m.opponent_id}</Link> : (m.opponent ?? DASH)}
                  {m.opponent_noc && <span className="noc">{m.opponent_noc}</span>}
                </td>
                <td className="n">
                  {m.score_for !== null && m.score_against !== null ? `${m.score_for}–${m.score_against}` : DASH}
                  {m.shoot_off && <span className="calc" title="Decided by a shoot-off">SO</span>}
                </td>
                <td>{m.walkover ? <span className="muted">Walkover</span> : m.won ? <b>Won</b> : "Lost"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > FIRST && (
        <button type="button" className="link" onClick={() => setAll(!all)}>
          {all ? `Show the latest ${FIRST}` : `Show all ${rows.length} matches`}
        </button>
      )}
    </>
  );
}
