import { describe, expect, it } from "vitest";
import { archer, renderArcher } from "./archerPage.test";
import { DASH, fmtDate } from "../src/lib/format";
import type { RatingHistoryPoint } from "../src/types";

const pt = (day: string, peak: number | null, consistency: number | null, form: number | null): RatingHistoryPoint =>
  ({ day, final_points: null, peak, consistency, form, competitions: 4 });

describe("the archer page: Rating over time", () => {
  const history = [pt("2026-03-31", 60, 55, 52), pt("2026-06-30", 66, null, 61), pt("2026-12-17", 72, 68, 74)];

  it("draws one line each for Peak, Consistency and Form, with the world line marks", () => {
    const { html, text } = renderArcher(archer({ rating_history: history }));
    expect(text).toContain("Rating over time");
    expect(html).toContain('class="rh-peak"');
    expect(html).toContain('class="rh-consistency"');
    expect(html).toContain('class="rh-form"');
    expect(html).toContain('href="/method#rating-history"');
    const marks = [...html.matchAll(/<text class="wt"[^>]*>([^<]*)</g)].map((m) => m[1]);
    expect(marks).toEqual(expect.arrayContaining(["#32", "#8", "#3"]));
  });

  it("names every quarter's three numbers for a screen reader, a missing one as a dash", () => {
    const { html } = renderArcher(archer({ rating_history: history }));
    expect(html).toContain(`aria-label="${fmtDate("2026-06-30")}: Peak 66, Consistency ${DASH}, Form 61"`);
  });

  it("breaks a line where a measure is missing rather than dropping it to zero", () => {
    const { html } = renderArcher(archer({ rating_history: history }));
    const d = html.match(/class="rh-consistency" d="([^"]*)"/)?.[1] ?? "";
    expect(d.match(/M/g)?.length).toBe(2);
  });

  it("leaves the card out for documents published before the history existed", () => {
    const { text } = renderArcher(archer());
    expect(text).not.toContain("Rating over time");
  });

  it("says so when there is only one rated point", () => {
    const { text } = renderArcher(archer({ rating_history: [pt("2026-12-17", 72, 68, 74)] }));
    expect(text).toContain("Not enough rated history yet");
  });
});
