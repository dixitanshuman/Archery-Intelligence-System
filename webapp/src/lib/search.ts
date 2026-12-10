import type { SearchEntry, SearchIndex } from "../types";

/**
 * How well an entry answers the query: 0 when the query opens the name or the id,
 * 1 when it only turns up somewhere inside one.
 *
 * Two tiers is the whole of it. "aryan" should reach Aryan Dabas before Aaryan
 * Ramesh Rathod, and that is the only distinction needed to get there.
 */
function quality(entry: SearchEntry, query: string): 0 | 1 {
  const opens = entry.name.toLowerCase().startsWith(query)
    || entry.id.toLowerCase().startsWith(query);
  return opens ? 0 : 1;
}

/**
 * Archers matching *query* by name or id, best first, capped at *limit*.
 *
 * Ordered by match quality, then by squad membership, then alphabetically:
 *
 * 1. a name or id the query opens beats one it merely appears inside;
 * 2. within a tier, a VBF archer comes first - the squad is two dozen people
 *    out of 2,551, so lifting them crowds nothing out, and they are who the
 *    staff are nearly always looking for;
 * 3. name then id, so the order is stable and the list does not reshuffle
 *    between keystrokes.
 *
 * Squad membership is deliberately the *second* key, not the first: a VBF
 * archer matched mid-name should still yield to a cleaner match, or typing a
 * name would surface the wrong archer for the sake of the badge.
 *
 * Before this ordering the list was simply the index's own alphabetical order,
 * truncated. Thirteen archers match "aryan"; Aryan Rajain, the only VBF one,
 * sorted ninth and so never appeared at all.
 */
export function matchArchers(index: SearchIndex, query: string, limit = 8): SearchEntry[] {
  const q = query.trim().toLowerCase();
  if (q.length < 2) return [];
  return index.archers
    .filter((a) => a.name.toLowerCase().includes(q) || a.id.toLowerCase().includes(q))
    .sort((a, b) =>
      quality(a, q) - quality(b, q)
      || Number(b.vbf) - Number(a.vbf)
      || a.name.localeCompare(b.name)
      || a.id.localeCompare(b.id))
    .slice(0, limit);
}
