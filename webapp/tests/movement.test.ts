import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { fmtMove, Move } from "../src/components/Move";
import { RatingBlock } from "../src/components/RatingBlock";
import type { Rating, RatingPart } from "../src/types";

vi.mock("../src/lib/api", () => ({ useDoc: () => ({ data: undefined, loading: false }) }));

const since = { competition: "4th NTPC National Ranking Archery Tournament", day: "2026-11-21" };
const part = (points: number, score: number | null = 600): RatingPart => ({ score, points });
const base: Rating = {
  final_points: 62, peak: part(60), consistency: part(55), form: part(70), coverage: 1,
  competitions: 4, provisional: false, benchmark: "Recurve Men(Senior)",
};
const html = (rating: Rating, s: typeof since | null = since) =>
  renderToStaticMarkup(createElement(MemoryRouter, null, createElement(RatingBlock, { rating, ageCategory: "Senior", since: s })));

describe("movement marks", () => {
  it("reads +, − (a true minus) or =, to one decimal", () => {
    expect(fmtMove(1.25)).toBe("+1.3");
    expect(fmtMove(-0.4)).toBe("−0.4");
    expect(fmtMove(0)).toBe("=");
  });
  it("shows nothing without a reference competition or a value", () => {
    expect(renderToStaticMarkup(createElement(Move, { d: 2, since: null }))).toBe("");
    expect(renderToStaticMarkup(createElement(Move, { d: null, since }))).toBe("");
  });
  it("marks the rating card's total, points and scores, and names the competition", () => {
    const out = html({ ...base, change: { final_points: 1.6, peak: { score: 2.5, points: 1.1 },
      consistency: { score: 0, points: 0 }, form: { score: -3, points: -2.2 } } });
    for (const mark of ["+1.6", "+2.5", "+1.1", "=", "−3.0", "−2.2"]) expect(out).toContain(`>${mark}<`);
    expect(out).toContain("since 4th NTPC National Ranking Archery Tournament");
  });
  it("calls a rating the competition created new, and an older publish shows no marks at all", () => {
    expect(html({ ...base, change: null })).toContain(">new<");
    const old = html(base, null);
    expect(old).not.toContain("class=\"mv");
  });
});
