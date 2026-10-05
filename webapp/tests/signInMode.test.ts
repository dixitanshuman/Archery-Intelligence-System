import { describe, expect, it, vi } from "vitest";
import { readMode } from "../src/lib/session";

describe("readMode", () => {
  it("reads the mode the function published", () => {
    expect(readMode({ mode: "password" })).toBe("password");
  });

  it("falls back to email when the field is missing or unknown, never to open", () => {
    expect(readMode({})).toBe("email");
    expect(readMode({ mode: "open" })).toBe("email");
    expect(readMode(null)).toBe("email");
  });

  it("passes off through, since only local development can report it", () => {
    expect(readMode({ mode: "off" })).toBe("off");
  });
});
