import { describe, expect, it } from "vitest";
import { CREATORS, TEAM, initials, slug } from "../src/data/team";

describe("the team page's data", () => {
  it("names each portrait file from the person's name", () => {
    expect(slug("Jong Woo Park")).toBe("jong-woo-park");
    expect(slug("  Pranjal Joshi ")).toBe("pranjal-joshi");
  });

  it("shows first and last initials until a portrait is in place", () => {
    expect(initials("Jong Woo Park")).toBe("JP");
    expect(initials("Ishan")).toBe("I");
  });

  it("gives no two different people the same portrait file", () => {
    const people = [...CREATORS, ...TEAM.flatMap((t) => t.people)];
    const byFile = new Map<string, Set<string>>();
    for (const p of people) byFile.set(slug(p.name), (byFile.get(slug(p.name)) ?? new Set()).add(p.name));
    for (const names of byFile.values()) expect(names.size).toBe(1);
  });
});
