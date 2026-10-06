import { isIP } from "node:net";

/**
 * The client's address, from the proxy that fronts the function.
 *
 * Netlify handed this over as `context.ip`; Vercel puts it in `x-forwarded-for`,
 * whose first hop is the client and whose later hops are proxies. Validated with
 * `net.isIP` because the value reaches an `inet` column, where anything else is a
 * 500 rather than a refusal. `net.isIP` accepts IPv6 zone identifiers (fe80::1%eth0),
 * which `inet` rejects, so we must guard against them.
 */
export function clientIp(headers: Headers): string | null {
  const first = (headers.get("x-forwarded-for") ?? "").split(",")[0].trim();
  if (first && isIP(first) && !first.includes("%")) return first;
  const real = (headers.get("x-real-ip") ?? "").trim();
  return real && isIP(real) && !real.includes("%") ? real : null;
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
  if (isIP(ip) !== 6 || ip.includes(".")) return ip;
  const full = expand(ip).toLowerCase();
  // An IPv4-mapped address is one host, not a /64 of them. The dotted form
  // (::ffff:1.2.3.4) is caught above; this catches the same range written in hex
  // (::ffff:102:304), in upper case, or with the zero groups spelled out.
  if (full.startsWith("0000:0000:0000:0000:0000:ffff:")) return ip;
  return `${full.split(":").slice(0, 4).join(":")}::/64`;
}
