import type { SearchEntry, SearchIndex } from "../types";

export function matchArchers(index: SearchIndex, query: string, limit = 8): SearchEntry[] {
  const q = query.trim().toLowerCase();
  if (q.length < 2) return [];
  return index.archers
    .filter((a) => a.name.toLowerCase().includes(q) || a.id.toLowerCase().includes(q))
    .slice(0, limit);
}
