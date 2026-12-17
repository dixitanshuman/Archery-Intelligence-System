import { scaleLinear, scaleUtc } from "d3-scale";
import { line } from "d3-shape";
import { useEffect, useState } from "react";
import { MONTHS, fmtDate, fmtWhole } from "../lib/format";
import type { RatingHistoryPoint } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 52, t: 16, b: 30 };

// The same fixed marks as the rating card's bars: the benchmark points of the #32, #8 and #3 world lines.
const ANCHORS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];

export const PARTS = [
  { key: "peak", name: "Peak" },
  { key: "consistency", name: "Consistency" },
  { key: "form", name: "Form" },
] as const;
type PartKey = (typeof PARTS)[number]["key"];

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

/** Peak, Consistency and Form points as they stood at each quarter end, with today's rating as the last point. */
export function RatingHistory({ history }: { history: RatingHistoryPoint[] }) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [history]);
  const drawn = PARTS.filter((p) => history.filter((h) => h[p.key] !== null).length > 0);
  if (history.length < 2 || drawn.length === 0) {
    return <p className="empty">Not enough rated history yet: the line needs at least two quarters with a rating.</p>;
  }

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = history.flatMap((h) => PARTS.map((p) => h[p.key])).filter((v): v is number => v !== null);
  const lo = Math.max(0, Math.floor((Math.min(...values) - 5) / 10) * 10);
  const hi = Math.max(Math.ceil((Math.max(...values) + 5) / 10) * 10, 95);
  const times = history.map((h) => utc(h.day).getTime());
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.03, 10 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const path = (key: PartKey) => line<RatingHistoryPoint>()
    .defined((h) => h[key] !== null)
    .x((h) => x(utc(h.day)))
    .y((h) => y(h[key] as number))(history) ?? "";
  // Each point owns the strip of the chart halfway to its neighbours, so hovering anywhere near a day picks it.
  const xs = history.map((h) => x(utc(h.day)));
  const edges = xs.map((v, i) => [i === 0 ? M.l : (xs[i - 1] + v) / 2, i === xs.length - 1 ? W - M.r : (v + xs[i + 1]) / 2]);
  const last = history[history.length - 1];
  const summary = drawn.map((p) => `${p.name} ${fmtWhole(last[p.key])}`).join(", ");

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Peak, Consistency and Form points from ${fmtDate(history[0].day)} to ${fmtDate(last.day)}; now ${summary}`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">{MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}</text>
      ))}
      {ANCHORS.filter((a) => a.at >= lo && a.at <= hi).map((a) => (
        <g key={a.at}>
          <line className="wl" x1={M.l} x2={W - M.r} y1={y(a.at)} y2={y(a.at)} />
          <text className="wt" x={W - M.r + 8} y={y(a.at) + 4}>{a.label}</text>
        </g>
      ))}
      {active !== null && active < history.length && (
        <line className="rh-cursor" x1={xs[active]} x2={xs[active]} y1={M.t} y2={H - M.b} />
      )}
      {drawn.map((p) => <path key={p.key} className={`rh-${p.key}`} d={path(p.key)} />)}
      {drawn.map((p) => history.map((h, i) => h[p.key] === null ? null : (
        <circle key={`${p.key}:${h.day}`} className={`rh-dot-${p.key}`} cx={xs[i]} cy={y(h[p.key] as number)}
          r={active === i ? 4.6 : 3} pointerEvents="none" />
      )))}
      {history.map((h, i) => {
        const label = `${fmtDate(h.day)}: ${PARTS.map((p) => `${p.name} ${fmtWhole(h[p.key])}`).join(", ")}`;
        return (
          <rect key={h.day} className="rh-hit" x={edges[i][0]} y={M.t} width={Math.max(edges[i][1] - edges[i][0], 1)}
            height={H - M.b - M.t} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </rect>
        );
      })}
      {(() => {
        const h = active !== null && active < history.length ? history[active] : null;
        if (!h) return null;
        const tipW = 190;
        const tipH = 86;
        const px = xs[active as number];
        const tipX = px + 12 + tipW > W - M.r ? px - 12 - tipW : px + 12;
        const tipY = M.t + 4;
        const isToday = active === history.length - 1;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>
              {fmtDate(h.day)}{isToday ? " · now" : ""}
            </text>
            {PARTS.map((p, k) => (
              <text key={p.key} x={tipX + 10} y={tipY + 36 + k * 16}>{p.name} {fmtWhole(h[p.key])}</text>
            ))}
          </g>
        );
      })()}
    </svg>
  );
}
