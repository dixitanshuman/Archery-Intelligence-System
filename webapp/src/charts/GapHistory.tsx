import { scaleLinear, scaleUtc } from "d3-scale";
import { useEffect, useState } from "react";
import { MONTHS, fmtDate, fmtGap } from "../lib/format";
import type { ResultRow } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 104, t: 16, b: 30 };

export type GapMeasure = "leader" | "top8";
const ZERO: Record<GapMeasure, string> = { leader: "Leader", top8: "Top-8 average" };
const VERSUS: Record<GapMeasure, string> = { leader: "vs leader", top8: "vs top 8" };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

/** Each competition's gap in the filter: the zero line is the reference, above it is ahead of it. */
export function GapHistory({ results, filter, measure, median }: {
  results: ResultRow[]; filter: string; measure: GapMeasure; median: number | null;
}) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, results, measure]);
  const value = (r: ResultRow) => (measure === "leader" ? r.gap_leader : r.gap_top8);
  const points = results.filter((r) => r.filters.includes(filter) && value(r) !== null);
  if (points.length === 0) return <p className="empty">No competition with a field of 8 or more for this filter.</p>;

  // Axis extents and label positions only: layout, not a statistic shown to anyone.
  const values = [...points.map((p) => value(p) as number), 0];
  const lo = Math.floor((Math.min(...values) - 2) / 5) * 5;
  const hi = Math.ceil((Math.max(...values) + 2) / 5) * 5;
  const times = points.map((p) => utc(p.day).getTime());
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const zeroY = y(0);
  const medianY = median === null ? null : y(median);
  const medianLabelY = medianY === null ? 0 : Math.abs(medianY - zeroY) < 14 ? zeroY + (medianY >= zeroY ? 18 : -10) : medianY + 4;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Gap ${VERSUS[measure].replace("vs ", "to the ")} over time: ${points.length} competitions`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{fmtGap(v)}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">
          {MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}
        </text>
      ))}
      <line className="zl" x1={M.l} x2={W - M.r} y1={zeroY} y2={zeroY} />
      <text className="zt" x={W - M.r + 8} y={zeroY + 4}>{ZERO[measure]}</text>
      {medianY !== null && (
        <g>
          <line className="wl" x1={M.l} x2={W - M.r} y1={medianY} y2={medianY} />
          <text className="wt" x={W - M.r + 8} y={medianLabelY}>Median {fmtGap(median)}</text>
        </g>
      )}
      {points.map((p, i) => {
        const label = `${p.competition}, ${fmtDate(p.day)}: ${fmtGap(value(p))} ${VERSUS[measure]}`;
        return (
          <circle key={`${p.competition_id}:${p.day}:${i}`} className={p.archive === "national" ? "pn" : "pi"}
            cx={x(utc(p.day))} cy={y(value(p) as number)} r={4.6} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {(() => {
        const p = active !== null && active < points.length ? points[active] : null;
        if (!p) return null;
        const px = x(utc(p.day));
        const py = y(value(p) as number);
        const tipW = 240;
        const tipH = 46;
        const gap = 10;
        const tipX = Math.min(Math.max(px - tipW / 2, M.l), W - M.r - tipW);
        const above = py - gap - tipH;
        const tipY = above < M.t ? py + gap : above;
        const name = p.competition.length > 40 ? `${p.competition.slice(0, 40)}…` : p.competition;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>{fmtGap(value(p))} {VERSUS[measure]} · {fmtDate(p.day)}</text>
            <text x={tipX + 10} y={tipY + 34}>{name}</text>
          </g>
        );
      })()}
    </svg>
  );
}
