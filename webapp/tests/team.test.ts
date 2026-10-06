import { describe, expect, it } from "vitest";
import { TEAM, slug } from "../src/data/team";
import { avatarFor } from "../src/components/RoleAvatar";

describe("the team page's data", () => {
  it("names each portrait file from the person's name", () => {
    expect(slug("Jong Woo Park")).toBe("jong-woo-park");
    expect(slug("  Pranjal Joshi ")).toBe("pranjal-joshi");
  });

  it("draws an avatar from the designation, the specific role before the general", () => {
    expect(avatarFor("High Performance Director")).toBe("director");
    expect(avatarFor("Performance Manager")).toBe("performance");
    expect(avatarFor("Sports Manager")).toBe("manager");
    expect(avatarFor("Sports Integrative Medicine")).toBe("medicine");
    expect(avatarFor("Sports Masseur")).toBe("massage");
    expect(avatarFor("Groundskeeper")).toBe("target");
  });

  it("gives every current designation its own scene", () => {
    for (const p of TEAM.flatMap((t) => t.people)) expect(avatarFor(p.role)).not.toBe("target");
  });

  it("marks exactly one person as the site's builder", () => {
    expect(TEAM.flatMap((t) => t.people).filter((p) => p.builder).map((p) => p.name)).toEqual(["Anshuman Dixit"]);
  });

  it("gives no two different people the same portrait file", () => {
    const people = TEAM.flatMap((t) => t.people);
    const byFile = new Map<string, Set<string>>();
    for (const p of people) byFile.set(slug(p.name), (byFile.get(slug(p.name)) ?? new Set()).add(p.name));
    for (const names of byFile.values()) expect(names.size).toBe(1);
  });
});
