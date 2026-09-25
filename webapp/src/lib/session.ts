import { useEffect, useState } from "react";

/** `testing` means sign-in is switched off on this machine (AUTH_MODE=off under netlify dev). */
export type SessionState =
  | { status: "loading" }
  | { status: "in"; email: string | null; expiresAt: string | null; testing: boolean }
  | { status: "out" };

export function useSession(): SessionState {
  const [state, setState] = useState<SessionState>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetch("/api/auth/session", { credentials: "same-origin" })
      .then(async (res) => {
        if (!live) return;
        if (!res.ok) { setState({ status: "out" }); return; }
        const body = (await res.json()) as { email: string | null; expires_at: string | null; testing?: boolean };
        setState({ status: "in", email: body.email, expiresAt: body.expires_at, testing: body.testing === true });
      })
      .catch(() => { if (live) setState({ status: "out" }); });
    return () => { live = false; };
  }, []);
  return state;
}
