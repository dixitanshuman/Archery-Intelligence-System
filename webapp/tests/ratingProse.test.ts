import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  absenceProse, blendProse, consistencyProse, formProse, peakProse, recentVersusForm, tailProse,
} from "../src/lib/ratingProse";
import type { RatingConstants } from "../src/types";

// What the publisher puts in the Method document under each model. tests/test_webapp_method.py pins this file
// to the real constants(), so a model change that is not reflected here fails there.
const models = JSON.parse(readFileSync(new URL("./fixtures/rating-constants.json", import.meta.url), "utf-8")) as
  Record<"v1" | "v2", RatingConstants>;
const v1 = models.v1;
const v2 = models.v2;

/** Every sentence the page builds from the rating model, in one string. */
const page = (rm: RatingConstants) => [
  peakProse(rm), consistencyProse(rm), formProse(rm), blendProse(rm), absenceProse(rm) ?? "", tailProse(rm), recentVersusForm(rm, 4),
].join("\n");

describe("the rating prose under v2", () => {
  it("describes the new model", () => {
    expect(peakProse(v2)).toMatch(/8 for a senior, 6 at under-21 and 4 at under-18/);
    expect(consistencyProse(v2)).toMatch(/best and worst 10% set aside/);
    expect(consistencyProse(v2)).toMatch(/At least 4 scores \(3 at under-18\) must be left after the trim/);
    expect(formProse(v2)).toMatch(/their best scores in the last 365 days: 4 for a senior, 4 at under-21 and 3 at under-18/);
    expect(blendProse(v2)).toMatch(/Form 40%, Peak 35%, Consistency 25%\. Form carries most because it is the only measure tied to the last year/);
    expect(tailProse(v2)).toMatch(/reach 0 at 50 points of score below it/);
    expect(absenceProse(v2)).toMatch(/no Consistency.*no Form/);
    expect(absenceProse(v2)).toContain('for example "Built from 75% of the model: no Consistency (too few rounds)"');
    expect(absenceProse(v2)).toContain("has not shot in the last 365 days has no Form");
    expect(recentVersusForm(v2, 4)).toMatch(/not the rating's Form, which takes their best scores in the last 365 days: 4 for a senior/);
  });
});

describe("the rating prose under v1, the model an operator can revert to", () => {
  it("describes the old model and not the new one", () => {
    expect(peakProse(v1)).toBe("the mean of their best 4 scores.");
    expect(consistencyProse(v1)).toBe("the mean of all of their scores.");
    expect(formProse(v1)).toBe("the mean of their latest 4 scores.");
    expect(blendProse(v1)).toMatch(/^Final Points is the plain mean of the three\./);
    expect(tailProse(v1)).toMatch(/to 0 at a score of 0/);
    expect(absenceProse(v1)).toBeNull();
    expect(recentVersusForm(v1, 4)).toBe("The rating's Form is the same mean, scored against the benchmark.");
  });
  it("never prints a blank, a null or a v2-only claim", () => {
    const text = page(v1);
    expect(text).not.toMatch(/null|undefined|NaN|\[object/);
    expect(text).not.toMatch(/ {2}/);
    expect(text).not.toMatch(/\bbest 4 scores in the last|days|set aside|trim|carries most|reach 0 at|\d+%/);
    expect(text).not.toMatch(/A senior has more rounds/);
  });
});

describe("a rule a model switches off is read, not assumed", () => {
  it("drops the window when there is none, and says latest when Form takes the latest", () => {
    expect(formProse(v1)).not.toMatch(/days|window/);
    expect(formProse({ ...v1, form_selects: "best" })).toBe("the mean of their best 4 scores.");
  });
  it("derives the absence example and window from the model, not from v2", () => {
    const text = absenceProse({ ...v2, weights: { peak: 0.5, consistency: 0.1, form: 0.4 }, form_window_days: 180 });
    expect(text).toContain("Built from 90% of the model: no Consistency (too few rounds)");
    expect(text).toContain("has not shot in the last 180 days has no Form");
    expect(text).not.toMatch(/365|75%/);
    // a model whose only absent measure is Form quotes that gap, with the share its weights leave
    const formOnly = absenceProse({ ...v2, min_kept: { senior: 1, u21: 1, u18: 1 }, form_window_days: 180 });
    expect(formOnly).toContain("Built from 60% of the model: no Form (nothing in the last 180 days)");
  });
  it("describes a stretched tail as neither a floor nor a straight line to the origin", () => {
    const text = tailProse({ ...v2, tail: "extend", zero_below: null });
    expect(text).toMatch(/slope of the lowest segment/);
    expect(text).not.toMatch(/to 0 at a score of 0|reach 0 at/);
  });
  it("falls back to the straight line when a floor has no span to read", () => {
    expect(tailProse({ ...v2, zero_below: null })).toMatch(/to 0 at a score of 0/);
  });
  it("only claims a senior has more rounds when the senior Peak really is larger", () => {
    expect(peakProse({ ...v2, peak_n: { senior: 4, u21: 6, u18: 4 } })).not.toMatch(/more rounds behind/);
  });
});
