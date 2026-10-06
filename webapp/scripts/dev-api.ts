/**
 * The API, served by Vite's own dev server.
 *
 * `netlify dev` used to run the functions alongside Vite; this plugin does the
 * same job with no CLI, no account and no network, so local development does not
 * depend on the host we deploy to. The route modules are loaded through
 * `ssrLoadModule`, so they are the very files the deployed functions wrap and
 * they hot-reload.
 *
 * It also loads `webapp/.env` into `process.env`, which Vite does not do on its
 * own (it only exposes VITE_-prefixed values to the browser), and sets
 * `VERCEL_ENV=development` so `AUTH_MODE=off` is permitted here and nowhere else.
 */
import type { Plugin } from "vite";
import { loadEnv } from "vite";
import { readBody, toWebRequest, writeWebResponse, type WebHandler } from "../server/node-web";

const ROUTES: { prefix: string; module: string }[] = [
  { prefix: "/api/auth/", module: "/server/routes/auth.ts" },
  { prefix: "/api/doc/", module: "/server/routes/doc.ts" },
];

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
          const handler = mod.default as WebHandler;
          await writeWebResponse(res, await handler(toWebRequest(req, await readBody(req))));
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
