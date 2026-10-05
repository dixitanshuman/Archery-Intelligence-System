import { scaleLinear, scaleUtc } from "d3-scale";
import { line } from "d3-shape";
import { useEffect, useState } from "react";
import { MONTHS, fmtDate, fmtScore, worldLineLabel } from "../lib/format";
import type { BestScore, FormPoint, ResultRow, WorldLine } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 104, t: 16, b: 30 };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

/** Every counted 720 round in the filter, the Form line, and the world qualifying scores. */
export function ScoreHistory({ results, formLine, worldLines, filter, best }: {
  results: ResultRow[]; formLine: FormPoint[]; worldLines: WorldLine[]; filter: string; best: BestScore | null;
}) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, results]);
  const points = results.filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor && !r.single_distance);
  if (points.length === 0) return <p className="empty">No full 720 round for this filter.</p>;

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = [...points.map((p) => p.score as number), ...worldLines.map((l) => l.score)];
  const lo = Math.floor((Math.min(...values) - 5) / 10) * 10;
  const hi = Math.ceil((Math.max(...values) + 5) / 10) * 10;
  const times = points.map((p) => utc(p.day).getTime());
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const formPath = line<FormPoint>().x((p) => x(utc(p.day))).y((p) => y(p.value))(formLine) ?? "";
  const bestPoint = best ? points.find((p) => p.day === best.day && Math.round((p.score as number) * 10) === Math.round(best.score * 10)) : undefined;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Qualification scores over time: ${points.length} rounds`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">
          {MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}
        </text>
      ))}
      {worldLines.map((l) => (
        <g key={l.label}>
          <line className="wl" x1={M.l} x2={W - M.r} y1={y(l.score)} y2={y(l.score)} />
          <text className="wt" x={W - M.r + 8} y={y(l.score) + 4}>{worldLineLabel(l.label)} · {Math.round(l.score)}</text>
        </g>
      ))}
      {formLine.length > 1 && <path className="form" d={formPath} />}
      {points.map((p, i) => {
        const label = `${p.competition}, ${fmtDate(p.day)}: ${fmtScore(p.score)}`;
        return (
          <circle key={`${p.competition_id}:${p.day}:${i}`} className={p.archive === "national" ? "pn" : "pi"}
            cx={x(utc(p.day))} cy={y(p.score as number)} r={4.6} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {(() => {
        const shown = active !== null && active < points.length ? points[active] : null;
        if (!shown) return null;
        const p = shown;
        const px = x(utc(p.day));
        const py = y(p.score as number);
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
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>{fmtScore(p.score)} · {fmtDate(p.day)}</text>
            <text x={tipX + 10} y={tipY + 34}>{name}</text>
          </g>
        );
      })()}
      {bestPoint && best && (
        <g>
          <circle className="hl" cx={x(utc(bestPoint.day))} cy={y(best.score)} r={10} />
          <text className="ann" x={x(utc(bestPoint.day)) + 14} y={y(best.score) + 4}>{fmtScore(best.score)} · best</text>
        </g>
      )}
    </svg>
  );
}
