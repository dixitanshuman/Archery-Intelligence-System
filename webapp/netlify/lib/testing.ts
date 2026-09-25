/**
 * Sign-in switched off while the operator tests the pages locally (2026-09-25).
 *
 * AUTH_MODE=off in webapp/.env lets every page load without a code or a session.
 * Like console mail, it works only under netlify dev: anywhere else it throws, so a
 * misconfigured deploy fails every request loudly instead of serving the archive to
 * anyone. Sign-in comes back by deleting the line; nothing else changes.
 */
export function signInOff(env: Record<string, string | undefined> = process.env): boolean {
  if (env.AUTH_MODE !== "off") return false;
  if (env.NETLIFY_DEV !== "true" && env.CONTEXT !== "dev") {
    throw new Error("AUTH_MODE=off works only under netlify dev.");
  }
  return true;
}
