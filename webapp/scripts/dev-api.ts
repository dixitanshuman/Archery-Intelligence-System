/**
 * The API, served by Vite's own dev server.
 *
 * `netlify dev` used to run the functions alongside Vite; this plugin does the
 * same job with no CLI, no account and no network, so local development does not
 * depend on the host we deploy to. The two route modules are loaded through
 * `ssrLoadModule`, so they are the very files Vercel runs and they hot-reload.
 *
 * It also loads `webapp/.env` into `process.env`, which Vite does not do on its
 * own (it only exposes VITE_-prefixed values to the browser), and sets
 * `VERCEL_ENV=development` so `AUTH_MODE=off` is permitted here and nowhere else.
 */
import { IncomingMessage, ServerResponse } from "node:http";
import type { Plugin } from "vite";
import { loadEnv } from "vite";

const ROUTES: { prefix: string; module: string }[] = [
  { prefix: "/api/auth/", module: "/api/auth/[...rest].ts" },
  { prefix: "/api/doc/", module: "/api/doc/[...rest].ts" },
];

function readBody(req: IncomingMessage): Promise<Buffer | undefined> {
  if (req.method === "GET" || req.method === "HEAD") return Promise.resolve(undefined);
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    req.on("data", (chunk) => chunks.push(chunk));
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

/** A Node request as the Web `Request` the handlers are written against. */
function toRequest(req: IncomingMessage, body: Buffer | undefined): Request {
  const headers = new Headers();
  for (const [name, value] of Object.entries(req.headers)) {
    if (value === undefined) continue;
    for (const one of Array.isArray(value) ? value : [value]) headers.append(name, one);
  }
  const host = req.headers.host ?? "localhost";
  return new Request(`http://${host}${req.url ?? "/"}`, {
    // A Uint8Array view, because Node's Buffer is not a BodyInit to TypeScript.
    body: body && body.length > 0 ? new Uint8Array(body) : undefined,
    headers,
    method: req.method ?? "GET",
  });
}

async function send(res: ServerResponse, response: Response): Promise<void> {
  // getSetCookie keeps multiple Set-Cookie headers apart; Headers.forEach folds
  // them into one comma-joined string, which browsers then read as one cookie.
  const cookies = response.headers.getSetCookie?.() ?? [];
  response.headers.forEach((value, name) => {
    if (name.toLowerCase() !== "set-cookie") res.setHeader(name, value);
  });
  if (cookies.length > 0) res.setHeader("set-cookie", cookies);
  res.statusCode = response.status;
  res.end(Buffer.from(await response.arrayBuffer()));
}

export function devApi(): Plugin {
  return {
    name: "vbf-dev-api",
    apply: "serve",
    config(_config, { mode }) {
      // The handlers read process.env; Vite does not populate it.
      for (const [key, value] of Object.entries(loadEnv(mode, process.cwd(), ""))) {
        if (process.env[key] === undefined) process.env[key] = value;
      }
      // AUTH_MODE=off is permitted only here. Anywhere else, signInOff throws.
      process.env.VERCEL_ENV ??= "development";
    },
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const path = (req.url ?? "/").split("?")[0];
        const route = ROUTES.find((r) => path.startsWith(r.prefix));
        if (!route) return next();
        try {
          const mod = await server.ssrLoadModule(route.module);
          const handler = mod.default as (request: Request) => Promise<Response>;
          await send(res, await handler(toRequest(req, await readBody(req))));
        } catch (error) {
          server.config.logger.error(
            `dev api ${path} failed: ${error instanceof Error ? error.stack ?? error.message : String(error)}`,
          );
          res.statusCode = 500;
          res.setHeader("content-type", "application/json; charset=utf-8");
          res.end(JSON.stringify({ error: "dev_server", message: String(error) }));
        }
      });
    },
  };
}
