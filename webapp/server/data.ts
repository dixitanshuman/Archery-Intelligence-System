import { createHash } from "node:crypto";
import { readSession } from "./cookie.js";
import { FILTERS } from "./filters.js";
import { jsonResponse } from "./http.js";
import type { DocHit, DocStore } from "./store.js";

export const KINDS = ["archer", "leaderboard", "analytics", "competition", "world_event", "state", "talent", "page"] as const;
const KIND_SET = new Set<string>(KINDS);
const FILTER_SET = new Set<string>(FILTERS);
const PATH = /^\/api\/doc\/([^/]+)\/([^/]+)\/?$/;

/** `signInOff` is set only by AUTH_MODE=off under netlify dev (see testing.ts). */
export interface DataDeps { store: DocStore; sessionSecret: string; now: () => Date; signInOff?: boolean }

export async function getDocument(deps: DataDeps, req: Request): Promise<Response> {
  const url = new URL(req.url);
  const match = PATH.exec(url.pathname);
  if (!match) return jsonResponse(404, { error: "not_found" });
  let kind: string;
  let key: string;
  try {
    kind = decodeURIComponent(match[1]);
    key = decodeURIComponent(match[2]);
  } catch {
    return jsonResponse(400, { error: "bad_request" });
  }
  const filter = url.searchParams.get("filter") ?? "all";
  if (!KIND_SET.has(kind) || !FILTER_SET.has(filter) || key.length === 0 || key.length > 120) {
    return jsonResponse(400, { error: "bad_request" });
  }
  let hit: DocHit | null;
  if (deps.signInOff) {
    hit = await deps.store.fetchOpen(kind, key, filter);
  } else {
    const now = deps.now();
    const token = readSession(deps.sessionSecret, req.headers.get("cookie"), Math.floor(now.getTime() / 1000));
    if (!token) return jsonResponse(401, { error: "signin" });
    const result = await deps.store.fetch(token.sessionId, kind, key, filter);
    if (!result.ok) return jsonResponse(401, { error: "signin" });
    hit = result.hit;
  }
  if (!hit) return jsonResponse(404, { error: "not_found" });

  // The publish number and a fingerprint of the content: a document corrected in place within one publish
  // gets a new tag, so browsers holding the old copy fetch the new one instead of being told it is unchanged.
  const etag = `"${hit.run}-${createHash("sha256").update(hit.doc).digest("base64url").slice(0, 16)}"`;
  const headers = { etag, "cache-control": "private, max-age=300" };
  if (req.headers.get("if-none-match") === etag) return new Response(null, { status: 304, headers });
  return new Response(hit.doc, { status: 200, headers: { ...headers, "content-type": "application/json; charset=utf-8" } });
}
