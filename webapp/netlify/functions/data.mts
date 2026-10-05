import type { Config } from "@netlify/functions";
import { getDocument } from "../../server/data";
import { getPool, withRetry } from "../../server/db";
import { jsonResponse } from "../../server/http";
import { PgDocStore } from "../../server/pg-store";
import { signInOff } from "../../server/testing";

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
