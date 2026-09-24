import { createHmac, randomInt, timingSafeEqual } from "node:crypto";

export const CODE_TTL_MS = 10 * 60 * 1000;
export const MAX_ATTEMPTS = 5;
export const SEND_GAP_MS = 60 * 1000;
export const MAX_CODES_PER_HOUR = 5;
export const MAX_CODES_PER_IP_PER_HOUR = 10;
export const MAX_CODES_SITE_PER_HOUR = 100;
export const HOUR_MS = 60 * 60 * 1000;
export const CODE_RETENTION_MS = 7 * 24 * HOUR_MS;

/** Six digits from a cryptographic generator, leading zeros kept. */
export function newCode(): string {
  return randomInt(0, 1_000_000).toString().padStart(6, "0");
}

/** Only this is stored: HMAC-SHA256(secret, email + ":" + code), hex. */
export function hashCode(secret: string, email: string, code: string): string {
  return createHmac("sha256", secret).update(`${email}:${code}`).digest("hex");
}

export function sameHash(a: string, b: string): boolean {
  const x = Buffer.from(a, "hex");
  const y = Buffer.from(b, "hex");
  return x.length === y.length && x.length > 0 && timingSafeEqual(x, y);
}

export function looksLikeCode(value: unknown): value is string {
  return typeof value === "string" && /^\d{6}$/.test(value);
}
