import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { Method } from "../src/pages/Method";

// The only stub: the fetch. Everything else is the real page, so a model-dependent number or phrase typed
// straight into its JSX is seen here, which the pure-prose tests (ratingProse.test.ts) cannot see.
vi.mock("../src/lib/api", () => ({
  useDoc: () => ({ data: (globalThis as unknown as { __methodDoc: unknown }).__methodDoc, loading: false }),
}));

// The full set of constants the publisher emits under each model (tests/test_webapp_method.py pins the key set
// and the rating's numbers to the real constants()).
const models = JSON.parse(readFileSync(new URL("./fixtures/rating-constants.json", import.meta.url), "utf-8")) as
  Record<"v1" | "v2", Record<string, unknown>>;

/** The page's text under one model: the real component, rendered to static markup, tags removed. */
function renderedText(model: "v1" | "v2", anchors: unknown[] = []): string {
  (globalThis as unknown as { __methodDoc: unknown }).__methodDoc = { constants: models[model], anchors };
  const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Method)));
  return html.replace(/<[^>]*>/g, "").replace(/&#x27;/g, "'").replace(/&quot;/g, "\"").replace(/&amp;/g, "&");
}

describe("the rendered Method page, under both rating models", () => {
  for (const model of ["v1", "v2"] as const) {
    it(`prints no blank, null or double space under ${model}`, () => {
      const text = renderedText(model);
      expect(text.length).toBeGreaterThan(2000);
      expect(text).not.toMatch(/\b(undefined|null|NaN|Infinity)\b|\[object/);
      expect(text).not.toMatch(/ {2}/);
    });
  }

  it("describes v2 as v2", () => {
    const text = renderedText("v2");
    expect(text).toContain("Peak: the mean of their best scores: 8 for a senior, 6 at under-21 and 4 at under-18.");
    expect(text).toContain("with the best and worst 10% set aside");
    expect(text).toContain("Form: the mean of their best scores in the last 365 days: 4 for a senior, 4 at under-21 and 3 at under-18.");
    expect(text).toContain("Final Points is a weighted blend: Form 40%, Peak 35%, Consistency 25%. Form carries most because it is the only measure tied to the last year.");
    expect(text).toContain("reach 0 at 50 points of score below it");
    expect(text).toContain("That is the common case, not an exception");
    expect(text).toContain('for example "Built from 75% of the model: no Consistency (too few rounds)"');
    expect(text).toContain("is not the rating's Form, which takes their best scores in the last 365 days");
  });

  it("describes v1 as v1, and says nothing that is only true of v2", () => {
    const text = renderedText("v1");
    expect(text).toContain("Peak: the mean of their best 4 scores.");
    expect(text).toContain("Consistency: the mean of all of their scores.");
    expect(text).toContain("Form: the mean of their latest 4 scores.");
    expect(text).toContain("Final Points is the plain mean of the three.");
    expect(text).toContain("points fall in a straight line to 0 at a score of 0");
    expect(text).toContain("The rating's Form is the same mean, scored against the benchmark.");
    expect(text).not.toMatch(/carries most|set aside|reach 0 at|Nothing in that window|common case, not an exception/);
    expect(text).not.toMatch(/best scores in the last|best 4 scores in the last|more rounds behind them/);
    expect(text).not.toMatch(/\d+% of the model/);
  });

  it("explains the merged Win % under Leaderboards, the section the Win % heading's (i) opens", () => {
    const text = renderedText("v2");
    expect(text).toContain("Win % here counts elimination and round-robin matches together");
  });

  it("names both statistics behind the word Trend: the tile's year-on-year change and Compare's Trend (pts/yr) rate", () => {
    const text = renderedText("v2");
    expect(text).toContain("the Trend tile is year by year");
    expect(text).toContain("Compare's Trend (pts/yr) row is a different statistic from the tile: a rate");
    expect(text).toContain("in points a year");
  });

  it("calls the spread measure Standard Deviation, and says it is not the rating's Consistency", () => {
    const text = renderedText("v2");
    expect(text).toContain("Standard deviation");
    expect(text).toContain("Where you see it: the Standard Deviation tile and Compare");
    expect(text).toContain("It is not the rating's Consistency.");
    expect(text).not.toContain("the Consistency tile");
    expect(text).not.toMatch(/except Consistency/);
  });

  it("heads the world-score table #1, #3, #8, #32 and fills it from the lines the publisher names World #1, #3, #8, #32", () => {
    const anchors = [{ label: "Recurve men 70 m", lines: [
      { label: "World #1", score: 678.2 }, { label: "#3", score: 671 }, { label: "#8", score: 662 }, { label: "#32", score: 641 }] }];
    (globalThis as unknown as { __methodDoc: unknown }).__methodDoc = { constants: models.v2, anchors };
    const table = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Method)))
      .match(/<table class="mini manchors"[\s\S]*?<\/table>/)?.[0] ?? "";
    expect(table.match(/<th[^>]*>([^<]*)<\/th>/g)?.map((h) => h.replace(/<[^>]*>/g, ""))).toEqual(["Benchmark row", "#1", "#3", "#8", "#32"]);
    expect(table.match(/<td[^>]*>([^<]*)<\/td>/g)?.map((h) => h.replace(/<[^>]*>/g, ""))).toEqual(["Recurve men 70 m", "678.2", "671", "662", "641"]);
    expect(table).not.toContain("World #");
  });
});
