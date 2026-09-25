import { describe, expect, it } from "vitest";
import { signInOff } from "../netlify/lib/testing";

describe("signInOff", () => {
  it("keeps sign-in on unless AUTH_MODE is exactly off", () => {
    expect(signInOff({})).toBe(false);
    expect(signInOff({ AUTH_MODE: "on", NETLIFY_DEV: "true" })).toBe(false);
    expect(signInOff({ AUTH_MODE: "OFF", NETLIFY_DEV: "true" })).toBe(false);
  });
  it("switches sign-in off only under netlify dev, and refuses anywhere else", () => {
    expect(signInOff({ AUTH_MODE: "off", NETLIFY_DEV: "true" })).toBe(true);
    expect(() => signInOff({ AUTH_MODE: "off" })).toThrow(/netlify dev/);
    expect(() => signInOff({ AUTH_MODE: "off", CONTEXT: "production" })).toThrow(/netlify dev/);
  });
});
