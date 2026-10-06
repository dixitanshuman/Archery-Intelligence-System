import { EventEmitter } from "node:events";
import type { IncomingMessage, ServerResponse } from "node:http";
import { describe, expect, it } from "vitest";
import { acceptsEither, isServerResponse, toWebRequest } from "../server/node-web";

/** Enough of ServerResponse for the adapter, recording what it was told. */
class FakeResponse extends EventEmitter {
  statusCode = 200;
  headers: Record<string, string | string[]> = {};
  body = "";
  setHeader(name: string, value: string | string[]) { this.headers[name.toLowerCase()] = value; }
  end(chunk?: Buffer | string) { this.body = chunk ? chunk.toString() : ""; }
}

function fakeRequest(init: { method?: string; url?: string; headers?: Record<string, string>; body?: string }) {
  const req = new EventEmitter() as unknown as IncomingMessage & EventEmitter;
  req.method = init.method ?? "GET";
  req.url = init.url ?? "/";
  req.headers = { host: "example.test", ...(init.headers ?? {}) };
  if (init.body !== undefined) {
    queueMicrotask(() => { req.emit("data", Buffer.from(init.body!)); req.emit("end"); });
  }
  return req;
}

const ok: (request: Request) => Promise<Response> = async (request) =>
  new Response(JSON.stringify({ url: request.url, method: request.method, body: await request.text() }), {
    status: 201,
    headers: { "content-type": "application/json", "set-cookie": "a=1; Path=/" },
  });

describe("isServerResponse", () => {
  it("recognises a response, and nothing else", () => {
    expect(isServerResponse(new FakeResponse())).toBe(true);
    expect(isServerResponse(undefined)).toBe(false);
    expect(isServerResponse(null)).toBe(false);
    expect(isServerResponse({})).toBe(false);
    expect(isServerResponse(new Request("https://example.test/"))).toBe(false);
  });
});

describe("toWebRequest", () => {
  it("builds an absolute URL, because req.url is path-only and new URL would throw", () => {
    const request = toWebRequest(fakeRequest({ url: "/api/doc/page/home?filter=all" }), undefined);
    expect(request.url).toBe("https://example.test/api/doc/page/home?filter=all");
    expect(new URL(request.url).pathname).toBe("/api/doc/page/home");
  });

  it("honours x-forwarded-proto", () => {
    const request = toWebRequest(fakeRequest({ headers: { "x-forwarded-proto": "http" } }), undefined);
    expect(request.url.startsWith("http://")).toBe(true);
  });

  it("carries the headers over", () => {
    const request = toWebRequest(fakeRequest({ headers: { cookie: "vbf_session=x", "x-forwarded-for": "203.0.113.5" } }), undefined);
    expect(request.headers.get("cookie")).toBe("vbf_session=x");
    expect(request.headers.get("x-forwarded-for")).toBe("203.0.113.5");
  });
});

describe("acceptsEither", () => {
  it("returns a Response when called the Web way", async () => {
    const result = await acceptsEither(ok)(new Request("https://example.test/api/auth/session"));
    expect(result).toBeInstanceOf(Response);
    expect((result as Response).status).toBe(201);
  });

  it("writes to the response when called the Node way, which is what the deploy did", async () => {
    const res = new FakeResponse();
    const returned = await acceptsEither(ok)(
      fakeRequest({ method: "POST", url: "/api/auth/password", body: '{"password":"x"}' }),
      res as unknown as ServerResponse,
    );
    expect(returned).toBeUndefined();
    expect(res.statusCode).toBe(201);
    expect(res.headers["content-type"]).toBe("application/json");
    expect(JSON.parse(res.body)).toMatchObject({ method: "POST", body: '{"password":"x"}' });
    expect(new URL(JSON.parse(res.body).url).pathname).toBe("/api/auth/password");
  });

  it("keeps Set-Cookie as its own header, not folded into a comma-joined string", async () => {
    const res = new FakeResponse();
    await acceptsEither(ok)(fakeRequest({}), res as unknown as ServerResponse);
    expect(res.headers["set-cookie"]).toEqual(["a=1; Path=/"]);
  });

  it("answers 500 rather than throwing out of the invocation", async () => {
    const res = new FakeResponse();
    const boom = async () => { throw new Error("nope"); };
    await acceptsEither(boom)(fakeRequest({}), res as unknown as ServerResponse);
    expect(res.statusCode).toBe(500);
    expect(JSON.parse(res.body)).toEqual({ error: "server" });
  });
});
