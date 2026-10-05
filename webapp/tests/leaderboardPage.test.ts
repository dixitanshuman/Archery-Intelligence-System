import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { Leaderboards } from "../src/pages/Leaderboards";
import type { LeaderIndex, LeaderRow, Leaderboard } from "../src/types";

// The only stub is the fetch: the page, its sorting, filtering and formatting are the real code.
const store = vi.hoisted(() => ({ board: undefined as unknown, index: undefined as unknown }));
vi.mock("../src/lib/api", () => ({
  useDoc: (_kind: string, key: string | undefined) => ({ data: key === "index" ? store.index : store.board, loading: false }),
}));

export function row(overrides: Partial<LeaderRow> = {}): LeaderRow {
  return {
    id: "AAI-1", name: "Archer", state: "Delhi", age: 25, vbf: false, prov_id: false,
    rating: 50, competitions: 5, provisional: false, rank: 1,
    peak: null, consistency: null, form: null,
    best_12m: null, recent_avg: null, medals: { gold: 0, silver: 0, bronze: 0 },
    win_pct: null, arrow_avg: null, gap: null,
    ...overrides,
  };
}

/** The Ranked table, as text: its header labels, then one array of cell texts per body row. */
function render(ranked: LeaderRow[], search = "", provisional: LeaderRow[] = []): { head: string[]; body: string[][]; html: string } {
  store.index = { categories: [{ key: "RM70", label: "Recurve Men · 70 m", filters: ["all"], ranked: ranked.length, provisional: provisional.length }] } satisfies LeaderIndex;
  store.board = { category: "RM70", label: "Recurve Men · 70 m", filter: "all", ranked, provisional, states: ["Delhi", "Goa"] } satisfies Leaderboard;
  const html = renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [`/leaderboards${search}`] }, createElement(Leaderboards)));
  const table = html.match(/<table aria-label="Ranked"[\s\S]*?<\/table>/)?.[0] ?? "";
  const text = (cell: string) => cell.replace(/<[^>]*>/g, "").replace(/&#x27;/g, "'").replace(/\s+/g, " ").trim();
  const cells = (tr: string, tag: string) => [...tr.matchAll(new RegExp(`<${tag}[^>]*>([^]*?)</${tag}>`, "g"))].map((m) => text(m[1]));
  const trs = [...table.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map((m) => m[1]);
  return { head: trs.length ? cells(trs[0], "th") : [], body: trs.slice(1).map((tr) => cells(tr, "td")), html };
}

describe("the leaderboard page, item 1: whole numbers on the board, full precision underneath", () => {
  it("rounds Rating, Best, Recent avg, Win % and Gap to whole numbers, and leaves Arrow avg at 2 decimals", () => {
    const { head, body } = render([row({
      rating: 64.5, best_12m: 655.5, recent_avg: 650.4,
      win_pct: 46.8, arrow_avg: 9.1, gap: -64.5,
    })]);
    const at = (label: string) => body[0][head.findIndex((h) => h.startsWith(label))];
    expect(at("Rating")).toBe("65");
    expect(at("Best")).toBe("656");
    expect(at("Recent avg")).toBe("650");
    expect(at("Win %")).toBe("47%");
    expect(at("Arrow avg")).toBe("9.10");
    expect(at("Gap")).toBe("−65");
  });

  it("rounds a positive and a negative gap the same distance from zero", () => {
    const { head, body } = render([row({ id: "AAI-1", gap: 2.5 }), row({ id: "AAI-2", gap: -2.5 }), row({ id: "AAI-3", gap: -0.4 })]);
    const gap = head.findIndex((h) => h.startsWith("Gap"));
    expect(body.map((r) => r[gap])).toEqual(["+3", "−3", "0"]);
  });

  it("still sorts on the full-precision value, so two rows that both show 65 are separated", () => {
    const { head, body } = render([
      row({ id: "AAI-1", name: "Lower", rating: 64.6, rank: 2 }), row({ id: "AAI-2", name: "Higher", rating: 65.4, rank: 1 }),
    ], "?sort=rating");
    const rating = head.findIndex((h) => h.startsWith("Rating"));
    expect(body.map((r) => r[rating])).toEqual(["65", "65"]);
    expect(body.map((r) => r[1].replace(/Delhi$/, ""))).toEqual(["Higher", "Lower"]);
  });
});

describe("the leaderboard page, item 2: Peak, Consistency and Form after Rating", () => {
  it("puts them straight after Rating, in that order, and shows a missing one as the dash", () => {
    const { head, body } = render([
      row({ id: "AAI-1", rating: 94.4, peak: 98.6, consistency: 80.1, form: 99.6 }),
      row({ id: "AAI-2", rating: 70, peak: 71.5, consistency: null, form: 66.2, rank: 2 }),
    ]);
    const at = head.findIndex((h) => h.startsWith("Rating"));
    expect(head.slice(at, at + 4).map((h) => h.replace(/Rating.*/, "Rating"))).toEqual(["Rating", "Peak", "Consistency", "Form"]);
    expect(body[0].slice(at, at + 4)).toEqual(["94", "99", "80", "100"]);
    expect(body[1].slice(at, at + 4)).toEqual(["70", "72", "—", "66"]);
  });

  it("sorts on each of them, a missing value last", () => {
    const rows = [
      row({ id: "AAI-1", name: "Aa", peak: 60, consistency: null, form: 90 }),
      row({ id: "AAI-2", name: "Bb", peak: 80, consistency: 70, form: 50, rank: 2 }),
      row({ id: "AAI-3", name: "Cc", peak: 70, consistency: 75, form: null, rank: 3 }),
    ];
    const order = (sort: string) => render(rows, `?sort=${sort}`).body.map((r) => r[1].replace(/Delhi$/, ""));
    expect(order("peak")).toEqual(["Bb", "Cc", "Aa"]);
    expect(order("consistency")).toEqual(["Cc", "Bb", "Aa"]);
    expect(order("form")).toEqual(["Aa", "Bb", "Cc"]);
  });
});
