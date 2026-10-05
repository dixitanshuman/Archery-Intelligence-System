/**
 * Sign-in switched off while the operator tests the pages locally (2026-09-25).
 *
 * AUTH_MODE=off in webapp/.env lets every page load without a password or a
 * session. Like console mail, it works only under `vercel dev`: anywhere else it
 * throws, so a misconfigured deploy fails every request loudly instead of serving
 * the archive to anyone. Sign-in comes back by deleting the line.
 */
export function signInOff(env: Record<string, string | undefined> = process.env): boolean {
  // Normalised exactly as authMode() does, so the two routes cannot disagree.
  if ((env.AUTH_MODE ?? "").trim().toLowerCase() !== "off") return false;
  if (env.VERCEL_ENV !== "development") {
    throw new Error("AUTH_MODE=off works only under vercel dev.");
  }
  return true;
}
