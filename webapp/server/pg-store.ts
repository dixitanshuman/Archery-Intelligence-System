import type pg from "pg";
import type { AuthStore, CodeRow, DocHit, DocStore, Outcome, RecentCodes } from "./store.js";

type Queryable = pg.Pool | pg.PoolClient;

export class PgAuthStore implements AuthStore {
  constructor(private readonly db: Queryable, private readonly pool?: pg.Pool) {}

  async isBlocked(email: string): Promise<boolean> {
    const { rowCount } = await this.db.query("select 1 from webapp_auth.blocked where email = $1", [email]);
    return (rowCount ?? 0) > 0;
  }

  async recentCodes(email: string, since: Date): Promise<RecentCodes> {
    const { rows } = await this.db.query(
      `select count(*)::int as n, max(created_at) as last_at, min(created_at) as oldest_at
         from webapp_auth.login_codes where email = $1 and created_at > $2`, [email, since]);
    return { count: rows[0].n, lastAt: rows[0].last_at, oldestAt: rows[0].oldest_at };
  }

  async recentCodesFromIp(ip: string, since: Date): Promise<number> {
    const { rows } = await this.db.query(
      "select count(*)::int as n from webapp_auth.login_codes where ip = $1 and created_at > $2", [ip, since]);
    return rows[0].n;
  }

  async recentCodesSiteWide(since: Date): Promise<number> {
    const { rows } = await this.db.query(
      "select count(*)::int as n from webapp_auth.login_codes where created_at > $1", [since]);
    return rows[0].n;
  }

  async insertCode(email: string, codeHash: string, expiresAt: Date, ip: string | null): Promise<number> {
    await this.db.query(
      `update webapp_auth.login_codes set voided_at = now()
        where email = $1 and used_at is null and voided_at is null`, [email]);
    const { rows } = await this.db.query(
      `insert into webapp_auth.login_codes (email, code_hash, expires_at, ip)
       values ($1, $2, $3, $4) returning code_id`, [email, codeHash, expiresAt, ip]);
    return Number(rows[0].code_id);
  }

  async voidCode(codeId: number): Promise<void> {
    await this.db.query("update webapp_auth.login_codes set voided_at = now() where code_id = $1", [codeId]);
  }

  async deleteCodesBefore(cutoff: Date): Promise<void> {
    await this.db.query("delete from webapp_auth.login_codes where created_at < $1", [cutoff]);
  }

  async latestCode(email: string): Promise<CodeRow | null> {
    const { rows } = await this.db.query(
      `select code_id, code_hash, expires_at, attempts from webapp_auth.login_codes
        where email = $1 and used_at is null and voided_at is null
        order by created_at desc limit 1`, [email]);
    const r = rows[0];
    return r ? { codeId: Number(r.code_id), codeHash: r.code_hash, expiresAt: r.expires_at, attempts: r.attempts } : null;
  }

  async bumpAttempts(codeId: number): Promise<number | null> {
    const { rows } = await this.db.query(
      `update webapp_auth.login_codes set attempts = attempts + 1
        where code_id = $1 and used_at is null and voided_at is null
        returning attempts`, [codeId]);
    return rows[0] ? rows[0].attempts : null;
  }

  async markUsed(codeId: number): Promise<boolean> {
    const { rowCount } = await this.db.query(
      `update webapp_auth.login_codes set used_at = now()
        where code_id = $1 and used_at is null and voided_at is null
        returning code_id`, [codeId]);
    return (rowCount ?? 0) > 0;
  }

  async createSession(email: string, expiresAt: Date): Promise<string> {
    const { rows } = await this.db.query(
      "insert into webapp_auth.sessions (email, expires_at) values ($1, $2) returning session_id", [email, expiresAt]);
    return rows[0].session_id;
  }

  async findSession(sessionId: string, now: Date): Promise<{ email: string; expiresAt: Date } | null> {
    const { rows } = await this.db.query(
      `select email, expires_at from webapp_auth.sessions s
        where s.session_id = $1::uuid and s.revoked_at is null and s.expires_at > $2
          and not exists (select 1 from webapp_auth.blocked b where b.email = s.email)`, [sessionId, now]);
    return rows[0] ? { email: rows[0].email, expiresAt: rows[0].expires_at } : null;
  }

  async logSignIn(email: string, outcome: Outcome, ip: string | null, userAgent: string | null): Promise<void> {
    await this.db.query(
      "insert into webapp_auth.sign_ins (email, outcome, ip, user_agent) values ($1, $2, $3, $4)",
      [email, outcome, ip, userAgent?.slice(0, 300) ?? null]);
  }

  async recentFailedPasswords(network: string, since: Date): Promise<number> {
    const { rows } = await this.db.query(
      `select count(*)::int as n from webapp_auth.password_attempts
        where ip <<= $1::inet and at > $2`, [network, since]);
    return rows[0].n;
  }

  async recordFailedPassword(ip: string, pruneBefore: Date): Promise<void> {
    await this.db.query("insert into webapp_auth.password_attempts (ip) values ($1)", [ip]);
    await this.db.query("delete from webapp_auth.password_attempts where at < $1", [pruneBefore]);
  }

  async withAddressLock<T>(email: string, work: (store: AuthStore) => Promise<T>): Promise<T> {
    if (!this.pool) throw new Error("withAddressLock needs the pool");
    const client = await this.pool.connect();
    try {
      await client.query("begin");
      await client.query("set local idle_in_transaction_session_timeout = '15s'");
      await client.query("select pg_advisory_xact_lock(hashtext($1))", [email]);
      const result = await work(new PgAuthStore(client));
      await client.query("commit");
      return result;
    } catch (error) {
      await client.query("rollback");
      throw error;
    } finally {
      client.release();
    }
  }
}

const DOC_SQL = `
  select exists (select 1 from webapp_auth.sessions s
                  where s.session_id = $4::uuid and s.revoked_at is null and s.expires_at > now()
                    and not exists (select 1 from webapp_auth.blocked b where b.email = s.email)) as ok,
         (select json_build_object('doc', d.doc::text, 'run', d.run_id)
            from webapp.documents d
           where d.kind = $1 and d.key = $2 and d.filter = $3) as hit`;

const OPEN_DOC_SQL = `
  select d.doc::text as doc, d.run_id as run
    from webapp.documents d
   where d.kind = $1 and d.key = $2 and d.filter = $3`;

export class PgDocStore implements DocStore {
  constructor(private readonly db: Queryable) {}

  async fetch(sessionId: string, kind: string, key: string, filter: string): Promise<{ ok: boolean; hit: DocHit | null }> {
    const { rows } = await this.db.query(DOC_SQL, [kind, key, filter, sessionId]);
    return { ok: rows[0].ok, hit: rows[0].hit };
  }

  async fetchOpen(kind: string, key: string, filter: string): Promise<DocHit | null> {
    const { rows } = await this.db.query(OPEN_DOC_SQL, [kind, key, filter]);
    return rows[0] ? { doc: rows[0].doc, run: Number(rows[0].run) } : null;
  }
}
