import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { RatingBlock } from "../src/components/RatingBlock";
import type { Rating, RatingPart } from "../src/types";

// The only stub: the fetch of the Method document, whose constants the card reads its look-back from.
vi.mock("../src/lib/api", () => ({
  useDoc: () => ({ data: (globalThis as unknown as { __methodDoc: unknown }).__methodDoc, loading: false }),
}));

const part = (points: number): RatingPart => ({ score: 600, points });
const rating: Rating = {
  final_points: 62, peak: part(60), consistency: part(55), form: part(70), coverage: 1,
  competitions: 4, provisional: false, benchmark: "Recurve Men(Senior)",
};

function card(doc: unknown): string {
  (globalThis as unknown as { __methodDoc: unknown }).__methodDoc = doc;
  const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(RatingBlock, { rating, ageCategory: "Senior" })));
  return html.replace(/<[^>]*>/g, "");
}

describe("the rating card's look-back comes from the published constants", () => {
  // 3, not the 2 the card used to print, so a literal cannot satisfy it.
  it("names the published number of years", () => {
    expect(card({ constants: { rating_years: 3 }, anchors: [] })).toContain("4 competitions in 3 years");
  });
  it("says 'year' for one", () => {
    expect(card({ constants: { rating_years: 1 }, anchors: [] })).toMatch(/4 competitions in 1 year(?!s)/);
  });
  it("leaves the span unsaid until the document has loaded, rather than guessing", () => {
    const text = card(undefined);
    expect(text).toContain("4 competitions");
    // Block text runs together ("...yearsPeak60"), so no word boundary: any "year" at all is a guess.
    expect(text).not.toContain("year");
  });
});
