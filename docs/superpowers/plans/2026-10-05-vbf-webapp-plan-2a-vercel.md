# The webapp on Vercel behind one shared password — Implementation Plan (Plan 2a)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put the VBF archery webapp on a Vercel URL that anyone holding one shared password can open on any device.

**Architecture:** The function library is already platform-neutral and both handlers are already Web-standard `(req: Request) => Response`, so the host swap is routing, headers and one renamed folder. A third `AUTH_MODE` — `password` — exchanges a scrypt-checked shared password for the session cookie the email-code path already mints, so 30-day sessions, revoke and the session chip come along unchanged. A new `webapp_publisher push` copies a checked local publish to a new Neon project that holds only the site's two schemas.

**Tech Stack:** Vite 7 + React 19 + react-router 7; TypeScript 5.9; `pg` 8; `node:crypto` (scrypt) with no new dependency; vitest 3; Python 3 with `psycopg` 3; Vercel Functions (Node); Neon Postgres 18.

**Spec:** `docs/superpowers/specs/2026-10-05-vbf-webapp-vercel-shared-link-design.md`

## Global Constraints

- Host: **Vercel Hobby**, account `dixitanshuman-9541`, no teams, 1 concurrent build.
- Deploys: **git-linked**, branch `webapp`, **Root Directory `webapp`**, private repo `Anshumanmahan/archery-intelligence-system`.
- Function region: **`sin1`** if Hobby permits it, otherwise **`iad1`**. Settled in Task 12 **before** the Neon project is created, because the database follows the functions.
- Site database: **new Neon project `vbf-archery-site`**, PG 18, holding only `webapp.*` and `webapp_auth.*`. `aws-ap-southeast-1` if the region is `sin1`, `aws-us-east-2` if `iad1`.
- `AUTH_MODE` is **`password`**, `email` or `off`. `off` must keep throwing outside development, so a misconfigured deploy fails loudly instead of serving the archive to anyone.
- **Every file under `db/webapp/` must be additive.** `migrate --site` refuses `drop column`, `drop table`, `drop constraint`, `truncate` and `delete from` (`_DESTRUCTIVE` in `database/migrate.py:51`).
- **No new runtime dependency.** Password hashing is `node:crypto` scrypt.
- The plaintext password goes in `webapp/.env.site-password` (git-ignored) and nowhere else: never in git, never in the database, never in a memory file, **never in chat**. Same for `SITE_DATABASE_URL` and the site's `DATABASE_URL`.
- Response headers include `X-Robots-Tag: noindex, nofollow`, and `robots.txt` denies everything.
- Node is pinned in `package.json` `engines` and in the Vercel project's settings.
- Tests: `npm test` (vitest, from `webapp/`) and `pytest tests/test_webapp_*.py` (from the repo root, using the main checkout's `.venv/Scripts/python.exe` — the worktree has no venv).
- Work happens in `.claude/worktrees/webapp` on branch `webapp`. Never switch the main checkout's branch.

---

### Task 1: Rename `netlify/lib` to `server/`

The folder's name is the only Netlify thing about it. Renaming it first means every later task writes the final import path.

**Files:**
- Move: `webapp/netlify/lib/` → `webapp/server/` (15 files, unchanged contents)
- Modify: every importer — `webapp/netlify/functions/auth.mts`, `webapp/netlify/functions/data.mts`, `webapp/src/pages/SignIn.tsx`, all of `webapp/tests/*.ts`
- Test: the existing suite is the test

**Interfaces:**
- Consumes: nothing.
- Produces: every module formerly at `../netlify/lib/X` is now at `../server/X` (from `tests/`) and `../../server/X` (from `src/pages/`). Module names and every export are unchanged.

- [ ] **Step 1: Record the green baseline**

Run, from `webapp/`:

```bash
npm test
```

Expected: PASS. Write the test count down; it must not drop by the end of this task.

- [ ] **Step 2: Move the folder with git, so history follows**

```bash
cd webapp && git mv netlify/lib server
```

- [ ] **Step 3: Repoint every import**

```bash
cd webapp && grep -rl "netlify/lib" src tests netlify | xargs sed -i 's#\.\./netlify/lib/#../server/#g; s#\.\./\.\./netlify/lib/#../../server/#g'
```

Then check nothing was missed:

```bash
cd webapp && grep -rn "netlify/lib" src tests netlify scripts | grep -v "^Binary"
```

Expected: no output. The two function files import `../lib/X`, which is now wrong — fix those two by hand to `../../server/X`.

- [ ] **Step 4: Typecheck and test**

```bash
cd webapp && npm run typecheck && npm test
```

Expected: PASS, with the same test count as Step 1.

- [ ] **Step 5: Commit**

```bash
git add -A webapp && git commit -m "The function library is named server/, because nothing in it was ever Netlify's"
```

---

### Task 2: The client's IP address, from the proxy header

Netlify handed us `context.ip`. Vercel does not, and the current validator accepts strings that are not addresses, which then fail the `inet` cast with a 500. This also closes the Plan 2 carry-over asking for `net.isIP` and /64 bucketing.

**Files:**
- Create: `webapp/server/ip.ts`
- Create: `webapp/tests/ip.test.ts`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `clientIp(headers: Headers): string | null` — the first `x-forwarded-for` hop if it is a real address, else `x-real-ip`, else null.
  - `rateNetwork(ip: string): string` — what to count by: the address itself for IPv4, the `/64` network for IPv6. Used only as a query parameter; the real address is what gets stored.

- [ ] **Step 1: Write the failing test**

Create `webapp/tests/ip.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { clientIp, rateNetwork } from "../server/ip";

const headers = (init: Record<string, string>) => new Headers(init);

describe("clientIp", () => {
  it("takes the first hop of x-forwarded-for", () => {
    expect(clientIp(headers({ "x-forwarded-for": "203.0.113.5, 70.41.3.18" }))).toBe("203.0.113.5");
  });

  it("falls back to x-real-ip", () => {
    expect(clientIp(headers({ "x-real-ip": "203.0.113.9" }))).toBe("203.0.113.9");
  });

  it("refuses a value that is not an address, rather than passing it to the inet cast", () => {
    expect(clientIp(headers({ "x-forwarded-for": "unknown" }))).toBeNull();
    expect(clientIp(headers({ "x-forwarded-for": "1.2.3" }))).toBeNull();
    expect(clientIp(headers({ "x-forwarded-for": "'; drop table sessions --" }))).toBeNull();
  });

  it("is null when the proxy said nothing", () => {
    expect(clientIp(headers({}))).toBeNull();
  });
});

describe("rateNetwork", () => {
  it("counts IPv4 by the address itself", () => {
    expect(rateNetwork("203.0.113.5")).toBe("203.0.113.5");
  });

  it("counts IPv6 by the /64, so a changed suffix is the same host", () => {
    const a = rateNetwork("2001:db8:85a3:1:1111:2222:3333:4444");
    const b = rateNetwork("2001:db8:85a3:1:9999:8888:7777:6666");
    expect(a).toBe(b);
    expect(a).toBe("2001:0db8:85a3:0001::/64");
  });

  it("expands a compressed IPv6 address before taking the /64", () => {
    expect(rateNetwork("2001:db8::1")).toBe("2001:0db8:0000:0000::/64");
  });

  it("leaves an IPv4-mapped address alone", () => {
    expect(rateNetwork("::ffff:203.0.113.5")).toBe("::ffff:203.0.113.5");
  });
});
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/ip.test.ts
```

Expected: FAIL — cannot resolve `../server/ip`.

- [ ] **Step 3: Write the implementation**

Create `webapp/server/ip.ts`:

```ts
import { isIP } from "node:net";

/**
 * The client's address, from the proxy that fronts the function.
 *
 * Netlify handed this over as `context.ip`; Vercel puts it in `x-forwarded-for`,
 * whose first hop is the client and whose later hops are proxies. Validated with
 * `net.isIP` because the value reaches an `inet` column, where anything else is a
 * 500 rather than a refusal.
 */
export function clientIp(headers: Headers): string | null {
  const first = (headers.get("x-forwarded-for") ?? "").split(",")[0].trim();
  if (first && isIP(first)) return first;
  const real = (headers.get("x-real-ip") ?? "").trim();
  return real && isIP(real) ? real : null;
}

/** Every group written out in full, so the first four can be taken off the front. */
function expand(ip: string): string {
  const [head, tail = ""] = ip.split("::");
  const left = head ? head.split(":") : [];
  const right = tail ? tail.split(":") : [];
  const groups = ip.includes("::")
    ? [...left, ...Array(Math.max(0, 8 - left.length - right.length)).fill("0"), ...right]
    : left;
  return groups.map((g) => (g || "0").padStart(4, "0")).join(":");
}

/**
 * What a rate limit counts by. A single IPv6 host is handed a /64, so counting
 * whole addresses would let it walk any limit by changing the suffix; IPv4 has no
 * such slack and is counted as itself. The row still stores the real address --
 * this is only ever a query parameter, compared with `ip <<= $1::inet`.
 */
export function rateNetwork(ip: string): string {
  // An IPv4-mapped address (::ffff:1.2.3.4) is one host, not a /64 of them.
  if (isIP(ip) !== 6 || ip.includes(".")) return ip;
  return `${expand(ip).split(":").slice(0, 4).join(":")}::/64`;
}
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd webapp && npx vitest run tests/ip.test.ts
```

Expected: PASS, 9 assertions across 9 tests.

- [ ] **Step 5: Commit**

```bash
git add webapp/server/ip.ts webapp/tests/ip.test.ts
git commit -m "The client's address comes from the proxy header, and IPv6 is counted by its /64"
```

---

### Task 3: Hashing and checking the shared password

**Files:**
- Create: `webapp/server/password.ts`
- Create: `webapp/tests/password.test.ts`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `hashPassword(password: string, salt?: string): string` — `"<salt hex>:<key hex>"`.
  - `samePassword(stored: string, given: string): boolean` — constant-time, false on any malformed stored value.
  - `MAX_PASSWORD_LENGTH = 200`.

- [ ] **Step 1: Write the failing test**

Create `webapp/tests/password.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { MAX_PASSWORD_LENGTH, hashPassword, samePassword } from "../server/password";

describe("hashPassword", () => {
  it("is salt:key, both hex", () => {
    const stored = hashPassword("correct horse battery staple");
    expect(stored).toMatch(/^[0-9a-f]{32}:[0-9a-f]{64}$/);
  });

  it("gives a different hash each time, because the salt is fresh", () => {
    expect(hashPassword("same")).not.toBe(hashPassword("same"));
  });

  it("is reproducible when the salt is given", () => {
    expect(hashPassword("same", "a".repeat(32))).toBe(hashPassword("same", "a".repeat(32)));
  });
});

describe("samePassword", () => {
  const stored = hashPassword("correct horse battery staple");

  it("accepts the right password", () => {
    expect(samePassword(stored, "correct horse battery staple")).toBe(true);
  });

  it("refuses a wrong one", () => {
    expect(samePassword(stored, "Correct horse battery staple")).toBe(false);
    expect(samePassword(stored, "")).toBe(false);
  });

  it("refuses rather than throws when the stored value is malformed", () => {
    expect(samePassword("", "x")).toBe(false);
    expect(samePassword("nosalt", "x")).toBe(false);
    expect(samePassword("aa:", "x")).toBe(false);
    expect(samePassword("aa:zzzz", "x")).toBe(false);
  });

  it("refuses an absurdly long password instead of grinding scrypt over it", () => {
    expect(samePassword(stored, "x".repeat(MAX_PASSWORD_LENGTH + 1))).toBe(false);
  });
});
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/password.test.ts
```

Expected: FAIL — cannot resolve `../server/password`.

- [ ] **Step 3: Write the implementation**

Create `webapp/server/password.ts`:

```ts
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

/** Constant-time once the lengths match; false for any stored value we cannot read. */
export function samePassword(stored: string, given: string): boolean {
  if (given.length === 0 || given.length > MAX_PASSWORD_LENGTH) return false;
  const [salt, key] = stored.split(":");
  if (!salt || !key || !/^[0-9a-f]+$/.test(key) || key.length % 2 !== 0) return false;
  const expected = Buffer.from(key, "hex");
  if (expected.length === 0) return false;
  let actual: Buffer;
  try {
    actual = scryptSync(given, salt, expected.length, COST);
  } catch {
    return false;
  }
  return expected.length === actual.length && timingSafeEqual(expected, actual);
}
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd webapp && npx vitest run tests/password.test.ts
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add webapp/server/password.ts webapp/tests/password.test.ts
git commit -m "The shared password is scrypt, salted per hash and compared in constant time"
```

---

### Task 4: `password_attempts`, the store methods, and the test double

The count of failed guesses cannot live in `sign_ins`: its `outcome` CHECK admits nine values, none honest for a password, and `migrate --site` refuses `drop constraint`. A new table is additive and needs nothing from the old constraint.

**Files:**
- Create: `db/webapp/0003_password_gate.sql`
- Modify: `db/webapp/grants.sql`
- Modify: `webapp/server/store.ts` (the `AuthStore` interface)
- Modify: `webapp/server/pg-store.ts` (`PgAuthStore`)
- Modify: `webapp/tests/fake-store.ts` (`FakeAuthStore`)
- Create: `webapp/tests/passwordStore.test.ts`

**Interfaces:**
- Consumes: nothing.
- Produces, on `AuthStore`:
  - `recentFailedPasswords(network: string, since: Date): Promise<number>`
  - `recordFailedPassword(ip: string, pruneBefore: Date): Promise<void>`

  `network` is `rateNetwork(ip)` from Task 2 and is matched with `ip <<= $1::inet`. `recordFailedPassword` stores the **real** address and deletes rows older than `pruneBefore` on the same call.

- [ ] **Step 1: Write the migration and the grant**

Create `db/webapp/0003_password_gate.sql`:

```sql
-- Failed guesses at the shared password, which is all the lockout needs to count.
-- Not a new outcome on webapp_auth.sign_ins: that column's CHECK would have to be
-- dropped and replaced, and `migrate --site` refuses `drop constraint` on purpose
-- (database/migrate.py). Successful entry still logs to sign_ins as 'signed_in'.
create table if not exists webapp_auth.password_attempts (
    attempt_id bigserial   primary key,
    at         timestamptz not null default now(),
    ip         inet
);

-- The lockout asks "how many from this address in the last hour", every attempt.
create index if not exists password_attempts_ip_at
    on webapp_auth.password_attempts (ip, at desc);
```

Append to `db/webapp/grants.sql`:

```sql
-- The password gate counts its own failures, and prunes them as it writes.
grant select, insert, delete on webapp_auth.password_attempts to webapp_site;
grant usage on sequence webapp_auth.password_attempts_attempt_id_seq to webapp_site;
```

- [ ] **Step 2: Write the failing test**

Create `webapp/tests/passwordStore.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { FakeAuthStore } from "./fake-store";

const AT = new Date("2026-10-05T10:00:00Z");
const hourAgo = new Date(AT.getTime() - 60 * 60 * 1000);

describe("the failed-password count", () => {
  it("starts at nothing", async () => {
    const store = new FakeAuthStore(() => AT);
    expect(await store.recentFailedPasswords("203.0.113.5", hourAgo)).toBe(0);
  });

  it("counts what this address recorded", async () => {
    const store = new FakeAuthStore(() => AT);
    await store.recordFailedPassword("203.0.113.5", hourAgo);
    await store.recordFailedPassword("203.0.113.5", hourAgo);
    expect(await store.recentFailedPasswords("203.0.113.5", hourAgo)).toBe(2);
  });

  it("does not count another address", async () => {
    const store = new FakeAuthStore(() => AT);
    await store.recordFailedPassword("203.0.113.9", hourAgo);
    expect(await store.recentFailedPasswords("203.0.113.5", hourAgo)).toBe(0);
  });

  it("counts an IPv6 host by its /64, however the suffix changes", async () => {
    const store = new FakeAuthStore(() => AT);
    await store.recordFailedPassword("2001:db8:85a3:1:1111:2222:3333:4444", hourAgo);
    await store.recordFailedPassword("2001:db8:85a3:1:9999:8888:7777:6666", hourAgo);
    expect(await store.recentFailedPasswords("2001:0db8:85a3:0001::/64", hourAgo)).toBe(2);
  });

  it("prunes what is older than the cutoff as it writes", async () => {
    const old = new Date(AT.getTime() - 48 * 60 * 60 * 1000);
    let clock = old;
    const store = new FakeAuthStore(() => clock);
    await store.recordFailedPassword("203.0.113.5", old);
    clock = AT;
    await store.recordFailedPassword("203.0.113.5", hourAgo);
    expect(await store.recentFailedPasswords("203.0.113.5", new Date(0))).toBe(1);
  });
});
```

- [ ] **Step 3: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/passwordStore.test.ts
```

Expected: FAIL — `store.recordFailedPassword is not a function`.

- [ ] **Step 4: Add the two methods to the interface**

In `webapp/server/store.ts`, inside `interface AuthStore`, after `logSignIn`:

```ts
  /**
   * Failed guesses at the shared password from this address in the window.
   * `network` is `rateNetwork(ip)`: an IPv4 address, or an IPv6 /64.
   */
  recentFailedPasswords(network: string, since: Date): Promise<number>;
  /** Records one failure against the real address, and drops rows older than `pruneBefore`. */
  recordFailedPassword(ip: string, pruneBefore: Date): Promise<void>;
```

- [ ] **Step 5: Implement them on `PgAuthStore`**

In `webapp/server/pg-store.ts`, inside `class PgAuthStore`, after `logSignIn`:

```ts
  async recentFailedPasswords(network: string, since: Date): Promise<number> {
    const { rows } = await this.db.query(
      `select count(*)::int as n from webapp_auth.password_attempts
        where ip <<= $1::inet and at > $2`, [network, since]);
    return rows[0].n;
  }

  async recordFailedPassword(ip: string, pruneBefore: Date): Promise<void> {
    await this.db.query("insert into webapp_auth.password_attempts (ip) values ($1)", [ip]);
    await this.db.query("delete from webapp_auth.password_attempts where at < $1", [pruneBefore]);
  }
```

- [ ] **Step 6: Implement them on `FakeAuthStore`**

In `webapp/tests/fake-store.ts`, add the field beside the others:

```ts
  passwordAttempts: { at: Date; ip: string }[] = [];
```

and the methods, which mirror `ip <<= $1::inet` by comparing on the network:

```ts
  async recentFailedPasswords(network: string, since: Date): Promise<number> {
    return this.passwordAttempts.filter(
      (a) => a.at > since && (a.ip === network || rateNetwork(a.ip) === network)).length;
  }

  async recordFailedPassword(ip: string, pruneBefore: Date): Promise<void> {
    this.passwordAttempts.push({ at: this.clock(), ip });
    this.passwordAttempts = this.passwordAttempts.filter((a) => a.at >= pruneBefore);
  }
```

and at the top of the file:

```ts
import { rateNetwork } from "../server/ip";
```

- [ ] **Step 7: Run the tests to verify they pass**

```bash
cd webapp && npm run typecheck && npx vitest run tests/passwordStore.test.ts && npm test
```

Expected: PASS throughout. The whole suite matters here: `FakeAuthStore` implements `AuthStore`, so a missed method breaks `auth.test.ts` too.

- [ ] **Step 8: Apply the migration locally and confirm it is additive**

```bash
cd .. && .venv/Scripts/python.exe -m webapp_publisher migrate
```

Expected: `applied: 0003_password_gate`.

```bash
cd .. && .venv/Scripts/python.exe -c "from database.migrate import destructive_statements; from pathlib import Path; print(destructive_statements(Path('db/webapp/0003_password_gate.sql').read_text()))"
```

Expected: `[]`. Anything else means `migrate --site` will refuse the file in Task 12.

- [ ] **Step 9: Commit**

```bash
git add db/webapp/0003_password_gate.sql db/webapp/grants.sql webapp/server/store.ts webapp/server/pg-store.ts webapp/tests/fake-store.ts webapp/tests/passwordStore.test.ts
git commit -m "Failed passwords are counted in their own table, because sign_ins' CHECK cannot be replaced additively"
```

---

### Task 5: The three auth modes

`AUTH_MODE` grows a third value. The guard that makes `off` throw outside development is kept exactly, on Vercel's variable instead of Netlify's.

**Files:**
- Modify: `webapp/server/testing.ts`
- Create: `webapp/server/mode.ts`
- Modify: `webapp/tests/testing.test.ts`
- Create: `webapp/tests/mode.test.ts`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `type AuthMode = "password" | "email" | "off"`
  - `authMode(env?: Record<string, string | undefined>): AuthMode` — defaults to `"email"`, so a missing variable can never mean "open".
  - `signInOff(env?)` keeps its exact signature and its throw.

- [ ] **Step 1: Write the failing test**

Create `webapp/tests/mode.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { authMode } from "../server/mode";

describe("authMode", () => {
  it("is email when nothing is set, so a missing variable never means open", () => {
    expect(authMode({})).toBe("email");
  });

  it("reads password", () => {
    expect(authMode({ AUTH_MODE: "password" })).toBe("password");
  });

  it("ignores case and surrounding space", () => {
    expect(authMode({ AUTH_MODE: " Password " })).toBe("password");
  });

  it("refuses a value it does not know, rather than guessing", () => {
    expect(() => authMode({ AUTH_MODE: "open" })).toThrow(/AUTH_MODE/);
  });

  it("reports off only where off is allowed", () => {
    expect(authMode({ AUTH_MODE: "off", VERCEL_ENV: "development" })).toBe("off");
    expect(() => authMode({ AUTH_MODE: "off" })).toThrow(/vercel dev/);
  });
});
```

And in `webapp/tests/testing.test.ts`, replace every `NETLIFY_DEV: "true"` with `VERCEL_ENV: "development"`, and every `CONTEXT: "dev"` with `VERCEL_ENV: "development"`. Keep the test that asserts the throw.

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/mode.test.ts tests/testing.test.ts
```

Expected: FAIL — cannot resolve `../server/mode`, and `testing.test.ts` fails because the guard still reads `NETLIFY_DEV`.

- [ ] **Step 3: Rework the guard**

Replace the body of `webapp/server/testing.ts`:

```ts
/**
 * Sign-in switched off while the operator tests the pages locally (2026-09-25).
 *
 * AUTH_MODE=off in webapp/.env lets every page load without a password or a
 * session. Like console mail, it works only under `vercel dev`: anywhere else it
 * throws, so a misconfigured deploy fails every request loudly instead of serving
 * the archive to anyone. Sign-in comes back by deleting the line.
 */
export function signInOff(env: Record<string, string | undefined> = process.env): boolean {
  if (env.AUTH_MODE !== "off") return false;
  if (env.VERCEL_ENV !== "development") {
    throw new Error("AUTH_MODE=off works only under vercel dev.");
  }
  return true;
}
```

- [ ] **Step 4: Write `mode.ts`**

Create `webapp/server/mode.ts`:

```ts
import { signInOff } from "./testing";

/** How someone proves they may read the archive. */
export type AuthMode = "password" | "email" | "off";

/**
 * The mode this deployment runs in. Absent means `email` -- the strictest of the
 * three -- so a variable that failed to reach the platform can never open the site.
 * `off` is delegated to `signInOff`, which throws outside development.
 */
export function authMode(env: Record<string, string | undefined> = process.env): AuthMode {
  const raw = (env.AUTH_MODE ?? "email").trim().toLowerCase();
  if (raw === "off") return signInOff({ ...env, AUTH_MODE: "off" }) ? "off" : "email";
  if (raw === "password" || raw === "email") return raw;
  throw new Error(`AUTH_MODE must be password, email or off, not ${JSON.stringify(raw)}.`);
}
```

- [ ] **Step 5: Run the tests to verify they pass**

```bash
cd webapp && npm run typecheck && npx vitest run tests/mode.test.ts tests/testing.test.ts
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add webapp/server/testing.ts webapp/server/mode.ts webapp/tests/mode.test.ts webapp/tests/testing.test.ts
git commit -m "Three auth modes, defaulting to the strictest, and the off switch now watches vercel dev"
```

---

### Task 6: Exchanging the password for a session

**Files:**
- Modify: `webapp/server/auth.ts`
- Create: `webapp/tests/authPassword.test.ts`

**Interfaces:**
- Consumes: `samePassword`, `MAX_PASSWORD_LENGTH` (Task 3); `rateNetwork` (Task 2); `recentFailedPasswords`, `recordFailedPassword` (Task 4).
- Produces:
  - `SHARED_EMAIL = "shared@link"`
  - `MAX_PASSWORD_TRIES = 10`
  - `interface PasswordDeps { store: AuthStore; passwordHash: string; sessionSecret: string; now: () => Date }`
  - `verifyPassword(deps: PasswordDeps, input: unknown, meta: Meta): Promise<Reply>` — 200 with a `set-cookie` on success, 400 on a wrong or malformed password, 429 once locked.

- [ ] **Step 1: Write the failing test**

Create `webapp/tests/authPassword.test.ts`:

```ts
import { beforeEach, describe, expect, it } from "vitest";
import { MAX_PASSWORD_TRIES, SHARED_EMAIL, verifyPassword } from "../server/auth";
import { COOKIE_NAME } from "../server/cookie";
import { hashPassword } from "../server/password";
import { FakeAuthStore } from "./fake-store";

const NOW = new Date("2026-10-05T10:00:00Z");
const PASSWORD = "correct horse battery staple";
const meta = { ip: "203.0.113.5", userAgent: "vitest" };

let store: FakeAuthStore;
const deps = () => ({
  store,
  passwordHash: hashPassword(PASSWORD),
  sessionSecret: "s".repeat(32),
  now: () => NOW,
});

beforeEach(() => { store = new FakeAuthStore(() => NOW); });

describe("verifyPassword", () => {
  it("signs in with the right password and sets the session cookie", async () => {
    const reply = await verifyPassword(deps(), { password: PASSWORD }, meta);
    expect(reply.status).toBe(200);
    expect(reply.headers?.["set-cookie"]).toContain(`${COOKIE_NAME}=`);
    expect(reply.headers?.["set-cookie"]).toContain("HttpOnly");
    expect(store.sessions.size).toBe(1);
    expect([...store.sessions.values()][0].email).toBe(SHARED_EMAIL);
  });

  it("logs the entry as signed_in, an outcome sign_ins already allows", async () => {
    await verifyPassword(deps(), { password: PASSWORD }, meta);
    expect(store.log).toEqual([{ email: SHARED_EMAIL, outcome: "signed_in" }]);
  });

  it("refuses a wrong password, records the failure and says how many tries are left", async () => {
    const reply = await verifyPassword(deps(), { password: "wrong" }, meta);
    expect(reply.status).toBe(400);
    expect(reply.body.error).toBe("wrong_password");
    expect(reply.body.tries_left).toBe(MAX_PASSWORD_TRIES - 1);
    expect(store.passwordAttempts).toHaveLength(1);
    expect(store.sessions.size).toBe(0);
  });

  it("locks the address out once the tries are spent", async () => {
    for (let i = 0; i < MAX_PASSWORD_TRIES; i += 1) {
      await verifyPassword(deps(), { password: "wrong" }, meta);
    }
    const reply = await verifyPassword(deps(), { password: PASSWORD }, meta);
    expect(reply.status).toBe(429);
    expect(reply.body.error).toBe("password_locked");
    expect(reply.headers?.["retry-after"]).toBe("3600");
    expect(store.sessions.size).toBe(0);
  });

  it("does not let one address lock out another", async () => {
    for (let i = 0; i < MAX_PASSWORD_TRIES; i += 1) {
      await verifyPassword(deps(), { password: "wrong" }, meta);
    }
    const elsewhere = await verifyPassword(deps(), { password: PASSWORD }, { ...meta, ip: "198.51.100.7" });
    expect(elsewhere.status).toBe(200);
  });

  it("refuses a request with no usable address rather than letting it through uncounted", async () => {
    const reply = await verifyPassword(deps(), { password: PASSWORD }, { ...meta, ip: null });
    expect(reply.status).toBe(400);
    expect(reply.body.error).toBe("no_ip");
    expect(store.sessions.size).toBe(0);
  });

  it("refuses a missing, empty or oversized password without touching scrypt", async () => {
    for (const password of [undefined, "", "x".repeat(201), 42]) {
      const reply = await verifyPassword(deps(), { password }, meta);
      expect(reply.status).toBe(400);
      expect(reply.body.error).toBe("password_format");
    }
  });
});
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/authPassword.test.ts
```

Expected: FAIL — `verifyPassword` is not exported from `../server/auth`.

- [ ] **Step 3: Write the implementation**

In `webapp/server/auth.ts`, extend the imports:

```ts
import { rateNetwork } from "./ip";
import { MAX_PASSWORD_LENGTH, samePassword } from "./password";
```

Add two messages to `MESSAGES`:

```ts
  password_format: "Enter the site password.",
  no_ip: "Couldn't read your connection. Try again, or use another network.",
  password_locked: "Too many wrong tries from this connection. Try again in an hour.",
```

And add, after `verifyCode`:

```ts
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

  const now = deps.now();
  const network = rateNetwork(meta.ip);
  const failures = await deps.store.recentFailedPasswords(network, new Date(now.getTime() - HOUR_MS));
  if (failures >= MAX_PASSWORD_TRIES) {
    return reply(429, { error: "password_locked", retry_after: 3600, message: MESSAGES.password_locked },
      { "retry-after": "3600" });
  }

  if (!samePassword(deps.passwordHash, given)) {
    await deps.store.recordFailedPassword(meta.ip, new Date(now.getTime() - ATTEMPT_RETENTION_MS));
    const left = MAX_PASSWORD_TRIES - failures - 1;
    return reply(400, {
      error: "wrong_password",
      tries_left: left,
      message: `That isn't the password. ${left} ${left === 1 ? "try" : "tries"} left.`,
    });
  }

  const expiresAt = new Date(now.getTime() + SESSION_SECONDS * 1000);
  const sessionId = await deps.store.createSession(SHARED_EMAIL, expiresAt);
  await deps.store.logSignIn(SHARED_EMAIL, "signed_in", meta.ip, meta.userAgent);
  const value = signSession(deps.sessionSecret, sessionId, Math.floor(expiresAt.getTime() / 1000));
  return reply(200, { email: null, expires_at: expiresAt.toISOString() },
    { "set-cookie": setCookieHeader(value, SESSION_SECONDS) });
}
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd webapp && npm run typecheck && npx vitest run tests/authPassword.test.ts && npm test
```

Expected: PASS throughout.

- [ ] **Step 5: Commit**

```bash
git add webapp/server/auth.ts webapp/tests/authPassword.test.ts
git commit -m "One password buys the same session a code did, with the attempts counted per address"
```

---

### Task 7: The Vercel functions

Catch-all routes, not rewrites: both handlers read `new URL(req.url).pathname`, and a rewrite would replace the path they read.

**Files:**
- Create: `webapp/api/auth/[...rest].ts`
- Create: `webapp/api/doc/[...rest].ts`
- Delete: `webapp/netlify/functions/auth.mts`, `webapp/netlify/functions/data.mts`, `webapp/netlify.toml`
- Modify: `webapp/package.json`
- Create: `webapp/tests/apiRoutes.test.ts`

**Interfaces:**
- Consumes: everything from Tasks 2–6.
- Produces: `/api/auth/request-code`, `/api/auth/verify`, `/api/auth/password`, `/api/auth/session`, `/api/doc/*`. Each module default-exports `(req: Request) => Promise<Response>`.

- [ ] **Step 1: Write the failing test**

Create `webapp/tests/apiRoutes.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import auth from "../api/auth/[...rest]";
import doc from "../api/doc/[...rest]";

const post = (path: string, body: unknown) =>
  new Request(`https://example.test${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", "x-forwarded-for": "203.0.113.5" },
    body: JSON.stringify(body),
  });

describe("the auth route", () => {
  it("is a handler taking a Request", () => {
    expect(typeof auth).toBe("function");
    expect(auth.length).toBeLessThanOrEqual(2);
  });

  it("refuses a body that is not JSON, before any database work", async () => {
    const res = await auth(new Request("https://example.test/api/auth/password", {
      method: "POST",
      headers: { "content-type": "text/plain", "x-forwarded-for": "203.0.113.5" },
      body: "password=x",
    }));
    expect(res.status).toBe(415);
  });

  it("refuses GET on a POST path", async () => {
    const res = await auth(new Request("https://example.test/api/auth/password"));
    expect(res.status).toBe(405);
  });

  it("404s a path it does not serve", async () => {
    const res = await auth(post("/api/auth/nonsense", {}));
    expect(res.status).toBe(404);
  });
});

describe("the doc route", () => {
  it("is a handler taking a Request", () => {
    expect(typeof doc).toBe("function");
  });
});
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/apiRoutes.test.ts
```

Expected: FAIL — cannot resolve `../api/auth/[...rest]`.

- [ ] **Step 3: Write the auth route**

Create `webapp/api/auth/[...rest].ts`. It is the old `auth.mts` with Netlify's `Context` replaced by `clientIp`, the mode decided by `authMode`, and the password path added:

```ts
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
      const reply = await currentSession(deps(), req.headers.get("cookie"));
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
```

- [ ] **Step 4: Write the doc route**

Create `webapp/api/doc/[...rest].ts`:

```ts
import { getDocument } from "../../server/data";
import { getPool, withRetry } from "../../server/db";
import { jsonResponse } from "../../server/http";
import { PgDocStore } from "../../server/pg-store";
import { signInOff } from "../../server/testing";

export default async function handler(req: Request): Promise<Response> {
  const sessionSecret = process.env.SESSION_SECRET;
  if (!sessionSecret) return jsonResponse(500, { error: "server" });
  try {
    const open = signInOff();
    return await withRetry(() =>
      getDocument({ store: new PgDocStore(getPool()), sessionSecret, now: () => new Date(), signInOff: open }, req));
  } catch (error) {
    console.error("data failed:", error instanceof Error ? error.message : "unknown error");
    return jsonResponse(500, { error: "server" });
  }
}
```

- [ ] **Step 5: Remove the Netlify host**

```bash
cd webapp && git rm -r netlify netlify.toml && npm uninstall netlify-cli @netlify/functions
```

In `webapp/package.json`, replace the `dev:netlify` script with `"dev:vercel": "node scripts/dev-clean.ts && vercel dev"`, drop `write-headers.ts` from `build` (Task 8 commits `vercel.json` instead), and pin Node:

```json
  "scripts": {
    "dev": "vite",
    "dev:vercel": "node scripts/dev-clean.ts && vercel dev",
    "build": "tsc --noEmit && vite build",
    "test": "vitest run",
    "typecheck": "tsc --noEmit"
  },
  "engines": { "node": "22.x" }
```

Add `vercel` to `devDependencies`:

```bash
cd webapp && npm install --save-dev vercel
```

- [ ] **Step 6: Run the tests to verify they pass**

```bash
cd webapp && npm run typecheck && npx vitest run tests/apiRoutes.test.ts && npm test
```

Expected: PASS. If `tsconfig.json` excludes `api/`, add it to `include`.

- [ ] **Step 7: Commit**

```bash
git add -A webapp && git commit -m "Two catch-all routes serve what two Netlify functions did, and Netlify's host files go"
```

---

### Task 8: `vercel.json`, the CSP, and keeping the link out of search

`vercel.json` is read by the platform before the build, so it is committed rather than generated. `scripts/headers.ts` stays the CSP's source and a test asserts the two cannot drift.

**Files:**
- Create: `webapp/vercel.json`
- Create: `webapp/public/robots.txt`
- Modify: `webapp/scripts/headers.ts`
- Delete: `webapp/scripts/write-headers.ts`
- Modify: `webapp/tests/headers.test.ts`

**Interfaces:**
- Consumes: nothing.
- Produces: `securityHeaders(): { key: string; value: string }[]` from `scripts/headers.ts`, the shape `vercel.json` wants.

- [ ] **Step 1: Write the failing test**

Append to `webapp/tests/headers.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { CSP, securityHeaders } from "../scripts/headers";

describe("vercel.json", () => {
  const config = JSON.parse(readFileSync(new URL("../vercel.json", import.meta.url), "utf-8"));
  const applied: { key: string; value: string }[] = config.headers[0].headers;

  it("carries exactly the headers scripts/headers.ts defines, so the two cannot drift", () => {
    expect(applied).toEqual(securityHeaders());
  });

  it("carries the CSP itself", () => {
    expect(applied.find((h) => h.key === "Content-Security-Policy")?.value).toBe(CSP);
  });

  it("tells crawlers to stay out, because the link is shared, not published", () => {
    expect(applied.find((h) => h.key === "X-Robots-Tag")?.value).toBe("noindex, nofollow");
  });

  it("runs the functions in one region, next to the database", () => {
    expect(config.regions).toHaveLength(1);
    expect(["sin1", "iad1"]).toContain(config.regions[0]);
  });

  it("sends every non-file route to the single page, after the API", () => {
    expect(config.rewrites.at(-1)).toEqual({ source: "/(.*)", destination: "/index.html" });
  });
});
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/headers.test.ts
```

Expected: FAIL — `vercel.json` does not exist, and `securityHeaders` is not exported.

- [ ] **Step 3: Rewrite `scripts/headers.ts`**

```ts
/**
 * The site's security headers, in the shape vercel.json wants.
 *
 * vercel.json is read by the platform before the build, so it is committed rather
 * than written by it -- and `tests/headers.test.ts` asserts the committed copy
 * still matches this file, so the two cannot drift apart unnoticed.
 */
