import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { TrendTileView, sinceNote, trendGlyph } from "../src/components/TrendTile";
import type { YearMean } from "../src/types";

// Oldest first, as published. 2022 is missing: 2023 is measured against 2021. 2021 is one round.
const YEARLY: YearMean[] = [
  { year: 2021, mean: 640, rounds: 1, change: null, since: null },
  { year: 2023, mean: 650.5, rounds: 2, change: 10.5, since: 2021 },
  { year: 2024, mean: 640, rounds: 9, change: -10.5, since: 2023 },
  { year: 2025, mean: 640, rounds: 3, change: 0, since: 2024 },
  { year: 2026, mean: 652, rounds: 1, change: 12, since: 2025 },
];

const view = (yearly: YearMean[], open: boolean) =>
  renderToStaticMarkup(createElement(MemoryRouter, null,
    createElement(TrendTileView, { yearly, open, onToggle: () => undefined, listId: "years" })));
const text = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();

describe("the Trend tile, year by year", () => {
  it("shows the latest year's direction and change, and which year it is measured against", () => {
    const html = view(YEARLY, false);
    expect(html).toMatch(/<button[^>]*aria-expanded="false"[^>]*>.*aria-label="up">▲<\/span>\+12/);
    expect(text(html)).toContain("2026 vs 2025 · 1 round");
    expect(html).not.toContain('class="pop"');
  });

  it("opens to every year, newest first, thin years and the round counts included", () => {
    const html = view(YEARLY, true);
    expect(html).toMatch(/<button[^>]*aria-expanded="true"/);
    const rows = [...html.matchAll(/<tr><th scope="row">(\d+)<\/th><td class="n">([^<]*)<\/td><td class="n">([^<]*)<\/td>/g)].map((m) => m.slice(1));
    expect(rows).toEqual([["2026", "652", "1 round"], ["2025", "640", "3 rounds"], ["2024", "640", "9 rounds"],
      ["2023", "650.5", "2 rounds"], ["2021", "640", "1 round"]]);
  });

  it("makes a gap year visible with the year the change is measured from, and a level year ▬ 0", () => {
    const t = text(view(YEARLY, true));
    expect(t).toContain("+10.5 vs 2021 · no rounds in 2022");
    expect(t).toContain("▬ 0 vs 2024");
    expect(t).toContain("▼ −10.5 vs 2023");
    expect(t).toContain("first year on record");
  });

  it("names every missing year when the gap is longer", () => {
    expect(sinceNote({ year: 2026, mean: 1, rounds: 1, change: 1, since: 2022 })).toBe("vs 2022 · no rounds in 2023–2025");
    expect(sinceNote({ year: 2026, mean: 1, rounds: 1, change: 1, since: 2025 })).toBe("vs 2025");
    expect(trendGlyph(0.1) + trendGlyph(-0.1) + trendGlyph(0)).toBe("▲▼▬");
  });

  it("with one year on record shows a dash for the change, but still lists the year", () => {
    const one = [YEARLY[0]];
    const closed = view(one, false);
    expect(text(closed)).toContain("only 2021 on record · 1 round");
    expect(closed).toMatch(/<button[^>]*>—<span/);
    expect(text(view(one, true))).toContain("2021 640 1 round first year on record");
  });

  it("with no counted round shows a dash and nothing to open", () => {
    const html = view([], false);
    expect(html).not.toContain("<button");
    expect(text(html)).toContain("no counted round");
  });
});
