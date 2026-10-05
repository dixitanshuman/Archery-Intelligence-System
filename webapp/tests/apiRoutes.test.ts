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
