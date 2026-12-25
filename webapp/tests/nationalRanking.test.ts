import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { rankTicks } from "../src/charts/RankHistory";
import { SquadRanking } from "../src/components/SquadRanking";
import { editionOn, editions, multiplierAt, rankHistory, rankingAt, sinceJoining } from "../src/lib/nationalRanking";
import { NationalRanking, Working } from "../src/pages/NationalRanking";
import type { NationalRankingDoc, RankingEvent } from "../src/types";
import { archer, renderArcher } from "./archerPage.test";

const docs = vi.hoisted(() => ({ ranking: undefined as unknown, joined: undefined as unknown }));
vi.mock("../src/lib/api", () => ({
  useDoc: (_kind: string, key: string) => ({ data: key === "national-ranking" ? docs.ranking : docs.joined, loading: false }),
}));

const event = (short: string, group: number, ended: string, places: [string, number][], over: Partial<RankingEvent> = {}): RankingEvent => ({
  competition_id: `n:${short}`, competition: short, short, category: "RM", level: "Senior", group, ended, estimated: false, places, ...over,
});
const doc = (events: RankingEvent[]): NationalRankingDoc => ({
  rule: {
    base: { 1: 100, 2: 80, 3: 60, 4: 40, 5: 20 }, pct: [100, 85, 70, 60, 50, 47.5, 45, 42.5, 35, 20, 10],
    periods: [[12, 1], [16, 0.75], [20, 0.5], [24, 0.25]], best_of: 4, aai_since: "2026-07-01",
  },
  events, missing: [], vbf: ["A"],
  people: { A: ["Asha One", "Delhi"], B: ["Bala Two", "Assam"], C: ["Chitra Three", null], "?9": ["Printed Name", null] },
});

afterEach(() => vi.useRealTimers());

describe("the monthly editions", () => {
  const d = doc([event("1st NRT", 2, "2024-08-19", [["A", 1]]), event("2nd NRT", 2, "2026-08-27", [["A", 1]])]);

  it("come out on the first Monday of every month after the first result", () => {
    const all = editions(d, "2025-01-10");
    expect(all).toEqual(["2024-09-02", "2024-10-07", "2024-11-04", "2024-12-02", "2025-01-06"]);
    for (const e of all) expect(new Date(`${e}T00:00:00Z`).getUTCDay()).toBe(1);
  });

  it("start with the 2026-27 season when only the AAI's own events count", () => {
    expect(editions(d, "2026-10-20", "aai")).toEqual(["2026-09-07", "2026-10-05"]);
  });

  it("stay in force until the next one, so any date finds its list", () => {
    const all = editions(d, "2025-01-10");
    expect(editionOn(all, "2024-10-06")).toBe("2024-09-02");
    expect(editionOn(all, "2024-10-07")).toBe("2024-10-07");
    expect(editionOn(all, "2024-08-30")).toBeNull();
  });
});

describe("the points", () => {
  it("fade over two years and never count an event that isn't over", () => {
    const d = doc([]);
    const worth = (edition: string) => multiplierAt(d, "2024-12-20", edition);
    expect(worth("2024-12-20")).toBeNull();
    expect(worth("2025-12-01")).toBe(1);
    expect(worth("2026-01-05")).toBe(0.75);
    expect(worth("2026-05-04")).toBe(0.5);
    expect(worth("2026-09-07")).toBe(0.25);
    expect(worth("2026-12-21")).toBe(0);
  });

  it("are base points times the position's share: 85 for a Senior Nationals silver, 28 for a last 16 at an NRT", () => {
    const d = doc([event("Senior Nationals", 1, "2026-11-18", [["A", 2], ["B", 17], ["C", 33]]), event("4th NRT", 2, "2026-11-30", [["B", 9]])]);
    const rows = rankingAt(d, "RM", "2026-12-07");
    expect(rows.map((r) => [r.id, r.rank, r.points])).toEqual([["A", 1, 85], ["B", 2, 48], ["C", 3, 10]]);
  });

  it("add up the best four, age levels together, and keep the rest as not counted", () => {
    const d = doc([
      event("1st NRT", 2, "2026-07-30", [["A", 1]]), event("2nd NRT", 2, "2026-08-27", [["A", 2]]),
      event("2nd NRT", 4, "2026-08-27", [["A", 1]], { level: "Junior" }),
      event("3rd NRT", 2, "2026-09-21", [["A", 9]]), event("4th NRT", 2, "2026-11-30", [["A", 3]]),
    ]);
    const [row] = rankingAt(d, "RM", "2026-12-07");
    expect(row.points).toBe(80 + 68 + 56 + 40);
    expect(row.events.filter((e) => !e.counts).map((e) => e.points)).toEqual([28]);
  });

  it("share a rank when level, and skip the next", () => {
    const d = doc([event("1st NRT", 2, "2026-07-30", [["A", 1], ["B", 9], ["C", 9], ["?9", 17]])]);
    expect(rankingAt(d, "RM", "2026-08-03").map((r) => r.rank)).toEqual([1, 2, 2, 4]);
  });
});

