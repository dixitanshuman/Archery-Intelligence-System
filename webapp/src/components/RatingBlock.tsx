import { DASH, fmtScore, worldLevel } from "../lib/format";
import type { Rating, RatingPart } from "../types";
import { Info } from "./Info";

const ANCHORS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];

export function RatingBlock({ rating }: { rating: Rating | null }) {
  if (!rating || rating.final_points === null) {
    return (
      <div className="rating">
        <div className="rl">Rating · Final Points<Info id="rating" /></div>
        <div className="rv">{DASH}</div>
        <div className="rs">No rating in this category: no full 720 round in the last two years.</div>
      </div>
    );
  }
  const parts: [string, RatingPart][] = [["Potential", rating.potential], ["Average", rating.average], ["Form", rating.form]];
  return (
    <div className="rating">
      <div className="rl">Rating · Final Points{rating.provisional ? " · provisional" : ""}<Info id="rating" /></div>
      <div className="rv">{fmtScore(rating.final_points)}</div>
      <div className="rs">
        <span className="rlevel">{worldLevel(rating.final_points)}<Info id="points" /></span>
        <span>{rating.competitions} competition{rating.competitions === 1 ? "" : "s"} in 2 years</span>
      </div>
      {parts.map(([name, part]) => (
        <div className="pr" key={name}>
          <span>{name}</span>
          <div className="tr">
            <i style={{ width: `${Math.min(part.points ?? 0, 100)}%` }} />
            {ANCHORS.map((a) => <b key={a.at} style={{ left: `${a.at}%` }} />)}
          </div>
          <em>{fmtScore(part.points)}</em>
        </div>
      ))}
      <div className="ticks">{ANCHORS.map((a) => <span key={a.at} style={{ left: `${a.at}%` }}>{a.label}</span>)}</div>
      {rating.provisional && <div className="note">Provisional: fewer than 3 competitions.</div>}
    </div>
  );
}
