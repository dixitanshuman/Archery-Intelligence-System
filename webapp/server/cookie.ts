import { createHmac, timingSafeEqual } from "node:crypto";

export const COOKIE_NAME = "vbf_session";
/** 30 days from sign-in, fixed: activity never extends it. */
export const SESSION_SECONDS = 30 * 24 * 60 * 60;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

function mac(secret: string, body: string): string {
  return createHmac("sha256", secret).update(body).digest("base64url");
}

/** `<session id>.<expires unix>.<HMAC of both>` */
export function signSession(secret: string, sessionId: string, expiresUnix: number): string {
  const body = `${sessionId}.${expiresUnix}`;
  return `${body}.${mac(secret, body)}`;
}

export function cookieValue(header: string | null, name: string): string | null {
  if (!header) return null;
  for (const part of header.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return rest.join("=");
  }
  return null;
}

export function readSession(
  secret: string,
  cookieHeader: string | null,
  nowUnix: number,
): { sessionId: string; expiresUnix: number } | null {
  const value = cookieValue(cookieHeader, COOKIE_NAME);
  if (!value) return null;
  const parts = value.split(".");
  if (parts.length !== 3) return null;
  const [sessionId, expires, signature] = parts;
  if (!UUID.test(sessionId) || !/^\d+$/.test(expires)) return null;
  const expected = Buffer.from(mac(secret, `${sessionId}.${expires}`));
  const given = Buffer.from(signature);
  if (expected.length !== given.length || !timingSafeEqual(expected, given)) return null;
  const expiresUnix = Number(expires);
  return expiresUnix > nowUnix ? { sessionId, expiresUnix } : null;
}

export function setCookieHeader(value: string, maxAgeSeconds: number): string {
  return `${COOKIE_NAME}=${value}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAgeSeconds}`;
}
