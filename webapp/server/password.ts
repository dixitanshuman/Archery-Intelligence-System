import { randomBytes, scryptSync, timingSafeEqual } from "node:crypto";

/** Long enough for any passphrase worth sharing, short enough that scrypt is cheap. */
export const MAX_PASSWORD_LENGTH = 200;

const KEY_BYTES = 32;
const SALT_BYTES = 16;
//: scrypt's own defaults, with maxmem raised to fit N=16384 r=8 comfortably.
const COST = { N: 16_384, r: 8, p: 1, maxmem: 64 * 1024 * 1024 } as const;

/** `<salt>:<key>`, both hex. Only this is ever stored or set as an env var. */
export function hashPassword(password: string, salt = randomBytes(SALT_BYTES).toString("hex")): string {
  return `${salt}:${scryptSync(password, salt, KEY_BYTES, COST).toString("hex")}`;
}

/**
 * Constant-time once the lengths match; false for any stored value we cannot read.
 *
 * The key must be the full KEY_BYTES long. The length is never taken from the stored
 * value: scrypt's output of n bytes is a prefix of its output of 32, so a truncated
 * key would still accept the real password and about 1 in 256 others per missing byte.
 */
export function samePassword(stored: string, given: string): boolean {
  if (given.length === 0 || given.length > MAX_PASSWORD_LENGTH) return false;
  const [salt, key] = stored.split(":");
  if (!salt || !key || !/^[0-9a-f]+$/.test(key) || key.length !== KEY_BYTES * 2) return false;
  const expected = Buffer.from(key, "hex");
  let actual: Buffer;
  try {
    actual = scryptSync(given, salt, KEY_BYTES, COST);
  } catch {
    return false;
  }
  return expected.length === actual.length && timingSafeEqual(expected, actual);
}
