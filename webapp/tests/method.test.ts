import { describe, expect, it } from "vitest";
import { METHOD_GROUPS, methodHref, methodTitle } from "../src/lib/method";

describe("How we measure sections", () => {
  const ids = METHOD_GROUPS.flatMap((g) => g.sections.map((s) => s.id));

  it("gives every section a unique id that is safe in a URL fragment", () => {
    expect(new Set(ids).size).toBe(ids.length);
    for (const id of ids) expect(id).toMatch(/^[a-z0-9-]+$/);
  });

  it("links an (i) straight to its section and names it", () => {
    expect(methodHref("gap-to-leader")).toBe("/method#gap-to-leader");
    expect(methodTitle("gap-to-leader")).toBe("Gap to the leader");
  });
});
