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

const part = (points: number, score: number | null = 600): RatingPart => ({ score, points });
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

describe("the rating card prints whole points, with the score behind each in brackets", () => {
  /** The card for a rating, as text, with the Method document loaded. */
  const text = (over: Partial<Rating>) => {
    (globalThis as unknown as { __methodDoc: unknown }).__methodDoc = { constants: { rating_years: 2 }, anchors: [] };
    const html = renderToStaticMarkup(createElement(MemoryRouter, null,
      createElement(RatingBlock, { rating: { ...rating, ...over }, ageCategory: "Senior" })));
    return html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");
  };

  // 94.4 is the number the archer page used to print; the operator asked for 94, as the leaderboard already shows.
  it("rounds Final Points, away from the decimal the page used to show", () => {
    expect(text({ final_points: 94.4 })).toContain(" 94 ");
    expect(text({ final_points: 94.4 })).not.toContain("94.4");
  });

  it("rounds a part's points up at .5 and prints its score beside them", () => {
    expect(text({ peak: { points: 98.6, score: 674.1 } })).toContain("Peak 99 (674)");
  });

  it("carries 99.6 to 100 rather than printing a fourth digit of a different kind", () => {
    expect(text({ form: { points: 99.6, score: 683.2 } })).toContain("Form 100 (683)");
  });

  it("leaves the brackets off a part whose score could not be measured", () => {
    const t = text({ consistency: { points: 80.1, score: null } });
    expect(t).toContain("Consistency 80 ");
    expect(t).not.toMatch(/Consistency 80 \(/);
  });
});

