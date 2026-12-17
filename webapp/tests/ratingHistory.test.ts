import { describe, expect, it } from "vitest";
import { archer, renderArcher } from "./archerPage.test";
import { DASH, fmtDate } from "../src/lib/format";
import type { RatingHistoryPoint, ResultRow } from "../src/types";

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

  it("puts every full 720 score of the period behind the lines, on a score axis of its own", () => {
    const score = (day: string, value: number, extra: Partial<ResultRow> = {}) => ({
      day, competition: `Cup ${day}`, competition_id: day, archive: "national", age: "Senior", filters: ["all"],
      score: value, rounds: 1, rank: null, rank_calculated: false, finish: null, medal: null, source: null, page: null,
      single_distance: false, first_distance: null, below_floor: false, gap_leader: null, gap_top8: null,
      best_other: null, top8_mean: null, ...extra,
    }) as ResultRow;
    const results = [
      score("2026-02-10", 640), score("2026-09-01", 668),
      score("2026-10-01", 610, { below_floor: true }), score("2023-01-01", 600),
    ];
    const { html, text } = renderArcher(archer({ rating_history: history, results }));
    expect(text).toContain("720 score");
    expect(html.match(/class="rh-score"/g)?.length).toBe(2);
    expect(html).toContain(`aria-label="Cup 2026-09-01, ${fmtDate("2026-09-01")}: score 668"`);
    expect(html).not.toContain(": score 600");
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
