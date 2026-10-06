import { scaleLog } from "d3-scale";
import { useEffect, useState } from "react";
import { fmtDate, ordinal } from "../lib/format";
import type { ResultRow } from "../types";

const W = 460;
const H = 300;
const M = { l: 44, r: 12, t: 12, b: 34 };
const TICKS = [1, 2, 4, 8, 16, 32, 64, 128];
const OFFSETS = [[0, 0], [6, 0], [-6, 0], [0, 6], [0, -6], [6, 6], [-6, -6], [6, -6], [-6, 6]];

/** Each competition's qualifying rank against where they finished; above the diagonal they beat their seed. */
export function SeedFinish({ results, filter }: { results: ResultRow[]; filter: string }) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, results]);
  const points = results.filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor
    && !r.single_distance && r.rank != null && r.finish != null);
  if (points.length === 0) return <p className="empty">No competition with both a qualifying rank and a finish for this filter.</p>;

  // Axis extents and point offsets only: layout, not a statistic shown to anyone.
  const most = Math.max(8, ...points.flatMap((p) => [p.rank as number, p.finish as number])) * 1.2;
  const x = scaleLog().domain([0.8, most]).range([M.l, W - M.r]);
  const y = scaleLog().domain([0.8, most]).range([M.t, H - M.b]);
  const seen = new Map<string, number>();
  const placed = points.map((p) => {
    const k = `${p.rank}:${p.finish}`;
    const n = seen.get(k) ?? 0;
    seen.set(k, n + 1);
    const [dx, dy] = OFFSETS[n % OFFSETS.length];
    return { p, cx: x(p.rank as number) + dx, cy: y(p.finish as number) + dy };
  });
  const shown = active !== null && active < placed.length ? placed[active] : null;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Qualifying rank against finish: ${points.length} competitions`}>
      {TICKS.filter((t) => t <= most).map((t) => (
        <g key={t}>
          <line className="gl" x1={x(t)} x2={x(t)} y1={M.t} y2={H - M.b} />
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} />
          <text className="ax" x={x(t)} y={H - M.b + 16} textAnchor="middle">Q{t}</text>
          <text className="ax" x={M.l - 6} y={y(t) + 4} textAnchor="end">{ordinal(t)}</text>
        </g>
      ))}
      <line className="diag" x1={x(0.8)} y1={y(0.8)} x2={x(most)} y2={y(most)} />
      <text className="ax" x={W - M.r - 4} y={M.t + 12} textAnchor="end">Finished above their seed</text>
      <text className="ax" x={M.l + 6} y={H - M.b - 8}>Finished below it</text>
      {placed.map(({ p, cx, cy }, i) => {
        const label = `${p.competition}, ${fmtDate(p.day)}: qualified ${ordinal(p.rank as number)}, finished ${ordinal(p.finish as number)}`;
        const cls = (p.finish as number) < (p.rank as number) ? "sf-up" : p.finish === p.rank ? "sf-same" : "sf-down";
        return (
          <circle key={`${p.competition_id}:${p.day}:${i}`} className={cls} cx={cx} cy={cy} r={4.4} tabIndex={0}
            aria-label={label} onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {shown && (() => {
        const tipW = 250;
        const tipH = 46;
        const tipX = Math.min(Math.max(shown.cx - tipW / 2, M.l), W - M.r - tipW);
        const over = shown.cy - 10 - tipH;
        const tipY = over < M.t ? shown.cy + 10 : over;
        const p = shown.p;
        const name = p.competition.length > 28 ? `${p.competition.slice(0, 28)}…` : p.competition;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>Q{p.rank} → {ordinal(p.finish as number)}{p.medal ? ` · ${p.medal}` : ""}</text>
            <text x={tipX + 10} y={tipY + 34}>{fmtDate(p.day)} · {name}</text>
          </g>
        );
      })()}
    </svg>
  );
}
