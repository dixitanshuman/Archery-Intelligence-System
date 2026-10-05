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
