import { normaliseAddress } from "./address.js";
import {
  CODE_RETENTION_MS, CODE_TTL_MS, HOUR_MS, MAX_ATTEMPTS, MAX_CODES_PER_HOUR, MAX_CODES_PER_IP_PER_HOUR,
  MAX_CODES_SITE_PER_HOUR, SEND_GAP_MS, hashCode, looksLikeCode, newCode, sameHash,
} from "./codes.js";
import { SESSION_SECONDS, readSession, setCookieHeader, signSession } from "./cookie.js";
import { rateNetwork } from "./ip.js";
import type { Mailer } from "./mail.js";
import { MAX_PASSWORD_LENGTH, samePassword } from "./password.js";
import type { AuthStore } from "./store.js";

export interface AuthDeps {
  store: AuthStore;
  mailer: Mailer;
  codeSecret: string;
  sessionSecret: string;
  now: () => Date;
}
export interface Meta { ip: string | null; userAgent: string | null }
export interface Reply { status: number; body: Record<string, unknown>; headers?: Record<string, string> }

const MESSAGES = {
  empty: "Enter your VBF email address.",
  format: "That doesn't look like an email address.",
  domain: "Only @vijayibharat.org addresses can sign in.",
  blocked: "This address can't sign in. Ask the site's administrator.",
  code_format: "The code is the 6 digits in the email.",
  no_code: "There's no active code for this address. Ask for a new one.",
  expired: "That code has expired. Ask for a new one.",
  locked: "Too many wrong tries. Ask for a new code.",
  send_failed: "The email couldn't be sent. Try again in a minute.",
  password_format: "Enter the site password.",
  no_ip: "Couldn't read your connection. Try again, or use another network.",
  password_locked: "Too many wrong tries from this connection. Try again in an hour.",
} as const;

const reply = (status: number, body: Record<string, unknown>, headers?: Record<string, string>): Reply =>
  ({ status, body, headers });

function field(input: unknown, name: string): unknown {
  return input && typeof input === "object" ? (input as Record<string, unknown>)[name] : undefined;
}

function waitText(seconds: number): string {
  return seconds < 90 ? `${seconds} seconds` : `${Math.ceil(seconds / 60)} minutes`;
}

export async function requestCode(deps: AuthDeps, input: unknown, meta: Meta): Promise<Reply> {
  const address = normaliseAddress(field(input, "email"));
  if (!address.ok) {
    if (address.reason === "domain") {
      const given = String(field(input, "email")).trim().toLowerCase().slice(0, 254);
      await deps.store.logSignIn(given, "refused_domain", meta.ip, meta.userAgent);
    }
    return reply(400, { error: address.reason, message: MESSAGES[address.reason] });
  }
  const email = address.email;
  const now = deps.now().getTime();

  return deps.store.withAddressLock(email, async (store) => {
    if (await store.isBlocked(email)) {
      await store.logSignIn(email, "blocked", meta.ip, meta.userAgent);
      return reply(403, { error: "blocked", message: MESSAGES.blocked });
    }
    const recent = await store.recentCodes(email, new Date(now - HOUR_MS));
    const sinceLast = recent.lastAt ? now - recent.lastAt.getTime() : Number.POSITIVE_INFINITY;
    if (sinceLast < SEND_GAP_MS || recent.count >= MAX_CODES_PER_HOUR) {
      const waitMs = sinceLast < SEND_GAP_MS
        ? SEND_GAP_MS - sinceLast
        : (recent.oldestAt ? recent.oldestAt.getTime() + HOUR_MS - now : HOUR_MS);
      const seconds = Math.max(1, Math.ceil(waitMs / 1000));
      await store.logSignIn(email, "rate_limited", meta.ip, meta.userAgent);
      return reply(429, {
        error: "rate_limited",
        retry_after: seconds,
        message: `Wait ${waitText(seconds)} before asking for another code.`,
      }, { "retry-after": String(seconds) });
    }
    const capped = async () => {
      await store.logSignIn(email, "rate_limited", meta.ip, meta.userAgent);
      return reply(429, {
        error: "rate_limited",
        retry_after: 3600,
        message: "Too many sign-in requests right now. Try again in an hour.",
      }, { "retry-after": "3600" });
    };
    if (meta.ip && (await store.recentCodesFromIp(meta.ip, new Date(now - HOUR_MS))) >= MAX_CODES_PER_IP_PER_HOUR) {
      return capped();
    }
    if ((await store.recentCodesSiteWide(new Date(now - HOUR_MS))) >= MAX_CODES_SITE_PER_HOUR) {
      return capped();
    }
    const code = newCode();
    const codeId = await store.insertCode(email, hashCode(deps.codeSecret, email, code), new Date(now + CODE_TTL_MS), meta.ip);
    await store.deleteCodesBefore(new Date(now - CODE_RETENTION_MS));
    try {
      await deps.mailer.sendCode(email, code);
    } catch (error) {
      console.error("mail send failed:", error instanceof Error ? error.message : "unknown error");
      await store.voidCode(codeId);
      await store.logSignIn(email, "send_failed", meta.ip, meta.userAgent);
      return reply(502, { error: "send_failed", message: MESSAGES.send_failed });
    }
    await store.logSignIn(email, "code_sent", meta.ip, meta.userAgent);
    return reply(200, { sent: true, email });
  });
}

