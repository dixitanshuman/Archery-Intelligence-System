import type { Config, Context } from "@netlify/functions";
import { currentSession, requestCode, verifyCode, type AuthDeps, type Reply } from "../../server/auth";
import { getPool } from "../../server/db";
import { isJsonContentType, jsonResponse } from "../../server/http";
import { mailerFromEnv, type Mailer } from "../../server/mail";
import { PgAuthStore } from "../../server/pg-store";
import { signInOff } from "../../server/testing";

function need(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set`);
  return value;
}

// Built once per warm instance, and only once actually sending is needed: the token cache
// would be pointless rebuilt per request, and GET /session and verify never send mail, so
// they shouldn't need GMAIL_* set at all.
let mailer: Mailer | null = null;
const lazyMailer: Mailer = {
  async sendCode(to, code) {
    if (!mailer) mailer = mailerFromEnv();
    return mailer.sendCode(to, code);
  },
};

function deps(): AuthDeps {
  const pool = getPool();
  return {
    store: new PgAuthStore(pool, pool),
    mailer: lazyMailer,
    codeSecret: need("CODE_SECRET"),
    sessionSecret: need("SESSION_SECRET"),
    now: () => new Date(),
  };
}

const send = (r: Reply) => jsonResponse(r.status, r.body, r.headers);
const IP = /^[0-9a-fA-F:.]{2,45}$/;

export default async (req: Request, context: Context): Promise<Response> => {
  const path = new URL(req.url).pathname;
  const meta = { ip: IP.test(context.ip ?? "") ? context.ip : null, userAgent: req.headers.get("user-agent") };
  try {
    if (path === "/api/auth/session" && req.method === "GET") {
      if (signInOff()) return jsonResponse(200, { email: null, expires_at: null, testing: true });
      return send(await currentSession(deps(), req.headers.get("cookie")));
    }
    if (req.method !== "POST") return jsonResponse(405, { error: "method" });
    // JSON only: a cross-site form cannot send it without a preflight.
    if (!isJsonContentType(req.headers.get("content-type"))) {
      return jsonResponse(415, { error: "content_type" });
    }
    const body = await req.json().catch(() => null);
    if (path === "/api/auth/request-code") return send(await requestCode(deps(), body, meta));
    if (path === "/api/auth/verify") return send(await verifyCode(deps(), body, meta));
    return jsonResponse(404, { error: "not_found" });
  } catch (error) {
    console.error("auth failed:", error instanceof Error ? error.message : "unknown error");
    return jsonResponse(500, { error: "server", message: "Something went wrong. Try again in a minute." });
  }
};

export const config: Config = { path: ["/api/auth/request-code", "/api/auth/verify", "/api/auth/session"] };
