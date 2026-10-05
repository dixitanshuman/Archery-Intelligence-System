/** What sign-in and the data function need from the database, and nothing more. */
export type Outcome =
  | "code_sent" | "signed_in" | "wrong_code" | "expired" | "locked"
  | "refused_domain" | "blocked" | "rate_limited" | "send_failed";

export interface CodeRow { codeId: number; codeHash: string; expiresAt: Date; attempts: number }
export interface RecentCodes { count: number; lastAt: Date | null; oldestAt: Date | null }

export interface AuthStore {
  isBlocked(email: string): Promise<boolean>;
  recentCodes(email: string, since: Date): Promise<RecentCodes>;
  recentCodesFromIp(ip: string, since: Date): Promise<number>;
  recentCodesSiteWide(since: Date): Promise<number>;
  /** Voids the address's earlier unused codes, then stores this one. */
  insertCode(email: string, codeHash: string, expiresAt: Date, ip: string | null): Promise<number>;
  voidCode(codeId: number): Promise<void>;
  deleteCodesBefore(cutoff: Date): Promise<void>;
  /** The newest code neither used nor voided, expired or not. */
  latestCode(email: string): Promise<CodeRow | null>;
  /** Raises the attempt count and returns it, in one statement; null if the code was used or voided first. */
  bumpAttempts(codeId: number): Promise<number | null>;
  /** Marks it used; false if it was already used or voided, so it works only once. */
  markUsed(codeId: number): Promise<boolean>;
  createSession(email: string, expiresAt: Date): Promise<string>;
  findSession(sessionId: string, now: Date): Promise<{ email: string; expiresAt: Date } | null>;
  logSignIn(email: string, outcome: Outcome, ip: string | null, userAgent: string | null): Promise<void>;
  /**
   * Failed guesses at the shared password from this address in the window.
   * `network` is `rateNetwork(ip)`: an IPv4 address, or an IPv6 /64.
   */
  recentFailedPasswords(network: string, since: Date): Promise<number>;
  /** Records one failure against the real address, and drops rows older than `pruneBefore`. */
  recordFailedPassword(ip: string, pruneBefore: Date): Promise<void>;
  /** Runs `work` in one transaction holding an advisory lock on the address. */
  withAddressLock<T>(email: string, work: (store: AuthStore) => Promise<T>): Promise<T>;
}

export interface DocHit { doc: string; run: number }

export interface DocStore {
  /** One query: is the session live, and the document if it exists. */
  fetch(sessionId: string, kind: string, key: string, filter: string): Promise<{ ok: boolean; hit: DocHit | null }>;
  /** The document with no session check: only for sign-in switched off in local testing. */
  fetchOpen(kind: string, key: string, filter: string): Promise<DocHit | null>;
}
