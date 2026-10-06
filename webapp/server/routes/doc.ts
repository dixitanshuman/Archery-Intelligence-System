import { getDocument } from "../data.js";
import { getPool, withRetry } from "../db.js";
import { jsonResponse } from "../http.js";
import { PgDocStore } from "../pg-store.js";
import { signInOff } from "../testing.js";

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
