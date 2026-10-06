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

  // There are no API entries here, so this cannot show that /api wins. It does, but by
  // Vercel's own ordering (the filesystem, including functions, is matched before
  // rewrites); nothing in this suite can observe that. What is asserted is that the
  // one rewrite is the catch-all to the single page.
  it("has exactly one rewrite, the catch-all to the single page", () => {
    expect(config.rewrites).toEqual([{ source: "/(.*)", destination: "/index.html" }]);
  });
});
