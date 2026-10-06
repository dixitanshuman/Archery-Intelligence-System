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

  it("accepts a hash of exactly the full size", () => {
    const [, key] = stored.split(":");
    expect(key).toHaveLength(64);
    expect(samePassword(stored, "correct horse battery staple")).toBe(true);
  });

  // scrypt's output of length n is a prefix of its output of length 32, so a
  // truncated key verified by its own length still accepts the real password, and
  // lets through about 1 arbitrary password in 256 per missing byte.
  it("refuses a key truncated by one byte, even with the right password", () => {
    const [salt, key] = stored.split(":");
    expect(samePassword(`${salt}:${key.slice(0, -2)}`, "correct horse battery staple")).toBe(false);
  });

  it("refuses a key cut down to a single byte, which would pass 1 in 256 guesses", () => {
    const [salt, key] = stored.split(":");
    const truncated = `${salt}:${key.slice(0, 2)}`;
    expect(samePassword(truncated, "correct horse battery staple")).toBe(false);
    let accepted = 0;
    for (let i = 0; i < 400; i += 1) if (samePassword(truncated, `guess-${i}`)) accepted += 1;
    expect(accepted).toBe(0);
  });

  it("refuses a key longer than the full size", () => {
    const [salt, key] = stored.split(":");
    expect(samePassword(`${salt}:${key}00`, "correct horse battery staple")).toBe(false);
  });

  it("refuses an absurdly long password instead of grinding scrypt over it", () => {
    expect(samePassword(stored, "x".repeat(MAX_PASSWORD_LENGTH + 1))).toBe(false);
  });
});
