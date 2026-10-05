/**
 * The site's security headers, in the shape vercel.json wants.
 *
 * vercel.json is read by the platform before the build, so it is committed rather
 * than written by it -- and `tests/headers.test.ts` asserts the committed copy
 * still matches this file, so the two cannot drift apart unnoticed.
 */
export const CSP =
  "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
  "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'";

export function securityHeaders(): { key: string; value: string }[] {
  return [
    { key: "Content-Security-Policy", value: CSP },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
    { key: "X-Frame-Options", value: "DENY" },
    // The link is shared by hand, not published. Keep it out of search results.
    { key: "X-Robots-Tag", value: "noindex, nofollow" },
  ];
}
