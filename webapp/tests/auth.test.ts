import { beforeEach, describe, expect, it } from "vitest";
import { currentSession, requestCode, verifyCode, type AuthDeps } from "../netlify/lib/auth";
import type { Mailer } from "../netlify/lib/mail";
import { FakeAuthStore } from "./fake-store";

class RecordingMailer implements Mailer {
  sent: { to: string; code: string }[] = [];
  fail = false;
  async sendCode(to: string, code: string) {
    if (this.fail) throw new Error("mail down");
    this.sent.push({ to, code });
  }
}

const EMAIL = "staff@vijayibharat.org";
const META = { ip: "203.0.113.9", userAgent: "test" };
let now: Date;
let store: FakeAuthStore;
let mailer: RecordingMailer;
let deps: AuthDeps;
const advance = (ms: number) => { now = new Date(now.getTime() + ms); };
const lastCode = () => mailer.sent[mailer.sent.length - 1].code;

beforeEach(() => {
  now = new Date("2026-09-23T10:00:00Z");
  store = new FakeAuthStore(() => now);
  mailer = new RecordingMailer();
  deps = { store, mailer, codeSecret: "code-secret", sessionSecret: "session-secret", now: () => now };
});

describe("requesting a code", () => {
  it("refuses another domain, logs it, and sends nothing", async () => {
    const reply = await requestCode(deps, { email: "x@gmail.com" }, META);
    expect(reply.status).toBe(400);
    expect(reply.body.error).toBe("domain");
    expect(mailer.sent).toHaveLength(0);
    expect(store.log).toEqual([{ email: "x@gmail.com", outcome: "refused_domain" }]);
  });

  it("sends a code and stores only its hash", async () => {
    const reply = await requestCode(deps, { email: " Staff@VijayiBharat.org " }, META);
    expect(reply.status).toBe(200);
    expect(mailer.sent).toEqual([{ to: EMAIL, code: expect.stringMatching(/^\d{6}$/) }]);
    expect(store.codes[0].codeHash).toMatch(/^[0-9a-f]{64}$/);
    expect(store.codes[0].codeHash).not.toBe(lastCode());
    expect(store.log.at(-1)).toEqual({ email: EMAIL, outcome: "code_sent" });
  });

  it("allows one code a minute", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    advance(30_000);
    const early = await requestCode(deps, { email: EMAIL }, META);
    expect(early.status).toBe(429);
    expect(early.body.retry_after).toBe(30);
    advance(31_000);
    expect((await requestCode(deps, { email: EMAIL }, META)).status).toBe(200);
  });

  it("allows five codes an hour", async () => {
    for (let i = 0; i < 5; i++) {
      expect((await requestCode(deps, { email: EMAIL }, META)).status).toBe(200);
      advance(61_000);
    }
    const sixth = await requestCode(deps, { email: EMAIL }, META);
    expect(sixth.status).toBe(429);
    expect(store.log.at(-1)?.outcome).toBe("rate_limited");
  });

  it("refuses a blocked address", async () => {
    store.blocked.add(EMAIL);
    const reply = await requestCode(deps, { email: EMAIL }, META);
    expect(reply.status).toBe(403);
    expect(mailer.sent).toHaveLength(0);
  });

  it("refuses a plus-addressed alias of a blocked mailbox", async () => {
    store.blocked.add(EMAIL);
    const reply = await requestCode(deps, { email: "staff+x@vijayibharat.org" }, META);
    expect(reply.status).toBe(403);
    expect(mailer.sent).toHaveLength(0);
  });

  it("allows ten codes an hour from one IP, then refuses the eleventh", async () => {
    for (let i = 0; i < 10; i++) {
      const reply = await requestCode(deps, { email: `ipuser${i}@vijayibharat.org` }, META);
      expect(reply.status).toBe(200);
    }
    const eleventh = await requestCode(deps, { email: "ipuser10@vijayibharat.org" }, META);
    expect(eleventh.status).toBe(429);
    expect(eleventh.body.retry_after).toBe(3600);
    expect(eleventh.body.message).toBe("Too many sign-in requests right now. Try again in an hour.");
    expect(store.log.at(-1)?.outcome).toBe("rate_limited");
  });

  it("allows a hundred codes site-wide an hour, then refuses the next", async () => {
    for (let i = 0; i < 100; i++) {
      const reply = await requestCode(
        deps, { email: `bulk${i}@vijayibharat.org` }, { ip: `10.0.1.${i}`, userAgent: "test" });
      expect(reply.status).toBe(200);
    }
    const next = await requestCode(
      deps, { email: "bulk100@vijayibharat.org" }, { ip: "10.0.1.100", userAgent: "test" });
    expect(next.status).toBe(429);
    expect(next.body.retry_after).toBe(3600);
  });

  it("voids the code when the mail cannot be sent", async () => {
    mailer.fail = true;
    const reply = await requestCode(deps, { email: EMAIL }, META);
    expect(reply.status).toBe(502);
    expect(await store.latestCode(EMAIL)).toBeNull();
  });
});

