import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { Leaderboards } from "../src/pages/Leaderboards";
import type { LeaderIndex, LeaderRow, Leaderboard } from "../src/types";

/*
 * The leaderboard's width design, pinned as data.
 *
 * There is no browser in this project's test setup, so nothing here lays a page out. What this file does is write
 * the responsive design down as a table - for each regime, the pixels each column needs - and check that (1) the
 * CSS has a rule for every tier a column carries and they drop in order, (2) the columns on the page are the
 * columns in the table, and (3) the board's width at its widest stays inside the allowance below.
 *
 * WHAT CHANGED ON 2026-10-06, and why this file no longer says "never scrolls sideways".
 * The board gained the three rating scores, a second arrow average and the group headings. Fifteen columns do not
 * fit 1154px however they are tuned: the compound board needs 1174. The operator was shown the arithmetic and
 * chose to accept a horizontal scroll rather than lose a column, having also asked that "Consistency" be shortened
 * to "Cons." (which bought 102px, and is why the overflow is 20px and not 122px). So the guarantee is now weaker
 * and explicit: OVERFLOW_ALLOWANCE records how far over the board may go, and a sixteenth column would fail this
 * file rather than quietly widen the scroll.
 *
 * What it cannot see: the widths in COLUMN_BUDGET were MEASURED in a browser (night theme, the live board, the
 * compound and recurve boards at 1400/900/420, 2026-10-06) and are only as true as that measurement; where the two
 * boards disagreed the larger reading is kept. A font change, a wider heading or a longer value moves the real
 * widths and no test here will notice; MEASURED_WITH pins the CSS the measurement depended on, so changing that at
 * least forces a re-measure. Re-measure by setting the table's width to min-content in the browser and reading each
 * heading cell's width.
 */

const store = vi.hoisted(() => ({ board: undefined as unknown, index: undefined as unknown }));
vi.mock("../src/lib/api", () => ({
  useDoc: (_kind: string, key: string | undefined) => ({ data: key === "index" ? store.index : store.board, loading: false }),
}));

