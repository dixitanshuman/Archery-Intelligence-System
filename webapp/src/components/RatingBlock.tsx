import { DASH, fmtScore, worldLevel } from "../lib/format";
import { useDoc } from "../lib/api";
import { coverageNote, unratedReason } from "../lib/rating";
import { formWindowOf } from "../lib/ratingProse";
import type { MethodDoc, Rating, RatingPart } from "../types";
import { Info } from "./Info";

const ANCHORS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];

/** `ageCategory` is only read to say why an archer has no rating: with no age group there is no benchmark. */
export function RatingBlock({ rating, ageCategory }: { rating: Rating | null; ageCategory: string | null }) {
  // The Form window is the model's, so the note names it from the published constants (cached after the first read).
  const method = useDoc<MethodDoc>("page", "method");
  const windowDays = formWindowOf(method.data?.constants);
  if (!rating || rating.final_points === null) {
    return (
      <div className="rating">
        <div className="rl">Rating · Final Points<Info id="rating" /></div>
        <div className="rv">{DASH}</div>
        <div className="rs">{unratedReason(rating, ageCategory)}{rating && ageCategory === null && <Info id="ages" />}</div>
      </div>
    );
  }
  const parts: [string, RatingPart][] = [["Peak", rating.peak], ["Consistency", rating.consistency], ["Form", rating.form]];
  return (
    <div className="rating">
      <div className="rl">Rating · Final Points{rating.provisional ? " · provisional" : ""}<Info id="rating" /></div>
      <div className="rv">{fmtScore(rating.final_points)}</div>
      <div className="rs">
        <span className="rlevel">{worldLevel(rating.final_points)}<Info id="points" /></span>
        <span>{rating.competitions} competition{rating.competitions === 1 ? "" : "s"} in 2 years</span>
      </div>
      {parts.map(([name, part]) => (
        <div className={part.points === null ? "pr absent" : "pr"} key={name}>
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
      {coverageNote(rating, windowDays) && <div className="note">{coverageNote(rating, windowDays)}</div>}
    </div>
  );
}
