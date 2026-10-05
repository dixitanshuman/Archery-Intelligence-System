import pg from "pg";

let pool: pg.Pool | null = null;

/** One small pool per function instance, reused while it stays warm. */
export function getPool(): pg.Pool {
  if (pool) return pool;
  const connectionString = process.env.DATABASE_URL;
  if (!connectionString) throw new Error("DATABASE_URL is not set");
  pool = new pg.Pool({ connectionString, max: 2, idleTimeoutMillis: 30_000, connectionTimeoutMillis: 10_000 });
  pool.on("error", () => { pool = null; });
  return pool;
}

const RETRYABLE = new Set(["ECONNRESET", "ECONNREFUSED", "ETIMEDOUT", "57P01", "57P03", "08001", "08006"]);

export function isConnectionError(error: unknown): boolean {
  const code = (error as { code?: string } | null)?.code;
  const message = error instanceof Error ? error.message : "";
  return (code !== undefined && RETRYABLE.has(code)) ||
    /Connection terminated|timeout exceeded when trying to connect/i.test(message);
}

/** Retry once on a dropped or refused connection: a sleeping Neon compute is waking. */
export async function withRetry<T>(work: () => Promise<T>): Promise<T> {
  try {
    return await work();
  } catch (error) {
    if (!isConnectionError(error)) throw error;
    pool = null;
    return work();
  }
}
