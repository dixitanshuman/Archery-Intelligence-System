import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { Leaderboards, ordered, renumbered } from "../src/pages/Leaderboards";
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
    peak_score: null, consistency_score: null, form_score: null, medals: { gold: 0, silver: 0, bronze: 0 },
    win_pct: null, h2h_arrow_avg: null, qual_arrow_avg: null, gap: null,
    ...overrides,
  };
}

/** The Ranked table, as text: its header labels, then one array of cell texts per body row. */
function render(ranked: LeaderRow[], search = "", provisional: LeaderRow[] = []): { head: string[]; body: string[][]; html: string } {
  store.index = { categories: [{ key: "RM70", label: "Recurve Men · 70 m", filters: ["all"], ranked: ranked.length, provisional: provisional.length }] } satisfies LeaderIndex;
  store.board = { category: "RM70", label: "Recurve Men · 70 m", filter: "all", ranked, provisional, states: ["Delhi", "Goa"] } satisfies Leaderboard;
  const html = renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [`/leaderboards${search}`] }, createElement(Leaderboards)));
  const table = html.match(/<table[^>]*aria-label="Ranked"[\s\S]*?<\/table>/)?.[0] ?? "";
  const text = (cell: string) => cell.replace(/<span class="short"[^>]*>[^<]*<\/span>/g, "").replace(/<[^>]*>/g, "").replace(/&#x27;/g, "'").replace(/\s+/g, " ").trim();
  const cells = (tr: string, tag: string) => [...tr.matchAll(new RegExp(`<${tag}[^>]*>([^]*?)</${tag}>`, "g"))].map((m) => text(m[1]));
  const trs = [...table.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map((m) => m[1]);
  return { head: trs.length ? cells(trs[0], "th") : [], body: trs.slice(1).map((tr) => cells(tr, "td")), html };
}

describe("the leaderboard page, item 1: whole numbers on the board, full precision underneath", () => {
  it("rounds Overall, the three scores, Win % and Gap to whole numbers, and shows Rated rounds as the count it is", () => {
    const { head, body } = render([row({
      rating: 64.5, peak: 98.6, competitions: 28, peak_score: 655.5, consistency_score: 650.4, form_score: 660.6,
      win_pct: 46.8, gap: -64.5,
    })]);
    // Peak, Consistency and Form each appear twice -- points under Rating, score under Scores -- so
    // a label alone is ambiguous and the second occurrence is the one that carries the score.
    const nth = (label: string, n = 1) => {
      const hits = head.flatMap((h, i) => (h.startsWith(label) ? [i] : []));
      return body[0][hits[n - 1]];
    };
    expect(nth("Overall")).toBe("65");
    expect(nth("Peak", 1)).toBe("99");        // points
    expect(nth("Peak", 2)).toBe("656");       // the score behind them
    expect(nth("Cons", 2)).toBe("650");
    expect(nth("Form", 2)).toBe("661");
    expect(nth("Rated rounds")).toBe("28");   // a count, never rounded or averaged
    expect(nth("Win %")).toBe("47%");
    expect(nth("Gap")).toBe("−65");
  });

  it("puts the group headings over the columns they belong to", () => {
    const { html } = render([row()]);
    const groups = [...(html.match(/<tr class="groups">[\s\S]*?<\/tr>/)?.[0] ?? "")
      .matchAll(/<th[^>]*colspan="(\d+)"[^>]*>([^<]*)<\/th>/gi)].map((m) => [m[2], Number(m[1])]);
    expect(groups).toEqual([["", 1], ["", 1], ["", 1], ["", 1], ["Rating", 4], ["Scores", 3], ["Qualify", 1], ["H2H", 1], ["", 1]]);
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
    const rating = head.findIndex((h) => h.startsWith("Overall"));
    expect(body.map((r) => r[rating])).toEqual(["65", "65"]);
    expect(body.map((r) => r[1].replace(/Delhi$/, ""))).toEqual(["Higher", "Lower"]);
  });
});

describe("the leaderboard page, item 2: Peak, Consistency and Form after Overall", () => {
  it("puts them straight after Overall, in that order, and shows a missing one as the dash", () => {
    const { head, body } = render([
      row({ id: "AAI-1", rating: 94.4, peak: 98.6, consistency: 80.1, form: 99.6 }),
      row({ id: "AAI-2", rating: 70, peak: 71.5, consistency: null, form: 66.2, rank: 2 }),
    ]);
    const at = head.findIndex((h) => h.startsWith("Overall"));
    expect(head.slice(at, at + 4).map((h) => h.replace(/Overall.*/, "Overall"))).toEqual(["Overall", "Peak", "Cons.", "Form"]);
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

/** A board the way the publisher ranks it: best rating first, level ratings sharing the first of their positions. */
function published(entries: { id: string; rating: number; state: string; age: number }[]): LeaderRow[] {
  const sorted = [...entries].sort((a, b) => b.rating - a.rating || a.id.localeCompare(b.id));
  let rank = 0, previous: number | null = null;
  return sorted.map((e, i) => {
    if (e.rating !== previous) { rank = i + 1; previous = e.rating; }
    return row({ id: e.id, name: e.id, rating: e.rating, state: e.state, age: e.age, rank });
  });
}
const BOARD = published([
  { id: "A", rating: 90, state: "Delhi", age: 30 }, { id: "B", rating: 80, state: "Goa", age: 17 },
  { id: "C", rating: 80, state: "Delhi", age: 19 }, { id: "D", rating: 70, state: "Goa", age: 17 },
  { id: "E", rating: 60, state: "Goa", age: 25 }, { id: "F", rating: 60, state: "Delhi", age: 16 },
  { id: "G", rating: 60, state: "Goa", age: 40 }, { id: "H", rating: 50, state: "Delhi", age: 22 },
]);
const ranksShown = (search: string) => render(BOARD, search).body.map((r) => `${r[0]}:${r[1].replace(/(Delhi|Goa)$/, "")}`);

describe("the leaderboard page, item 5: Rank renumbers 1..n over the rows shown, by the sorted column", () => {
  it("fixture check: the published ranks have ties and gaps after them", () => {
    expect(BOARD.map((r) => r.rank)).toEqual([1, 2, 2, 4, 5, 5, 5, 8]);
  });

  it("with no age or state filter the Rank column is exactly the published rank", () => {
    expect(ranksShown("")).toEqual(["1:A", "2:B", "2:C", "4:D", "5:E", "5:F", "5:G", "8:H"]);
    expect(renumbered(BOARD).map((r) => r.rank)).toEqual(BOARD.map((r) => r.rank));
  });

  it("renumbers from 1 under a state filter, with no gaps", () => {
    // Goa keeps B(2) D(4) E(5) G(5): their places among themselves are 1, 2, 3, 3
    expect(ranksShown("?state=Goa")).toEqual(["1:B", "2:D", "3:E", "3:G"]);
  });

  it("keeps archers on the same rating level, and the next one skips as a tie does", () => {
    // Under 21 keeps B(2) C(2) D(4) F(5): two level at the top, then 3 and 4
    expect(ranksShown("?age=u18")).toEqual(["1:B", "2:D", "3:F"]);
    expect(ranksShown("?age=u21")).toEqual(["1:B", "1:C", "3:D", "4:F"]);
  });

  it("counts the sorted column, not the rating, once the table is sorted another way", () => {
    // By age: F16 B17 D17 C19 H22 E25 A30 G40, so the two 17-year-olds are level and 19 takes 4th.
    expect(ranksShown("?sort=age")).toEqual(["1:F", "2:B", "2:D", "4:C", "5:H", "6:E", "7:A", "8:G"]);
  });

  it("renumbers the rows it keeps when a filter and a sort are both on, and leaves a provisional row without a rank", () => {
    const body = render(BOARD, "?state=Goa&sort=age", [row({ id: "P", name: "Prov", rank: null, provisional: true })]).body;
    expect(body.map((r) => `${r[0]}:${r[1].replace(/Goa$/, "")}`)).toEqual(["1:B", "1:D", "3:E", "4:G"]);
    const html = render(BOARD, "", [row({ id: "P", name: "Prov", rank: null, provisional: true })]).html;
    expect(html).toMatch(/<td class="n">—<\/td><td class="nm"><a[^>]*>Prov<\/a>/);
  });

  it("puts the rows missing the sorted column last, level with each other", () => {
    const rows = [row({ id: "x", rank: 1, win_pct: null }), row({ id: "y", rank: 2, win_pct: 40 }),
      row({ id: "z", rank: 3, win_pct: null }), row({ id: "w", rank: 4, win_pct: 60 })];
    const shown = renumbered(ordered(rows, "win_pct"), "win_pct");
    expect(shown.map((r) => [r.id, r.rank])).toEqual([["w", 1], ["y", 2], ["x", 3], ["z", 3]]);
  });

  it("renumbered keeps the order it is given and does not change the rows it is handed", () => {
    const rows = [row({ id: "x", rank: 7 }), row({ id: "y", rank: 3 }), row({ id: "z", rank: 3 })];
    expect(renumbered(rows).map((r) => [r.id, r.rank])).toEqual([["x", 3], ["y", 1], ["z", 1]]);
    expect(rows.map((r) => r.rank)).toEqual([7, 3, 3]);
  });
});

describe("the leaderboard page: a second click turns a column round", () => {
  it("reverses the rows and counts the rank down the board as it now reads", () => {
    // Age downwards: G40 A30 E25 H22 C19, then the two 17s level and F16 last.
    expect(ranksShown("?sort=age&dir=desc")).toEqual(
      ["1:G", "2:A", "3:E", "4:H", "5:C", "6:B", "6:D", "8:F"]);
  });

  it("reads the board upside down when Rank is the column reversed, and relabels nobody", () => {
    // The published ranks themselves, from the tail: reversing the view is not a demotion.
    expect(ranksShown("?dir=desc")).toEqual(["8:H", "5:G", "5:F", "5:E", "4:D", "2:C", "2:B", "1:A"]);
  });

  it("marks the direction on the sorted column alone, which is what draws the arrow", () => {
    expect(render(BOARD, "?sort=age").html).toMatch(/data-col="age" aria-sort="ascending"/);
    const down = render(BOARD, "?sort=age&dir=desc").html;
    expect(down).toMatch(/data-col="age" aria-sort="descending"/);
    expect([...down.matchAll(/aria-sort="(ascending|descending)"/g)]).toHaveLength(1);
  });

  it("keeps the blanks at the bottom whichever way the column runs", () => {
    const rows = [row({ id: "x", rank: 1, win_pct: null }), row({ id: "y", rank: 2, win_pct: 40 }),
      row({ id: "z", rank: 3, win_pct: 60 })];
    expect(ordered(rows, "win_pct", "desc").map((r) => r.id)).toEqual(["z", "y", "x"]);
    expect(ordered(rows, "win_pct", "asc").map((r) => r.id)).toEqual(["y", "z", "x"]);
  });

  it("ranks medals as a medal table does, one gold ahead of any number of silvers", () => {
    const rows = [
      row({ id: "x", rank: 1, medals: { gold: 0, silver: 9, bronze: 9 } }),
      row({ id: "y", rank: 2, medals: { gold: 1, silver: 0, bronze: 0 } }),
      row({ id: "z", rank: 3, medals: { gold: 1, silver: 0, bronze: 0 } }),
      row({ id: "w", rank: 4, medals: { gold: 0, silver: 0, bronze: 1 } }),
    ];
    const shown = renumbered(ordered(rows, "medals"), "medals");
    expect(shown.map((r) => [r.id, r.rank])).toEqual([["y", 1], ["z", 1], ["x", 3], ["w", 4]]);
  });
});

describe("the leaderboard page, item 8: value columns centred, the archer column left", () => {
  const css = readFileSync(new URL("../src/styles/app.css", import.meta.url), "utf-8");
  const rule = (selector: string) => css.split(String.fromCharCode(10)).map((l) => l.trim()).find((l) => l.startsWith(selector + " {")) ?? "";

  it("marks every column but the archer's as a value column, on a table the stylesheet centres", () => {
    const { html } = render([row()]);
    expect(html).toMatch(/<table class="board" aria-label="Ranked">/);
    const headers = [...html.matchAll(/<th class="([^"]*)"[^>]*><button[^>]*>([^<]*)</g)].map((m) => [m[2], m[1]]);
    expect(headers.filter(([, cls]) => !cls.split(" ").includes("n")).map(([label]) => label)).toEqual(["Archer"]);
    const cells = html.match(/<tbody><tr>([\s\S]*?)<\/tr>/)?.[1] ?? "";
    expect([...cells.matchAll(/<td class="(n|nm)[ "]/g)].map((m) => m[1] === "n")).toEqual(
      [true, false, true, true, true, true, true, true, true, true, true, true, true, true]);
  });

  it("centres the value cells and the group headings, and never the name column", () => {
    expect(rule("table.board td.n, table.board th.n")).toMatch(/text-align:\s*center/);
    const centred = [...css.replace(/\/\*[^]*?\*\//g, "").matchAll(/([^{}]+)\{[^{}]*text-align:\s*center[^{}]*\}/g)].map((m) => m[1].trim()).filter((sel) => sel.includes("board"));
    // Only these two. The second is the group row's labelled cells: th.g, never a bare th, because the blank
    // cells of that row sit over Rank, Archer, Age and Rated rounds and one of them covers the name column.
    expect(centred).toEqual(["table.board td.n, table.board th.n", "table.board tr.groups th.g"]);
    expect(rule("td.n, th.n")).toMatch(/text-align:\s*right/);                       // every other table keeps its right alignment
  });
});

describe("the leaderboard page, never scrolling sideways: columns drop out whole as the screen narrows", () => {
  const css = readFileSync(new URL("../src/styles/app.css", import.meta.url), "utf-8");
  const breakpoints = [...css.matchAll(/@media \(max-width: (\d+)px\) \{ table\.board \.hide-(\d) \{ display: none; \} \}/g)]
    .map((m) => ({ width: Number(m[1]), tier: Number(m[2]) }));

  it("has a media rule for every tier a column carries, Medals first and Gap to leader second", () => {
    const { html } = render([row()]);
    const tierOf = (label: string) => html.match(new RegExp(`<th class="[^"]*hide-([0-9])[^"]*"[^>]*><button[^>]*>${label}`))?.[1];
    expect(tierOf("Medals")).toBe("1");         // Medals sorts like every other column, so its heading is a button
    expect(html).toMatch(/<th class="n hide-1" title="National medals[^>]*data-col="medals"/);
    expect(tierOf("Gap to leader")).toBe("2");
    const used = new Set([...html.matchAll(/hide-(\d)/g)].map((m) => Number(m[1])));
    expect([...used].sort()).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
    expect(breakpoints.map((b) => b.tier).sort()).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
  });

  it("drops a later tier at the same width or narrower than an earlier one, so a column never comes back as the screen shrinks", () => {
    const byTier = [...breakpoints].sort((a, b) => a.tier - b.tier);
    for (let i = 1; i < byTier.length; i++) expect(byTier[i].width).toBeLessThanOrEqual(byTier[i - 1].width);
  });

  it("never drops Rank, Archer, Overall, Peak, Consistency or Form", () => {
    const { html } = render([row()]);
    for (const label of ["Rank", "Archer", "Overall", "Peak", "Cons.", "Form"]) {
      const th = html.match(new RegExp(`<th class="([^"]*)"[^>]*><button[^>]*>(?:<span[^>]*>)?${label}`))?.[1];
      expect(th, label).toBeDefined();
      expect(th, label).not.toMatch(/hide-/);
    }
  });

  it("writes Consistency as Cons. at every width, with the full word still the accessible name", () => {
    // It was a CSS-shown short form until 2026-10-06. The heading now appears twice -- points under Rating,
    // score under Scores -- and the full word twice cost 102px the board did not have, so "Cons." is the label
    // and the accessible name carries the word.
    const { html } = render([row()]);
    expect([...html.matchAll(/aria-label="Consistency"/g)]).toHaveLength(2);
    expect(html).not.toContain('<span class="full">');
    expect(html).toMatch(/<button[^>]*aria-label="Consistency"[^>]*>Cons\.<\/button>/);
  });
});

describe("the leaderboard page: the (i) beside a merged figure opens the section that explains the merge", () => {
  it("points the Win % heading at the Leaderboards part of How we measure, not at the elimination-only record", () => {
    const { html } = render([row()]);
    const th = html.match(/<th[^>]*><button[^>]*>Win %<\/button>([\s\S]*?)<\/th>/)?.[1] ?? "";
    expect(th).toContain('href="/method#leaderboards"');
    expect(th).not.toContain("#elimination");
  });
});
