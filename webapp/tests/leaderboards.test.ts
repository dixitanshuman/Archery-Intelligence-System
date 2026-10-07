import { describe, expect, it } from "vitest";
import { inAge, ordered } from "../src/pages/Leaderboards";
import type { LeaderRow } from "../src/types";

function row(overrides: Partial<LeaderRow> = {}): LeaderRow {
  return {
    id: "AAI-1", name: "Archer", state: null, age: null, vbf: false, prov_id: false,
    rating: 0, competitions: 5, provisional: false, rank: null,
    peak: null, consistency: null, form: null,
    peak_score: null, consistency_score: null, form_score: null, medals: { gold: 0, silver: 0, bronze: 0 },
    win_pct: null, h2h_arrow_avg: null, qual_arrow_avg: null, gap: null,
    ...overrides,
  };
}

describe("ordered", () => {
  it("keeps the published order for rank, including null ranks", () => {
    const rows = [
      row({ id: "AAI-3", rank: null, name: "C" }),
      row({ id: "AAI-1", rank: 1, name: "A" }),
      row({ id: "AAI-2", rank: null, name: "B" }),
    ];
    expect(ordered(rows, "rank").map((r) => r.id)).toEqual(["AAI-3", "AAI-1", "AAI-2"]);
  });

  it("sorts rating descending", () => {
    const rows = [
      row({ id: "AAI-1", rating: 50 }),
      row({ id: "AAI-2", rating: 90 }),
      row({ id: "AAI-3", rating: 70 }),
    ];
    expect(ordered(rows, "rating").map((r) => r.id)).toEqual(["AAI-2", "AAI-3", "AAI-1"]);
  });

  it("puts a null gap last", () => {
    const rows = [
      row({ id: "AAI-1", gap: -5 }),
      row({ id: "AAI-2", gap: null }),
      row({ id: "AAI-3", gap: 3 }),
    ];
    expect(ordered(rows, "gap").map((r) => r.id)).toEqual(["AAI-3", "AAI-1", "AAI-2"]);
  });
});

describe("inAge", () => {
  it("drops a null age under u18, but not under all ages", () => {
    expect(inAge(row({ age: null }), "u18")).toBe(false);
    expect(inAge(row({ age: 17 }), "u18")).toBe(true);
    expect(inAge(row({ age: 18 }), "u18")).toBe(false);
    expect(inAge(row({ age: null }), "all")).toBe(true);
  });

  it("21 and over is the exact complement of under 21, and drops a null age", () => {
    expect(inAge(row({ age: 20 }), "21plus")).toBe(false);
    expect(inAge(row({ age: 21 }), "21plus")).toBe(true);
    expect(inAge(row({ age: 21 }), "u21")).toBe(false);
    expect(inAge(row({ age: null }), "21plus")).toBe(false);
  });
});
