import type { Rating } from "../types";
import { noFormPhrase } from "./ratingProse";

/** The measures a rating could not compute, in the words its card uses. Absent means null, never 0:
 *  an archer whose Consistency scored 0 points has a Consistency, a poor one. */
export function missingMeasures(rating: Rating, formWindowDays?: number | null): string[] {
  const gaps: string[] = [];
  if (rating.peak.points === null) gaps.push("no Peak");
  if (rating.consistency.points === null) gaps.push("no Consistency (too few rounds)");
  if (rating.form.points === null) gaps.push(noFormPhrase(formWindowDays));
  return gaps;
}

/** What a rating built from fewer than all three measures says about itself; null for a whole one.
 *  Most archers on this corpus have no Consistency, so this reads as a description, not a warning. */
export function coverageNote(rating: Rating, formWindowDays?: number | null): string | null {
  if (!(rating.coverage < 1)) return null;
  const gaps = missingMeasures(rating, formWindowDays);
  const built = `Built from ${Math.round(rating.coverage * 100)}% of the model`;
  return gaps.length ? `${built}: ${gaps.join(", ")}.` : `${built}.`;
}

/** Why a category shows no Final Points. A rating that is null means no full 720 round was counted; a rating
 *  with scores but no points means there was nothing to score them against, which for an archer with no age
 *  group is a Senior-level entry with no date of birth. */
export function unratedReason(rating: Rating | null, ageCategory: string | null): string {
  if (!rating) return "No rating in this category: no full 720 round in the last two years.";
  if (ageCategory === null) {
    return "Not rated: there is no date of birth on record, and a Senior-level entry does not say which age group's benchmark applies.";
  }
  return "Not rated: there is no world benchmark to score these results against.";
}
