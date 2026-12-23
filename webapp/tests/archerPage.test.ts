import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { Archer } from "../src/pages/Archer";
import { RM70, age } from "./championFixtures";
import type { ArcherCategory, ArcherDoc, ChampionsDoc, NationalRankingDoc, Stats } from "../src/types";

// The only stub is the fetch: the page and every chart on it are the real code.
const store = vi.hoisted(() => ({ archer: undefined as unknown, champions: undefined as unknown, ranking: undefined as unknown, joined: undefined as unknown }));
vi.mock("../src/lib/api", () => ({
  useDoc: (kind: string, key: string | undefined) => ({
    data: kind === "archer" ? store.archer : key === "champions" ? store.champions : key === "method" ? { constants: { rating_years: 2 }, anchors: [] }
      : key === "national-ranking" ? store.ranking : key === "vbf-joined" ? store.joined : {},
    loading: false,
  }),
}));

export function stats(over: Partial<Stats> = {}): Stats {
  return {
    competitions: 6, best_12m: null, best_all: null, recent_avg: null, qual_arrow_avg: null, elimination: null,
    round_robin: null, gap: null, form_line: [], yearly: [], trend: null, consistency: null, conversion: null, match_play: null,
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
export function renderArcher(doc: ArcherDoc, champions: ChampionsDoc = {}, search = "",
  ranking?: NationalRankingDoc, joined?: Record<string, string>): { text: string; html: string } {
  store.archer = doc;
  store.champions = champions;
  store.ranking = ranking;
  store.joined = joined && { joined };
  const html = renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [`/archer/AAI-1${search}`] },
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

describe("the archer page, item 11: the four world lines read alike", () => {
  const result = {
    day: "2026-05-01", competition: "Nationals", competition_id: "n:1", archive: "national" as const,
    age: "Senior", filters: ["all"], score: 650,
    rounds: 1, rank: 3, rank_calculated: false, finish: 3, medal: null, source: null, page: null, single_distance: false,
    first_distance: null, below_floor: false, gap_leader: null, gap_top8: null, best_other: null, top8_mean: null,
  };
  const doc = archer({
    results: [result, { ...result, day: "2026-06-01", score: 660 }],
    world_lines: [{ label: "World #1", score: 678.4 }, { label: "#3", score: 671 }, { label: "#8", score: 662 }, { label: "#32", score: 641 }],
  });

  it("labels them #1 · 678, #3 · 671, #8 · 662, #32 · 641 on the score chart", () => {
    const { html } = renderArcher(doc);
    const labels = [...html.matchAll(/<text class="wt"[^>]*>([^<]*)</g)].map((m) => m[1]);
    expect(labels).toEqual(["#1 · 678", "#3 · 671", "#8 · 662", "#32 · 641"]);
  });
});

describe("the archer page: a result says which age field it was shot in", () => {
  const row = {
    day: "2026-05-01", competition: "Nationals", competition_id: "n:1", archive: "national" as const,
    age: "Junior", filters: ["all"], score: 650, rounds: 1, rank: 3, rank_calculated: false, finish: 3,
    medal: null, source: null, page: null, single_distance: false, first_distance: null, below_floor: false,
    gap_leader: null, gap_top8: null, best_other: null, top8_mean: null,
  };

  it("puts the event's age level after the date and the archive, in the same line", () => {
    const { html } = renderArcher(archer({ results: [row] }));
    expect(html).toContain('<div class="dt">1 May 2026 · National · Junior</div>');
  });

  it("costs the table no column: its headings are the four it always had", () => {
    const { html } = renderArcher(archer({ results: [row] }));
    // The page holds several tables; the results one is the table carrying the vs leader heading.
    const table = [...html.matchAll(/<table>[\s\S]*?<\/table>/g)].map((m) => m[0]).find((t) => t.includes("vs leader")) ?? "";
    // The space is what keeps <thead> out: "<th" plus "ead" is a th tag to a looser pattern.
    expect([...table.matchAll(/<th(?:\s[^>]*)?>([^<]*)</g)].map((m) => m[1]))
      .toEqual(["Competition", "Score", "vs leader", "Rank → Finish"]);
  });

  it("says nothing extra when the document was published before the age level was carried", () => {
    const { html } = renderArcher(archer({ results: [{ ...row, age: null }]  }));
    expect(html).toContain('<div class="dt">1 May 2026 · National</div>');
  });
});

describe("the archer page, item 10: the Trend tile sits in the stat grid and goes year by year", () => {
  it("is one of the grid's tiles, in its old place, between Rated rounds and Standard Deviation", () => {
    const { html } = renderArcher(archer({ stats: { all: stats({ yearly: [
      { year: 2025, mean: 640, rounds: 4, change: null, since: null }, { year: 2026, mean: 652, rounds: 5, change: 12, since: 2025 }] }) } }));
    const grid = html.match(/<section class="kpis">([\s\S]*?)<\/section>/)?.[1] ?? "";
    const labels = [...grid.matchAll(/<div class="k">([^<]*)</g)].map((m) => m[1]);
    expect(labels.slice(0, 5)).toEqual(["Best · 12 months", "Best ever", "Rated rounds", "Trend", "Standard Deviation"]);
    expect(grid).toContain("2026 vs 2025 · 5 rounds");
  });
});

describe("the archer page's Age and the champions card", () => {
  const category = (band: "U-18" | "U-21" | "21 or above") => archer({ stats: { all: stats() }, age_curve: age(band) });
  it("shows the explanation for a U-18 archer at 70 m inside the card, under its heading", () => {
    const { text: t } = renderArcher(category("U-18"), { RM70 });
    expect(t).toContain("Age and the champions");
    expect(t).toContain("No Sub Junior (U-18) champions to compare with at 70 m.");
  });
  it("names the Junior champions for a U-21 archer", () => {
    const { text: t } = renderArcher(category("U-21"), { RM70 });
    expect(t).toContain("so the champions shown are the Junior (U-21) medallists");
  });
});

describe("the archer page, the stat grid after the 2026-10-07 changes", () => {
  const rating = {
    final_points: 94.4, peak: { points: 98.6, score: 674.1 }, consistency: { points: 80.1, score: 660.2 },
    form: { points: 99.6, score: 683.2 }, coverage: 1, competitions: 28, provisional: false,
    benchmark: "Recurve Men(Senior)",
  };
  /** The tile labels in the stat grid, in page order, and the grid's markup. */
  const grid = (doc = archer({ rating, stats: { all: stats({ competitions: 6 }) } })) => {
    const html = renderArcher(doc).html.match(/<section class="kpis">([\s\S]*?)<\/section>/)?.[1] ?? "";
    return { html, labels: [...html.matchAll(/<div class="k">([^<]*)</g)].map((m) => m[1]) };
  };
  const tile = (html: string, label: string) =>
    html.match(new RegExp(`<div class="k">${label}[^]*?<div class="v">([^<]*)<[^]*?<div class="s">([^<]*)<`));

  it("has no Recent average tile any more", () => {
    expect(grid().labels).not.toContain("Recent average");
  });

  // The rating counted 28; this filter's stats counted 6. The tile must show the rating's number, which is the
  // one the leaderboard prints, not the filter's - so a filter that disagrees is what proves which it read.
  it("shows the rating's Rated rounds, not the filter's own count of rounds", () => {
    const [, value, sub] = tile(grid().html, "Rated rounds") ?? [];
    expect(value).toBe("28");
    expect(sub).toBe("last 2 years · rounds, not events");
  });

  it("has a dash, and says so, for an archer with no rating in the category", () => {
    const [, value, sub] = tile(grid(archer({ rating: null, stats: { all: stats() } })).html, "Rated rounds") ?? [];
    expect(value).toBe("—");
    expect(sub).toBe("not rated in this category");
  });

  it("calls the top-8 gap Gap to Top 8, on the tile and on its chart tab, and nowhere says vs top 8", () => {
    const { html } = renderArcher(archer({ rating, stats: { all: stats({
      gap: { leader: -13.5, top8: -7.7, led: 3, n: 28 } }) } }));
    expect(html).toContain('<div class="k">Gap to Top 8');
    expect(html).toMatch(/<button[^>]*>Gap to Top 8<\/button>/);
    expect(html).not.toContain("vs top 8");
  });
});