describe("verifying a code", () => {
  it("signs in with the right code and sets the 30-day cookie", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const reply = await verifyCode(deps, { email: EMAIL, code: lastCode() }, META);
    expect(reply.status).toBe(200);
    const cookie = reply.headers!["set-cookie"];
    expect(cookie).toMatch(/^vbf_session=.+; Path=\/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000$/);
    const session = await currentSession(deps, cookie.split(";")[0]);
    expect(session.status).toBe(200);
    expect(session.body.email).toBe(EMAIL);
    expect(session.body.expires_at).toBe("2026-10-23T10:00:00.000Z");
  });

  it("cannot verify the same code twice", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const code = lastCode();
    const first = await verifyCode(deps, { email: EMAIL, code }, META);
    expect(first.status).toBe(200);
    const second = await verifyCode(deps, { email: EMAIL, code }, META);
    expect(second.status).toBe(400);
    expect(second.body.error).toBe("no_code");
    expect(store.sessions.size).toBe(1);
  });

  it("refuses a code voided between fetching it and marking it used", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const code = lastCode();
    const originalBump = store.bumpAttempts.bind(store);
    store.bumpAttempts = async (codeId: number) => {
      const attempts = await originalBump(codeId);
      await store.voidCode(codeId);
      return attempts;
    };
    const reply = await verifyCode(deps, { email: EMAIL, code }, META);
    expect(reply.status).toBe(400);
    expect(reply.body.error).toBe("no_code");
    expect(store.sessions.size).toBe(0);
  });

  it("counts wrong tries and locks the code on the fifth", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const right = lastCode();
    const wrong = right === "000000" ? "111111" : "000000";
    for (const left of [4, 3, 2, 1]) {
      const reply = await verifyCode(deps, { email: EMAIL, code: wrong }, META);
      expect(reply.body).toMatchObject({ error: "wrong_code", tries_left: left });
    }
    expect((await verifyCode(deps, { email: EMAIL, code: wrong }, META)).body.error).toBe("locked");
    expect((await verifyCode(deps, { email: EMAIL, code: right }, META)).body.error).toBe("no_code");
  });

  it("refuses an expired code", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    advance(10 * 60 * 1000);
    expect((await verifyCode(deps, { email: EMAIL, code: lastCode() }, META)).body.error).toBe("expired");
  });

  it("a new code replaces the old one", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const first = lastCode();
    advance(61_000);
    await requestCode(deps, { email: EMAIL }, META);
    const second = lastCode();
    if (first !== second) {
      expect((await verifyCode(deps, { email: EMAIL, code: first }, META)).body.error).toBe("wrong_code");
    }
    expect((await verifyCode(deps, { email: EMAIL, code: second }, META)).status).toBe(200);
  });

  it("refuses a code that is not six digits", async () => {
    expect((await verifyCode(deps, { email: EMAIL, code: "12ab56" }, META)).body.error).toBe("code_format");
  });
});

describe("a blocked address", () => {
  it("cannot verify a code it already has", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const code = lastCode();
    store.blocked.add(EMAIL);
    const reply = await verifyCode(deps, { email: EMAIL, code }, META);
    expect(reply.status).toBe(403);
    expect(reply.body.error).toBe("blocked");
    expect(store.sessions.size).toBe(0);
    expect(store.log.at(-1)).toEqual({ email: EMAIL, outcome: "blocked" });
  });

  it("loses a live session once blocked", async () => {
    await requestCode(deps, { email: EMAIL }, META);
    const reply = await verifyCode(deps, { email: EMAIL, code: lastCode() }, META);
    const cookie = reply.headers!["set-cookie"].split(";")[0];
    expect((await currentSession(deps, cookie)).status).toBe(200);
    store.blocked.add(EMAIL);
    expect((await currentSession(deps, cookie)).status).toBe(401);
  });
});

describe("the session", () => {
  it("is 401 without a cookie, once revoked, and once expired", async () => {
    expect((await currentSession(deps, null)).status).toBe(401);
    await requestCode(deps, { email: EMAIL }, META);
    const reply = await verifyCode(deps, { email: EMAIL, code: lastCode() }, META);
    const cookie = reply.headers!["set-cookie"].split(";")[0];
    const [id] = [...store.sessions.keys()];
    store.sessions.get(id)!.revoked = true;
    expect((await currentSession(deps, cookie)).status).toBe(401);
    store.sessions.get(id)!.revoked = false;
    advance(30 * 24 * 60 * 60 * 1000);
    expect((await currentSession(deps, cookie)).status).toBe(401);
  });
});
