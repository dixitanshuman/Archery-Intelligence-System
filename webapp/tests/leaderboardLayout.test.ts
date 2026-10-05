import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { Leaderboards } from "../src/pages/Leaderboards";
import type { LeaderIndex, LeaderRow, Leaderboard } from "../src/types";

/*
 * "The leaderboard never scrolls sideways", pinned as data.
 *
 * There is no browser in this project's test setup, so nothing here lays a page out. What this file does is write
 * the responsive design down as a table - for each width band, the columns on show and the pixels they need - and
 * check that (1) the CSS's media rules produce exactly that table at every width from 320 to 2000, (2) the
 * table's budgets never exceed the room the band has, and (3) the columns on the page are the columns in the table.
 * Add a column, move a breakpoint or change a padding and a test here fails, so the change is reviewed
 * on purpose rather than discovered as a horizontal scroll bar.
 *
 * What it cannot see: the widths in COLUMN_BUDGET were MEASURED in a browser (night theme, the widest type, the live
 * board, 2026-10-05) and are only as true as that measurement. A font change, a wider heading or a longer value
 * moves the real widths and no test here will notice; MEASURED_WITH below pins the CSS properties the measurement
 * depended on, so changing one of those at least forces a re-measure. Re-measure by setting the table's width to
 * min-content in the browser and reading each heading cell's width.
 */

const store = vi.hoisted(() => ({ board: undefined as unknown, index: undefined as unknown }));
vi.mock("../src/lib/api", () => ({
  useDoc: (_kind: string, key: string | undefined) => ({ data: key === "index" ? store.index : store.board, loading: false }),
}));

