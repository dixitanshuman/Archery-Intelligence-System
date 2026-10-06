/**
 * Sets, or rotates, the one password that opens the site.
 *
 *   node scripts/set-password.mjs            generate a password and hash it
 *   node scripts/set-password.mjs --rotate   the same thing, said plainly
 *   node scripts/set-password.mjs --from-file  re-hash what you typed into the file
 *
 * The plaintext goes to webapp/.env.site-password, which git ignores, and nowhere
 * else -- not into git, not into the database, not into a memory file, and never
 * into a chat. Only the hash is printed, and only the hash goes to Vercel.
 *
 * Rotating does not sign anyone out: sessions are rows in webapp_auth.sessions,
 * not signatures over the password.
 */
import { randomBytes, randomInt, scryptSync } from "node:crypto";
import { chmodSync, readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const HERE = new URL(".", import.meta.url);
const PLAINTEXT = new URL("../.env.site-password", HERE);
const ENV = new URL("../.env", HERE);

/** Short, unambiguous words: the password gets read aloud and typed on phones. */
const WORDS = [
  "arrow", "anchor", "bamboo", "barebow", "clicker", "compound", "draw", "fletch",
  "gold", "limb", "nock", "plunger", "quiver", "recurve", "release", "riser",
  "shaft", "sight", "spine", "stabiliser", "target", "tiller", "vane", "yard",
];

/** Digits 2-9 and A-Z without I, L or O, so nothing is mistaken for 1 or 0. 31 characters. */
const SUFFIX_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";
const SUFFIX_LENGTH = 5;

/**
 * Four words from 24 (18.3 bits) and five characters from 31 (24.8 bits): 43.1 bits,
 * e.g. gold-nock-riser-vane-7K2QM. Every draw is `randomInt`, never `Math.random`.
 */
export function generatePassword(words = 4) {
  const readable = Array.from({ length: words }, () => WORDS[randomInt(WORDS.length)]);
  const suffix = Array.from({ length: SUFFIX_LENGTH }, () => SUFFIX_ALPHABET[randomInt(SUFFIX_ALPHABET.length)]).join("");
  return `${readable.join("-")}-${suffix}`;
}

/*
 * Inlined from server/password.ts so that `npm run password` runs under plain node,
 * which cannot import a .ts file on the pinned Node 22. The parameters MUST match;
 * tests/setPassword.test.ts hashes here and checks with samePassword from the server.
 */
const KEY_BYTES = 32;
const SALT_BYTES = 16;
const COST = { N: 16_384, r: 8, p: 1, maxmem: 64 * 1024 * 1024 };
/** Must track MAX_PASSWORD_LENGTH in server/password.ts: samePassword rejects anything longer. */
const MAX_PASSWORD_LENGTH = 200;

/** `<salt>:<key>`, both hex. */
export function hashPassword(password, salt = randomBytes(SALT_BYTES).toString("hex")) {
  return `${salt}:${scryptSync(password, salt, KEY_BYTES, COST).toString("hex")}`;
}

/**
 * An error message when the site could never accept this password, else null. Without it,
 * --from-file would hash a long passphrase that samePassword then always rejects.
 */
export function refuseIfTooLong(password) {
  if (password.length <= MAX_PASSWORD_LENGTH) return null;
  return `  That password is ${password.length} characters; the longest the site accepts is ${MAX_PASSWORD_LENGTH}. `
    + "The site could not accept a longer one, so nothing was written. Shorten it in .env.site-password and run again.";
}

/**
 * Sets `key` to `value` in .env text, in canonical `KEY=value` form. An existing line is
 * found however it is written -- indented, `export `-prefixed, or with spaces around the
 * `=` -- and replaced in place, because a second line for one key leaves the winner to
 * whoever parses the file. A different key that merely starts the same (`KEY_OLD=`) is
 * not the same key and is left alone.
 */
export function upsertEnvLine(text, key, value) {
  const line = `${key}=${value}`;
  const escaped = key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const same = new RegExp(`^\\s*(?:export\\s+)?${escaped}\\s*=`);
  const lines = text.split("\n").filter((l) => l !== "");
  const at = lines.findIndex((l) => same.test(l));
  if (at === -1) return `${[...lines, line].join("\n")}\n`;
  // Replace the first match, and drop any further lines for the same key.
  const kept = lines.flatMap((l, i) => (i === at ? [line] : same.test(l) ? [] : [l]));
  return `${kept.join("\n")}\n`;
}

function read(url) {
  try { return readFileSync(url, "utf-8"); } catch { return ""; }
}

function main() {
  const fromFile = process.argv.includes("--from-file");
  const password = fromFile ? read(PLAINTEXT).trim() : generatePassword();
  if (!password) {
    console.error("  .env.site-password is empty. Type the password you want into it, or drop --from-file.");
    process.exit(2);
  }
  const tooLong = refuseIfTooLong(password);
  if (tooLong) {
    console.error(tooLong);
    process.exit(2);
  }
  const hash = hashPassword(password);
  if (!fromFile) {
    writeFileSync(PLAINTEXT, `${password}\n`, { encoding: "utf-8", mode: 0o600 });
    // `mode` only applies when the file is created; tighten one that already existed.
    try { chmodSync(PLAINTEXT, 0o600); } catch { /* not every filesystem has modes */ }
  }
  writeFileSync(ENV, upsertEnvLine(read(ENV), "SITE_PASSWORD_HASH", hash), "utf-8");

  console.log(`  password : written to webapp/.env.site-password (${password.length} characters)`);
  console.log(`  hash     : ${hash}`);
  console.log("\n  Put that hash into Vercel as SITE_PASSWORD_HASH. The password itself stays in that file.");
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) main();
