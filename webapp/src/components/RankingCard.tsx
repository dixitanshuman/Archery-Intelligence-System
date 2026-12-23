import { Link } from "react-router";
import { RankHistory, type RankMeasure } from "../charts/RankHistory";
import { useDoc } from "../lib/api";
import { fmtDate, ordinal } from "../lib/format";
import { RANK_CATEGORIES, fmtRankPoints, rankHistory, today } from "../lib/nationalRanking";
import type { NationalRankingDoc, VbfJoinedDoc } from "../types";
import { Info } from "./Info";

/** The archer page's national ranking, month by month. Shown only to those who have been on the list. */
export function RankingCard({ id, name, category, measure, onMeasure }: {
  id: string; name: string; category: string; measure: RankMeasure; onMeasure: (m: RankMeasure) => void;
}) {
  const ranking = useDoc<NationalRankingDoc>("page", "national-ranking");
  const dates = useDoc<VbfJoinedDoc>("page", "vbf-joined");
  const event = category.slice(0, 2);
  const label = RANK_CATEGORIES.find((c) => c.key === event)?.label;
  if (!ranking.data || !label) return null;
  const history = rankHistory(ranking.data, id, event, today());
  if (history.length === 0) return null;
  const joined = dates.data?.joined[id] ?? null;
  const now = history[history.length - 1];
  const best = history.reduce((b, p) => (p.rank !== null && (b.rank === null || p.rank < b.rank) ? p : b));
  return (
    <section className="row1">
      <div className="card">
        <h3>National ranking over time<Info id="national-ranking" /></h3>
        <div className="switch" role="group" aria-label="National ranking scale">
          {([["rank", "Rank"], ["points", "Points"]] as const).map(([key, text]) => (
            <button key={key} type="button" className="pill" aria-pressed={measure === key} onClick={() => onMeasure(key)}>{text}</button>
          ))}
        </div>
        <p className="standing-line">
          {now.rank === null ? "Not on the current list" : <><b>{ordinal(now.rank)}</b> of {now.of} in {label}, {fmtRankPoints(now.points as number)} points</>}
          {" · "}best {ordinal(best.rank as number)}, {fmtDate(best.edition)}
        </p>
        <p className="sub">
          The Indian Archery ranking rule applied on the first Monday of every month, all age levels together ·{" "}
          <Link to={`/national-ranking?cat=${event}`}>See the full list</Link>
        </p>
        {joined !== null && joined >= history[0].edition && (
          <div className="legend">
            <span><i className="lg-before" />Before joining VBF</span>
            <span><i className="lg-line" />Since joining</span>
          </div>
        )}
        <RankHistory history={history} joined={joined} measure={measure} name={name} />
        {joined !== null && joined < history[0].edition && (
          <p className="sub">Joined VBF on {fmtDate(joined)}, before this line starts.</p>
        )}
      </div>
    </section>
  );
}
