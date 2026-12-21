import type { SquadMember } from "../types";

/** The ways the Members table can be split. Level is the default. */
export const GROUPINGS = [
  { key: "level", label: "Level" },
  { key: "distance", label: "Distance" },
  { key: "category", label: "Category" },
  { key: "bow", label: "Bow" },
  { key: "state", label: "State" },
  { key: "none", label: "No grouping" },
] as const;
export type Grouping = (typeof GROUPINGS)[number]["key"];

export function groupingOf(value: string | null): Grouping {
  return GROUPINGS.some((g) => g.key === value) ? (value as Grouping) : "level";
}

const LEVEL_ORDER = ["Senior", "Junior", "Sub Junior"];
const EVENT_ORDER = ["RM70", "RW70", "RM60", "RW60", "CM50", "CW50"];
const BOW_ORDER = ["Recurve", "Compound"];
const MISSING: Record<Exclude<Grouping, "none">, string> = {
  level: "Level not on record", distance: "Distance not on record", category: "No category", bow: "Bow not on record", state: "State not on record",
};

/** The distance a category is shot at, from its key: "RM70" -> 70, "CW50" -> 50; null when the key carries none. */
export function distanceOf(category: string): number | null {
  const d = /(\d+)$/.exec(category);
  return d ? Number(d[1]) : null;
}

function keyOf(m: SquadMember, by: Exclude<Grouping, "none">): string | null {
  if (by === "level") return m.level ?? null;
  if (by === "distance") { const d = distanceOf(m.category); return d === null ? null : `${d} m`; }
  if (by === "category") return m.label ?? null;
  if (by === "bow") return m.bow ?? null;
  return m.state ?? null;
}

function rank(name: string, by: Exclude<Grouping, "none">, members: SquadMember[]): [number, string] {
  const order = by === "level" ? LEVEL_ORDER : by === "bow" ? BOW_ORDER : null;
  if (order) { const i = order.indexOf(name); return [i < 0 ? order.length : i, name]; }
  // Longest first, as staff read the events: 70 m, 60 m, 50 m.
  if (by === "distance") return [-parseInt(name, 10), name];
  if (by === "category") {
    const key = members.find((m) => m.label === name)?.category ?? "";
    const i = EVENT_ORDER.indexOf(key);
    return [i < 0 ? EVENT_ORDER.length : i, name];
  }
  return [0, name];
}

/** The members split into groups, each keeping the table's own order (best rated first). Members with no value for
 *  the grouping are gathered last, under a name that says so, rather than left out. */
export function groupMembers(members: SquadMember[], by: Grouping): { name: string | null; members: SquadMember[] }[] {
  if (by === "none") return [{ name: null, members }];
  const groups = new Map<string, SquadMember[]>();
  const missing: SquadMember[] = [];
  for (const m of members) {
    const k = keyOf(m, by);
    if (k === null) missing.push(m);
    else groups.set(k, [...(groups.get(k) ?? []), m]);
  }
  const named = [...groups.entries()].sort(([a], [b]) => {
    const [ra, na] = rank(a, by, members);
    const [rb, nb] = rank(b, by, members);
    return ra - rb || na.localeCompare(nb);
  }).map(([name, ms]) => ({ name, members: ms }));
  return missing.length ? [...named, { name: MISSING[by], members: missing }] : named;
}
