import { describe, expect, it } from "vitest";
import { MAX_PASSWORD_LENGTH, hashPassword, samePassword } from "../server/password";

describe("hashPassword", () => {
  it("is salt:key, both hex", () => {
    const stored = hashPassword("correct horse battery staple");
    expect(stored).toMatch(/^[0-9a-f]{32}:[0-9a-f]{64}$/);
  });

  it("gives a different hash each time, because the salt is fresh", () => {
    expect(hashPassword("same")).not.toBe(hashPassword("same"));
  });

  it("is reproducible when the salt is given", () => {
    expect(hashPassword("same", "a".repeat(32))).toBe(hashPassword("same", "a".repeat(32)));
  });
});

describe("samePassword", () => {
  const stored = hashPassword("correct horse battery staple");

  it("accepts the right password", () => {
    expect(samePassword(stored, "correct horse battery staple")).toBe(true);
  });

  it("refuses a wrong one", () => {
    expect(samePassword(stored, "Correct horse battery staple")).toBe(false);
    expect(samePassword(stored, "")).toBe(false);
  });

  it("refuses rather than throws when the stored value is malformed", () => {
    expect(samePassword("", "x")).toBe(false);
    expect(samePassword("nosalt", "x")).toBe(false);
    expect(samePassword("aa:", "x")).toBe(false);
    expect(samePassword("aa:zzzz", "x")).toBe(false);
  });

  it("refuses an absurdly long password instead of grinding scrypt over it", () => {
    expect(samePassword(stored, "x".repeat(MAX_PASSWORD_LENGTH + 1))).toBe(false);
  });
});
