import { Link } from "react-router";
import { fmtPct, roundLabel } from "../lib/format";
import type { Elimination, MatchPlay } from "../types";

/** Won and lost by round, close matches, shoot-offs, and the opponents met most often. */
export function MatchPlayCard({ play, elimination, cat }: { play: MatchPlay | null; elimination: Elimination | null; cat: string }) {
  if (!play) return <p className="empty">No matches shot for this filter.</p>;
  return (
    <>
      <div className="rounds">
        {play.by_round.map((r) => (
          <div className="rr" key={r.round}>
            <span>{roundLabel(r.round)}</span>
            <span className="rbar" role="img" aria-label={`${r.wins} won, ${r.losses} lost`}>
              <i className="w" style={{ flexGrow: r.wins }} />
              <i className="l" style={{ flexGrow: r.losses }} />
            </span>
            <span className="rrv">{r.wins}–{r.losses}{r.win_pct !== null ? ` · ${fmtPct(r.win_pct)}%` : ""}</span>
          </div>
        ))}
      </div>
      <div className="mp-facts">
        <span><b>{play.close.wins}–{play.close.losses}</b> in close matches{play.close.win_pct !== null ? ` · ${fmtPct(play.close.win_pct)}%` : ""}</span>
        {elimination && elimination.shoot_offs > 0 && (
          <span><b>{elimination.shoot_off_wins}/{elimination.shoot_offs}</b> shoot-offs won</span>
        )}
      </div>
      {play.opponents.length > 0 && (
        <>
          <h4 className="mini-h">Met most often</h4>
          <table className="mini">
            <tbody>
              {play.opponents.map((o) => (
                <tr key={o.id ?? o.name}>
                  <td>{o.id ? <Link to={`/archer/${o.id}?cat=${cat}`}>{o.name}</Link> : o.name}
                    {o.noc && <span className="noc">{o.noc}</span>}</td>
                  <td className="n">{o.wins}–{o.losses}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </>
  );
}
