import type { BoardData } from "../components/EventBoards";
import type { Lineup, PlayerCardRow, SquadDoc } from "../types";

/** The Squad page's own filter: an age level, a distance, or both. Every section of the page follows it. */
export const LEVELS = [
  { key: "senior", label: "Senior", value: "Senior" },
  { key: "junior", label: "Junior", value: "Junior" },
  { key: "subjunior", label: "Sub Junior", value: "Sub Junior" },
] as const;
export const DISTANCES = [70, 60, 50] as const;

/** The page is viewed either by level or by distance, never both: the mode picks which, then one value of it
 *  (or all) narrows every section. */
export type SquadMode = "level" | "distance";
export interface SquadFilter { mode: SquadMode; level: string | null; distance: number | null }

/** The filter from the page's address: `?by=distance&dist=70`, or `?level=junior` (level is the default mode).
 *  A value of the other mode is ignored, and anything it does not know means all. */
export function filterOf(params: URLSearchParams): SquadFilter {
  if (params.get("by") === "distance") {
    const d = Number(params.get("dist"));
    return { mode: "distance", level: null, distance: (DISTANCES as readonly number[]).includes(d) ? d : null };
  }
  return { mode: "level", level: LEVELS.find((l) => l.key === params.get("level"))?.value ?? null, distance: null };
}

export function isFiltered(f: SquadFilter): boolean {
  return f.level !== null || f.distance !== null;
}

/** "Junior · 70 m", for headings and empty states. */
export function filterLabel(f: SquadFilter): string {
  return [f.level, f.distance !== null ? `${f.distance} m` : null].filter(Boolean).join(" · ");
}

/** The distance a category is shot at, from its key: "RM70" -> 70, "CW50" -> 50; null when the key carries none. */
export function distanceOf(category: string | null | undefined): number | null {
  const d = category ? /(\d+)$/.exec(category) : null;
  return d ? Number(d[1]) : null;
}

const mean = (xs: number[]): number | null => (xs.length ? Math.round((xs.reduce((a, b) => a + b, 0) / xs.length) * 10) / 10 : null);

/** The line-up for only the filtered archers. Team and overall ratings are the same means the publisher takes
 *  (a lane's first k, every place on the line), taken again over who is left. */
function filterLineup(lineup: Lineup, keep: (c: PlayerCardRow) => boolean, unratedKept: (name: string) => boolean,
  distanceOk: (d: number) => boolean): Lineup {
  const lanes = lineup.lanes.filter((l) => distanceOk(l.distance)).map((l) => {
    const ranked = l.ranked.filter(keep);
    return { ...l, ranked, team_ratings: Array.from({ length: lineup.max_team }, (_, i) => mean(ranked.slice(0, i + 1).map((r) => r.rating))) };
  });
  const overall: (number | null)[] = [];
  const on_line: number[] = [];
  for (let k = 1; k <= lineup.max_team; k++) {
    const places = lanes.flatMap((l) => l.ranked.slice(0, k));
    overall.push(mean(places.map((r) => r.rating)));
    on_line.push(new Set(places.map((r) => r.id)).size);
  }
  const mains = lineup.mains.filter((c) => keep(c) && distanceOk(distanceOf(c.category) ?? -1));
  const unrated = lineup.unrated.filter(unratedKept);
  return { ...lineup, lanes, mains, unrated, overall, on_line, members: mains.length + unrated.length };
}

/** The squad document with only the archers the filter keeps, in every section. An archer's level is who they are
 *  (their age level today), read from the members list; the distance is each row's own event. A row whose level or
 *  distance is not on record is dropped while that part of the filter is on, never guessed. */
export function filterSquad(doc: SquadDoc, f: SquadFilter): SquadDoc {
  if (!isFiltered(f)) return doc;
  const levelOf = new Map(doc.members.map((m) => [m.id, m.level ?? null]));
  const levelOk = (id: string) => f.level === null || levelOf.get(id) === f.level;
  const distanceOk = (d: number | null) => f.distance === null || d === f.distance;
  const rowOk = (id: string, category: string | null | undefined) => levelOk(id) && distanceOk(distanceOf(category));

  const members = doc.members.filter((m) => rowOk(m.id, m.category));
  const keptNames = new Set(members.map((m) => m.name));
  return {
    ...doc,
    members,
    events: doc.events?.filter((e) => distanceOk(distanceOf(e.key))).map((e) => ({ ...e, rows: e.rows.filter((r) => levelOk(r.id)) })),
    watch: doc.watch && {
      ...doc.watch,
      attention: doc.watch.attention.filter((w) => rowOk(w.id, w.category)),
      good: doc.watch.good.filter((w) => rowOk(w.id, w.category)),
    },
    latest: doc.latest && { ...doc.latest, rows: doc.latest.rows.filter((r) => rowOk(r.id, r.category)) },
    // The line-up names its unrated members only by name: keep one when the filtered members list does.
    lineup: doc.lineup && filterLineup(doc.lineup, (c) => levelOk(c.id), (name) => keptNames.has(name), (d) => distanceOk(d)),
    // Roster members with nothing on record have no level or event, so they belong to no filter.
    no_results: [],
    roster: members.length,
  };
}

/** The squad by level: a board per age level, each holding its members' rows from every event board they are on
 *  (so an archer rated at 60 m and 70 m appears twice, each row naming its event), best rated first. Built from
 *  the event boards already filtered, so it follows the page's filter too. Members whose level is not on record
 *  are left off. */
export function levelBoards(doc: SquadDoc, f: SquadFilter): BoardData[] {
  const levelOf = new Map(doc.members.map((m) => [m.id, m.level ?? null]));
  const rows = (doc.events ?? []).flatMap((e) => e.rows.map((r) => ({ ...r, category: e.key, event: e.label })));
  const levels = f.level !== null ? LEVELS.filter((l) => l.value === f.level) : LEVELS;
  return levels.map((l) => ({
    key: `level-${l.key}`, label: l.label,
    rows: rows.filter((r) => levelOf.get(r.id) === l.value)
      .sort((a, b) => (b.rating ?? -1) - (a.rating ?? -1) || a.name.localeCompare(b.name)),
  }));
}
