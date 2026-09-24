/**
 * Production-only security headers, written to dist/_headers after the build.
 * Kept out of netlify.toml so `netlify dev` never applies the CSP to Vite's
 * development server, whose hot-reload preamble is an inline script.
 */
export const CSP =
  "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
  "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'";

export function headersFile(): string {
  return [
    "/*",
    `  Content-Security-Policy: ${CSP}`,
    "  X-Content-Type-Options: nosniff",
    "  Referrer-Policy: strict-origin-when-cross-origin",
    "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()",
    "  X-Frame-Options: DENY",
    "",
  ].join("\n");
}
