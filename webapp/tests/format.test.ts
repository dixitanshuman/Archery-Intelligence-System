import { describe, expect, it } from "vitest";
import { DASH, fmtArrow, fmtDate, fmtGap, fmtPct, fmtScore, fmtWhole, gapPhrase, worldLineLabel, ordinal, roundLabel, safeNext, worldLevel } from "../src/lib/format";
import { matchArchers } from "../src/lib/search";

describe("format", () => {
  it("shows a missing value as a dash, never zero", () => {
    expect(fmtScore(null)).toBe(DASH);
    expect(fmtScore(undefined)).toBe(DASH);
    expect(fmtPct(null)).toBe(DASH);
    expect(fmtArrow(null)).toBe(DASH);
  });
  it("shows whole scores without a decimal and others with one", () => {
    expect(fmtScore(691)).toBe("691");
    expect(fmtScore(683.25)).toBe("683.3");
    expect(fmtPct(87.3)).toBe("87.3");
    expect(fmtPct(100)).toBe("100");
    expect(fmtArrow(9.4)).toBe("9.40");
  });
  it("writes dates the way staff read them", () => {
    expect(fmtDate("2026-07-07")).toBe("7 Jul 2026");
  });
  it("writes ordinals", () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 22, 33].map(ordinal)).toEqual(
      ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "33rd"]);
  });
  it("only follows a same-site path after sign-in", () => {
    expect(safeNext("/archer/AAI-2416?cat=RM70")).toBe("/archer/AAI-2416?cat=RM70");
    expect(safeNext("//evil.com")).toBe("/");
    expect(safeNext("https://evil.com")).toBe("/");
    expect(safeNext("/\\evil.com")).toBe("/");
    expect(safeNext(null)).toBe("/");
  });
  it("names the world level a rating sits at", () => {
    expect(worldLevel(87.7)).toBe("Between world #8 and #3 level");
    expect(worldLevel(100)).toBe("At the world #1 level");
    expect(worldLevel(12)).toBe("Below the world #32 level");
  });
  it("signs a gap with a true minus and never shows -0", () => {
    expect(fmtGap(-9)).toBe("−9");
    expect(fmtGap(4)).toBe("+4");
    expect(fmtGap(0)).toBe("0");
    expect(fmtGap(-0.04)).toBe("0");
    expect(fmtGap(-3.33)).toBe("−3.3");
    expect(fmtGap(17.38)).toBe("+17.4");
    expect(fmtGap(null)).toBe(DASH);
  });
  it("puts a gap to the leader into words", () => {
    expect(gapPhrase(3)).toBe("led by 3");
    expect(gapPhrase(0)).toBe("tied for the lead");
    expect(gapPhrase(-0.04)).toBe("tied for the lead");
    expect(gapPhrase(-10.33)).toBe("10.3 behind the leader");
    expect(gapPhrase(null)).toBe(DASH);
    expect(gapPhrase(undefined)).toBe(DASH);
  });
  it("names bracket rounds the way staff say them", () => {
    expect(roundLabel("Quarter")).toBe("Quarter-final");
    expect(roundLabel("3rd-4th")).toBe("Bronze match");
    expect(roundLabel("5th-6th")).toBe("5th-6th");
    expect(roundLabel("Place matches")).toBe("Place matches");
  });
});

describe("matchArchers", () => {
  const index = { archers: [
    { id: "AAI-2416", name: "Bommadevara Dhiraj", state: "Delhi", cats: ["RM70"], vbf: false, prov: false },
    { id: "AAI-6563", name: "Juyel Sarkar", state: "West Bengal", cats: ["RM70"], vbf: true, prov: false },
  ] };
  it("matches by name or id, case-insensitively, from two characters", () => {
    expect(matchArchers(index, "dhi").map((a) => a.id)).toEqual(["AAI-2416"]);
    expect(matchArchers(index, "aai-65").map((a) => a.id)).toEqual(["AAI-6563"]);
    expect(matchArchers(index, "d")).toEqual([]);
  });
});

describe("fmtWhole", () => {
  it("rounds half up on the magnitude, the same distance from zero for either sign", () => {
    expect(fmtWhole(64.5)).toBe("65");
    expect(fmtWhole(64.4)).toBe("64");
    expect(fmtWhole(-64.5)).toBe("−65");       // Math.round(-64.5) is -64
    expect(fmtWhole(-64.4)).toBe("−64");
    expect(fmtWhole(0.5, true)).toBe("+1");
    expect(fmtWhole(-0.5, true)).toBe("−1");
    expect(fmtWhole(-2.5, true)).toBe("−3");
    expect(fmtWhole(2.5, true)).toBe("+3");
  });
  it("shows a value that rounds to nothing as a bare 0, never -0 or +0", () => {
    expect(fmtWhole(0, true)).toBe("0");
    expect(fmtWhole(-0.4, true)).toBe("0");
    expect(fmtWhole(0.4, true)).toBe("0");
    expect(fmtWhole(-0.4)).toBe("0");
  });
  it("does not push a value just under .5 up", () => {
    expect(fmtWhole(0.49999999999999994)).toBe("0");
  });
  it("shows a missing value as a dash", () => {
    expect(fmtWhole(null)).toBe(DASH);
    expect(fmtWhole(undefined, true)).toBe(DASH);
  });
});

describe("worldLineLabel", () => {
  it("drops World from the first line so the four read alike", () => {
    expect(["World #1", "#3", "#8", "#32"].map(worldLineLabel)).toEqual(["#1", "#3", "#8", "#32"]);
  });
  it("leaves a label that already reads that way, and any other word, alone", () => {
    expect(worldLineLabel("#1")).toBe("#1");
    expect(worldLineLabel("Worldwide #1")).toBe("Worldwide #1");
  });
});
