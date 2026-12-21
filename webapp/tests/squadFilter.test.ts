import { describe, expect, it } from "vitest";
import { filterLabel, levelLanes, filterOf, filterSquad, levelBoards } from "../src/lib/squadFilter";
import type { PlayerCardRow, SquadDoc, SquadMember } from "../src/types";

const m = (id: string, level: string | null, category: string, rating: number): SquadMember => ({
  id, name: id, state: null, age: 18, category, label: category, rating, provisional: false, rank: 1, form: null,
  last_competed: null, latest: null, others: [], level, bow: category.startsWith("C") ? "Compound" : "Recurve",
});
const card = (id: string, category: string, rating: number): PlayerCardRow => ({
  id, name: id, state: null, age: 18, vbf: true, photo: null, category, label: category, rating, overall: rating, tier: "gold",
  provisional: false, rank: 1, peak: null, consistency: null, form: null, best: null, arrow: null, win: null,
});
const ev = (id: string) => ({ id, name: id, rating: 80, band: "world8" as const, provisional: false, rank: 1, form: null, consistency: null, rise: null });

const doc: SquadDoc = {
  members: [m("S70", "Senior", "RM70", 90), m("J70", "Junior", "RM70", 80), m("J60", "Junior", "RW60", 70), m("SJ50", "Sub Junior", "CW50", 60), m("U", null, "RM70", 50)],
  events: [{ key: "RM70", label: "RM70", rows: [ev("S70"), ev("J70"), ev("U")] }, { key: "RW60", label: "RW60", rows: [ev("J60")] }, { key: "CW50", label: "CW50", rows: [ev("SJ50")] }],
  watch: { attention: [{ kind: "inactive", id: "S70", name: "S70", category: "RM70", label: null }, { kind: "inactive", id: "J60", name: "J60", category: null, label: null }],
    good: [{ kind: "pb", id: "J70", name: "J70", category: "RM70", label: null }], thresholds: { dip: -5, in_form: 5, inactive_days: 90, near: 3, pb_days: 60 } },
  latest: { competition: "X", competition_id: "n:1", day: "2026-12-01", rows: [
    { id: "J70", name: "J70", label: "", category: "RM70", score: 650, rounds: 1, rank: 1, finish: 1, medal: null },
    { id: "SJ50", name: "SJ50", label: "", category: "CW50", score: 690, rounds: 1, rank: 1, finish: 1, medal: null }] },
  lineup: {
    lanes: [{ key: "RM70", label: "RM70", distance: 70, ranked: [card("S70", "RM70", 90), card("J70", "RM70", 80), card("U", "RM70", 50)], team_ratings: [90, 85, 73.3, 73.3, 73.3, 73.3] },
      { key: "RW60", label: "RW60", distance: 60, ranked: [card("J60", "RW60", 70)], team_ratings: [70, 70, 70, 70, 70, 70] }],
    mains: [card("S70", "RM70", 90), card("J70", "RM70", 80), card("J60", "RW60", 70), card("U", "RM70", 50)],
    unrated: [], team_size: 3, max_team: 6, overall: [], on_line: [], members: 4,
  },
  no_results: [{ id: "N", name: "N" }], roster: 6,
};

