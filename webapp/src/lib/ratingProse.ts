import type { MethodDoc, PerCategory, RatingConstants } from "../types";
import { ratingConstants } from "./method";

/** The sentences How we measure writes about the rating, one function per rule.
 *
 *  The rating model can be switched back (v1: latest-N Form with no window, no trim, equal weights, points
 *  falling straight to the origin), so none of this assumes the numbers or the shape of v2. A rule that a
 *  model switches off is published as null, 0 or a different word, and is read here: it is described
 *  differently or left out, never printed as a blank. The text is plain strings so tests/ratingProse.test.ts
 *  can pin it against both models' published constants. */

const uniform = (p: PerCategory) => p.senior === p.u21 && p.u21 === p.u18;

/** "8 for a senior, 6 at under-21 and 4 at under-18". */
export const perCategory = (p: PerCategory) => `${p.senior} for a senior, ${p.u21} at under-21 and ${p.u18} at under-18`;

/** How many scores a measure takes: one number when every age category takes the same, else per category. */
const howMany = (p: PerCategory) => (uniform(p) ? String(p.senior) : null);

export function peakProse(rm: RatingConstants): string {
  const n = howMany(rm.peak_n);
  if (n) return `the mean of their best ${n} scores.`;
  const base = `the mean of their best scores: ${perCategory(rm.peak_n)}.`;
  return rm.peak_n.senior > rm.peak_n.u18
    ? `${base} A senior has more rounds behind them, so a ceiling drawn from only ${rm.peak_n.u18} of them would be noise.`
    : base;
}

export function consistencyProse(rm: RatingConstants): string {
  const trimmed = rm.trim_pct > 0;
  const base = trimmed
    ? `the mean of their scores with the best and worst ${rm.trim_pct}% set aside, so one exceptional day and one disaster stop deciding how reliable they look.`
    : "the mean of all of their scores.";
  if (rm.min_kept.senior <= 1) return base;
  const need = rm.min_kept.u18 !== rm.min_kept.senior ? `${rm.min_kept.senior} scores (${rm.min_kept.u18} at under-18)` : `${rm.min_kept.senior} scores`;
  return `${base} At least ${need} must ${trimmed ? "be left after the trim" : "be counted"}; below that it is left blank rather than guessed at.`;
}

/** What Form takes: "their best 4 scores in the last 365 days", or "their latest 4 scores". */
export function formRule(rm: RatingConstants): string {
  const pick = rm.form_selects === "best" ? "best" : "latest";
  const window = rm.form_window_days === null ? "" : ` in the last ${rm.form_window_days} days`;
  const n = howMany(rm.form_n);
  return n ? `their ${pick} ${n} scores${window}` : `their ${pick} scores${window}: ${perCategory(rm.form_n)}`;
}

export function formProse(rm: RatingConstants): string {
  const base = `the mean of ${formRule(rm)}.`;
  return rm.form_window_days === null ? base : `${base} Nothing in that window means no Form.`;
}

const NAMES = { peak: "Peak", consistency: "Consistency", form: "Form" } as const;
type Measure = keyof typeof NAMES;

export function blendProse(rm: RatingConstants): string {
  const order = (Object.keys(NAMES) as Measure[]).sort((a, b) => rm.weights[b] - rm.weights[a]);
  const equal = order.every((m) => Math.abs(rm.weights[m] - rm.weights[order[0]]) < 1e-9);
  const rescale = "Where a measure is missing the remaining weights are rescaled, rather than a neutral value being invented for it.";
  if (equal) return `Final Points is the plain mean of the three. ${rescale}`;
  const split = order.map((m) => `${NAMES[m]} ${Math.round(rm.weights[m] * 100)}%`).join(", ");
  const top = order[0];
  const why = top === "form" && rm.form_window_days !== null ? " because it is the only measure tied to the last year" : "";
  return `Final Points is a weighted blend: ${split}. ${NAMES[top]} carries most${why}. ${rescale}`;
}

/** The reason a rating has no Form, in the card's words. The window is the model's own; until it is known
 *  (the Method document is still loading) the phrase names the window without a number. */
export function noFormPhrase(windowDays: number | null | undefined): string {
  return `no Form (nothing in ${windowDays ? `the last ${windowDays} days` : "the Form window"})`;
}

/** The Form window from the Method document: undefined until it has loaded, null when the model has none. */
export function formWindowOf(constants: MethodDoc["constants"] | undefined): number | null | undefined {
  if (!constants) return undefined;
  const rm = ratingConstants(constants);
  return rm.form_window_days === null ? null : rm.form_window_days;
}

/** When a measure can be absent, which is the common case on a corpus where most archers have few rounds. */
export function absenceProse(rm: RatingConstants): string | null {
  const days = rm.form_window_days;
  const consistencyCanBeAbsent = rm.min_kept.senior > 1;
  const gaps: string[] = [];
  if (consistencyCanBeAbsent) gaps.push("an archer with only a few rounds has no Consistency");
  if (days !== null) gaps.push(`one who has not shot in the last ${days} days has no Form`);
  if (gaps.length === 0) return null;
  // The example is the card's own sentence for the first gap, with the share the model's weights leave.
  const [weight, reason] = consistencyCanBeAbsent
    ? [rm.weights.consistency, "no Consistency (too few rounds)"]
    : [rm.weights.form, noFormPhrase(days)];
  return `That is the common case, not an exception: ${gaps.join(", and ")}. Their card says how much of the model the number rests on, `
    + `for example "Built from ${Math.round((1 - weight) * 100)}% of the model: ${reason}". It is still a real rating, built from fewer measures, `
    + "and it moves as soon as the missing one can be computed.";
}

/** How points behave below the lowest anchor (the 50-point one). */
export function tailProse(rm: RatingConstants): string {
  if (rm.tail === "floor-below" && rm.zero_below !== null) {
    return `Below the 50 anchor, points fall in a straight line and reach 0 at ${rm.zero_below} points of score below it. `
      + `A round ${rm.zero_below} short of a world top-32 score is not a partial rating; it is none.`;
  }
  if (rm.tail === "extend") {
    return "Below the 50 anchor, points keep falling at the slope of the lowest segment, down to 0.";
  }
  return "Below the 50 anchor, points fall in a straight line to 0 at a score of 0. "
    + "That way everyone below world top-32 stays spread out and ranked, rather than bunched at zero.";
}

/** The recent-average section's note on how it differs from the rating's Form. */
export function recentVersusForm(rm: RatingConstants, recentN: number): string {
  const same = rm.form_selects === "latest" && rm.form_window_days === null && uniform(rm.form_n) && rm.form_n.senior === recentN;
  return same
    ? "The rating's Form is the same mean, scored against the benchmark."
    : `It is a plain recent average and is not the rating's Form, which takes ${formRule(rm)} and is scored against the benchmark.`;
}
