import { describe, expect, it } from "vitest";
import { archer, renderArcher } from "./archerPage.test";
import type { Rating } from "../src/types";

const part = (score: number | null, points: number | null) => ({ score, points });
const RATING: Rating = {
  final_points: 72.4, peak: part(668.2, 80.1), consistency: part(660.5, 70.2), form: part(664.0, 67.0),
  coverage: 1, competitions: 9, provisional: false, benchmark: "Recurve Men(U-21)",
  projections: [{ level: "Senior", final_points: 58.3, peak: part(667.1, 64.4), consistency: part(660.5, 55.0),
    form: part(664.0, 55.6), coverage: 1, benchmark: "Recurve Men(21 or above)" }],
};
const junior = archer({ rating: RATING }, { age_category: "Junior", age: 19, date_of_birth: "2007-03-01" });

describe("the rating card's age-level switch (forward only)", () => {
  it("offers the archer's own level and each older level, and shows today's rating by default", () => {
    const { html, text } = renderArcher(junior);
    expect(html).toContain('aria-label="Rate as age level"');
    expect(html).toMatch(/aria-pressed="true"[^>]*>Junior<small>today<\/small>/);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Senior</);
    expect(text).toContain("Rating · Final Points");
    expect(text).not.toContain("A what-if");
    expect(html).toMatch(/class="rv">72/);
  });

  it("shows the senior what-if when picked in the address, and says it is not their rating", () => {
    const { html, text } = renderArcher(junior, {}, "?as=senior");
    expect(text).toContain("As a Senior · Final Points");
    expect(html).toMatch(/class="rv">58/);
    expect(text).toContain("A what-if, not their rating");
    expect(html).toContain('class="rating projected"');
    expect(html).toMatch(/aria-pressed="true"[^>]*>Senior</);
  });

  it("has no switch when there is no older level (a senior, a 60 m archer, an older publish)", () => {
    const senior = archer({ rating: { ...RATING, projections: [] } }, { age_category: "Senior" });
    expect(renderArcher(senior).html).not.toContain("Rate as age level");
    const older = archer({ rating: { ...RATING, projections: undefined } });
    expect(renderArcher(older).html).not.toContain("Rate as age level");
  });

  it("ignores a level in the address that the archer has no projection for", () => {
    const { text } = renderArcher(junior, {}, "?as=martian");
    expect(text).toContain("Rating · Final Points");
  });
});

describe("a recurve sub-junior's 60 m card offers Junior and Senior from their 70 m scores", () => {
  const SUB: Rating = {
    ...RATING, benchmark: "Recurve Men(U-18)",
    projections: [
      { level: "Junior", final_points: 61.2, peak: part(650.0, 66.0), consistency: part(640.0, 58.0), form: part(645.0, 60.0),
        coverage: 1, benchmark: "Recurve Men(U-21)", competitions: 4, distance: "70m" },
      { level: "Senior", final_points: 48.9, peak: part(650.0, 52.0), consistency: part(640.0, 45.0), form: part(645.0, 49.0),
        coverage: 1, benchmark: "Recurve Men(21 or above)", competitions: 4, distance: "70m" },
    ],
  };
  const sub = archer({ rating: SUB }, { age_category: "Sub Junior", age: 16, date_of_birth: "2010-05-01" });

  it("lists all three levels, today's first", () => {
    const { html } = renderArcher(sub);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Sub Junior<small>today<\/small>/);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Junior</);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Senior</);
  });

  it("says the what-if is measured from their 70 m scores", () => {
    const { html, text } = renderArcher(sub, {}, "?as=junior");
    expect(html).toMatch(/class="rv">61/);
    expect(text).toContain("their 70 m scores measured by the Junior rules");
    expect(text).toContain("4 competitions");
  });

  it("keeps the switch and says why when they have no 70 m score", () => {
    const none = archer({ rating: { ...SUB, projections: SUB.projections!.map((p) => ({ ...p, final_points: null, competitions: 0 })) } },
      { age_category: "Sub Junior" });
    const { html, text } = renderArcher(none, {}, "?as=senior");
    expect(html).toContain('aria-label="Rate as age level"');
    expect(text).toMatch(/No 70 m scores.* to rate them as a Senior/);
  });
});
