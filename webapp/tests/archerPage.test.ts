import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { Archer } from "../src/pages/Archer";
import type { ArcherCategory, ArcherDoc, ChampionsDoc, Stats } from "../src/types";

// The only stub is the fetch: the page and every chart on it are the real code.
const store = vi.hoisted(() => ({ archer: undefined as unknown, champions: undefined as unknown }));
vi.mock("../src/lib/api", () => ({
  useDoc: (kind: string, key: string | undefined) => ({
    data: kind === "archer" ? store.archer : key === "champions" ? store.champions : key === "method" ? { constants: { rating_years: 2 }, anchors: [] } : {},
    loading: false,
  }),
}));

export function stats(over: Partial<Stats> = {}): Stats {
  return {
    competitions: 6, best_12m: null, best_all: null, recent_avg: null, qual_arrow_avg: null, elimination: null,
    round_robin: null, gap: null, form_line: [], trend: null, consistency: null, conversion: null, match_play: null,
    abroad: null, standing: null, ...over,
  };
}

export function archer(category: Partial<ArcherCategory> = {}, over: Partial<ArcherDoc> = {}): ArcherDoc {
  return {
    aai_id: "AAI-1", name: "Test Archer", state: "Delhi", gender: "Male", date_of_birth: "2009-01-01", age: 17,
    age_category: "Sub Junior", provisional_id: false, vbf: false, world_rank: null,
    medals: { gold: 0, silver: 0, bronze: 0 }, last_competed: null,
    categories: [{
      key: "RM70", label: "Recurve Men · 70 m", rating: null, filters: ["all"], stats: { all: stats() },
      world_lines: [], results: [], matches: [], h2h: {}, age_curve: null, ...category,
    }],
    ...over,
  };
}

/** The Archer page for one archer, as text with the tags removed, and the markup. */
export function renderArcher(doc: ArcherDoc, champions: ChampionsDoc = {}): { text: string; html: string } {
  store.archer = doc;
  store.champions = champions;
  const html = renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: ["/archer/AAI-1"] },
    createElement(Routes, null, createElement(Route, { path: "/archer/:aai", element: createElement(Archer) }))));
  return { html, text: html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/&amp;/g, "&").replace(/\s+/g, " ") };
}

describe("the archer page, item 9: the spread tile is Standard Deviation", () => {
  const withSpread = archer({ stats: { all: stats({ consistency: { sd: 8.1, cv: 1.21, rounds: 12 } }) } });

  it("labels the tile Standard Deviation, with its value, and no tile called Consistency", () => {
    const { html } = renderArcher(withSpread);
    const tile = html.match(/<div class="kpi"><div class="k">Standard Deviation[\s\S]*?<\/div><div class="v">([^<]*)</);
    expect(tile?.[1]).toBe("±8.1");
    expect(html).not.toMatch(/<div class="k">Consistency/);
  });

  it("links the tile's (i) to the Standard deviation section of How we measure", () => {
    const { html } = renderArcher(withSpread);
    expect(html).toContain('href="/method#standard-deviation"');
    expect(html).toContain("How we measure: Standard deviation");
    expect(html).not.toContain("/method#consistency");
  });
});