export async function verifyCode(deps: AuthDeps, input: unknown, meta: Meta): Promise<Reply> {
  const address = normaliseAddress(field(input, "email"));
  if (!address.ok) return reply(400, { error: address.reason, message: MESSAGES[address.reason] });
  const email = address.email;
  const code = field(input, "code");
  if (!looksLikeCode(code)) return reply(400, { error: "code_format", message: MESSAGES.code_format });

  const now = deps.now();
  const log = (outcome: Parameters<AuthDeps["store"]["logSignIn"]>[1]) =>
    deps.store.logSignIn(email, outcome, meta.ip, meta.userAgent);

  if (await deps.store.isBlocked(email)) {
    await log("blocked");
    return reply(403, { error: "blocked", message: MESSAGES.blocked });
  }

  const current = await deps.store.latestCode(email);
  if (!current) {
    await log("expired");
    return reply(400, { error: "no_code", message: MESSAGES.no_code });
  }
  if (current.expiresAt.getTime() <= now.getTime()) {
    await log("expired");
    return reply(400, { error: "expired", message: MESSAGES.expired });
  }
  // Counted before comparing, so parallel guesses cannot dodge the limit.
  const attempts = await deps.store.bumpAttempts(current.codeId);
  if (attempts === null) {
    await log("expired");
    return reply(400, { error: "no_code", message: MESSAGES.no_code });
  }
  if (attempts > MAX_ATTEMPTS) {
    await deps.store.voidCode(current.codeId);
    await log("locked");
    return reply(400, { error: "locked", message: MESSAGES.locked });
  }
  if (!sameHash(current.codeHash, hashCode(deps.codeSecret, email, code))) {
    const left = MAX_ATTEMPTS - attempts;
    if (left <= 0) {
      await deps.store.voidCode(current.codeId);
      await log("locked");
      return reply(400, { error: "locked", message: MESSAGES.locked });
    }
    await log("wrong_code");
    return reply(400, {
      error: "wrong_code",
      tries_left: left,
      message: `That code isn't right. ${left} ${left === 1 ? "try" : "tries"} left.`,
    });
  }

  if (!(await deps.store.markUsed(current.codeId))) {
    await log("expired");
    return reply(400, { error: "no_code", message: MESSAGES.no_code });
  }
  const expiresAt = new Date(now.getTime() + SESSION_SECONDS * 1000);
  const sessionId = await deps.store.createSession(email, expiresAt);
  await log("signed_in");
  const value = signSession(deps.sessionSecret, sessionId, Math.floor(expiresAt.getTime() / 1000));
  return reply(200, { email, expires_at: expiresAt.toISOString() }, { "set-cookie": setCookieHeader(value, SESSION_SECONDS) });
}

/** Every shared-password session is this address: honest, and the column is not null. */
export const SHARED_EMAIL = "shared@link";
/** Wrong guesses allowed from one address (an IPv6 /64) per hour. */
export const MAX_PASSWORD_TRIES = 10;
/** Failures older than this are pruned on the path that writes them. */
export const ATTEMPT_RETENTION_MS = 7 * HOUR_MS * 24;

export interface PasswordDeps {
  store: AuthStore;
  passwordHash: string;
  sessionSecret: string;
  now: () => Date;
}

export async function verifyPassword(deps: PasswordDeps, input: unknown, meta: Meta): Promise<Reply> {
  const given = field(input, "password");
  if (typeof given !== "string" || given.length === 0 || given.length > MAX_PASSWORD_LENGTH) {
    return reply(400, { error: "password_format", message: MESSAGES.password_format });
  }
  // No address means no way to count this guess, so it is refused rather than
  // allowed through as the one attempt no limit can see.
  if (!meta.ip) return reply(400, { error: "no_ip", message: MESSAGES.no_ip });

  const ip = meta.ip;
  const now = deps.now();
  const network = rateNetwork(ip);

  // One transaction per network, behind an advisory lock: the count, the lock
  // check, the comparison and the record must not interleave, or a burst of
  // concurrent guesses would all read the same count and overshoot the cap.
  // The lock key is the network, not an email; it is only a key.
  return deps.store.withAddressLock(network, async (store) => {
    const failures = await store.recentFailedPasswords(network, new Date(now.getTime() - HOUR_MS));
    if (failures >= MAX_PASSWORD_TRIES) {
      return reply(429, { error: "password_locked", retry_after: 3600, message: MESSAGES.password_locked },
        { "retry-after": "3600" });
    }

    if (!samePassword(deps.passwordHash, given)) {
      await store.recordFailedPassword(ip, new Date(now.getTime() - ATTEMPT_RETENTION_MS));
      const left = MAX_PASSWORD_TRIES - failures - 1;
      return reply(400, {
        error: "wrong_password",
        tries_left: left,
        message: `That isn't the password. ${left} ${left === 1 ? "try" : "tries"} left.`,
      });
    }

    const expiresAt = new Date(now.getTime() + SESSION_SECONDS * 1000);
    const sessionId = await store.createSession(SHARED_EMAIL, expiresAt);
    await store.logSignIn(SHARED_EMAIL, "signed_in", ip, meta.userAgent);
    const value = signSession(deps.sessionSecret, sessionId, Math.floor(expiresAt.getTime() / 1000));
    return reply(200, { email: null, expires_at: expiresAt.toISOString() },
      { "set-cookie": setCookieHeader(value, SESSION_SECONDS) });
  });
}

export async function currentSession(
  deps: Pick<AuthDeps, "store" | "sessionSecret" | "now">,
  cookieHeader: string | null,
): Promise<Reply> {
  const now = deps.now();
  const token = readSession(deps.sessionSecret, cookieHeader, Math.floor(now.getTime() / 1000));
  if (!token) return reply(401, { error: "signin" });
  const session = await deps.store.findSession(token.sessionId, now);
  if (!session) return reply(401, { error: "signin" });
  return reply(200, { email: session.email, expires_at: session.expiresAt.toISOString() });
}
