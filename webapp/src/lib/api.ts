import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

export class Unauthorised extends Error {}
export class NotFound extends Error {}

const cache = new Map<string, unknown>();

export async function fetchDoc<T>(kind: string, key: string, filter = "all"): Promise<T> {
  const id = `${kind}|${key}|${filter}`;
  if (cache.has(id)) return cache.get(id) as T;
  const res = await fetch(
    `/api/doc/${encodeURIComponent(kind)}/${encodeURIComponent(key)}?filter=${encodeURIComponent(filter)}`,
    { credentials: "same-origin" },
  );
  if (res.status === 401) throw new Unauthorised();
  if (res.status === 404) throw new NotFound();
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const doc = (await res.json()) as T;
  cache.set(id, doc);
  return doc;
}

export function signInPath(location: { pathname: string; search: string }): string {
  return `/signin?next=${encodeURIComponent(location.pathname + location.search)}`;
}

export interface DocState<T> { data?: T; error?: "not_found" | "failed"; loading: boolean }

/** Fetch a document once per visit; a 401 goes to sign-in and comes back here. */
export function useDoc<T>(kind: string, key: string | undefined, filter = "all"): DocState<T> {
  const navigate = useNavigate();
  const location = useLocation();
  const [state, setState] = useState<DocState<T>>({ loading: true });
  useEffect(() => {
    if (!key) return;
    let live = true;
    setState({ loading: true });
    fetchDoc<T>(kind, key, filter)
      .then((data) => { if (live) setState({ data, loading: false }); })
      .catch((error: unknown) => {
        if (!live) return;
        if (error instanceof Unauthorised) {
          navigate(signInPath(location), { replace: true });
          return;
        }
        setState({ error: error instanceof NotFound ? "not_found" : "failed", loading: false });
      });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, key, filter]);
  return state;
}

export async function postJson(path: string, body: unknown): Promise<{ status: number; body: Record<string, unknown> }> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify(body),
  });
  const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
  return { status: res.status, body: data };
}
