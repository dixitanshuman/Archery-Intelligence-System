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
