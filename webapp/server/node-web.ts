/**
 * Serving a Web-standard handler from a Node request/response pair.
 *
 * Our routes are written against `Request` and `Response`, which is what the
 * platform documents. The first production deploy showed Vercel invoking them
 * Node-style instead: the `Response` we returned was discarded, nothing was ever
 * written to `res`, and every call failed with the platform's own 500 rather than
 * ours -- outside our try/catch, so nothing in the handler could report it.
 *
 * `acceptsEither` makes a handler work under both regimes. Vite's dev server uses
 * the same two converters, so local and deployed behaviour cannot drift.
 */
import type { IncomingMessage, ServerResponse } from "node:http";

export type WebHandler = (request: Request) => Promise<Response>;

/** A `ServerResponse`, as told apart from a second Web argument or nothing at all. */
export function isServerResponse(value: unknown): value is ServerResponse {
  const candidate = value as Partial<ServerResponse> | null | undefined;
  return typeof candidate?.setHeader === "function" && typeof candidate?.end === "function";
}

export function readBody(req: IncomingMessage): Promise<Buffer | undefined> {
  if (req.method === "GET" || req.method === "HEAD") return Promise.resolve(undefined);
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk: Buffer) => chunks.push(chunk));
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

/** A Node request as the Web `Request` the handlers are written against. */
export function toWebRequest(req: IncomingMessage, body: Buffer | undefined): Request {
  const headers = new Headers();
  for (const [name, value] of Object.entries(req.headers)) {
    if (value === undefined) continue;
    for (const one of Array.isArray(value) ? value : [value]) headers.append(name, one);
  }
  // req.url is path-only, and `new URL` needs an origin or it throws.
  const host = req.headers.host ?? "localhost";
  const proto = (req.headers["x-forwarded-proto"] as string | undefined) ?? "https";
  return new Request(`${proto}://${host}${req.url ?? "/"}`, {
    body: body && body.length > 0 ? new Uint8Array(body) : undefined,
    headers,
    method: req.method ?? "GET",
  });
}

export async function writeWebResponse(res: ServerResponse, response: Response): Promise<void> {
  // getSetCookie keeps multiple Set-Cookie headers apart; Headers.forEach folds
  // them into one comma-joined string, which browsers read as a single cookie.
  const cookies = response.headers.getSetCookie?.() ?? [];
  response.headers.forEach((value, name) => {
    if (name.toLowerCase() !== "set-cookie") res.setHeader(name, value);
  });
  if (cookies.length > 0) res.setHeader("set-cookie", cookies);
  res.statusCode = response.status;
  res.end(Buffer.from(await response.arrayBuffer()));
}

/**
 * The same handler, callable as `(Request)` or as Node's `(req, res)`.
 *
 * Which one the platform uses is its choice, not ours, and it is not something a
 * test here can observe -- so the handler simply answers to both.
 */
export function acceptsEither(handler: WebHandler) {
  return async function route(request: Request | IncomingMessage, maybeRes?: unknown): Promise<Response | void> {
    if (!isServerResponse(maybeRes)) return handler(request as Request);
    const req = request as IncomingMessage;
    try {
      await writeWebResponse(maybeRes, await handler(toWebRequest(req, await readBody(req))));
    } catch (error) {
      console.error("route failed:", error instanceof Error ? error.stack ?? error.message : String(error));
      maybeRes.statusCode = 500;
      maybeRes.setHeader("content-type", "application/json; charset=utf-8");
      maybeRes.end(JSON.stringify({ error: "server" }));
    }
  };
}
