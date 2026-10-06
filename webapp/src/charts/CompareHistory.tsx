import { scaleLinear, scaleUtc } from "d3-scale";
import { line } from "d3-shape";
import { useEffect, useState } from "react";
import { MONTHS, fmtDate, fmtScore } from "../lib/format";
import type { ResultRow } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 24, t: 16, b: 30 };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

interface Pt { r: ResultRow; t: number; s: number; who: 0 | 1 }

/** Both archers' counted 720 rounds in the filter, one line each. */
export function CompareHistory({ a, b, names, filter }: { a: ResultRow[]; b: ResultRow[]; names: [string, string]; filter: string }) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, a, b]);
  // Drawing order is chronological: layout, not a statistic.
  const pick = (rows: ResultRow[], who: 0 | 1): Pt[] => rows
    .filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor && !r.single_distance)
    .map((r) => ({ r, t: utc(r.day).getTime(), s: r.score as number, who }))
    .sort((x, y) => x.t - y.t);
  const pa = pick(a, 0);
  const pb = pick(b, 1);
  const pts = [...pa, ...pb];
  if (pts.length === 0) return <p className="empty">Neither archer has a full 720 round for this filter.</p>;

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = pts.map((p) => p.s);
  const lo = Math.floor((Math.min(...values) - 5) / 10) * 10;
  const hi = Math.ceil((Math.max(...values) + 5) / 10) * 10;
  const times = pts.map((p) => p.t);
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const path = (series: Pt[]) => line<Pt>().x((p) => x(p.t)).y((p) => y(p.s))(series) ?? "";
  const shown = active !== null && active < pts.length ? pts[active] : null;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Scores over time: ${names[0]} ${pa.length} rounds, ${names[1]} ${pb.length} rounds`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">{MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}</text>
      ))}
      {pa.length > 1 && <path className="athl" d={path(pa)} />}
      {pb.length > 1 && <path className="restl" d={path(pb)} />}
      {pts.map((p, i) => {
        const label = `${names[p.who]}, ${p.r.competition}, ${fmtDate(p.r.day)}: ${fmtScore(p.s)}`;
        return (
          <circle key={`${p.who}:${p.r.competition_id}:${p.r.day}:${i}`} className={p.who === 0 ? "ca" : "cb"}
            cx={x(p.t)} cy={y(p.s)} r={4.2} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {shown && (() => {
        const tipW = 270;
        const tipH = 46;
        const px = x(shown.t);
        const py = y(shown.s);
        const tipX = Math.min(Math.max(px - tipW / 2, M.l), W - M.r - tipW);
        const over = py - 10 - tipH;
        const tipY = over < M.t ? py + 10 : over;
        const name = shown.r.competition.length > 28 ? `${shown.r.competition.slice(0, 28)}…` : shown.r.competition;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>{names[shown.who]} · {fmtScore(shown.s)}</text>
            <text x={tipX + 10} y={tipY + 34}>{fmtDate(shown.r.day)} · {name}</text>
          </g>
        );
      })()}
    </svg>
  );
}
