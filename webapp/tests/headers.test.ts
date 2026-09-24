import { describe, expect, it } from "vitest";
import { CSP, headersFile } from "../scripts/headers";

describe("production headers", () => {
  it("carry the spec's content security policy exactly", () => {
    expect(CSP).toBe(
      "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
        "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'",
    );
  });

  it("apply to every path and forbid framing and sniffing", () => {
    const file = headersFile();
    expect(file.startsWith("/*\n")).toBe(true);
    expect(file).toContain(`  Content-Security-Policy: ${CSP}\n`);
    expect(file).toContain("  X-Frame-Options: DENY\n");
    expect(file).toContain("  X-Content-Type-Options: nosniff\n");
    expect(file).toContain("  Referrer-Policy: strict-origin-when-cross-origin\n");
  });
});
