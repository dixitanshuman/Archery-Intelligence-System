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
/** A change as a soft tinted pill, so it reads as a note on the number rather than a second number beside it. */
function Pill({ d, since, label }: { d: number | null | undefined; since?: MovementSince | null; label: string }) {
  if (!since || d === null || d === undefined) return <span className="pill-slot" />;
  return <span className="pill-slot"><Move d={d} since={since} label={label} /></span>;
}

/** The age-level switch: the archer's own level, then each older level their distance has. */
export interface LevelChoice {
  current: string | null; options: string[]; value: string | null; onChange: (level: string | null) => void;
  /** The distance the chosen level's scores come from, when not the card's own (a recurve sub-junior's 70 m). */
  from?: string | null;
  /** The archer's own age level today, when it differs from the level the card rates them at (a sub-junior on 70 m). */
  ageNow?: string | null;
}

/** A segmented switch on the right of the card's head: today's level, then each older level as a what-if. */
function LevelSelect({ levels }: { levels: LevelChoice }) {
  const choices: [string | null, string][] = [[null, levels.current ?? "Today"], ...levels.options.map((o): [string, string] => [o, o])];
  return (
    <div className="rlv">
      <span className="rlv-k">Rated as</span>
      <div className="rlv-seg" role="group" aria-label="Rate as age level">
        {choices.map(([value, label]) => {
          const on = (levels.value ?? null) === value;
          return (
            <button type="button" key={label} className={on ? "on" : ""} aria-pressed={on}
              title={value ? `What-if: rated as a ${value}` : "Their rating today"}
              onClick={() => levels.onChange(value)}>
              {label}{value === null && !(levels.ageNow && levels.ageNow !== levels.current) && <small>today</small>}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function RatingBlock({ rating, ageCategory, since, levels }: {
  rating: Rating | null; ageCategory: string | null; since?: MovementSince | null; levels?: LevelChoice;
}) {
  // The Form window is the model's, so the note names it from the published constants (cached after the first read).
  const method = useDoc<MethodDoc>("page", "method");
  const windowDays = formWindowOf(method.data?.constants);
  // The look-back is published too, so the card does not restate it; until the document loads the span is left unsaid.
  const years = method.data?.constants.rating_years;
  const projected = Boolean(levels?.value);
  const from = levels?.from ? levels.from.replace(/m$/, " m") : null;
  const switcher = levels && levels.options.length > 0 ? <LevelSelect levels={levels} /> : null;
  if (!rating || rating.final_points === null) {
    return (
      <div className={"rating" + (projected ? " projected" : "")}>
        <div className="rhead">
          <div className="rl">{projected ? `As a ${levels?.value} · Final Points` : "Rating · Final Points"}<Info id="rating" /></div>
          {switcher}
        </div>
        <div className="rv">{DASH}</div>
        <div className="rs">
          {projected
            ? (from && !rating?.competitions
              ? `No ${from} scores${years ? ` in the last ${years} year${years === 1 ? "" : "s"}` : ""} to rate them as a ${levels?.value}.`
              : `Not enough scores to rate them as a ${levels?.value}.`)
            : <>{unratedReason(rating, ageCategory)}{rating && ageCategory === null && <Info id="ages" />}</>}
        </div>
      </div>
    );
  }
  const parts: [string, RatingPart, RatingPart | undefined][] = [
    ["Peak", rating.peak, rating.change?.peak], ["Consistency", rating.consistency, rating.change?.consistency],
    ["Form", rating.form, rating.change?.form]];
  const showMoves = Boolean(since && rating.change);
  return (
    <div className={"rating" + (projected ? " projected" : "")}>
      <div className="rhead">
        <div className="rl">{projected ? `As a ${levels?.value} · Final Points` : "Rating · Final Points"}{rating.provisional ? " · provisional" : ""}<Info id="rating" /></div>
        {switcher}
      </div>
      <div className="rv">{fmtWhole(rating.final_points)}
        {rating.change === null ? <NewMark since={since} /> : <Move d={rating.change?.final_points} since={since} label="Final Points" />}</div>
      <div className="rs">
        <span className="rlevel">{worldLevel(rating.final_points)}<Info id="points" /></span>
        <span>{rating.competitions} competition{rating.competitions === 1 ? "" : "s"}{years ? ` in ${years} year${years === 1 ? "" : "s"}` : ""}</span>
      </div>
      {showMoves ? parts.map(([name, part, moved]) => (
        // With movement each measure gets two lines: its name, score and points on top, each change as a soft pill,
        // and the bar beneath at full width. Nothing has to share a narrow column, so nothing crowds.
        <div className={part.points === null ? "prm absent" : "prm"} key={name}>
          <div className="prm-top">
            <span className="prm-name">{name}</span>
            <span className="prm-score" title={`${name} score`}>
              {part.score !== null && <>Score {fmtWhole(part.score)}<Pill d={moved?.score} since={since} label={`${name} score`} /></>}
            </span>
            <span className="prm-pts">{fmtWhole(part.points)}</span>
            <Pill d={moved?.points} since={since} label={`${name} points`} />
          </div>
          <div className="tr">
            <i style={{ width: `${Math.min(part.points ?? 0, 100)}%` }} />
            {ANCHORS.map((a) => <b key={a.at} style={{ left: `${a.at}%` }} />)}
          </div>
        </div>
      )) : parts.map(([name, part]) => (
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
      <div className={"ticks" + (showMoves ? " withmv" : "")}>{ANCHORS.map((a) => <span key={a.at} style={{ left: `${a.at}%` }}>{a.label}</span>)}</div>
      {showMoves && since && <div className="note mv-note">▲ ▼ = change {sinceText(since)}</div>}
      {since && rating.change === null && <div className="note mv-note">New rating {sinceText(since)}</div>}
      {levels?.ageNow && levels.current && levels.ageNow !== levels.current && (
        <div className="note age-note">
          {levels.ageNow} today, rated as a {levels.current}: this distance has no {levels.ageNow} benchmark.
        </div>
      )}
      {projected && (
        <div className="note proj-note">
          A what-if, not their rating: {from ? `their ${from} scores` : "today's scores"} measured by the {levels?.value} rules and the {levels?.value} world benchmark.
        </div>
      )}
      {rating.provisional && <div className="note">Provisional: fewer than 3 competitions.</div>}
      {coverageNote(rating, windowDays) && <div className="note">{coverageNote(rating, windowDays)}</div>}
    </div>
  );
}