export const CSP =
  "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
  "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'";

export function securityHeaders(): { key: string; value: string }[] {
  return [
    { key: "Content-Security-Policy", value: CSP },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
    { key: "X-Frame-Options", value: "DENY" },
    // The link is shared by hand, not published. Keep it out of search results.
    { key: "X-Robots-Tag", value: "noindex, nofollow" },
  ];
}
```

Delete `webapp/scripts/write-headers.ts`. If `tests/headers.test.ts` asserts on the old `headersFile()`, delete those assertions — the CSP string itself is now covered by the test above.

- [ ] **Step 4: Write `vercel.json`**

Create `webapp/vercel.json`. `regions` starts as `sin1` and Task 12 corrects it to `iad1` if Hobby refuses:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "regions": ["sin1"],
  "headers": [
    {
      "source": "/(.*)",
      "headers": [
        { "key": "Content-Security-Policy", "value": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'" },
        { "key": "X-Content-Type-Options", "value": "nosniff" },
        { "key": "Referrer-Policy", "value": "strict-origin-when-cross-origin" },
        { "key": "Permissions-Policy", "value": "camera=(), microphone=(), geolocation=(), payment=()" },
        { "key": "X-Frame-Options", "value": "DENY" },
        { "key": "X-Robots-Tag", "value": "noindex, nofollow" }
      ]
    }
  ],
  "rewrites": [
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

Create `webapp/public/robots.txt`:

```
User-agent: *
Disallow: /
```

- [ ] **Step 5: Run the tests to verify they pass**

```bash
cd webapp && npx vitest run tests/headers.test.ts && npm run build
```

Expected: PASS, and a clean build. Confirm `dist/robots.txt` exists and `dist/_headers` does not.

- [ ] **Step 6: Commit**

```bash
git add -A webapp && git commit -m "The CSP lives in vercel.json, with a test that it still matches its source"
```

---

### Task 9: The password on the sign-in page

**Files:**
- Modify: `webapp/src/pages/SignIn.tsx`
- Modify: `webapp/src/lib/session.ts`
- Create: `webapp/tests/signInMode.test.ts`

**Interfaces:**
- Consumes: `/api/auth/session`'s new `mode` field (Task 7); `/api/auth/password` (Tasks 6–7).
- Produces: `SessionState` gains `mode: AuthMode`; `SignIn` renders a password form when the mode is `password`.

- [ ] **Step 1: Write the failing test**

Create `webapp/tests/signInMode.test.ts`:

```ts
import { describe, expect, it, vi } from "vitest";
import { readMode } from "../src/lib/session";

