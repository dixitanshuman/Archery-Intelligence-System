import type { NationalRankingDoc, RankingEvent } from "../types";

/** The AAI national ranking (indianarchery.org/rules, point 3) for any month. The publisher settles who finished
 *  where in each counted event; this adds the points up: base points x position % x period multiplier, best four. */

/** "full" counts every event in the rule's 24 months. "aai" counts what the AAI's own list does, which started
 *  afresh with the 2026-27 season. */
export type Scope = "full" | "aai";
export const RANK_CATEGORIES = [
  { key: "RM", label: "Recurve Men" }, { key: "RW", label: "Recurve Women" },
  { key: "CM", label: "Compound Men" }, { key: "CW", label: "Compound Women" },
] as const;

export interface Counted {
  event: RankingEvent; position: number; raw: number; multiplier: number; points: number;
  /** One of the best four, so part of the total. */
  counts: boolean;
}
export interface RankRow { id: string; name: string; state: string | null; rank: number; points: number; events: Counted[] }
export interface RankPoint { edition: string; rank: number | null; points: number | null; of: number }

const iso = (d: Date): string => d.toISOString().slice(0, 10);

function addMonths(day: string, months: number): string {
  const [y, m, d] = day.split("-").map(Number);
  const last = new Date(Date.UTC(y, m - 1 + months + 1, 0)).getUTCDate();
  return iso(new Date(Date.UTC(y, m - 1 + months, Math.min(d, last))));
}

function firstMonday(year: number, month: number): string {
  const first = new Date(Date.UTC(year, month, 1)).getUTCDay();
  return iso(new Date(Date.UTC(year, month, 1 + ((8 - first) % 7))));
}

/** Every edition so far, oldest first: the first Monday of each month, from the first one with a result behind it. */
export function editions(doc: NationalRankingDoc, today: string, scope: Scope = "full"): string[] {
  const ends = doc.events.map((e) => e.ended).filter((d) => scope === "full" || d >= doc.rule.aai_since).sort();
  if (ends.length === 0) return [];
  const [y, m] = ends[0].split("-").map(Number);
  const out: string[] = [];
  for (let k = 0; ; k += 1) {
    const day = firstMonday(y, m - 1 + k);
    if (day > today) return out;
    if (day > ends[0]) out.push(day);
  }
}

/** The edition in force on a day: the latest one out by then, or null before the first. */
export function editionOn(all: string[], day: string): string | null {
  return all.filter((e) => e <= day).pop() ?? null;
}

/** What an event is still worth in an edition: 1 for its first 12 months, then less, then nothing. Null when it
 *  wasn't over yet. */
export function multiplierAt(doc: NationalRankingDoc, ended: string, edition: string): number | null {
  if (ended >= edition) return null;
  return doc.rule.periods.find(([months]) => edition < addMonths(ended, months))?.[1] ?? 0;
}

function percent(doc: NationalRankingDoc, position: number): number {
  const index = position <= 8 ? position - 1 : position <= 16 ? 8 : position <= 32 ? 9 : 10;
  return doc.rule.pct[index];
}

const cache = new WeakMap<NationalRankingDoc, Map<string, RankRow[]>>();

/** One bow and gender's ranking in one edition, best first. Level totals share a rank, and the next is skipped. */
export function rankingAt(doc: NationalRankingDoc, category: string, edition: string, scope: Scope = "full"): RankRow[] {
  const kept = cache.get(doc) ?? new Map<string, RankRow[]>();
  cache.set(doc, kept);
  const key = `${category}|${edition}|${scope}`;
  const known = kept.get(key);
  if (known) return known;

  const byArcher = new Map<string, Counted[]>();
  for (const event of doc.events) {
    if (event.category !== category || (scope === "aai" && event.ended < doc.rule.aai_since)) continue;
    const multiplier = multiplierAt(doc, event.ended, edition);
    if (!multiplier) continue;
    for (const [id, position] of event.places) {
      const raw = (doc.rule.base[String(event.group)] * percent(doc, position)) / 100;
      const list = byArcher.get(id) ?? [];
      list.push({ event, position, raw, multiplier, points: raw * multiplier, counts: false });
      byArcher.set(id, list);
    }
  }
  const rows = [...byArcher].map(([id, events]) => {
    events.sort((a, b) => b.points - a.points || b.event.ended.localeCompare(a.event.ended));
    events.forEach((e, i) => { e.counts = i < doc.rule.best_of; });
    // Points come in steps of 1/16, so a sum of four is exact and level totals compare equal.
    const points = events.filter((e) => e.counts).reduce((sum, e) => sum + e.points, 0);
    const [name, state] = doc.people[id] ?? [id, null];
    return { id, name, state, rank: 0, points, events };
  });
  rows.sort((a, b) => b.points - a.points || a.name.localeCompare(b.name));
  rows.forEach((r, i) => { r.rank = i > 0 && rows[i - 1].points === r.points ? rows[i - 1].rank : i + 1; });
  kept.set(key, rows);
  return rows;
}

/** An archer's place in every edition from the first they were ranked in; a null rank is a month off the list. */
export function rankHistory(doc: NationalRankingDoc, id: string, category: string, today: string,
  scope: Scope = "full"): RankPoint[] {
  const points = editions(doc, today, scope).map((edition) => {
    const rows = rankingAt(doc, category, edition, scope);
    const mine = rows.find((r) => r.id === id);
    return { edition, rank: mine?.rank ?? null, points: mine?.points ?? null, of: rows.length };
  });
  const first = points.findIndex((p) => p.rank !== null);
  return first < 0 ? [] : points.slice(first);
}

export interface SinceJoining {
  joined: string | null;
  /** The edition in force the day they joined; null when they weren't ranked, or joined before the first edition. */
  at: RankPoint | null;
  now: RankPoint | null;
  best: RankPoint | null;
  /** Places gained since joining: positive is up the list. */
  gained: number | null;
}

/** Where an archer stood when they joined VBF, their best edition since, and now. */
export function sinceJoining(history: RankPoint[], joined: string | null): SinceJoining {
  const ranked = history.filter((p) => p.rank !== null);
  const before = joined === null ? undefined : history.filter((p) => p.edition <= joined).pop();
  const at = before && before.rank !== null ? before : null;
  const last = history[history.length - 1];
  const now = last && last.rank !== null ? last : null;
  const since = ranked.filter((p) => joined === null || p.edition > joined);
  const best = since.reduce<RankPoint | null>((b, p) => (b === null || (p.rank as number) < (b.rank as number) ? p : b), null);
  return { joined, at, now, best, gained: at && now ? (at.rank as number) - (now.rank as number) : null };
}

export function positionLabel(position: number): string {
  if (position <= 8) return `${position}${position === 1 ? "st" : position === 2 ? "nd" : position === 3 ? "rd" : "th"}`;
  return position <= 16 ? "last 16" : position <= 32 ? "last 32" : "last 64";
}

/** Points as the AAI prints them: whole when whole, otherwise the decimals they have. */
export const fmtRankPoints = (v: number): string => String(Math.round(v * 100) / 100);

export const today = (): string => {
  const d = new Date();
  return iso(new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())));
};
