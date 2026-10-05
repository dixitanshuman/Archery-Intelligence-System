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

  it("sends every non-file route to the single page, after the API", () => {
    expect(config.rewrites.at(-1)).toEqual({ source: "/(.*)", destination: "/index.html" });
  });
});
