import { describe, expect, it } from "vitest";
import { authMode } from "../server/mode";

describe("authMode", () => {
  it("is email when nothing is set, so a missing variable never means open", () => {
    expect(authMode({})).toBe("email");
  });

  it("reads password", () => {
    expect(authMode({ AUTH_MODE: "password" })).toBe("password");
  });

  it("ignores case and surrounding space", () => {
    expect(authMode({ AUTH_MODE: " Password " })).toBe("password");
  });

  it("refuses a value it does not know, rather than guessing", () => {
    expect(() => authMode({ AUTH_MODE: "open" })).toThrow(/AUTH_MODE/);
  });

  it("reports off only where off is allowed", () => {
    expect(authMode({ AUTH_MODE: "off", VERCEL_ENV: "development" })).toBe("off");
    expect(() => authMode({ AUTH_MODE: "off" })).toThrow(/vercel dev/);
  });
});
