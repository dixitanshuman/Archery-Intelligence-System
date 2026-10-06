import { describe, expect, it } from "vitest";
import { coverageNote, missingMeasures, unratedReason } from "../src/lib/rating";
import type { Rating, RatingPart } from "../src/types";

const part = (points: number | null): RatingPart => ({ score: points === null ? null : 600, points });
const rating = (peak: number | null, consistency: number | null, form: number | null, coverage: number): Rating => ({
  final_points: 60, peak: part(peak), consistency: part(consistency), form: part(form), coverage,
  competitions: 4, provisional: false, benchmark: "Recurve Men(Senior)",
});

describe("what a rating says about the measures it lacks", () => {
  it("says nothing about a whole rating", () => {
    expect(coverageNote(rating(60, 55, 70, 1))).toBeNull();
  });
  it("names the missing Consistency and the share of the model left", () => {
    expect(coverageNote(rating(60, null, 70, 0.75))).toBe("Built from 75% of the model: no Consistency (too few rounds).");
  });
  it("names both gaps when only Peak exists", () => {
    expect(coverageNote(rating(60, null, null, 0.35), 365)).toBe(
      "Built from 35% of the model: no Consistency (too few rounds), no Form (nothing in the last 365 days).");
  });
  it("names the Form window the model has, and does not invent one while it is unknown", () => {
    expect(coverageNote(rating(60, 55, null, 0.6), 90)).toBe("Built from 60% of the model: no Form (nothing in the last 90 days).");
    expect(coverageNote(rating(60, 55, null, 0.6))).toBe("Built from 60% of the model: no Form (nothing in the Form window).");
  });
  it("names a missing Peak too, so a gap is never silently dropped", () => {
    expect(missingMeasures(rating(null, 50, 60, 0.65))).toEqual(["no Peak"]);
  });
  it("does not call a measure that scored 0 points missing", () => {
    expect(missingMeasures(rating(60, 0, 0, 1))).toEqual([]);
    expect(missingMeasures(rating(60, null, 0, 0.75))).toEqual(["no Consistency (too few rounds)"]);
  });
});

describe("why a category has no Final Points", () => {
  it("blames the rounds when nothing counted", () => {
    expect(unratedReason(null, "Senior")).toMatch(/no full 720 round/);
  });
  it("blames the missing date of birth when there are scores but no age group", () => {
    const text = unratedReason({ ...rating(null, null, null, 0), final_points: null }, null);
    expect(text).toMatch(/date of birth/);
    expect(text).not.toMatch(/720/);
  });
  it("blames the benchmark, not the birth date, when the archer has an age group", () => {
    const text = unratedReason({ ...rating(null, null, null, 0), final_points: null }, "Senior");
    expect(text).toMatch(/no world benchmark/);
    expect(text).not.toMatch(/date of birth/);
  });
});
