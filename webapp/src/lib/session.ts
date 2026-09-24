import { useEffect, useState } from "react";

export type SessionState =
  | { status: "loading" }
  | { status: "in"; email: string; expiresAt: string }
  | { status: "out" };

export function useSession(): SessionState {
  const [state, setState] = useState<SessionState>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetch("/api/auth/session", { credentials: "same-origin" })
      .then(async (res) => {
        if (!live) return;
        if (!res.ok) { setState({ status: "out" }); return; }
        const body = (await res.json()) as { email: string; expires_at: string };
        setState({ status: "in", email: body.email, expiresAt: body.expires_at });
      })
      .catch(() => { if (live) setState({ status: "out" }); });
    return () => { live = false; };
  }, []);
  return state;
}
