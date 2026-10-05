import { useEffect, useState } from "react";

export type AuthMode = "password" | "email" | "off";

/** The mode the function published. Anything unrecognised means email, never open. */
export function readMode(body: unknown): AuthMode {
  const mode = (body as { mode?: unknown } | null)?.mode;
  return mode === "password" || mode === "off" ? mode : "email";
}

/**
 * `testing` means sign-in is switched off on this machine (AUTH_MODE=off under netlify dev).
 * `mode` rides on both signed-in and signed-out states: the sign-in page needs it while signed out.
 * The loading state has no mode yet, so a page must wait for it before choosing a form.
 */
export type SessionState =
  | { status: "loading" }
  | { status: "in"; email: string | null; expiresAt: string | null; testing: boolean; mode: AuthMode }
  | { status: "out"; mode: AuthMode };

export function useSession(): SessionState {
  const [state, setState] = useState<SessionState>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetch("/api/auth/session", { credentials: "same-origin" })
      .then(async (res) => {
        if (!live) return;
        const body = (await res.json().catch(() => null)) as
          { email: string | null; expires_at: string | null; testing?: boolean; mode?: string } | null;
        const mode = readMode(body);
        if (!res.ok || !body) { setState({ status: "out", mode }); return; }
        setState({ status: "in", email: body.email, expiresAt: body.expires_at, testing: body.testing === true, mode });
      })
      .catch(() => { if (live) setState({ status: "out", mode: "email" }); });
    return () => { live = false; };
  }, []);
  return state;
}
