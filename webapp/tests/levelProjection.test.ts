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

describe("a recurve sub-junior's 60 m card has no switch", () => {
  it("ignores cross-distance projections from an older publish", () => {
    const SUB: Rating = { ...RATING, projections: [{ level: "Junior", final_points: 61.2, peak: part(650, 66),
      consistency: part(640, 58), form: part(645, 60), coverage: 1, benchmark: "Recurve Men(U-21)", competitions: 4, distance: "70m" }] };
    const { html } = renderArcher(archer({ rating: SUB }, { age_category: "Sub Junior" }));
    expect(html).not.toContain("Rate as age level");
  });
});

describe("a sub-junior on 70 m is rated as a junior today", () => {
  it("labels the button Junior and says they are a Sub Junior today", () => {
    const sub70 = archer({ rating: RATING }, { age_category: "Sub Junior", age: 16 });
    const { html } = renderArcher(sub70);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Junior</);
    expect(html).not.toMatch(/>Junior<small>today/);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Senior</);
    expect(renderArcher(sub70).text).toContain("Sub Junior today, rated as a Junior: this distance has no Sub Junior benchmark.");
  });
});