describe("readMode", () => {
  it("reads the mode the function published", () => {
    expect(readMode({ mode: "password" })).toBe("password");
  });

  it("falls back to email when the field is missing or unknown, never to open", () => {
    expect(readMode({})).toBe("email");
    expect(readMode({ mode: "open" })).toBe("email");
    expect(readMode(null)).toBe("email");
  });

  it("passes off through, since only local development can report it", () => {
    expect(readMode({ mode: "off" })).toBe("off");
  });
});
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/signInMode.test.ts
```

Expected: FAIL — `readMode` is not exported from `../src/lib/session`.

- [ ] **Step 3: Teach the session hook about the mode**

In `webapp/src/lib/session.ts`, add above `useSession`:

```ts
export type AuthMode = "password" | "email" | "off";

/** The mode the function published. Anything unrecognised means email, never open. */
export function readMode(body: unknown): AuthMode {
  const mode = (body as { mode?: unknown } | null)?.mode;
  return mode === "password" || mode === "off" ? mode : "email";
}
```

Add `mode: AuthMode` to both the `"in"` and `"out"` branches of `SessionState` — the sign-in page needs it while signed out, which is the whole point:

```ts
export type SessionState =
  | { status: "loading" }
  | { status: "in"; email: string | null; expiresAt: string | null; testing: boolean; mode: AuthMode }
  | { status: "out"; mode: AuthMode };
