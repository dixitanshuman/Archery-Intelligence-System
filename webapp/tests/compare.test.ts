import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { betterSide } from "../src/lib/compare";

describe("betterSide", () => {
  it("picks the higher value when higher is better", () => {
    expect(betterSide(86.2, 67.7, "high")).toBe("a");
    expect(betterSide(-11, -4, "high")).toBe("b");
  });
  it("picks the lower value when lower is better", () => {
    expect(betterSide(7.9, 5.1, "low")).toBe("b");
  });
  it("picks neither on a tie, a missing side, or a row without a direction", () => {
    expect(betterSide(680, 680, "high")).toBeNull();
    expect(betterSide(680, null, "high")).toBeNull();
    expect(betterSide(undefined, 680, "low")).toBeNull();
    expect(betterSide(12, 9, null)).toBeNull();
  });
});

describe("the Compare page's Trend row", () => {
  // ROWS is not exported and the page needs two full archer documents to render, so this reads the source.
  const source = readFileSync(new URL("../src/pages/Compare.tsx", import.meta.url), "utf-8");

  it("is labelled with its unit, because the archer page's Trend tile is a different statistic (year-on-year change)", () => {
    expect(source).toContain('label: "Trend (pts/yr)"');
    expect(source).not.toMatch(/label:\s*"Trend"/);
  });
});
