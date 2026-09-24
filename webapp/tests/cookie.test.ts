import { describe, expect, it } from "vitest";
import { SESSION_SECONDS, cookieValue, readSession, setCookieHeader, signSession } from "../netlify/lib/cookie";

const ID = "3f2b8c1e-9a4d-4c2b-8f1e-2d3c4b5a6e7f";
const NOW = 1_790_000_000;

describe("session cookie", () => {
  it("round-trips", () => {
    const value = signSession("secret", ID, NOW + 100);
    expect(readSession("secret", `vbf_session=${value}`, NOW)).toEqual({ sessionId: ID, expiresUnix: NOW + 100 });
  });
  it("refuses a tampered signature, a moved expiry, a wrong secret and an expired one", () => {
    const value = signSession("secret", ID, NOW + 100);
    const [id, exp, sig] = value.split(".");
    const flipped = sig.slice(0, -1) + (sig.endsWith("A") ? "B" : "A");
    expect(readSession("secret", `vbf_session=${id}.${exp}.${flipped}`, NOW)).toBeNull();
    expect(readSession("secret", `vbf_session=${id}.${NOW + 999999}.${sig}`, NOW)).toBeNull();
    expect(readSession("other", `vbf_session=${value}`, NOW)).toBeNull();
    expect(readSession("secret", `vbf_session=${value}`, NOW + 100)).toBeNull();
  });
  it("refuses malformed values and a missing cookie", () => {
    expect(readSession("secret", null, NOW)).toBeNull();
    expect(readSession("secret", "vbf_session=nonsense", NOW)).toBeNull();
    expect(readSession("secret", "vbf_session=not-a-uuid.123.abc", NOW)).toBeNull();
  });
  it("finds its cookie among others", () => {
    expect(cookieValue("a=1; vbf_session=xyz; b=2", "vbf_session")).toBe("xyz");
    expect(cookieValue("a=1", "vbf_session")).toBeNull();
  });
  it("sets a 30-day, HttpOnly, Secure, SameSite=Lax cookie", () => {
    expect(SESSION_SECONDS).toBe(2592000);
    expect(setCookieHeader("v", SESSION_SECONDS)).toBe(
      "vbf_session=v; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000",
    );
  });
});