```

In the fetch, read the body even on a 401, because that is where the mode arrives for a visitor who is not signed in:

```ts
    fetch("/api/auth/session", { credentials: "same-origin" })
      .then(async (res) => {
        if (!live) return;
        const body = (await res.json().catch(() => null)) as
          { email: string | null; expires_at: string | null; testing?: boolean; mode?: string } | null;
        const mode = readMode(body);
        if (!res.ok || !body) { setState({ status: "out", mode }); return; }
        setState({ status: "in", email: body.email, expiresAt: body.expires_at, testing: body.testing === true, mode });
      })
      .catch(() => { if (live) setState({ status: "out", mode: "email" }); });
```

- [ ] **Step 4: Add the password form**

In `webapp/src/pages/SignIn.tsx`, add the hook and a submit handler, and render one field when the mode is `password`. Keep the email branch untouched for `email` mode:

```tsx
import { useSession } from "../lib/session";

// inside SignIn(), beside the other state:
  const session = useSession();
  const [password, setPassword] = useState("");

  async function enter(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(null);
    const res = await postJson("/api/auth/password", { password }).catch(() => null);
    setBusy(false);
    if (!res) { setError(OFFLINE); return; }
    if (res.status === 200) { navigate(next, { replace: true }); return; }
    setError(String(res.body.message ?? "Something went wrong."));
  }
