import { DASH, fmtPct, fmtScore, ordinal } from "../lib/format";
import type { Abroad } from "../types";

/** World events: how many, where they qualified and finished, and the record against each nation. */
export function AbroadCard({ abroad }: { abroad: Abroad | null }) {
  if (!abroad) return <p className="empty">No international results for this filter.</p>;
  return (
    <>
      <div className="facts3">
        <div><strong>{abroad.events}</strong><span>world event{abroad.events === 1 ? "" : "s"}</span></div>
        <div>
          <strong>{abroad.median_rank === null ? DASH : `Q${fmtScore(abroad.median_rank)}`}</strong>
          <span>median qualifying rank{abroad.best_rank !== null ? ` · best Q${abroad.best_rank}` : ""}</span>
        </div>
        <div><strong>{abroad.best_finish === null ? DASH : ordinal(abroad.best_finish)}</strong><span>best finish</span></div>
      </div>
      <p className="sub">{abroad.wins}–{abroad.losses} in matches abroad{abroad.win_pct !== null ? ` · ${fmtPct(abroad.win_pct)}%` : ""}</p>
      {abroad.nations.length > 0 && (
        <div className="scroll-list">
          <table className="mini">
            <thead><tr><th>Against</th><th className="n">Won</th><th className="n">Lost</th></tr></thead>
            <tbody>
              {abroad.nations.map((n) => (
                <tr key={n.noc}><td>{n.noc}</td><td className="n">{n.wins}</td><td className="n">{n.losses}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