describe("one archer over time", () => {
  const d = doc([
    event("1st NRT", 2, "2025-01-10", [["B", 1], ["C", 2], ["A", 3]]),
    event("2nd NRT", 2, "2025-03-20", [["A", 1]]),
  ]);

  it("starts at their first edition and keeps a month off the list as a gap", () => {
    const h = rankHistory(d, "A", "RM", "2027-06-10");
    expect(h[0]).toEqual({ edition: "2025-02-03", rank: 3, points: 56, of: 3 });
    expect(h.find((p) => p.edition === "2025-04-07")?.rank).toBe(1);
    expect(h[h.length - 1]).toMatchObject({ edition: "2027-06-07", rank: null });
  });

  it("measures from the edition in force on the day they joined VBF", () => {
    const h = rankHistory(d, "A", "RM", "2025-06-10");
    expect(sinceJoining(h, "2025-03-01")).toMatchObject({ at: { rank: 3 }, now: { rank: 1 }, best: { rank: 1 }, gained: 2 });
    expect(sinceJoining(h, "2024-02-01")).toMatchObject({ at: null, now: { rank: 1 }, gained: null });
  });
});

describe("the rank axis", () => {
  it("has first place at the top and few round marks", () => {
    expect(rankTicks(5)).toEqual([1, 2, 3, 4, 5]);
    expect(rankTicks(42)).toEqual([1, 10, 20, 30, 40]);
    expect(rankTicks(107, true)).toEqual([1, 50, 100]);
  });
});

describe("the working behind a total", () => {
  it("links each event to its competition page, whose address has no archive prefix", () => {
    const row = rankingAt(doc([event("1st NRT", 2, "2026-07-30", [["A", 1]], { competition_id: "n:45" })]), "RM", "2026-08-03")[0];
    const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Working, { row })));
    expect(html).toContain('href="/competitions/45"');
  });
});

const strip = (html: string): string => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/\s+/g, " ");

describe("the pages", () => {
  const d = doc([
    event("1st NRT", 2, "2025-01-10", [["B", 1], ["C", 2], ["A", 3]]),
    event("Senior Nationals", 1, "2025-03-20", [["A", 1], ["?9", 5]], { estimated: true }),
  ]);

  const page = (search: string) => {
    vi.useFakeTimers({ now: new Date("2025-06-10T06:00:00Z") });
    docs.ranking = d;
    const html = renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [`/national-ranking${search}`] }, createElement(NationalRanking)));
    return { html, text: strip(html) };
  };

  it("show the list of the edition in force on the date asked for", () => {
    const { text } = page("?rule=full&date=2025-03-15");
    expect(text).toContain("Ranking of 3 Mar 2025, in force until 7 Apr 2025 · 3 archers");
    expect(text.indexOf("Bala Two")).toBeLessThan(text.indexOf("Asha One"));
  });

  it("show the current list with no date, how it moved, and no link for a name without an AAI id", () => {
    const { html, text } = page("?rule=full");
    expect(text).toContain("Ranking of 2 Jun 2025, the current one · 4 archers");
    expect(text.indexOf("Asha One")).toBeLessThan(text.indexOf("Bala Two"));
    expect(html).toContain('href="/archer/A"');
    expect(html).not.toContain('href="/archer/?9"');
  });

  it("open on the AAI's own list, under the heading AAI Ranking", () => {
    const { html, text } = page("");
    expect(text).toContain("AAI Ranking");
    expect(text).not.toContain("National ranking");
    expect(html).toMatch(/aria-pressed="true"[^>]*>AAI Ranking</);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Last 24 months</);
  });

  it("say so before the first edition", () => {
    expect(page("?rule=full&date=2025-01-15").text).toContain("No ranking yet on 15 Jan 2025: the first is 3 Feb 2025");
  });

  it("give each squad member a chart with the day they joined and the move since", () => {
    vi.useFakeTimers({ now: new Date("2025-06-10T06:00:00Z") });
    docs.ranking = d;
    docs.joined = { joined: { A: "2025-03-01" } };
    const members = [{ id: "A", name: "Asha One", category: "RM70" }, { id: "Z", name: "Zed Four", category: "RM70" }];
    const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(SquadRanking, { members })));
    const text = strip(html);
    expect(html).toContain('class="nr-join"');
    expect(text).toMatch(/#3 on joining, #1 now ▲ 2/);
    expect(text).toContain("Never on the list: Zed Four.");
  });
});

describe("the squad's event filter", () => {
  const show = (search: string) => {
    vi.useFakeTimers({ now: new Date("2025-06-10T06:00:00Z") });
    docs.ranking = doc([event("1st NRT", 2, "2025-01-10", [["A", 1]]), event("1st NRT", 2, "2025-01-10", [["B", 1]], { category: "CW" })]);
    docs.joined = { joined: {} };
    const members = [{ id: "A", name: "Asha One", category: "RM70" }, { id: "B", name: "Bala Two", category: "CW50" }];
    return strip(renderToStaticMarkup(createElement(MemoryRouter, { initialEntries: [`/squad${search}`] }, createElement(SquadRanking, { members }))));
  };

  it("opens on the first event, shows one event's archers when chosen, and everyone on All", () => {
    expect(show("")).toContain("Asha One");
    expect(show("")).not.toContain("Bala Two");
    expect(show("?event=cw")).toContain("Bala Two");
    expect(show("?event=cw")).not.toContain("Asha One");
    expect(show("?event=all")).toMatch(/Asha One.*Bala Two/);
  });

  it("offers only the events the squad shoots", () => {
    expect(show("")).toContain("CW Compound Women · 1");
    expect(show("")).not.toContain("Recurve Women");
  });
});

describe("the archer page", () => {
  it("leaves the card out until the ranking is published", () => {
    docs.ranking = undefined;
    expect(renderArcher(archer()).text).not.toContain("AAI Ranking over time");
  });
});