```

and, as the first branch of the form area:

```tsx
        {session.mode === "password" ? (
          <form onSubmit={enter}>
            <p>Enter the site password to see the archive on this device. It is remembered for 30 days.</p>
            <label htmlFor="password">Site password</label>
            <input id="password" type="password" autoComplete="current-password" required
              value={password} onChange={(e) => setPassword(e.target.value)} />
            <button className="primary" disabled={busy || password.length === 0}>
              {busy ? "Checking…" : "Open the archive"}
            </button>
          </form>
        ) : step === "email" ? (
```

Leave the existing `email`-step and `code`-step branches as the remaining arms of the chain.

- [ ] **Step 5: Run the tests and build**

```bash
cd webapp && npm run typecheck && npm test && npm run build
```

Expected: PASS. Fix any `SessionState` consumer the new `mode` field broke — `src/App.tsx` destructures `session`, so check it compiles.

- [ ] **Step 6: Commit**

```bash
git add -A webapp && git commit -m "The sign-in page asks for the password when that is the mode, and the mode comes from the server"
```

---

### Task 10: The script that sets and rotates the password

**Files:**
- Create: `webapp/scripts/set-password.mjs`
- Modify: `webapp/.gitignore`
- Create: `webapp/tests/setPassword.test.ts`

**Interfaces:**
- Consumes: `hashPassword` (Task 3).
- Produces: `node scripts/set-password.mjs [--rotate] [--from-file]`, writing the plaintext to `webapp/.env.site-password` and `SITE_PASSWORD_HASH=` into `webapp/.env`. Exported for test: `generatePassword(words?: number): string`, `upsertEnvLine(text: string, key: string, value: string): string`.

- [ ] **Step 1: Ignore the plaintext before it can be written**

Append to `webapp/.gitignore`:

```
.env.site-password
```

Confirm:

```bash
cd webapp && echo "x" > .env.site-password && git status --porcelain .env.site-password && rm .env.site-password
```

Expected: no output from `git status` — git does not see it.

- [ ] **Step 2: Write the failing test**

Create `webapp/tests/setPassword.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { generatePassword, upsertEnvLine } from "../scripts/set-password.mjs";
import { samePassword } from "../server/password";
import { hashPassword } from "../server/password";

describe("generatePassword", () => {
  it("is words joined by dashes, so it can be read out over a phone", () => {
    expect(generatePassword(4)).toMatch(/^[a-z]+(-[a-z]+){3}$/);
  });

  it("differs every time", () => {
    expect(generatePassword()).not.toBe(generatePassword());
  });

  it("produces something the checker accepts", () => {
    const password = generatePassword();
    expect(samePassword(hashPassword(password), password)).toBe(true);
  });
});

describe("upsertEnvLine", () => {
  it("adds the line when the key is absent", () => {
    expect(upsertEnvLine("A=1\n", "SITE_PASSWORD_HASH", "ab:cd")).toBe("A=1\nSITE_PASSWORD_HASH=ab:cd\n");
  });

  it("replaces the line when the key is present, leaving the rest alone", () => {
    const before = "A=1\nSITE_PASSWORD_HASH=old\nB=2\n";
    expect(upsertEnvLine(before, "SITE_PASSWORD_HASH", "new")).toBe("A=1\nSITE_PASSWORD_HASH=new\nB=2\n");
  });

  it("does not touch a key that merely starts the same", () => {
    const before = "SITE_PASSWORD_HASH_OLD=keep\n";
    expect(upsertEnvLine(before, "SITE_PASSWORD_HASH", "new"))
      .toBe("SITE_PASSWORD_HASH_OLD=keep\nSITE_PASSWORD_HASH=new\n");
  });
});
```

- [ ] **Step 3: Run it to make sure it fails**

```bash
cd webapp && npx vitest run tests/setPassword.test.ts
```

Expected: FAIL — cannot resolve `../scripts/set-password.mjs`.

- [ ] **Step 4: Write the script**

Create `webapp/scripts/set-password.mjs`:

```js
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
import { randomInt } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { hashPassword } from "../server/password.ts";

const HERE = new URL(".", import.meta.url);
const PLAINTEXT = new URL("../.env.site-password", HERE);
const ENV = new URL("../.env", HERE);

/** Short, unambiguous words: the password gets read aloud and typed on phones. */
const WORDS = [
  "arrow", "anchor", "bamboo", "barebow", "clicker", "compound", "draw", "fletch",
  "gold", "limb", "nock", "plunger", "quiver", "recurve", "release", "riser",
  "shaft", "sight", "spine", "stabiliser", "target", "tiller", "vane", "yard",
];

export function generatePassword(words = 4) {
  return Array.from({ length: words }, () => WORDS[randomInt(WORDS.length)]).join("-");
}

export function upsertEnvLine(text, key, value) {
  const line = `${key}=${value}`;
  const lines = text.split("\n").filter((l) => l !== "");
  const at = lines.findIndex((l) => l.startsWith(`${key}=`));
  if (at === -1) lines.push(line); else lines[at] = line;
  return `${lines.join("\n")}\n`;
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
  const hash = hashPassword(password);
  if (!fromFile) writeFileSync(PLAINTEXT, `${password}\n`, { encoding: "utf-8", mode: 0o600 });
  writeFileSync(ENV, upsertEnvLine(read(ENV), "SITE_PASSWORD_HASH", hash), "utf-8");

  console.log(`  password : written to webapp/.env.site-password (${password.length} characters)`);
  console.log(`  hash     : ${hash}`);
  console.log("\n  Put that hash into Vercel as SITE_PASSWORD_HASH. The password itself stays in that file.");
}

if (import.meta.url === `file://${process.argv[1]}`.replace(/\\/g, "/")) main();
```

The script imports a `.ts` file, so it runs under Node's type stripping (Node 22.18+ / 24) or via `npx tsx scripts/set-password.mjs`. Add the convenience script to `package.json`:

```json
    "password": "node scripts/set-password.mjs"
```

- [ ] **Step 5: Run the tests to verify they pass**

```bash
cd webapp && npx vitest run tests/setPassword.test.ts
```

Expected: PASS.

- [ ] **Step 6: Generate the real password and check it end to end**

```bash
cd webapp && npm run password
```

Expected: a hash printed, `.env.site-password` written, `SITE_PASSWORD_HASH` in `.env`. Then confirm the file is still invisible to git:

```bash
cd webapp && git status --porcelain
```

Expected: `.env.site-password` does **not** appear.

- [ ] **Step 7: Commit**

```bash
git add webapp/scripts/set-password.mjs webapp/.gitignore webapp/tests/setPassword.test.ts webapp/package.json
git commit -m "One script sets or rotates the site password, and the plaintext never leaves the ignored file"
```

---

### Task 11: `grant()` refuses a role that was given too much

`ensure_role` already creates the role by SQL, so the site project never needs the Neon console — whose role would arrive with `neon_superuser`. `grant()` should refuse that role rather than quietly widen it, and its error message currently tells the operator to do the wrong thing.

**Files:**
- Modify: `webapp_publisher/migrate.py`
- Modify: `tests/test_webapp_migrate.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `elevated_memberships(conn) -> list[str]`; `grant(url)` raises `MigrationError` when the role holds any of them.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_webapp_migrate.py`:

```python
import pytest

from webapp_publisher import migrate


class _FakeConn:
    """Just enough of psycopg's Connection for grant()'s two queries."""

    def __init__(self, role_exists: bool, memberships: list[str]):
        self._role_exists = role_exists
        self._memberships = memberships
        self.executed: list[str] = []

    def execute(self, query, params=None):
        text = str(query)
        self.executed.append(text)
        if "pg_roles" in text and "rolname" in text:
            return _FakeCursor([{"ok": 1}] if self._role_exists else [])
        if "pg_auth_members" in text:
            return _FakeCursor([{"rolname": r} for r in self._memberships])
        return _FakeCursor([])


class _FakeCursor:
    def __init__(self, rows): self._rows = rows
    def fetchone(self): return self._rows[0] if self._rows else None
    def fetchall(self): return self._rows


def test_elevated_memberships_lists_what_the_role_should_not_have():
    conn = _FakeConn(True, ["neon_superuser"])
    assert migrate.elevated_memberships(conn) == ["neon_superuser"]


def test_elevated_memberships_is_empty_for_a_plain_role():
    assert migrate.elevated_memberships(_FakeConn(True, [])) == []


def test_grant_refuses_a_role_carrying_neon_superuser(monkeypatch):
    conn = _FakeConn(True, ["neon_superuser"])
    monkeypatch.setattr(migrate.psycopg, "connect", lambda url: _ctx(conn))
    with pytest.raises(migrate.MigrationError, match="neon_superuser"):
        migrate.grant("postgresql://x/y")


def test_grant_error_names_ensure_role_not_the_console(monkeypatch):
    conn = _FakeConn(False, [])
    monkeypatch.setattr(migrate.psycopg, "connect", lambda url: _ctx(conn))
    with pytest.raises(migrate.MigrationError) as caught:
        migrate.grant("postgresql://x/y")
    assert "console" not in str(caught.value).lower()


class _ctx:
    def __init__(self, conn): self._conn = conn
    def __enter__(self): return self._conn
    def __exit__(self, *_): return False
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd .. && .venv/Scripts/python.exe -m pytest tests/test_webapp_migrate.py -v
```

Expected: FAIL — `module 'webapp_publisher.migrate' has no attribute 'elevated_memberships'`.

- [ ] **Step 3: Write the implementation**

In `webapp_publisher/migrate.py`, add above `grant`:

```python
#: Memberships that would make the site's own role far more than a reader. The
#: Neon console hands out neon_superuser when it creates a role, which is why the
#: site's role is created with ensure_role instead.
ELEVATED = ("neon_superuser", "pg_write_all_data", "pg_read_all_data", "rds_superuser")


def elevated_memberships(conn: psycopg.Connection) -> list[str]:
    """The ELEVATED roles *SITE_ROLE* is a member of, directly or by inheritance."""
    rows = conn.execute(
        """
        select distinct g.rolname
          from pg_auth_members m
          join pg_roles g on g.oid = m.roleid
          join pg_roles r on r.oid = m.member
         where r.rolname = %s and g.rolname = any(%s)
        """,
        (SITE_ROLE, list(ELEVATED)),
    ).fetchall()
    return sorted(row["rolname"] for row in rows)
```

and replace `grant`:

```python
def grant(url: str) -> None:
    """Apply grants.sql to a role that holds nothing it should not."""
    with psycopg.connect(url) as conn:
        if not _role_exists(conn):
            raise MigrationError(
                f"Role {SITE_ROLE} does not exist yet. Create it with "
                f"`python -m webapp_publisher devenv` locally, or with "
                f"migrate.ensure_role() on the site project - never in the Neon "
                f"console, which would add neon_superuser.")
        elevated = elevated_memberships(conn)
        if elevated:
            raise MigrationError(
                f"Role {SITE_ROLE} is a member of {', '.join(elevated)} and must "
                f"not be: the site's own connection would inherit far more than "
                f"reading documents. Drop those memberships, or drop the role and "
                f"recreate it with migrate.ensure_role(), then grant again.")
        conn.execute(GRANTS_FILE.read_text(encoding="utf-8"))
```

`psycopg.connect` must return `dict_row` rows for `row["rolname"]`. Check how `apply()` connects; if it passes `row_factory=dict_row`, do the same here, otherwise index with `row[0]`.

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd .. && .venv/Scripts/python.exe -m pytest tests/test_webapp_migrate.py -v
```

Expected: PASS.

- [ ] **Step 5: Confirm the local role is still grantable**

```bash
cd .. && .venv/Scripts/python.exe -m webapp_publisher devenv
```

Expected: it succeeds. The local `webapp_site` was made by `ensure_role`, so it holds no elevated membership.

- [ ] **Step 6: Commit**

```bash
git add webapp_publisher/migrate.py tests/test_webapp_migrate.py
git commit -m "A role carrying neon_superuser is refused its grants, and the error stops recommending the console"
```

---

### Task 12: `push` — a checked publish, copied to the site

**Files:**
- Create: `webapp_publisher/push.py`
- Modify: `webapp_publisher/__main__.py`
- Create: `tests/test_webapp_push.py`

**Interfaces:**
- Consumes: `migrate.site_url()`.
- Produces: `push(*, dry_run: bool) -> int` and `latest_run(conn) -> dict | None`; CLI `python -m webapp_publisher push [--dry-run]`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_webapp_push.py`:

```python
import pytest

from webapp_publisher import push


def test_rows_to_copy_carries_every_column_the_site_table_needs():
    rows = [("archer", "AAI-1387", "all", '{"x":1}')]
    assert push.copy_columns() == ("kind", "key", "filter", "doc", "run_id")
    assert push.row_for(rows[0], run_id=7) == ("archer", "AAI-1387", "all", '{"x":1}', 7)


def test_nothing_to_push_is_an_error_not_an_empty_site():
    with pytest.raises(push.PushError, match="no finished publish"):
        push.check_source(None)


def test_a_publish_with_no_documents_is_refused():
    with pytest.raises(push.PushError, match="0 documents"):
        push.check_source({"run_id": 4, "documents": 0, "bytes": 0})


def test_a_sound_publish_passes_the_check():
    row = {"run_id": 4, "documents": 1200, "bytes": 10_800_000}
    assert push.check_source(row) is row
```

- [ ] **Step 2: Run it to make sure it fails**

```bash
cd .. && .venv/Scripts/python.exe -m pytest tests/test_webapp_push.py -v
```

Expected: FAIL — no module `webapp_publisher.push`.

- [ ] **Step 3: Write the implementation**

Create `webapp_publisher/push.py`:

```python
"""Copy the newest local publish to the site project, whole.

    python -m webapp_publisher push             copy the latest publish
    python -m webapp_publisher push --dry-run    say what would move

A copy, not a rebuild: the numbers the site serves are the ones that were checked
locally by ``publish``'s guards. The whole set moves in one transaction, so the
site never serves a half-written publish.
"""

from __future__ import annotations

import psycopg
from psycopg.rows import dict_row

from database.connection import connect
from webapp_publisher import migrate


class PushError(RuntimeError):
    """A push that must not happen, said plainly."""


def copy_columns() -> tuple[str, ...]:
    return ("kind", "key", "filter", "doc", "run_id")


def row_for(row: tuple, *, run_id: int) -> tuple:
    kind, key, filter_, doc = row
    return (kind, key, filter_, doc, run_id)


def latest_run(conn) -> dict | None:
    return conn.execute(
        "select run_id, documents, bytes, national_as_of, world_as_of, notes "
        "from webapp.publish_runs where finished_at is not null "
        "order by run_id desc limit 1").fetchone()


def check_source(row: dict | None) -> dict:
    if row is None:
        raise PushError("There is no finished publish to push. Run `python -m webapp_publisher` first.")
    if not row.get("documents"):
        raise PushError(f"Run {row['run_id']} holds 0 documents. Nothing will be pushed over a live site.")
    return row


def push(*, dry_run: bool) -> int:
    with connect() as local:
        source = check_source(latest_run(local))
        print(f"  source   : run {source['run_id']}, {source['documents']} documents "
              f"({(source['bytes'] or 0) / 1e6:.1f} MB)")
        if dry_run:
            print("\n  Dry run: nothing pushed.")
            return 0
        url = migrate.site_url()
        with psycopg.connect(url, row_factory=dict_row) as site:
            run_id = site.execute(
                "insert into webapp.publish_runs (national_as_of, world_as_of, documents, bytes, notes) "
                "values (%s, %s, %s, %s, %s) returning run_id",
                (source["national_as_of"], source["world_as_of"], source["documents"],
                 source["bytes"], source["notes"])).fetchone()["run_id"]
            site.execute("delete from webapp.documents")
            with local.cursor() as read, site.cursor() as write:
                read.execute("select kind, key, filter, doc::text from webapp.documents "
                             "where run_id = %s", (source["run_id"],))
                with write.copy("copy webapp.documents (kind, key, filter, doc, run_id) "
                                "from stdin") as copy:
                    for row in read:
                        copy.write_row(row_for(tuple(row.values()), run_id=run_id))
            site.execute("update webapp.publish_runs set finished_at = now() where run_id = %s", (run_id,))
            moved = site.execute("select count(*) as n from webapp.documents").fetchone()["n"]
        if moved != source["documents"]:
            raise PushError(f"Pushed {moved} documents but the publish held {source['documents']}. "
                            f"The transaction rolled back nothing - check the site before sharing it.")
    print(f"\n  Pushed run {source['run_id']} as site run {run_id}: {moved} documents.")
    return 0
```

Note the `delete from webapp.documents` here is **runtime code, not a migration**, so the additive-only guard does not apply — and it must stay out of `db/webapp/`.

In `webapp_publisher/__main__.py`, add `"push"` to the `choices` tuple and, before the `migrate` branch:

```python
    if args.command == "push":
        try:
            return push.push(dry_run=args.dry_run)
        except (push.PushError, migrate.MigrationError) as exc:
            print(f"\n  {exc}\n")
            return 2
```

Add `push` to the import line and the docstring.

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd .. && .venv/Scripts/python.exe -m pytest tests/test_webapp_push.py -v
```

Expected: PASS.

- [ ] **Step 5: Check the dry run against the real local publish**

```bash
cd .. && .venv/Scripts/python.exe -m webapp_publisher push --dry-run
```

Expected: the latest run's id, document count and size. No `SITE_DATABASE_URL` is needed for a dry run.

- [ ] **Step 6: Commit**

```bash
git add webapp_publisher/push.py webapp_publisher/__main__.py tests/test_webapp_push.py
git commit -m "push copies a checked publish to the site in one transaction, or refuses to"
```

---

### Task 13: Go live

**This task creates things outside the repository and needs the operator's go-ahead before Step 3.** Everything before that is read-only or local.

**Files:**
- Modify: `webapp/vercel.json` (only if the region turns out to be `iad1`)
- Modify: `scripts/daily_publish.cmd`
- Modify: `webapp/.env` (git-ignored)

**Interfaces:**
- Consumes: every earlier task.
- Produces: a reachable URL, and a daily publish that reaches the site.

- [ ] **Step 1: Full local verification first**

```bash
cd webapp && npm run typecheck && npm test && npm run build
cd .. && .venv/Scripts/python.exe -m pytest tests/test_webapp_migrate.py tests/test_webapp_push.py -v
```

Expected: everything PASS. Nothing goes to the internet until it does.

- [ ] **Step 2: Settle the region before anything depends on it**

Set `AUTH_MODE=password` in `webapp/.env`, then deploy a throwaway preview with `regions: ["sin1"]` and read back what region the function actually ran in — `process.env.VERCEL_REGION`, or the deployment's own configuration. If Hobby refuses `sin1`, change `vercel.json` to `["iad1"]`, re-run `npx vitest run tests/headers.test.ts`, and commit that change before Step 3.

The outcome decides the Neon region: `sin1` → `aws-ap-southeast-1`; `iad1` → `aws-us-east-2`. Write the answer into the spec's decisions table either way.

- [ ] **Step 3: Confirm with the operator, then create the cloud resources**

List exactly what will be created before creating it:
- a **Neon project** `vbf-archery-site` in the region from Step 2;
- a **Vercel project** linked to `Anshumanmahan/archery-intelligence-system`, Root Directory `webapp`, production branch `webapp`;
- a **push of branch `webapp`** to that private repo (it exists only on this laptop today).

Then, in order:

```bash
cd .. && git push -u origin webapp
```

Create the Neon project. Put its **owner** connection string into `SITE_DATABASE_URL` in the repo-root `.env` — never into chat. Then:

```bash
cd .. && .venv/Scripts/python.exe -m webapp_publisher migrate --site
```

Expected: `applied: 0001_webapp, 0002_webapp_auth, 0003_password_gate`.

Create `webapp_site` **by SQL, not in the console**, with a fresh random password, then grant it:

```bash
cd .. && .venv/Scripts/python.exe -c "from webapp_publisher import migrate; from secrets import token_urlsafe; p=token_urlsafe(24); migrate.ensure_role(migrate.site_url(), p); migrate.grant(migrate.site_url()); print('role created; its URL goes to Vercel as DATABASE_URL')"
```

If `grant()` refuses, Task 11 is doing its job — the role carries a membership it should not.

- [ ] **Step 4: Set the Vercel environment variables**

On the project, production scope: `DATABASE_URL` (the `webapp_site` URL, not the owner's), `SESSION_SECRET` (32+ random bytes), `SITE_PASSWORD_HASH` (from Task 10), `AUTH_MODE=password`. `CODE_SECRET` and the `GMAIL_*` variables are **not** needed in `password` mode, and `AUTH_MODE=off` must appear nowhere.

- [ ] **Step 5: Push the data, then deploy**

```bash
cd .. && .venv/Scripts/python.exe -m webapp_publisher push
```

Expected: the document count matching the local publish. Then trigger the production deploy from branch `webapp` and wait for it to build.

- [ ] **Step 6: Verify the live site before the link is shared**

- The site password opens it on a device that has never seen it, and the session survives a reload.
- A wrong password is refused, says how many tries are left, and locks out after ten.
- `curl -si <url>/api/doc/page/home` with no cookie returns **401**, not a document.
- `curl -sI <url>` carries the CSP, `X-Frame-Options: DENY` and `X-Robots-Tag: noindex, nofollow`.
- `curl -s <url>/robots.txt` disallows everything.
- `/api/auth/request-code` returns **404**, because the email path is off in this mode.

Any failure stops the task: do not share the link.

- [ ] **Step 7: The daily publish reaches the site**

In `scripts/daily_publish.cmd`, add the push after the publish, so a failed publish does not push stale data:

```bat
python -m webapp_publisher || exit /b 1
python -m webapp_publisher push
```

Run it once by hand and confirm both steps appear in `Logs/daily_publish.log`.

- [ ] **Step 8: Commit, and record what only this session knows**

```bash
git add -A && git commit -m "Live on Vercel: the region settled, the daily publish reaches the site"
```

Then update memory: `webapp-plan-2-carry-overs` (Plan 2a done, what remains in 2b), `postgres-and-webapp-phase` (Vercel, not Netlify; the region; the site project), `daily-publish-task` (it now pushes), and a new note recording that the password lives in `webapp/.env.site-password` and rotates with `npm run password` — **the path and the command, never the password**.

---

## Self-Review

**Spec coverage.** Platform surface → Tasks 1, 2, 7, 8. Password gate → Tasks 3, 4, 5, 6, 9, 10. Site database → Tasks 4, 11, 13. Publisher's push → Task 12. Daily publish → Task 13 Step 7. Testing → the test steps throughout, plus Task 13 Step 6. Region decided before the database → Task 13 Step 2, gated ahead of Step 3. `noindex` and `robots.txt` → Task 8. Node pinned → Task 7 Step 5. Netlify removed → Task 7 Step 5. `grant()` refusing elevated roles → Task 11. Risks accepted need no task. **One gap found and closed:** the spec says `AUTH_MODE` has three values but never says what an unknown value does; Task 5 makes it throw and makes absence mean `email`, so a variable that fails to arrive cannot open the site.

**Placeholders.** None. Every code step carries the code; every run step carries the command and the expected result. Task 13 is operational by nature, and its uncertainty — which region Hobby allows — is resolved by a step rather than deferred.

**Type consistency.** `rateNetwork` is used by Task 4's fake store and Task 6's handler with the same signature defined in Task 2. `recentFailedPasswords(network, since)` and `recordFailedPassword(ip, pruneBefore)` match across `store.ts`, `pg-store.ts`, `fake-store.ts` and `auth.ts`. `samePassword(stored, given)` keeps that argument order in Tasks 3, 6 and 10. `AuthMode` is declared twice on purpose — `server/mode.ts` for the function, `src/lib/session.ts` for the browser — because the client must not import server code; both carry the same three values. `SHARED_EMAIL` is defined once, in Task 6, and asserted in that task's tests only.
