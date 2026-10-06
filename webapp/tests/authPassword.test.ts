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

  it("serialises attempts per network, keyed on the network and not on an email", async () => {
    await verifyPassword(deps(), { password: "wrong" }, { ...meta, ip: "2001:db8:85a3:1:1111:2222:3333:4444" });
    expect(store.locks).toEqual(["2001:0db8:85a3:0001::/64"]);
  });
});
