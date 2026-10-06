import { rateNetwork } from "../server/ip";
import type { AuthStore, CodeRow, DocHit, DocStore, Outcome, RecentCodes } from "../server/store";

interface StoredCode extends CodeRow { email: string; createdAt: Date; usedAt: Date | null; voidedAt: Date | null; ip: string | null }

/** The AuthStore contract in memory, so the sign-in rules are tested without Postgres. */
export class FakeAuthStore implements AuthStore {
  codes: StoredCode[] = [];
  sessions = new Map<string, { email: string; expiresAt: Date; revoked: boolean }>();
  blocked = new Set<string>();
  log: { email: string; outcome: Outcome }[] = [];
  private nextId = 1;
  passwordAttempts: { at: Date; ip: string }[] = [];
  /** Keys passed to withAddressLock, so a test can prove which lock a path asked for. */
  locks: string[] = [];

  constructor(private readonly clock: () => Date) {}

  async isBlocked(email: string) { return this.blocked.has(email); }

  async recentCodes(email: string, since: Date): Promise<RecentCodes> {
    const times = this.codes.filter((c) => c.email === email && c.createdAt > since).map((c) => c.createdAt.getTime());
    return {
      count: times.length,
      lastAt: times.length ? new Date(Math.max(...times)) : null,
      oldestAt: times.length ? new Date(Math.min(...times)) : null,
    };
  }

  async insertCode(email: string, codeHash: string, expiresAt: Date, ip: string | null) {
    for (const c of this.codes) if (c.email === email && !c.usedAt && !c.voidedAt) c.voidedAt = this.clock();
    const codeId = this.nextId++;
    this.codes.push({ codeId, email, codeHash, expiresAt, attempts: 0, createdAt: this.clock(), usedAt: null, voidedAt: null, ip });
    return codeId;
  }

  async recentCodesFromIp(ip: string, since: Date): Promise<number> {
    return this.codes.filter((c) => c.ip === ip && c.createdAt > since).length;
  }

  async recentCodesSiteWide(since: Date): Promise<number> {
    return this.codes.filter((c) => c.createdAt > since).length;
  }

  async voidCode(codeId: number) { const c = this.find(codeId); if (c) c.voidedAt = this.clock(); }
  async deleteCodesBefore(cutoff: Date) { this.codes = this.codes.filter((c) => c.createdAt >= cutoff); }

  async latestCode(email: string) {
    const open = this.codes.filter((c) => c.email === email && !c.usedAt && !c.voidedAt);
    open.sort((a, b) => b.createdAt.getTime() - a.createdAt.getTime());
    const c = open[0];
    return c ? { codeId: c.codeId, codeHash: c.codeHash, expiresAt: c.expiresAt, attempts: c.attempts } : null;
  }

  async bumpAttempts(codeId: number) {
    const c = this.find(codeId);
    if (!c || c.usedAt || c.voidedAt) return null;
    c.attempts += 1;
    return c.attempts;
  }

  async markUsed(codeId: number) {
    const c = this.find(codeId);
    if (!c || c.usedAt || c.voidedAt) return false;
    c.usedAt = this.clock();
    return true;
  }

  async createSession(email: string, expiresAt: Date) {
    const id = `00000000-0000-4000-8000-${String(this.sessions.size + 1).padStart(12, "0")}`;
    this.sessions.set(id, { email, expiresAt, revoked: false });
    return id;
  }

  async findSession(sessionId: string, now: Date) {
    const s = this.sessions.get(sessionId);
    if (!s || s.revoked || s.expiresAt <= now || this.blocked.has(s.email)) return null;
    return { email: s.email, expiresAt: s.expiresAt };
  }

  async logSignIn(email: string, outcome: Outcome) { this.log.push({ email, outcome }); }

  async recentFailedPasswords(network: string, since: Date): Promise<number> {
    return this.passwordAttempts.filter(
      (a) => a.at > since && (a.ip === network || rateNetwork(a.ip) === network)).length;
  }

  async recordFailedPassword(ip: string, pruneBefore: Date): Promise<void> {
    this.passwordAttempts.push({ at: this.clock(), ip });
    this.passwordAttempts = this.passwordAttempts.filter((a) => a.at >= pruneBefore);
  }
  async withAddressLock<T>(key: string, work: (store: AuthStore) => Promise<T>): Promise<T> {
    this.locks.push(key);
    return work(this);
  }

  private find(codeId: number) { return this.codes.find((c) => c.codeId === codeId); }
}

export class FakeDocStore implements DocStore {
  constructor(private readonly live: Set<string>, private readonly docs: Map<string, DocHit>) {}
  async fetch(sessionId: string, kind: string, key: string, filter: string) {
    return { ok: this.live.has(sessionId), hit: this.docs.get(`${kind}|${key}|${filter}`) ?? null };
  }
  async fetchOpen(kind: string, key: string, filter: string) {
    return this.docs.get(`${kind}|${key}|${filter}`) ?? null;
  }
}
