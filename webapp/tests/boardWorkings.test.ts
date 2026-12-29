import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { ScoreList, used } from "../src/components/BoardWorkings";
import { Leaderboards } from "../src/pages/Leaderboards";
import type { CountedScore, LeaderIndex, LeaderRow, LeaderWorkings, Leaderboard } from "../src/types";

const store = vi.hoisted(() => ({ index: undefined as unknown, board: undefined as unknown, workings: undefined as unknown, asked: [] as (string | undefined)[] }));
vi.mock("../src/lib/api", () => ({
  useDoc: (_kind: string, key: string | undefined) => {
    store.asked.push(key);
    if (key === "index") return { data: store.index, loading: false };
    if (key?.startsWith("workings-")) return { data: store.workings, loading: false };
    return { data: store.board, loading: false };
  },
}));

function row(overrides: Partial<LeaderRow> = {}): LeaderRow {
  return {
    id: "AAI-1", name: "Asha", state: "Delhi", age: 25, vbf: false, prov_id: false,
    rating: 81.4, competitions: 5, provisional: false, rank: 1,
    peak: 88.7, consistency: 80.5, form: 93.8,
    peak_score: 671.0, consistency_score: 662.3, form_score: 668.0, medals: { gold: 0, silver: 0, bronze: 0 },
    win_pct: 55, h2h_arrow_avg: null, qual_arrow_avg: null, gap: -4, ...overrides,
  };
}

const s = (competition: string, score: number, marks: Partial<CountedScore> = {}): CountedScore => ({
  competition, day: "2026-11-02", level: "Senior", score, peak: false, consistency: false, form: false, ...marks,
});
const SCORES = [
  s("Nationals", 672, { peak: true, consistency: true, form: true }),
  s("Trials", 670, { peak: true, consistency: true, form: true }),
  s("State meet", 640),
];

function page(search: string) {
  store.asked = [];
  store.index = { categories: [{ key: "RM70", label: "Recurve Men · 70 m", filters: ["all"], ranked: 1, provisional: 0 }] } satisfies LeaderIndex;
  store.board = { category: "RM70", label: "Recurve Men · 70 m", filter: "all", ranked: [row()], provisional: [], states: ["Delhi"] } satisfies Leaderboard;
  store.workings = { category: "RM70", label: "Recurve Men · 70 m", archers: { "AAI-1": SCORES } } satisfies LeaderWorkings;
  return renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [`/leaderboards${search}`] }, createElement(Leaderboards)));
}

describe("the leaderboard's rating workings view", () => {
  it("is off by default, and the scores are not fetched until it is opened", () => {
    const html = page("");
    expect(html).toContain("Full board");
    expect(html).toContain("Rating workings");
    expect(html).not.toContain("wk-part");
    expect(store.asked.filter((k) => k?.startsWith("workings-"))).toEqual([]);
  });

  it("shows only the overall rating and its three parts, each with the score behind it", () => {
    const html = page("?view=workings");
    expect(store.asked).toContain("workings-RM70");
    const table = html.match(/<table[^>]*aria-label="Ranked"[\s\S]*?<\/table>/)?.[0] ?? "";
    const head = [...table.matchAll(/<th[^>]*>([\s\S]*?)<\/th>/g)].map((m) => m[1].replace(/<[^>]*>/g, ""));
    expect(head.slice(0, 7)).toEqual(["Rank", "Archer", "Overall", "Peak", "Consistency", "Form", "Rated rounds"]);
    expect(table).not.toContain("Win %");
    expect(table).not.toContain("Medals");
    expect(table).toContain('aria-label="Overall 81"');
    expect(table).toMatch(/<b class="wk-pts">89<\/b><span class="wk-bar"[^>]*><i style="width:88.7%"><\/i><\/span><span class="wk-score">671<\/span>/);
    expect(table).toContain("Show scores");
  });
});

describe("the scores behind one rating", () => {
  it("lists each score and marks the measures it fed, with the mean of the marked scores", () => {
    const html = renderToStaticMarkup(createElement(ScoreList, { scores: SCORES, row: row() }));
    expect(html).toContain("Nationals");
    expect(html).toContain("2 Nov 2026");
    expect((html.match(/counted in Peak/g) ?? []).length).toBe(2);
    expect(html).toContain('class="wk-unused"');
    // Each measure's summary: the mean of the marked scores, how many there were, and the points they earned.
    expect(html).toMatch(/Peak<\/span><span class="wk-sum-v">671<\/span><span class="wk-sum-d">mean of <span class="wk-n">2<\/span> of 3 scores · <b>89<\/b> pts/);
    expect(html).toContain("not counted");
  });

  it("shows only the scores a measure used once its card is picked, and says how to see them all", () => {
    const scores = [...SCORES, s("Asia Cup", 660, { consistency: true })];
    const html = renderToStaticMarkup(createElement(ScoreList, { scores, row: row(), initial: "peak" }));
    const body = html.match(/<tbody>[\s\S]*<\/tbody>/)?.[0] ?? "";
    expect(body).toContain("Nationals");
    expect(body).toContain("Trials");
    expect(body).not.toContain("State meet");
    expect(body).not.toContain("Asia Cup");
    expect(html).toContain('aria-pressed="true"');
    expect(html).toContain("Showing only the 2 scores Peak was computed from.");
    expect(html).toContain("Show all 4 scores");
  });

  it("shows every score until a card is picked", () => {
    const html = renderToStaticMarkup(createElement(ScoreList, { scores: SCORES, row: row() }));
    expect(html).toContain("State meet");
    expect(html).not.toContain("Showing only");
    expect(html).not.toContain('aria-pressed="true"');
  });

  it("says so when no scores were published", () => {
    const html = renderToStaticMarkup(createElement(ScoreList, { scores: undefined, row: row() }));
    expect(html).toContain("No scores were published");
  });

  it("averages only the marked scores", () => {
    expect(used(SCORES, "peak")).toEqual({ n: 2, mean: 671 });
    expect(used([s("x", 600)], "form")).toEqual({ n: 0, mean: null });
  });
});
