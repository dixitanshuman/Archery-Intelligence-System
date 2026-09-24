/** Only VBF addresses sign in. Checked on the server; the page's own check is a courtesy. */
export const DOMAIN = "vijayibharat.org";

export type AddressResult = { ok: true; email: string } | { ok: false; reason: "empty" | "format" | "domain" };

const LOCAL_PART = /^[a-z0-9._%+-]+$/;

export function normaliseAddress(input: unknown): AddressResult {
  const text = typeof input === "string" ? input.trim().toLowerCase() : "";
  if (!text) return { ok: false, reason: "empty" };
  const parts = text.split("@");
  if (parts.length !== 2) return { ok: false, reason: "format" };
  const [local, domain] = parts;
  if (!local || !LOCAL_PART.test(local) || !domain || /\s/.test(domain)) return { ok: false, reason: "format" };
  if (domain !== DOMAIN) return { ok: false, reason: "domain" };
  return { ok: true, email: `${local}@${domain}` };
}
