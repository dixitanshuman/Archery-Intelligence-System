import { describe, expect, it } from "vitest";
import { normaliseAddress } from "../netlify/lib/address";

describe("normaliseAddress", () => {
  it("accepts a VBF address, trimmed and lowercased", () => {
    expect(normaliseAddress("  Name.Surname@VijayiBharat.org ")).toEqual({ ok: true, email: "name.surname@vijayibharat.org" });
  });
  it("accepts plus-addressing, the same mailbox", () => {
    expect(normaliseAddress("name+site@vijayibharat.org")).toEqual({ ok: true, email: "name+site@vijayibharat.org" });
  });
  it.each([
    ["x@vijayibharat.org.evil.com"],
    ["x@notvijayibharat.org"],
    ["x@gmail.com"],
    ["x@sub.vijayibharat.org"],
  ])("refuses another domain: %s", (input) => {
    expect(normaliseAddress(input)).toEqual({ ok: false, reason: "domain" });
  });
  it.each([["a@b@vijayibharat.org"], ["@vijayibharat.org"], ["x y@vijayibharat.org"], ["plainaddress"]])(
    "refuses a malformed address: %s",
    (input) => {
      expect(normaliseAddress(input)).toEqual({ ok: false, reason: "format" });
    },
  );
  it("treats nothing as empty", () => {
    expect(normaliseAddress("   ")).toEqual({ ok: false, reason: "empty" });
    expect(normaliseAddress(undefined)).toEqual({ ok: false, reason: "empty" });
    expect(normaliseAddress(42)).toEqual({ ok: false, reason: "empty" });
  });
});
