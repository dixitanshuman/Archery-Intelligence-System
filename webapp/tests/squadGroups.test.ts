import { describe, expect, it } from "vitest";
import { distanceOf, groupMembers, groupingOf } from "../src/lib/squadGroups";
import type { SquadMember } from "../src/types";

const m = (id: string, over: Partial<SquadMember>): SquadMember => ({
  id, name: id, state: "Delhi", age: 20, category: "RM70", label: "Recurve Men · 70 m", rating: 70, provisional: false,
  rank: 1, form: null, last_competed: null, latest: null, others: [], level: "Senior", bow: "Recurve", ...over,
});

describe("grouping the squad members", () => {
  const members = [
    m("A", { level: "Junior" }), m("B", { level: "Senior", category: "CW50", label: "Compound Women · 50 m", bow: "Compound", state: "Punjab" }),
    m("C", { level: "Sub Junior" }), m("D", { level: null, state: null }), m("E", { level: "Senior" }),
  ];

  it("defaults to level, for anything it does not know", () => {
    expect(groupingOf(null)).toBe("level");
    expect(groupingOf("nonsense")).toBe("level");
    expect(groupingOf("state")).toBe("state");
    expect(groupingOf(null, "distance")).toBe("distance");
  });

  it("orders levels Senior, Junior, Sub Junior and keeps each group's own order", () => {
    const g = groupMembers(members, "level");
    expect(g.map((x) => x.name)).toEqual(["Senior", "Junior", "Sub Junior", "Level not on record"]);
    expect(g[0].members.map((x) => x.id)).toEqual(["B", "E"]);
  });

  it("puts recurve 70 m before compound by category, and states alphabetically", () => {
    expect(groupMembers(members, "category").map((x) => x.name)).toEqual(["Recurve Men · 70 m", "Compound Women · 50 m"]);
    expect(groupMembers(members, "state").map((x) => x.name)).toEqual(["Delhi", "Punjab", "State not on record"]);
  });

  it("groups by distance, longest first, whatever the bow or gender", () => {
    const more = [...members, m("F", { category: "RW60", label: "Recurve Women · 60 m" }), m("G", { category: "RW70", label: "Recurve Women · 70 m" })];
    const g = groupMembers(more, "distance");
    expect(g.map((x) => x.name)).toEqual(["70 m", "60 m", "50 m"]);
    expect(g[0].members.map((x) => x.id)).toEqual(["A", "C", "D", "E", "G"]);
    expect(groupingOf("distance")).toBe("distance");
  });

  it("reads the distance off the category key", () => {
    expect(distanceOf("RM70")).toBe(70);
    expect(distanceOf("CW50")).toBe(50);
    expect(distanceOf("XX")).toBeNull();
  });

  it("leaves one unnamed group with no grouping", () => {
    expect(groupMembers(members, "none")).toEqual([{ name: null, members }]);
  });
});
