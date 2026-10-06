import { signInOff } from "./testing.js";

/** How someone proves they may read the archive. */
export type AuthMode = "password" | "email" | "off";

/**
 * The mode this deployment runs in. Absent means `email` -- the strictest of the
 * three -- so a variable that failed to reach the platform can never open the site.
 * `off` is delegated to `signInOff`, which throws outside development.
 */
export function authMode(env: Record<string, string | undefined> = process.env): AuthMode {
  const raw = (env.AUTH_MODE ?? "email").trim().toLowerCase();
  if (raw === "off") {
    signInOff({ ...env, AUTH_MODE: "off" });
    return "off";
  }
  if (raw === "password" || raw === "email") return raw;
  throw new Error(`AUTH_MODE must be password, email or off, not ${JSON.stringify(raw)}.`);
}