describe("filtering the whole squad page", () => {
  it("reads the filter from the address, ignoring what it does not know", () => {
    expect(filterOf(new URLSearchParams("level=junior"))).toEqual({ mode: "level", level: "Junior", distance: null });
    expect(filterOf(new URLSearchParams("by=distance&dist=70"))).toEqual({ mode: "distance", level: null, distance: 70 });
    expect(filterOf(new URLSearchParams("level=x&dist=65"))).toEqual({ mode: "level", level: null, distance: null });
    expect(filterLabel({ mode: "distance", level: null, distance: 50 })).toBe("50 m");
  });

  it("is one mode at a time: a value of the other mode is ignored", () => {
    expect(filterOf(new URLSearchParams("level=junior&dist=70"))).toEqual({ mode: "level", level: "Junior", distance: null });
    expect(filterOf(new URLSearchParams("by=distance&level=junior&dist=60"))).toEqual({ mode: "distance", level: null, distance: 60 });
  });

  it("leaves the document alone with no filter", () => {
    expect(filterSquad(doc, { mode: "level", level: null, distance: null })).toBe(doc);
  });

  it("keeps only juniors in every section", () => {
    const d = filterSquad(doc, { mode: "level", level: "Junior", distance: null });
    expect(d.members.map((x) => x.id)).toEqual(["J70", "J60"]);
    expect(d.events!.map((e) => e.rows.map((r) => r.id))).toEqual([["J70"], ["J60"], []]);
    expect(d.watch!.attention.map((w) => w.id)).toEqual(["J60"]);
    expect(d.watch!.good.map((w) => w.id)).toEqual(["J70"]);
    expect(d.latest!.rows.map((r) => r.id)).toEqual(["J70"]);
    expect(d.lineup!.mains.map((c) => c.id)).toEqual(["J70", "J60"]);
    expect(d.no_results).toEqual([]);
  });

  it("keeps only 70 m events and recomputes the line-up's team and overall ratings", () => {
    const d = filterSquad(doc, { mode: "distance", level: null, distance: 70 });
    expect(d.events!.map((e) => e.key)).toEqual(["RM70"]);
    expect(d.watch!.attention.map((w) => w.id)).toEqual(["S70"]); // a row with no event is dropped under a distance filter
    expect(d.lineup!.lanes.map((l) => l.key)).toEqual(["RM70"]);
    expect(d.lineup!.lanes[0].team_ratings.slice(0, 3)).toEqual([90, 85, 73.3]);
    expect(d.lineup!.overall[1]).toBe(85);
    expect(d.lineup!.on_line[2]).toBe(3);
  });


  it("builds each level's boards by bow and gender from every event, best first, each row naming its event", () => {
    const rated = { ...doc, events: doc.events!.map((e) => ({ ...e, rows: e.rows.map((r, i) => ({ ...r, rating: 90 - i * 5 })) })) };
    const g = levelBoards(rated, { mode: "level", level: null, distance: null });
    expect(g.map((x) => x.level)).toEqual(["Senior", "Junior", "Sub Junior"]);
    expect(g[1].boards.map((b) => b.label)).toEqual(["Recurve Men", "Recurve Women"]);
    expect(g[1].boards[0].rows.map((r) => `${r.id}@${r.category}`)).toEqual(["J70@RM70"]);
    expect(g[2].boards.map((b) => b.label)).toEqual(["Compound Women"]);
    // J60 is a junior rated only at 60 m: listed once, unrated, as having no 70 m rating yet.
    expect(g[1].boards[1].rows.map((r) => [r.id, r.rating, r.event])).toEqual([["J60", null, "not rated at 70 m as a junior yet"]]);
    expect(levelBoards(rated, { mode: "level", level: "Junior", distance: null }).map((x) => x.level)).toEqual(["Junior"]);
  });

  it("rates each archer once, at their level's distance: juniors at 70 m even with a better 60 m rating", () => {
    const both = {
      ...doc,
      events: [
        { key: "RM70", label: "RM70", rows: [{ ...doc.events![0].rows[1], rating: 80 }] },
        { key: "RM60", label: "RM60", rows: [{ ...doc.events![0].rows[1], rating: 95 }] },
      ],
    };
    const board = levelBoards(both, { mode: "level", level: "Junior", distance: null })[0].boards[0];
    expect(board.rows.map((r) => `${r.id}@${r.category}:${r.rating}`)).toEqual(["J70@RM70:80"]);
    const sub = levelBoards({ ...both, members: both.members.map((m) => (m.id === "J70" ? { ...m, level: "Sub Junior" } : m)) },
      { mode: "level", level: "Sub Junior", distance: null })[0].boards[0];
    expect(sub.rows.map((r) => `${r.id}@${r.category}:${r.rating}`)).toEqual(["J70@RM60:95"]);
  });

  it("lays the range out as each level's four bow-and-gender lanes, columns lined up, ratings taken again", () => {
    const levels = new Map(doc.members.map((x) => [x.id, x.level ?? null]));
    const r = levelLanes(doc.lineup!, levels);
    expect(r.lanes.map((l) => l.label)).toEqual([
      "Recurve Men Senior", "Recurve Women Senior", "Compound Men Senior", "Compound Women Senior",
      "Recurve Men Junior", "Recurve Women Junior", "Compound Men Junior", "Compound Women Junior",
      "Recurve Men Sub Junior", "Recurve Women Sub Junior", "Compound Men Sub Junior", "Compound Women Sub Junior"]);
    expect(r.lanes.map((l) => l.ranked.map((c) => c.id).join(",")).filter(Boolean)).toEqual(["S70", "J70"]);
    expect(r.lanes[4].team_ratings[0]).toBe(80);
    expect(r.on_line[2]).toBe(2);
    // A junior rated only at 60 m is not shown with that rating: they are named as not yet rated at 70 m.
    expect(r.unrated).toContain("J60 (not rated at 70 m as a junior yet)");
    expect(r.mains.map((c) => c.id)).not.toContain("J60");
    expect(levelLanes(doc.lineup!, levels, "Junior").lanes.map((l) => l.level)).toEqual(["Junior", "Junior", "Junior", "Junior"]);
  });
});
