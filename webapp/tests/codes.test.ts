import { describe, expect, it } from "vitest";
import { hashCode, looksLikeCode, newCode, sameHash } from "../netlify/lib/codes";

describe("codes", () => {
  it("are always six digits", () => {
    for (let i = 0; i < 500; i++) expect(newCode()).toMatch(/^\d{6}$/);
  });
  it("hash differently per address and per secret", () => {
    const a = hashCode("s1", "a@vijayibharat.org", "123456");
    expect(a).toBe(hashCode("s1", "a@vijayibharat.org", "123456"));
    expect(a).not.toBe(hashCode("s1", "b@vijayibharat.org", "123456"));
    expect(a).not.toBe(hashCode("s2", "a@vijayibharat.org", "123456"));
    expect(a).toMatch(/^[0-9a-f]{64}$/);
  });
  it("compare in constant time, and never match different lengths", () => {
    const h = hashCode("s", "a@vijayibharat.org", "000111");
    expect(sameHash(h, h)).toBe(true);
    expect(sameHash(h, hashCode("s", "a@vijayibharat.org", "000112"))).toBe(false);
    expect(sameHash(h, "abcd")).toBe(false);
  });
  it("recognise a code's shape", () => {
    expect(looksLikeCode("012345")).toBe(true);
    expect(looksLikeCode("12345")).toBe(false);
    expect(looksLikeCode("12a456")).toBe(false);
    expect(looksLikeCode(123456)).toBe(false);
  });
});