const css = readFileSync(new URL("../src/styles/app.css", import.meta.url), "utf-8").replace(/\/\*[^]*?\*\//g, "");

// ---------------------------------------------------------------- the design, as data

type Regime = "normal" | "tight" | "tighter";
const ALL = ["Rank", "Archer", "Age", "Rating", "Peak", "Consistency", "Form", "Best · 12 mo", "Recent avg", "Rated comps",
  "Win %", "Arrow avg", "Gap to leader", "Medals"];
const minus = (...gone: string[]) => ALL.filter((c) => !gone.includes(c));

/** Px each column needs (its min-content width) in each regime. A column has no figure in a regime where it is never shown. */
const COLUMN_BUDGET: Record<string, Partial<Record<Regime, number>>> = {
  "Rank": { normal: 65, tight: 53, tighter: 42 },
  "Archer": { normal: 180, tight: 96, tighter: 86 },
  "Age": { normal: 62, tight: 31 },
  "Rating": { normal: 84, tight: 50, tighter: 40 },
  "Peak": { normal: 70, tight: 38, tighter: 30 },
  "Consistency": { normal: 128, tight: 44, tighter: 34 },
  "Form": { normal: 73, tight: 41, tighter: 32 },
  "Best · 12 mo": { normal: 48, tight: 37 },
  "Recent avg": { normal: 66, tight: 53 },
  "Rated comps": { normal: 62 },
  "Win %": { normal: 78, tight: 45, tighter: 36 },
  "Arrow avg": { normal: 63, tight: 50, tighter: 41 },
  "Gap to leader": { normal: 64 },
  "Medals": { normal: 88 },
};

/** One row per width band: `from` is the narrowest viewport the band covers (it runs up to the next band's `from`). */
const BANDS: { from: number; columns: string[]; budget: number }[] = [
  { from: 1260, columns: ALL, budget: 1131 },
  { from: 1180, columns: minus("Medals"), budget: 1043 },
  { from: 1120, columns: minus("Medals", "Gap to leader"), budget: 979 },
  { from: 1040, columns: minus("Medals", "Gap to leader", "Rated comps"), budget: 917 },
  { from: 620, columns: minus("Medals", "Gap to leader", "Rated comps"), budget: 538 },      // type and padding tighten at 1039
  { from: 570, columns: minus("Medals", "Gap to leader", "Rated comps", "Recent avg"), budget: 485 },
  { from: 540, columns: minus("Medals", "Gap to leader", "Rated comps", "Recent avg", "Age"), budget: 454 },
  { from: 520, columns: minus("Medals", "Gap to leader", "Rated comps", "Recent avg", "Age", "Best · 12 mo"), budget: 417 },
  { from: 410, columns: minus("Medals", "Gap to leader", "Rated comps", "Recent avg", "Age", "Best · 12 mo"), budget: 341 },   // tightens again at 519
  { from: 370, columns: minus("Medals", "Gap to leader", "Rated comps", "Recent avg", "Age", "Best · 12 mo", "Arrow avg"), budget: 300 },
  { from: 320, columns: minus("Medals", "Gap to leader", "Rated comps", "Recent avg", "Age", "Best · 12 mo", "Arrow avg", "Win %"), budget: 264 },
];
const MIN_VIEWPORT = 320;
const MAX_VIEWPORT = 2000;

/** The CSS the budgets were measured against. Changing any of these makes COLUMN_BUDGET stale. */
const MEASURED_WITH: Record<Regime, { nameMin: number; tableFont: number; headFont: number; cellPadX: number; cardPadX: number; gutter: number }> = {
  normal: { nameMin: 180, tableFont: 13, headFont: 11, cellPadX: 8, cardPadX: 18, gutter: 24 },
  tight: { nameMin: 96, tableFont: 12.5, headFont: 10.5, cellPadX: 4, cardPadX: 8, gutter: 24 },
  tighter: { nameMin: 76, tableFont: 12, headFont: 9.5, cellPadX: 2, cardPadX: 4, gutter: 16 },
};
/** Allowances in the room calculation. Desktop browsers cannot be narrowed below about 500px and carry a 15px classic scroll bar;
 *  phones have overlay scroll bars. The page is at most 1240px wide; a card has a 1px border either side. */
const SCROLLBAR = 15;
const NO_SCROLLBAR_BELOW = 500;
const PAGE_MAX = 1240;
const CARD_BORDER = 2;

// ---------------------------------------------------------------- reading the CSS and the page

/** Every top-level `@media (max-width: Npx) { ... }` block: its width and its body, braces matched. */
function mediaBlocks(): { width: number; body: string }[] {
  const blocks: { width: number; body: string }[] = [];
  for (const m of css.matchAll(/@media \(max-width: (\d+)px\) \{/g)) {
    let depth = 1, i = m.index! + m[0].length;
    for (; i < css.length && depth > 0; i++) depth += css[i] === "{" ? 1 : css[i] === "}" ? -1 : 0;
    blocks.push({ width: Number(m[1]), body: css.slice(m.index! + m[0].length, i - 1) });
  }
  return blocks;
}
const mediaBlock = (width: number, containing: string): string => mediaBlocks().find((b) => b.width === width && b.body.includes(containing))?.body ?? "";
const px = (text: string, re: RegExp): number => Number(text.match(re)?.[1] ?? NaN);

/** The widths at which a block that retunes the board table (it sets `table.board .nm`) begins: 1039 and 519. */
const tuneWidths = mediaBlocks().filter((b) => b.body.includes("table.board .nm {")).map((b) => b.width).sort((a, b) => b - a);
/** The viewport widths at or below which each hide-N class is display: none. */
const hideRules = [...css.matchAll(/@media \(max-width: (\d+)px\) \{ table\.board \.hide-(\d) \{ display: none; \} \}/g)]
  .map((m) => ({ width: Number(m[1]), tier: Number(m[2]) }));

function regimeAt(w: number): Regime {
  const [tight, tighter] = tuneWidths;
  return w <= tighter ? "tighter" : w <= tight ? "tight" : "normal";
}

/** What the CSS says for each regime, in the units MEASURED_WITH uses. */
function cssFacts(regime: Regime) {
  const scope = regime === "normal" ? css : mediaBlock(regime === "tight" ? tuneWidths[0] : tuneWidths[1], "table.board .nm {");
  const tableFont = regime === "normal" ? px(css, /\ntable \{[^}]*font-size: ([\d.]+)px/) : px(scope, /table\.board \{ font-size: ([\d.]+)px/);
  const headFont = regime === "normal" ? px(css, /\nth \{[^}]*font-size: ([\d.]+)px/) : px(scope, /table\.board th \{ font-size: ([\d.]+)px/);
  const cellPadX = regime === "normal" ? px(css, /\ntd \{ padding: \d+px (\d+)px/) : px(scope, /table\.board th, table\.board td \{ padding-left: (\d+)px/);
  const cardPadX = regime === "normal" ? px(css, /\n\.card \{ padding: \d+px (\d+)px/) : px(scope, /\.board-card \{ padding: \d+px (\d+)px/);
  const nameMin = regime === "normal" ? px(css, /\ntable\.board \.nm \{ min-width: (\d+)px/) : px(scope, /table\.board \.nm \{ min-width: (\d+)px/);
  const gutter = regime === "tighter" ? px(css, /@media \(max-width: 520px\) \{\s*\.bar, [^{}]*\.row1[^{}]*\{ padding-left: (\d+)px/) : px(css, /\n\.row1 \{ padding: \d+px (\d+)px/);
  return { nameMin, tableFont, headFont, cellPadX, cardPadX, gutter };
}

/** The room a board has, in px, at a viewport width: the page, less its gutters, the card's border and padding. */
function room(w: number): number {
  const regime = regimeAt(w);
  const bar = w >= NO_SCROLLBAR_BELOW ? SCROLLBAR : 0;
  const gutterNow = w <= 520 ? MEASURED_WITH.tighter.gutter : MEASURED_WITH.normal.gutter;
  return Math.min(w - bar, PAGE_MAX) - 2 * gutterNow - CARD_BORDER - 2 * MEASURED_WITH[regime].cardPadX;
}

const row = (): LeaderRow => ({
  id: "AAI-1", name: "Archer", state: "Delhi", age: 25, vbf: false, prov_id: false, rating: 50, competitions: 5, provisional: false,
  rank: 1, peak: null, consistency: null, form: null, best_12m: null, recent_avg: null, medals: { gold: 0, silver: 0, bronze: 0 },
  win_pct: null, arrow_avg: null, gap: null,
});

/** The Ranked table's headings, in page order, each with the hide tier its class carries (0 for a column that never drops). */
function headings(): { label: string; tier: number }[] {
  store.index = { categories: [{ key: "RM70", label: "Recurve Men · 70 m", filters: ["all"], ranked: 1, provisional: 0 }] } satisfies LeaderIndex;
  store.board = { category: "RM70", label: "Recurve Men · 70 m", filter: "all", ranked: [row()], provisional: [], states: ["Delhi"] } satisfies Leaderboard;
  const html = renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: ["/leaderboards"] }, createElement(Leaderboards)));
  const head = html.match(/<table[^>]*aria-label="Ranked"[\s\S]*?<thead>([\s\S]*?)<\/thead>/)?.[1] ?? "";
  return [...head.matchAll(/<th class="([^"]*)"[^>]*>([\s\S]*?)<\/th>/g)].map((m) => ({
    tier: Number(m[1].match(/hide-(\d)/)?.[1] ?? 0),
    label: m[2].replace(/<span class="short"[^>]*>[^<]*<\/span>/g, "").replace(/<[^>]*>/g, "").trim(),
  }));
}

/** The columns the CSS leaves on show at a viewport width. */
function visibleAt(w: number, cols: { label: string; tier: number }[]): string[] {
  return cols.filter((c) => !c.tier || !hideRules.some((h) => h.tier === c.tier && w <= h.width)).map((c) => c.label);
}

// ---------------------------------------------------------------- the tests

describe("the leaderboard's width design, written down: columns on show and the pixels they need, band by band", () => {
  const cols = headings();

  it("lists exactly the columns on the page: a new or renamed column must be given a budget and a place in every band", () => {
    expect(cols.map((c) => c.label)).toEqual(ALL);
    expect(Object.keys(COLUMN_BUDGET)).toEqual(ALL);
  });

  it("has a band starting at every width where the CSS changes the board, and no other", () => {
    const cssBreaks = new Set([...hideRules.map((h) => h.width + 1), ...tuneWidths.map((w) => w + 1), MIN_VIEWPORT]);
    expect(BANDS.map((b) => b.from).sort((a, b) => a - b)).toEqual([...cssBreaks].sort((a, b) => a - b));
    expect(tuneWidths).toEqual([1039, 519]);
  });

  it("agrees with the CSS at every width from 320 to 2000: the same columns on show as the band says", () => {
    for (let w = MIN_VIEWPORT; w <= MAX_VIEWPORT; w++) {
      const band = BANDS.find((b) => w >= b.from);
      expect(band, `no band covers ${w}px`).toBeDefined();
      expect(visibleAt(w, cols), `${w}px`).toEqual(band!.columns);
    }
  });

  it("states each band's budget as the sum of its columns' budgets in that band's regime", () => {
    for (const band of BANDS) {
      const regime = regimeAt(band.from);
      const parts = band.columns.map((c) => COLUMN_BUDGET[c][regime]);
      expect(parts.every((p) => typeof p === "number"), `${band.from}px: every column shown has a budget in the ${regime} regime`).toBe(true);
      const sum = parts.reduce<number>((total, p) => total + (p as number), 0);
      expect(Math.abs(sum - band.budget), `${band.from}px: columns sum to ${sum}`).toBeLessThanOrEqual(1);   // 1px of rounding in the measurement
    }
  });

  it("never needs more room than the band has at its narrowest width, and narrower bands need no more than wider ones", () => {
    for (const band of BANDS) expect(band.budget, `${band.from}px`).toBeLessThanOrEqual(room(band.from));
    for (let w = MIN_VIEWPORT; w <= MAX_VIEWPORT; w++) {
      const band = BANDS.find((b) => w >= b.from)!;
      expect(band.budget, `${w}px`).toBeLessThanOrEqual(room(w));
    }
    for (let i = 1; i < BANDS.length; i++) {
      const [wider, narrower] = [BANDS[i - 1], BANDS[i]];
      expect(narrower.from).toBeLessThan(wider.from);
      expect(narrower.budget, `${narrower.from}px against ${wider.from}px`).toBeLessThanOrEqual(wider.budget);
      expect(narrower.columns.every((c) => wider.columns.includes(c)), `${narrower.from}px shows only columns the wider band shows`).toBe(true);
    }
  });

  it("keeps Rank, Archer, Rating, Peak, Consistency and Form in every band", () => {
    for (const band of BANDS) for (const c of ["Rank", "Archer", "Rating", "Peak", "Consistency", "Form"]) expect(band.columns, `${band.from}px`).toContain(c);
  });

  for (const regime of ["normal", "tight", "tighter"] as const) {
    it(`is still measured against the CSS in the ${regime} regime: type size, padding and the Archer column's floor`, () => {
      expect(cssFacts(regime)).toEqual(MEASURED_WITH[regime]);
      const archer = COLUMN_BUDGET["Archer"][regime] as number;
      expect(archer, "the Archer column budget covers the name column's CSS floor").toBeGreaterThanOrEqual(MEASURED_WITH[regime].nameMin);
    });
  }
});

// ---------------------------------------------------------------- the app bar above every page

/** The bar is one row from this width up and wraps below it. Measured at 1440 in the night theme (the widest type), 2026-10-05:
 *  brand 123, nav 725, the tools (search at its 150 floor, theme switch 193, session 151 plus 2 gaps of 12) 489, gaps of 20 between the three, padding 24 a side. */
const BAR = { oneRowFrom: 1440, brand: 123, nav: 725, toolsAtSearchFloor: 489, gap: 20, padX: 24, searchFloor: 150 };

describe("the app bar's width design: one row on a desktop, wrapping below it, the nav never forced onto two lines in between", () => {
  const rule = (selector: string) => css.match(new RegExp(String.raw`(?:^|\})\s*${selector.replace(/[.]/g, String.raw`\.`)}\s*\{([^}]*)\}`))?.[1] ?? "";

  it("lets the bar and the nav wrap by default, so no page scrolls sideways on a phone", () => {
    expect(rule(".bar")).toMatch(/flex-wrap:\s*wrap/);
    expect(rule(".nav")).toMatch(/flex-wrap:\s*wrap/);
    expect(rule(".nav")).toMatch(/max-width:\s*100%/);
  });

  it("goes to one row only at the width the budget below was measured for, and there the nav keeps its width while the search box shrinks", () => {
    expect(css).toContain(`@media (min-width: ${BAR.oneRowFrom}px) {`);
    const wide = css.slice(css.indexOf(`@media (min-width: ${BAR.oneRowFrom}px) {`)).match(/\{([^]*?\n)\}/)?.[1] ?? "";
    expect(wide).toMatch(/\.bar \{ flex-wrap: nowrap; \}/);
    expect(wide).toMatch(/\.nav \{ flex-shrink: 0; \}/);
    expect(wide).toMatch(new RegExp(String.raw`\.bar-tools \.search \{ flex: 0 1 240px; min-width: ${BAR.searchFloor}px; \}`));
  });

  it("fits brand, nav and tools on one row at the width it starts, with the search box at its floor", () => {
    const needed = BAR.brand + BAR.nav + BAR.toolsAtSearchFloor + 2 * BAR.gap + 2 * BAR.padX;
    expect(needed).toBeLessThanOrEqual(BAR.oneRowFrom - SCROLLBAR);
  });
});
