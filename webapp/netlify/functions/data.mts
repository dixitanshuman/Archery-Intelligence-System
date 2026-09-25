import type { Config } from "@netlify/functions";
import { getDocument } from "../lib/data";
import { getPool, withRetry } from "../lib/db";
import { jsonResponse } from "../lib/http";
import { PgDocStore } from "../lib/pg-store";
import { signInOff } from "../lib/testing";

export default async (req: Request): Promise<Response> => {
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
};

export const config: Config = { path: "/api/doc/*" };