const css = readFileSync(new URL("../src/styles/app.css", import.meta.url), "utf-8").replace(/\/\*[^]*?\*\//g, "");

// ---------------------------------------------------------------- the design, as data

type Regime = "normal" | "tight" | "tighter";

/** Every column, in page order, with the tier at which it drops (0 never drops). Keyed by data-col, because three
 *  headings now appear twice: Peak, Cons. and Form are points under Rating and scores under Scores. */
const COLUMNS: { col: string; tier: number; compoundOnly?: boolean }[] = [
  { col: "rank", tier: 0 }, { col: "name", tier: 0 }, { col: "age", tier: 6 },
  { col: "rating", tier: 0 }, { col: "peak", tier: 0 }, { col: "consistency", tier: 0 }, { col: "form", tier: 0 },
  { col: "peak_score", tier: 6 }, { col: "consistency_score", tier: 5 }, { col: "form_score", tier: 3 },
  { col: "win_pct", tier: 8 }, { col: "h2h_arrow_avg", tier: 4, compoundOnly: true },
  { col: "qual_arrow_avg", tier: 7 }, { col: "gap", tier: 2 }, { col: "medals", tier: 1 },
];

/** Px each column needs (its min-content width) in each regime. A column has no figure in a regime the CSS never
 *  shows it in. */
const COLUMN_BUDGET: Record<string, Partial<Record<Regime, number>>> = {
  rank: { normal: 65, tight: 52, tighter: 41 },
  name: { normal: 180, tight: 107, tighter: 99 },
  age: { normal: 62, tight: 30 },
  rating: { normal: 94, tight: 56, tighter: 45 },
  peak: { normal: 70, tight: 36, tighter: 28 },
  consistency: { normal: 77, tight: 42, tighter: 32 },
  form: { normal: 73, tight: 40, tighter: 31 },
  peak_score: { normal: 70, tight: 36 },
  consistency_score: { normal: 77, tight: 42 },
  form_score: { normal: 73 },
  win_pct: { normal: 78, tight: 44, tighter: 35 },
  h2h_arrow_avg: { normal: 62, tight: 50 },
  qual_arrow_avg: { normal: 63, tight: 50, tighter: 76 },
  gap: { normal: 64 },
  medals: { normal: 88 },
};

/** How far past the room a board may reach at its widest, by the operator's decision of 2026-10-06. Recurve must
 *  still fit. Compound is allowed 42px: the browser measured the real overflow at 20px, and the budgets above add
 *  another 22 because each column keeps the LARGER of the two boards' readings, which over-states a board whose
 *  own columns measured narrower. The allowance is the conservative figure on purpose -- it is the one a new
 *  column would have to pass. */
const OVERFLOW_ALLOWANCE = { recurve: 0, compound: 42 };

/** The CSS the budgets were measured against. Changing any of these makes COLUMN_BUDGET stale. */
const MEASURED_WITH: Record<Regime, { nameMin: number }> = {
  normal: { nameMin: 180 }, tight: { nameMin: 96 }, tighter: { nameMin: 76 },
};
const SCROLLBAR = 15;
const PAGE_MAX = 1240;
const CARD_BORDER = 2;
const CARD_PAD_X: Record<Regime, number> = { normal: 18, tight: 8, tighter: 4 };
const GUTTER = { wide: 24, narrow: 16 };

// ---------------------------------------------------------------- reading the CSS and the page

function mediaBlocks(): { width: number; body: string }[] {
  const blocks: { width: number; body: string }[] = [];
  for (const m of css.matchAll(/@media \(max-width: (\d+)px\) \{/g)) {
    let depth = 1, i = m.index! + m[0].length;
    for (; i < css.length && depth > 0; i++) depth += css[i] === "{" ? 1 : css[i] === "}" ? -1 : 0;
    blocks.push({ width: Number(m[1]), body: css.slice(m.index! + m[0].length, i - 1) });
  }
  return blocks;
}
/** The viewport widths at or below which each hide-N class is display: none. */
const hideRules = [...css.matchAll(/@media \(max-width: (\d+)px\) \{ table\.board \.hide-(\d) \{ display: none; \} \}/g)]
  .map((m) => ({ width: Number(m[1]), tier: Number(m[2]) }));
/** The widths at which a block that retunes the board table (it sets `table.board .nm`) begins: 1039 and 519. */
const tuneWidths = mediaBlocks().filter((b) => b.body.includes("table.board .nm {")).map((b) => b.width).sort((a, b) => b - a);

function regimeAt(w: number): Regime {
  const [tight, tighter] = tuneWidths;
  return w <= tighter ? "tighter" : w <= tight ? "tight" : "normal";
}

/** The room a board has, in px, at a viewport width: the page, less its gutters, the card's border and padding. */
function room(w: number): number {
  const regime = regimeAt(w);
  const gutter = w <= 520 ? GUTTER.narrow : GUTTER.wide;
  return Math.min(w - SCROLLBAR, PAGE_MAX) - 2 * gutter - CARD_BORDER - 2 * CARD_PAD_X[regime];
}

const row = (): LeaderRow => ({
  id: "AAI-1", name: "Archer", state: "Delhi", age: 25, vbf: false, prov_id: false, rating: 50, provisional: false,
  rank: 1, peak: null, consistency: null, form: null, peak_score: null, consistency_score: null, form_score: null,
  medals: { gold: 0, silver: 0, bronze: 0 }, win_pct: null, h2h_arrow_avg: null, qual_arrow_avg: null, gap: null,
});

function render(category: string): string {
  store.index = { categories: [{ key: category, label: category, filters: ["all"], ranked: 1, provisional: 0 }] } satisfies LeaderIndex;
  store.board = { category, label: category, filter: "all", ranked: [row()], provisional: [], states: ["Delhi"] } satisfies Leaderboard;
  return renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: ["/leaderboards"] }, createElement(Leaderboards)));
}

