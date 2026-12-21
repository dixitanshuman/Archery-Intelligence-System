import { describe, expect, it } from "vitest";
import { signSession } from "../server/cookie";
import { getDocument } from "../server/data";
import { isConnectionError } from "../server/db";
import { FakeDocStore } from "./fake-store";

const LIVE = "00000000-0000-4000-8000-000000000001";
const DEAD = "00000000-0000-4000-8000-000000000002";
const NOW = new Date("2026-09-23T10:00:00Z");
const exp = Math.floor(NOW.getTime() / 1000) + 3600;
const cookie = (id: string) => `vbf_session=${signSession("s", id, exp)}`;
const store = new FakeDocStore(new Set([LIVE]), new Map([
  ["archer|AAI-2416|all", { doc: '{"aai_id":"AAI-2416"}', run: 7 }],
  ["analytics|age_score:RM70|nrt", { doc: '{"points":[]}', run: 7 }],
]));
const deps = { store, sessionSecret: "s", now: () => NOW };
const get = (path: string, headers: Record<string, string> = {}) =>
  getDocument(deps, new Request(`http://localhost${path}`, { headers }));

describe("GET /api/doc", () => {
  it("returns the document with its ETag and a private five-minute cache", async () => {
    const res = await get("/api/doc/archer/AAI-2416", { cookie: cookie(LIVE) });
    expect(res.status).toBe(200);
    expect(await res.text()).toBe('{"aai_id":"AAI-2416"}');
    expect(res.headers.get("etag")).toMatch(/^"7-[\w-]{16}"$/);
    expect(res.headers.get("cache-control")).toBe("private, max-age=300");
  });
  it("answers 304 when the document has not changed", async () => {
    const etag = (await get("/api/doc/archer/AAI-2416", { cookie: cookie(LIVE) })).headers.get("etag")!;
    const res = await get("/api/doc/archer/AAI-2416", { cookie: cookie(LIVE), "if-none-match": etag });
    expect(res.status).toBe(304);
  });
  it("changes the ETag when a document is corrected within the same publish", async () => {
    const before = (await get("/api/doc/archer/AAI-2416", { cookie: cookie(LIVE) })).headers.get("etag")!;
    const patched = new FakeDocStore(new Set([LIVE]), new Map([["archer|AAI-2416|all", { doc: '{"aai_id":"AAI-2416","level":"Junior"}', run: 7 }]]));
    const res = await getDocument({ ...deps, store: patched },
      new Request("http://localhost/api/doc/archer/AAI-2416", { headers: { cookie: cookie(LIVE), "if-none-match": before } }));
    expect(res.status).toBe(200);
    expect(res.headers.get("etag")).not.toBe(before);
  });
  it("decodes keys and takes the filter from the query", async () => {
    const res = await get("/api/doc/analytics/age_score%3ARM70?filter=nrt", { cookie: cookie(LIVE) });
    expect(res.status).toBe(200);
  });
  it("is 401 without a cookie or with a revoked session", async () => {
    expect((await get("/api/doc/archer/AAI-2416")).status).toBe(401);
    expect((await get("/api/doc/archer/AAI-2416", { cookie: cookie(DEAD) })).status).toBe(401);
  });
  it("is 404 for a document that does not exist", async () => {
    expect((await get("/api/doc/archer/AAI-0000", { cookie: cookie(LIVE) })).status).toBe(404);
  });
  it("serves without a session only when sign-in is switched off for local testing", async () => {
    const open = (path: string) => getDocument({ ...deps, signInOff: true }, new Request(`http://localhost${path}`));
    const res = await open("/api/doc/archer/AAI-2416");
    expect(res.status).toBe(200);
    expect(await res.text()).toBe('{"aai_id":"AAI-2416"}');
    expect((await open("/api/doc/archer/AAI-0000")).status).toBe(404);
    expect((await open("/api/doc/secrets/x")).status).toBe(400);
  });
  it("is 400 for an unknown kind or filter", async () => {
    expect((await get("/api/doc/secrets/x", { cookie: cookie(LIVE) })).status).toBe(400);
    expect((await get("/api/doc/archer/AAI-2416?filter=everything", { cookie: cookie(LIVE) })).status).toBe(400);
  });
});

describe("isConnectionError", () => {
  it("recognises a dropped or refused connection, and nothing else", () => {
    expect(isConnectionError(Object.assign(new Error("x"), { code: "ECONNRESET" }))).toBe(true);
    expect(isConnectionError(new Error("Connection terminated unexpectedly"))).toBe(true);
    expect(isConnectionError(Object.assign(new Error("x"), { code: "42P01" }))).toBe(false);
  });
});
