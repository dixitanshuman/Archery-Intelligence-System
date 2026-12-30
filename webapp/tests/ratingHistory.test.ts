import { describe, expect, it } from "vitest";
import { archer, renderArcher } from "./archerPage.test";
import { RM70, age } from "./championFixtures";
import { DASH, fmtDate } from "../src/lib/format";
import type { RatingHistoryPoint } from "../src/types";

const pt = (day: string, peak: number | null, consistency: number | null, form: number | null): RatingHistoryPoint =>
  ({ day, final_points: peak === null ? null : peak - 2, peak, consistency, form,
     peak_score: peak === null ? null : 600 + peak, consistency_score: consistency === null ? null : 600 + consistency,
     form_score: form === null ? null : 600 + form, competitions: 4,
     level: day < "2026-06-01" ? "Sub Junior" : "Junior" });

describe("the archer page: Rating over time", () => {
  const history = [pt("2026-03-31", 60, 55, 52), pt("2026-06-30", 66, null, 61), pt("2026-12-17", 72, 68, 74)];

  it("draws one line each for Peak, Consistency and Form, with the world line marks", () => {
    const { html, text } = renderArcher(archer({ rating_history: history }), {}, "?history=points");
    expect(text).toContain("Rating over time");
    expect(html).toContain('class="rh-peak"');
    expect(html).toContain('class="rh-consistency"');
    expect(html).toContain('class="rh-form"');
    expect(html).toContain('href="/method#rating-history"');
    const marks = [...html.matchAll(/<text class="wt rh-mark-t"[^>]*>([^<]*)</g)].map((m) => m[1]);
    expect(marks).toEqual(expect.arrayContaining(["#32", "#8", "#3"]));
  });

  it("draws the Rating itself as a line in the points view", () => {
    const { html, text } = renderArcher(archer({ rating_history: history }), {}, "?history=points");
    expect(html).toContain('class="rh-rating"');
    expect(text).toContain("Rating & points");
  });

  it("opens on the Score view, with Score as the first button", () => {
    const { html } = renderArcher(archer({ rating_history: history }));
    expect(html).not.toContain('class="rh-rating"');
    const group = html.match(/aria-label="Rating over time scale">([\s\S]*?)<\/div>/)?.[1] ?? "";
    const buttons = [...group.matchAll(/<button[^>]*aria-pressed="(true|false)"[^>]*>([^<]*)</g)].map((m) => [m[2], m[1]]);
    expect(buttons).toEqual([["Score", "true"], ["Rating &amp; points", "false"]]);
  });

  it("switches to the 720 score behind each part, against the world qualifying scores", () => {
    const doc = archer({ rating_history: history,
      world_lines: [{ label: "World #1", score: 678 }, { label: "#8", score: 662 }, { label: "#32", score: 641 }] });
    const { html } = renderArcher(doc, {}, "?history=score");
    expect(html).not.toContain('class="rh-rating"');
    expect(html).toContain('class="rh-peak"');
    expect(html).toContain(`aria-label="${fmtDate("2026-06-30")} (Junior): Peak 666, Consistency ${DASH}, Form 661"`);
    const marks = [...html.matchAll(/<text class="wt rh-mark-t"[^>]*>([^<]*)</g)].map((m) => m[1]);
    expect(marks).toEqual(expect.arrayContaining(["#1", "#8", "#32"]));
  });

  it("labels each run of quarters with the age level, with a divider where it changed", () => {
    const { html } = renderArcher(archer({ rating_history: history }));
    const labels = [...html.matchAll(/<text class="rh-level-t"[^>]*>([^<]*)</g)].map((m) => m[1]);
    expect(labels).toEqual(["Sub Junior", "Junior"]);
    expect(html.match(/class="rh-level-div"/g)?.length).toBe(1);
  });

  it("runs the points scale to exactly 100", () => {
    const { html } = renderArcher(archer({ rating_history: history }), {}, "?history=points");
    const ticks = [...html.matchAll(/<text class="ax"[^>]*text-anchor="end"[^>]*>([^<]*)</g)].map((m) => Number(m[1]));
    expect(Math.max(...ticks)).toBe(100);
  });

  it("names every quarter's three numbers for a screen reader, a missing one as a dash", () => {
    const { html } = renderArcher(archer({ rating_history: history }), {}, "?history=points");
    expect(html).toContain(`aria-label="${fmtDate("2026-06-30")} (Junior): Rating 64, Peak 66, Consistency ${DASH}, Form 61"`);
  });

  it("breaks a line where a measure is missing rather than dropping it to zero", () => {
    const { html } = renderArcher(archer({ rating_history: history }));
    const d = html.match(/class="rh-consistency" d="([^"]*)"/)?.[1] ?? "";
    expect(d.match(/M/g)?.length).toBe(2);
  });

  it("sits full width directly above Age and the champions", () => {
    const { html } = renderArcher(archer({ rating_history: history, age_curve: age("U-21") }), { RM70 });
    expect(html).not.toMatch(/<section class="row2 even">[^]*?Rating over time/);
    const rows = [...html.matchAll(/<section class="row1">([\s\S]*?)<\/section>/g)].map((m) => m[1]);
    const at = rows.findIndex((r) => r.includes("Rating over time"));
    expect(at).toBeGreaterThanOrEqual(0);
    expect(rows[at + 1]).toContain("Age and the champions");
  });

  it("takes the full width when there is no age curve", () => {
    const { html } = renderArcher(archer({ rating_history: history }));
    const row = html.match(/<section class="row1">([\s\S]*?)<\/section>/)?.[1] ?? "";
    expect(row).toContain("Rating over time");
  });

  it("hides the lines switched off in the legend, and marks their buttons off", () => {
    const { html } = renderArcher(archer({ rating_history: history }), {}, "?hide=rating,form");
    expect(html).not.toContain('class="rh-rating"');
    expect(html).not.toContain('class="rh-form"');
    expect(html).toContain('class="rh-peak"');
    expect(html).toMatch(/aria-pressed="false"[^>]*>(<i[^>]*><\/i>)?Rating/);
    expect(html).toMatch(/aria-pressed="true"[^>]*>(<i[^>]*><\/i>)?Peak/);
  });

  it("says so when every line is switched off", () => {
    const { text } = renderArcher(archer({ rating_history: history }), {}, "?hide=rating,peak,consistency,form");
    expect(text).toContain("Every line is switched off");
  });

  it("marks the day a squad member joined VBF, for squad members only", () => {
    const vbfDoc = archer({ rating_history: history }, { vbf: true });
    const { html, text } = renderArcher(vbfDoc, {}, "", undefined, { "AAI-1": "2026-05-01" });
    expect(html).toContain('class="rh-join"');
    expect(text).toContain(`Joined VBF · ${fmtDate("2026-05-01")}`);
    const notSquad = renderArcher(archer({ rating_history: history }), {}, "", undefined, { "AAI-1": "2026-05-01" });
    expect(notSquad.html).not.toContain('class="rh-join"');
  });

  it("says when they joined before the history begins", () => {
    const { html, text } = renderArcher(archer({ rating_history: history }, { vbf: true }), {}, "", undefined, { "AAI-1": "2020-01-15" });
    expect(html).not.toContain('class="rh-join"');
    expect(text).toContain(`Joined VBF on ${fmtDate("2020-01-15")}, before this history begins.`);
  });

  it("leaves the card out for documents published before the history existed", () => {
    const { text } = renderArcher(archer());
    expect(text).not.toContain("Rating over time");
  });

  it("says so when there is only one rated point", () => {
    const { text } = renderArcher(archer({ rating_history: [pt("2026-12-17", 72, 68, 74)] }));
    expect(text).toContain("Not enough rated history yet");
  });
});
