import { describe, expect, it, vi } from "vitest";
import { ConsoleMailer, GmailMailer, mailerFromEnv, rawMessage } from "../netlify/lib/mail";

describe("mailerFromEnv", () => {
  it("allows console mail only under netlify dev", () => {
    expect(() => mailerFromEnv({ MAIL_MODE: "console" })).toThrow(/netlify dev/);
    expect(mailerFromEnv({ MAIL_MODE: "console", NETLIFY_DEV: "true" })).toBeInstanceOf(ConsoleMailer);
  });
  it("needs every Gmail setting", () => {
    expect(() => mailerFromEnv({ GMAIL_CLIENT_ID: "a" })).toThrow(/GMAIL_CLIENT_SECRET/);
  });
});

describe("the message", () => {
  it("puts the code in the subject and addresses the recipient", () => {
    const decoded = Buffer.from(rawMessage("me@vijayibharat.org", "you@vijayibharat.org", "042917"), "base64url").toString("utf-8");
    expect(decoded).toContain("From: me@vijayibharat.org\r\n");
    expect(decoded).toContain("To: you@vijayibharat.org\r\n");
    expect(decoded).toContain("Subject: VBF's BullsAi sign-in code: 042917\r\n");
    expect(decoded).toContain("expires in 10 minutes");
  });
});

describe("GmailMailer", () => {
  it("swaps the refresh token once, then sends with it", async () => {
    const fetch = vi.fn(async (url: string | URL | Request, _init?: RequestInit) => {
      if (String(url).includes("oauth2")) {
        return new Response(JSON.stringify({ access_token: "tok", expires_in: 3600 }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    const mailer = new GmailMailer({ clientId: "c", clientSecret: "s", refreshToken: "r", sender: "me@vijayibharat.org", fetch: fetch as unknown as typeof globalThis.fetch });
    await mailer.sendCode("you@vijayibharat.org", "123456");
    await mailer.sendCode("you@vijayibharat.org", "654321");
    const urls = fetch.mock.calls.map((c) => String(c[0]));
    expect(urls.filter((u) => u.includes("oauth2"))).toHaveLength(1);
    expect(urls.filter((u) => u.includes("messages/send"))).toHaveLength(2);
    const sendInit = fetch.mock.calls[1][1] as RequestInit;
    expect((sendInit.headers as Record<string, string>).authorization).toBe("Bearer tok");
  });
  it("times out both fetches instead of hanging forever", async () => {
    const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
      expect(init?.signal).toBeInstanceOf(AbortSignal);
      if (String(url).includes("oauth2")) {
        return new Response(JSON.stringify({ access_token: "tok", expires_in: 3600 }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    const mailer = new GmailMailer({ clientId: "c", clientSecret: "s", refreshToken: "r", sender: "me@vijayibharat.org", fetch: fetch as unknown as typeof globalThis.fetch });
    await mailer.sendCode("you@vijayibharat.org", "123456");
    expect(fetch).toHaveBeenCalledTimes(2);
  });
  it("fails loudly when Gmail refuses", async () => {
    const fetch = vi.fn(async (_url: string | URL | Request, _init?: RequestInit) => new Response("no", { status: 401 }));
    const mailer = new GmailMailer({ clientId: "c", clientSecret: "s", refreshToken: "r", sender: "me@vijayibharat.org", fetch: fetch as unknown as typeof globalThis.fetch });
    await expect(mailer.sendCode("you@vijayibharat.org", "123456")).rejects.toThrow(/token exchange failed: 401/);
  });
});
