import { DASH, fmtWhole, worldLevel } from "../lib/format";
import { useDoc } from "../lib/api";
import { coverageNote, unratedReason } from "../lib/rating";
import { formWindowOf } from "../lib/ratingProse";
import type { MethodDoc, MovementSince, Rating, RatingPart } from "../types";
import { Move, NewMark, sinceText } from "./Move";
import { Info } from "./Info";

// The 50/75/90 marks are the fixed benchmark points of the #32, #8 and #3 world lines. They are not among the
// published method constants (only the Method page's prose restates them), so they stay a literal here.
const ANCHORS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];

/** `ageCategory` is only read to say why an archer has no rating: with no age group there is no benchmark. */
export function RatingBlock({ rating, ageCategory, since }: {
  rating: Rating | null; ageCategory: string | null; since?: MovementSince | null;
}) {
  // The Form window is the model's, so the note names it from the published constants (cached after the first read).
  const method = useDoc<MethodDoc>("page", "method");
  const windowDays = formWindowOf(method.data?.constants);
  // The look-back is published too, so the card does not restate it; until the document loads the span is left unsaid.
  const years = method.data?.constants.rating_years;
  if (!rating || rating.final_points === null) {
    return (
      <div className="rating">
        <div className="rl">Rating · Final Points<Info id="rating" /></div>
        <div className="rv">{DASH}</div>
        <div className="rs">{unratedReason(rating, ageCategory)}{rating && ageCategory === null && <Info id="ages" />}</div>
      </div>
    );
  }
  const parts: [string, RatingPart, RatingPart | undefined][] = [
    ["Peak", rating.peak, rating.change?.peak], ["Consistency", rating.consistency, rating.change?.consistency],
    ["Form", rating.form, rating.change?.form]];
  return (
    <div className="rating">
      <div className="rl">Rating · Final Points{rating.provisional ? " · provisional" : ""}<Info id="rating" /></div>
      <div className="rv">{fmtWhole(rating.final_points)}
        {rating.change === null ? <NewMark since={since} /> : <Move d={rating.change?.final_points} since={since} label="Final Points" />}</div>
      <div className="rs">
        <span className="rlevel">{worldLevel(rating.final_points)}<Info id="points" /></span>
        <span>{rating.competitions} competition{rating.competitions === 1 ? "" : "s"}{years ? ` in ${years} year${years === 1 ? "" : "s"}` : ""}</span>
      </div>
      {parts.map(([name, part]) => (
        <div className={part.points === null ? "pr absent" : "pr"} key={name}>
          <span>{name}</span>
          <div className="tr">
            <i style={{ width: `${Math.min(part.points ?? 0, 100)}%` }} />
            {ANCHORS.map((a) => <b key={a.at} style={{ left: `${a.at}%` }} />)}
          </div>
          {/* Points, then the score they were measured from in brackets - both whole, as the leaderboard prints them. */}
          <em>{fmtWhole(part.points)}{part.score !== null && <small title={`${name} score`}>({fmtWhole(part.score)})</small>}</em>
        </div>
      ))}
      <div className="ticks">{ANCHORS.map((a) => <span key={a.at} style={{ left: `${a.at}%` }}>{a.label}</span>)}</div>
      {/* The movement in a table of its own under the bars, points and score in aligned columns, rather than
          squeezed between the numbers on each bar's row. */}
      {since && rating.change && (
        <table className="mv-table">
          <caption>Change {sinceText(since)}</caption>
          <thead><tr><th scope="col"><span className="vh">Measure</span></th><th scope="col">Points</th><th scope="col">Score</th></tr></thead>
          <tbody>
            {parts.map(([name, , moved]) => (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td><Move d={moved?.points} since={since} label={`${name} points`} /></td>
                <td><Move d={moved?.score} since={since} label={`${name} score`} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {since && rating.change === null && <div className="note mv-note">New rating {sinceText(since)}</div>}
      {rating.provisional && <div className="note">Provisional: fewer than 3 competitions.</div>}
      {coverageNote(rating, windowDays) && <div className="note">{coverageNote(rating, windowDays)}</div>}
    </div>
  );
}
