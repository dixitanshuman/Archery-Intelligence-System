import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { CSP, securityHeaders } from "../scripts/headers";

describe("production headers", () => {
  it("carry the spec's content security policy exactly", () => {
    expect(CSP).toBe(
      "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
        "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'",
    );
  });
});

describe("vercel.json", () => {
  const config = JSON.parse(readFileSync(new URL("../vercel.json", import.meta.url), "utf-8"));
  const applied: { key: string; value: string }[] = config.headers[0].headers;

  it("carries exactly the headers scripts/headers.ts defines, so the two cannot drift", () => {
    expect(applied).toEqual(securityHeaders());
  });

  // Literal pins. The drift test above compares the file with its own source, so on
  // its own it would stay green if a header were deleted from securityHeaders().
  it("applies to every path", () => {
    expect(config.headers).toHaveLength(1);
    expect(config.headers[0].source).toBe("/(.*)");
  });

  it("pins each header to its literal value", () => {
    const value = (key: string) => applied.find((h) => h.key === key)?.value;
    expect(value("X-Content-Type-Options")).toBe("nosniff");
    expect(value("Referrer-Policy")).toBe("strict-origin-when-cross-origin");
    expect(value("X-Frame-Options")).toBe("DENY");
    expect(value("Permissions-Policy")).toBe("camera=(), microphone=(), geolocation=(), payment=()");
  });

  it("carries the CSP itself", () => {
    expect(applied.find((h) => h.key === "Content-Security-Policy")?.value).toBe(CSP);
  });

  it("tells crawlers to stay out, because the link is shared, not published", () => {
    expect(applied.find((h) => h.key === "X-Robots-Tag")?.value).toBe("noindex, nofollow");
  });

  it("runs the functions in one region, next to the database", () => {
    expect(config.regions).toHaveLength(1);
    expect(["sin1", "iad1"]).toContain(config.regions[0]);
  });

  // The first deploy disproved the assumption this comment used to record. Both
  // functions were built and listed, and `/api/auth/session` still returned
  // index.html with a 200: on Vercel the rewrite beat the function, so the handlers
  // were never reached. The source therefore excludes /api/ explicitly rather than
  // trusting any ordering between rewrites and the filesystem.
  it("has exactly one rewrite, the catch-all to the single page", () => {
    expect(config.rewrites).toEqual([{ source: "/((?!api/).*)", destination: "/index.html" }]);
  });

  it("does not rewrite the API, so the functions are reached", () => {
    const source = config.rewrites[0].source as string;
    const matches = (path: string) => new RegExp(`^${source}$`).test(path);
    expect(matches("/api/auth/session")).toBe(false);
    expect(matches("/api/auth/password")).toBe(false);
    expect(matches("/api/doc/page/home")).toBe(false);
  });

  it("still rewrites every page route to the single page", () => {
    const source = config.rewrites[0].source as string;
    const matches = (path: string) => new RegExp(`^${source}$`).test(path);
    for (const path of ["/", "/signin", "/archer/AAI-1615", "/leaderboards", "/apiary"]) {
      expect(matches(path), path).toBe(true);
    }
  });
});
