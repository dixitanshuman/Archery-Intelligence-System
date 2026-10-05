import { describe, expect, it } from "vitest";
import { signInOff } from "../server/testing";

describe("signInOff", () => {
  it("keeps sign-in on unless AUTH_MODE is off", () => {
    expect(signInOff({})).toBe(false);
    expect(signInOff({ AUTH_MODE: "on", VERCEL_ENV: "development" })).toBe(false);
  });
  it("switches sign-in off only under vercel dev, and refuses anywhere else", () => {
    expect(signInOff({ AUTH_MODE: "off", VERCEL_ENV: "development" })).toBe(true);
    expect(() => signInOff({ AUTH_MODE: "off" })).toThrow(/vercel dev/);
    expect(() => signInOff({ AUTH_MODE: "off", VERCEL_ENV: "production" })).toThrow(/vercel dev/);
  });
  it("reads AUTH_MODE as authMode does: trimmed and case-insensitive", () => {
    expect(() => signInOff({ AUTH_MODE: " OFF ", VERCEL_ENV: "production" })).toThrow(/vercel dev/);
    expect(signInOff({ AUTH_MODE: " OFF ", VERCEL_ENV: "development" })).toBe(true);
  });
});
