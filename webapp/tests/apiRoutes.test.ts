import { afterEach, describe, expect, it, vi } from "vitest";
import auth from "../api/auth/[...rest]";
import doc from "../api/doc/[...rest]";

// The 401 contract is reached through currentSession, which builds its dependencies
// before it looks at the cookie. A signed-out request never touches the store, so
// stand-ins for the pool and the store are enough; no database is involved.
vi.mock("../server/db", () => ({ getPool: () => ({}) }));
vi.mock("../server/pg-store", () => ({ PgAuthStore: class {} }));

afterEach(() => { vi.unstubAllEnvs(); });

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

  // `/api/auth/nonsense` 404s in every mode, so it cannot show gating. These can: each
  // path is a real route that exists in one mode and is hidden in the other.
  describe("in password mode", () => {
    it.each(["/api/auth/request-code", "/api/auth/verify"])("hides %s", async (path) => {
      vi.stubEnv("AUTH_MODE", "password");
      const res = await auth(post(path, { email: "a@example.test", code: "123456" }));
      expect(res.status).toBe(404);
      expect(await res.json()).toEqual({ error: "not_found" });
    });
  });

  describe("in email mode", () => {
    it.each([["set to email", "email"], ["unset", undefined]] as const)("hides /api/auth/password with AUTH_MODE %s", async (_label, mode) => {
      vi.stubEnv("AUTH_MODE", mode);
      const res = await auth(post("/api/auth/password", { password: "x" }));
      expect(res.status).toBe(404);
      expect(await res.json()).toEqual({ error: "not_found" });
    });
  });

  // useSession reads `mode` off this 401 to pick the password form or the email form.
  // If it went missing, every visitor would be shown the email form.
  describe("GET /api/auth/session while signed out", () => {
    const session = () => auth(new Request("https://example.test/api/auth/session"));

    it.each(["password", "email"] as const)("is a 401 that says the mode is %s", async (mode) => {
      vi.stubEnv("AUTH_MODE", mode);
      vi.stubEnv("SESSION_SECRET", "s".repeat(32));
      vi.stubEnv("CODE_SECRET", "c".repeat(32));
      const res = await session();
      expect(res.status).toBe(401);
      expect(await res.json()).toEqual({ error: "signin", mode });
    });

    it("says email when AUTH_MODE is unset", async () => {
      vi.stubEnv("AUTH_MODE", undefined);
      vi.stubEnv("SESSION_SECRET", "s".repeat(32));
      vi.stubEnv("CODE_SECRET", "c".repeat(32));
      const res = await session();
      expect(res.status).toBe(401);
      expect((await res.json()).mode).toBe("email");
    });

    it("needs no CODE_SECRET in password mode, which never sends a code", async () => {
      vi.stubEnv("AUTH_MODE", "password");
      vi.stubEnv("SESSION_SECRET", "s".repeat(32));
      vi.stubEnv("CODE_SECRET", undefined);
      const res = await session();
      expect(res.status).toBe(401);
      expect((await res.json()).mode).toBe("password");
    });
  });
});

describe("the doc route", () => {
  it("is a handler taking a Request", () => {
    expect(typeof doc).toBe("function");
  });
});