/** The Ranked table's columns for a category, in page order, each with the hide tier its class carries. */
function columnsOn(category: string): { col: string; tier: number }[] {
  const head = render(category).match(/<table[^>]*aria-label="Ranked"[\s\S]*?<\/thead>/)?.[0] ?? "";
  return [...head.matchAll(/<th class="([^"]*)"[^>]*data-col="([^"]*)"/g)].map((m) => ({
    col: m[2], tier: Number(m[1].match(/hide-(\d)/)?.[1] ?? 0),
  }));
}

const needs = (cols: { col: string }[], regime: Regime) =>
  cols.reduce((sum, c) => sum + (COLUMN_BUDGET[c.col][regime] ?? 0), 0);

// ---------------------------------------------------------------- the tests

describe("the leaderboard's width design: the columns, the order they drop, and the room they need", () => {
  it("lists exactly the columns on the page: a new or renamed column must be given a budget and a tier", () => {
    expect(columnsOn("CM50")).toEqual(COLUMNS.map(({ col, tier }) => ({ col, tier })));
    expect(Object.keys(COLUMN_BUDGET)).toEqual(COLUMNS.map((c) => c.col));
  });

  it("drops the compound-only arrow average on a recurve board, and nothing else", () => {
    const recurve = columnsOn("RM70").map((c) => c.col);
    expect(recurve).toEqual(COLUMNS.filter((c) => !c.compoundOnly).map((c) => c.col));
  });

  it("has a media rule for every tier a column carries, Medals first and Gap to leader second", () => {
    for (const tier of [...new Set(COLUMNS.map((c) => c.tier).filter(Boolean))]) {
      expect(hideRules.some((h) => h.tier === tier), `hide-${tier}`).toBe(true);
    }
    expect(COLUMNS.find((c) => c.col === "medals")!.tier).toBe(1);
    expect(COLUMNS.find((c) => c.col === "gap")!.tier).toBe(2);
  });

  it("drops a later tier at the same width or narrower than an earlier one, so a column never comes back as the screen shrinks", () => {
    const byTier = [...hideRules].sort((a, b) => a.tier - b.tier);
    for (let i = 1; i < byTier.length; i++) expect(byTier[i].width).toBeLessThanOrEqual(byTier[i - 1].width);
  });

  it("keeps the recurve board inside its room at the widest, and the compound board inside its allowance", () => {
    const have = room(PAGE_MAX + 100);          // wide enough that the page sits at its 1240px cap
    const recurve = needs(columnsOn("RM70"), "normal");
    const compound = needs(columnsOn("CM50"), "normal");
    expect(recurve - have, `recurve needs ${recurve} of ${have}`).toBeLessThanOrEqual(OVERFLOW_ALLOWANCE.recurve);
    expect(compound - have, `compound needs ${compound} of ${have}`).toBeLessThanOrEqual(OVERFLOW_ALLOWANCE.compound);
  });

  it("writes Consistency as Cons., with the full word still the accessible name", () => {
    const html = render("RM70");
    expect(html).toContain('aria-label="Consistency"');
    expect(html).not.toMatch(/<button[^>]*>Consistency<\/button>/);
  });

  it("pins the name column's min-width in each regime, so a change to it forces a re-measure", () => {
    const scope = (regime: Regime) => regime === "normal" ? css
      : mediaBlocks().find((b) => b.width === (regime === "tight" ? tuneWidths[0] : tuneWidths[1])
                                  && b.body.includes("table.board .nm {"))!.body;
    for (const regime of ["normal", "tight", "tighter"] as Regime[]) {
      expect(Number(scope(regime).match(/table\.board \.nm \{ min-width: (\d+)px/)?.[1]), regime)
        .toBe(MEASURED_WITH[regime].nameMin);
    }
  });
});
