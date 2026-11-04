import { Link } from "react-router";
import { DASH, fmtDate, fmtGap, fmtScore, ordinal } from "../lib/format";
import { DayChip } from "./DayChip";
import type { ResultRow } from "../types";

function Score({ r }: { r: ResultRow }) {
  if (r.single_distance) return <span className="muted">{r.first_distance ?? DASH} · one distance</span>;
  if (r.below_floor) return <span className="muted">{fmtScore(r.score)} · below 400</span>;
  return <b>{fmtScore(r.score)}{r.rounds > 1 && <span className="calc">avg of {r.rounds}</span>}</b>;
}

function Gap({ r }: { r: ResultRow }) {
  if (r.gap_leader == null) return <>{DASH}</>;
  return <><b>{fmtGap(r.gap_leader)}</b><div className="dt">top 8 {fmtGap(r.gap_top8)}</div></>;
}

function Finish({ r }: { r: ResultRow }) {
  if (r.medal) return <span className={`md ${r.medal.toLowerCase()}`}>{r.medal}</span>;
  return r.finish ? <b>{ordinal(r.finish)}</b> : <>{DASH}</>;
}

export function ResultsTable({ rows }: { rows: ResultRow[] }) {
  if (rows.length === 0) return <p className="empty">No qualification results for this filter.</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Competition</th><th className="n">Score</th><th className="n" title="Points from the best other score in the same field; positive means they led">vs leader</th><th>Rank → Finish</th></tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.competition_id}:${i}`}>
              <td>
                <div className="cn">{r.archive === "national"
                  ? <Link to={`/competitions/${r.competition_id.replace("n:", "")}`}>{r.competition}</Link> : r.competition}</div>
                {/* The age level is the event's, so a senior who also shot Junior reads as two different fields. */}
                <div className="dt">{fmtDate(r.day)} · {r.archive === "national" ? "National" : "International"}
                  {r.age && ` · ${r.age}`}</div>
                <DayChip band={r.day_band} index={r.day_index} />
                {r.vs_usual != null && <span className="vsu" title="This score against the archer's own usual level">own level {fmtGap(r.vs_usual)}</span>}
              </td>
              <td className="n"><Score r={r} /></td>
              <td className="n"><Gap r={r} /></td>
              <td>
                {r.rank ? <>Q{r.rank}{r.rank_calculated && <span className="calc" title="Calculated: the page printed no rank">calc.</span>}</> : DASH}
                {" → "}<Finish r={r} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
