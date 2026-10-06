import { currentSession, requestCode, verifyCode, verifyPassword, type AuthDeps, type PasswordDeps, type Reply } from "../../server/auth";
import { getPool } from "../../server/db";
import { isJsonContentType, jsonResponse } from "../../server/http";
import { clientIp } from "../../server/ip";
import { mailerFromEnv, type Mailer } from "../../server/mail";
import { authMode } from "../../server/mode";
import { PgAuthStore } from "../../server/pg-store";

function need(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set`);
  return value;
}

// Built once per warm instance, and only when sending is actually needed: GET
// /session, verify and the password path never send mail, so they should not
// need GMAIL_* set at all.
let mailer: Mailer | null = null;
const lazyMailer: Mailer = {
  async sendCode(to, code) {
    if (!mailer) mailer = mailerFromEnv();
    return mailer.sendCode(to, code);
  },
};

/** What reading a session needs: no code secret, so a password-mode deploy can omit it. */
function sessionDeps(): Pick<AuthDeps, "store" | "sessionSecret" | "now"> {
  const pool = getPool();
  return {
    store: new PgAuthStore(pool, pool),
    sessionSecret: need("SESSION_SECRET"),
    now: () => new Date(),
  };
}

function deps(): AuthDeps {
  return {
    ...sessionDeps(),
    mailer: lazyMailer,
    codeSecret: need("CODE_SECRET"),
  };
}

function passwordDeps(): PasswordDeps {
  const pool = getPool();
  return {
    store: new PgAuthStore(pool, pool),
    passwordHash: need("SITE_PASSWORD_HASH"),
    sessionSecret: need("SESSION_SECRET"),
    now: () => new Date(),
  };
}

const send = (r: Reply) => jsonResponse(r.status, r.body, r.headers);

export default async function handler(req: Request): Promise<Response> {
  const path = new URL(req.url).pathname;
  const meta = { ip: clientIp(req.headers), userAgent: req.headers.get("user-agent") };
  try {
    const mode = authMode();
    if (path === "/api/auth/session" && req.method === "GET") {
      if (mode === "off") return jsonResponse(200, { email: null, expires_at: null, testing: true, mode });
      const reply = await currentSession(sessionDeps(), req.headers.get("cookie"));
      return jsonResponse(reply.status, { ...reply.body, mode }, reply.headers);
    }
    if (req.method !== "POST") return jsonResponse(405, { error: "method" });
    // JSON only: a cross-site form cannot send it without a preflight.
    if (!isJsonContentType(req.headers.get("content-type"))) {
      return jsonResponse(415, { error: "content_type" });
    }
    const body = await req.json().catch(() => null);
    if (path === "/api/auth/password") {
      if (mode !== "password") return jsonResponse(404, { error: "not_found" });
      return send(await verifyPassword(passwordDeps(), body, meta));
    }
    if (mode === "password") return jsonResponse(404, { error: "not_found" });
    if (path === "/api/auth/request-code") return send(await requestCode(deps(), body, meta));
    if (path === "/api/auth/verify") return send(await verifyCode(deps(), body, meta));
    return jsonResponse(404, { error: "not_found" });
  } catch (error) {
    console.error("auth failed:", error instanceof Error ? error.message : "unknown error");
    return jsonResponse(500, { error: "server", message: "Something went wrong. Try again in a minute." });
  }
}
