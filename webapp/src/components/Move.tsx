import { fmtDate } from "../lib/format";
import type { MovementSince } from "../types";

/** "▲1.2", "▼0.8" or "=": how a number moved with the latest competition. One decimal, so a change too small to
 *  move the whole number beside it still shows. Nothing at all when there is no movement to show: a publish from
 *  before movement existed (`since` missing), or a measure missing on either side (`d` null). */
export function fmtMove(d: number): string {
  if (d === 0) return "=";
  return `${d > 0 ? "▲" : "▼"}${Math.abs(d).toFixed(1)}`;
}

export function sinceText(since: MovementSince): string {
  return `since ${since.competition} (${fmtDate(since.day)})`;
}

/** `compact` shows the arrow alone (the amount is in the tooltip and read to a screen reader): the leaderboard's
 *  measure columns, where a number beside every number is more than a reader can scan. */
export function Move({ d, since, label, compact = false }: {
  d: number | null | undefined; since: MovementSince | null | undefined; label?: string; compact?: boolean;
}) {
  if (!since || d === null || d === undefined) return null;
  const cls = d > 0 ? "up" : d < 0 ? "down" : "eq";
  const words = d === 0 ? "unchanged" : `${d > 0 ? "up" : "down"} ${Math.abs(d).toFixed(1)}`;
  return (
    <span className={`mv ${cls}`} title={`${label ? `${label} ` : ""}${words} ${sinceText(since)}`}>
      <span aria-hidden="true">{compact ? fmtMove(d).slice(0, 1) : fmtMove(d)}</span><span className="vh">{words} {sinceText(since)}</span>
    </span>
  );
}

/** A rating the latest competition created: there was nothing to move from. */
export function NewMark({ since }: { since: MovementSince | null | undefined }) {
  if (!since) return null;
  return <span className="mv new" title={`Rated for the first time ${sinceText(since)}`}>new</span>;
}
