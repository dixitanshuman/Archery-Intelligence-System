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

/** The distance an age level is rated at for a bow: recurve seniors and juniors at 70 m, recurve sub juniors at
 *  60 m, compound at 50 m. A junior who also shoots 60 m is still rated at 70 m on the level views. */
export function levelDistance(level: string | null | undefined, bowGender: string): number {
  if (bowGender.startsWith("C")) return 50;
  return level === "Sub Junior" ? 60 : 70;
}

const mean = (xs: number[]): number | null => (xs.length ? Math.round((xs.reduce((a, b) => a + b, 0) / xs.length) * 10) / 10 : null);

/** Team ratings, the overall squad rating and who stands on the line, for every team size, taken again over the
 *  given lanes with the same means the publisher uses (a lane's first k; every place on the line). */
function rebuild(lineup: Lineup, lanes: Lineup["lanes"]): Lineup {
  const withTeams = lanes.map((l) => ({
    ...l, team_ratings: Array.from({ length: lineup.max_team }, (_, i) => mean(l.ranked.slice(0, i + 1).map((r) => r.rating))),
  }));
  const overall: (number | null)[] = [];
  const on_line: number[] = [];
  for (let k = 1; k <= lineup.max_team; k++) {
    const places = withTeams.flatMap((l) => l.ranked.slice(0, k));
    overall.push(mean(places.map((r) => r.rating)));
    on_line.push(new Set(places.map((r) => r.id)).size);
  }
  return { ...lineup, lanes: withTeams, overall, on_line };
}

/** The line-up for only the filtered archers. */
function filterLineup(lineup: Lineup, keep: (c: PlayerCardRow) => boolean, unratedKept: (name: string) => boolean,
  distanceOk: (d: number) => boolean): Lineup {
  const lanes = lineup.lanes.filter((l) => distanceOk(l.distance)).map((l) => ({ ...l, ranked: l.ranked.filter(keep) }));
  const mains = lineup.mains.filter((c) => keep(c) && distanceOk(distanceOf(c.category) ?? -1));
  const unrated = lineup.unrated.filter(unratedKept);
  return { ...rebuild(lineup, lanes), mains, unrated, members: mains.length + unrated.length };
}


/** One lane from several: every card once (an archer on two of them keeps their better card), best rated first. */
function merged(cards: PlayerCardRow[]): PlayerCardRow[] {
  const best = new Map<string, PlayerCardRow>();
  for (const c of [...cards].sort((a, b) => b.rating - a.rating || a.name.localeCompare(b.name))) {
    if (!best.has(c.id)) best.set(c.id, c);
  }
  return [...best.values()];
}

/** The range laid out by age level and event: for each level (Senior, Junior, Sub Junior) the same four lanes in the
 *  same order, Recurve Men, Recurve Women, Compound Men, Compound Women, so the columns line up level under level.
 *  A lane holds that level's archers from every event of its bow and gender (a junior at 60 m and 70 m once, with
 *  their better card); a lane with nobody stays, as open spots. Team ratings, the overall squad rating and who
 *  stands on the line are taken again. `only` keeps one level (the page's filter). */
export function levelLanes(lineup: Lineup, levelOf: Map<string, string | null>, only: string | null = null): Lineup {
  const all = [...lineup.lanes.flatMap((l) => l.ranked), ...lineup.mains];
  const levels = only !== null ? LEVELS.filter((l) => l.value === only) : LEVELS;
  const lanes = levels.flatMap((lv) => BOW_GENDERS.map(([code, label]) => ({
    key: `${lv.key}-${code}`, label: `${label} ${lv.label}`, distance: 0, tag: label, level: lv.label, team_ratings: [],
    ranked: merged(all.filter((c) => levelOf.get(c.id) === lv.value && c.category === `${code}${levelDistance(lv.value, code)}`)),
  })));
  // Each archer once: their card at their level's distance. Anyone with a level but no rating there is named as
  // not yet rated at it, rather than shown with a card from another distance.
  const placed = new Set(lanes.flatMap((l) => l.ranked.map((c) => c.id)));
  const mains = merged(lanes.flatMap((l) => l.ranked));
  const keptLevel = (id: string) => levels.some((lv) => lv.value === levelOf.get(id));
  const missing = merged(all).filter((c) => !placed.has(c.id) && keptLevel(c.id))
    .map((c) => `${c.name} (not rated at ${levelDistance(levelOf.get(c.id), c.category)} m as a ${(levelOf.get(c.id) ?? "").toLowerCase()} yet)`);
  const noLevel = merged(lineup.mains).filter((c) => !levelOf.get(c.id) && only === null);
  return { ...rebuild(lineup, lanes), mains: [...mains, ...noLevel], unrated: [...lineup.unrated, ...missing.sort()] };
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

const BOW_GENDERS = [["RM", "Recurve Men"], ["RW", "Recurve Women"], ["CM", "Compound Men"], ["CW", "Compound Women"]] as const;

/** The squad by level: for each age level, a board per bow and gender (Recurve Men, Recurve Women, Compound Men,
 *  Compound Women), each holding its members' rows from every event board of that bow and gender (a junior at 60 m
 *  and 70 m appears twice, each row naming its event), best rated first. Built from the event boards already
 *  filtered, so it follows the page's filter too. Boards with nobody on them are left out; members whose level is
 *  not on record are left off. */
export function levelBoards(doc: SquadDoc, f: SquadFilter): { level: string; boards: BoardData[] }[] {
  const levelOf = new Map(doc.members.map((m) => [m.id, m.level ?? null]));
  const rows = (doc.events ?? []).flatMap((e) => e.rows.map((r) => ({ ...r, category: e.key, event: e.label })));
  const levels = f.level !== null ? LEVELS.filter((l) => l.value === f.level) : LEVELS;
  return levels.map((l) => ({
    level: l.label,
    boards: BOW_GENDERS.map(([code, label]) => {
      const want = `${code}${levelDistance(l.value, code)}`;
      const mine = rows.filter((r) => levelOf.get(r.id) === l.value && r.category.startsWith(code));
      const rated = mine.filter((r) => r.category === want);
      const has = new Set(rated.map((r) => r.id));
      // Rated only at another distance: listed once, unrated, so nobody drops off and no other distance's rating shows.
      const other = [...new Map(mine.filter((r) => !has.has(r.id)).map((r) => [r.id, r])).values()].map((r) => ({
        ...r, rating: null, rank: null, rise: null, provisional: false, band: "unrated" as const,
        event: `not rated at ${levelDistance(l.value, code)} m as a ${l.value.toLowerCase()} yet`,
      }));
      return {
        key: `level-${l.key}-${code}`, label,
        rows: [...rated, ...other].sort((a, b) => (b.rating ?? -1) - (a.rating ?? -1) || a.name.localeCompare(b.name)),
      };
    }).filter((b) => b.rows.length > 0),
  }));
}
