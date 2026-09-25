import { scaleLinear, scaleUtc } from "d3-scale";
import { area, line } from "d3-shape";
import { useEffect, useId, useState } from "react";
import { MONTHS, fmtDate, fmtScore, gapPhrase } from "../lib/format";
import type { ResultRow } from "../types";

const W = 760;
const H = 300;
const M = { l: 44, r: 24, t: 16, b: 30 };

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

interface Mark { r: ResultRow; t: number; score: number; best: number; top8: number | null; dx: number }

/** Their score and the best score of everyone else at each competition, with the gap between shaded. */
export function LeaderLines({ results, filter }: { results: ResultRow[]; filter: string }) {
  const clip = `ll${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [filter, results]);
  // Chronological order is the drawing order, not a statistic; (t, best, score) breaks same-date ties deterministically.
  const marks: Mark[] = results
    .filter((r) => r.filters.includes(filter) && r.score !== null && !r.below_floor && !r.single_distance && r.best_other != null)
    .map((r) => ({ r, t: utc(r.day).getTime(), score: r.score as number, best: r.best_other as number, top8: r.top8_mean ?? null, dx: 0 }))
    .sort((a, b) => a.t - b.t || a.best - b.best || a.score - b.score);
  // Spread marks that share a date a few pixels apart, so none sit on top of each other: layout, not a statistic.
  for (let i = 0; i < marks.length; ) {
    let j = i;
    while (j < marks.length && marks[j].t === marks[i].t) j++;
    const k = j - i;
    for (let n = i; n < j; n++) marks[n].dx = (n - i - (k - 1) / 2) * 8;
    i = j;
  }
  if (marks.length === 0) return <p className="empty">No competition with a field of 8 or more for this filter.</p>;

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = marks.flatMap((m) => (m.top8 === null ? [m.score, m.best] : [m.score, m.best, m.top8]));
  const lo = Math.floor((Math.min(...values) - 5) / 10) * 10;
  const hi = Math.ceil((Math.max(...values) + 5) / 10) * 10;
  const times = marks.map((m) => m.t);
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.04, 15 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]);
  const X = (m: Mark) => x(m.t) + m.dx;
  const athlete = line<Mark>().x(X).y((m) => y(m.score))(marks) ?? "";
  const rest = line<Mark>().x(X).y((m) => y(m.best))(marks) ?? "";
  const withTop8 = marks.filter((m) => m.top8 !== null);
  const top8 = line<Mark>().x(X).y((m) => y(m.top8 as number))(withTop8) ?? "";
  const band = area<Mark>().x(X).y0((m) => y(m.best)).y1((m) => y(m.score))(marks) ?? "";
  const above = area<Mark>().x(X).y0(M.t).y1((m) => y(m.best))(marks) ?? "";
  const below = area<Mark>().x(X).y0((m) => y(m.best)).y1(H - M.b)(marks) ?? "";
  const shown = active !== null && active < marks.length ? marks[active] : null;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`Score and the leader's score over time: ${marks.length} competitions`}>
      <defs>
        <clipPath id={`${clip}-up`}><path d={above} /></clipPath>
        <clipPath id={`${clip}-down`}><path d={below} /></clipPath>
      </defs>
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
      <path className="band-led" d={band} clipPath={`url(#${clip}-up)`} />
      <path className="band-behind" d={band} clipPath={`url(#${clip}-down)`} />
      {withTop8.length > 1 && <path className="t8l" d={top8} />}
      <path className="restl" d={rest} />
      <path className="athl" d={athlete} />
      {marks.map((m, i) => (
        <line key={`rk-${m.r.competition_id}:${m.r.day}:${i}`} className="restk"
          x1={X(m) - 7} x2={X(m) + 7} y1={y(m.best)} y2={y(m.best)} />
      ))}
      {marks.map((m, i) => m.top8 === null ? null : (
        <line key={`tk-${m.r.competition_id}:${m.r.day}:${i}`} className="t8k"
          x1={X(m) - 7} x2={X(m) + 7} y1={y(m.top8)} y2={y(m.top8)} />
      ))}
      {marks.map((m, i) => {
        const label = `${m.r.competition}, ${fmtDate(m.r.day)}: ${fmtScore(m.score)}, ${gapPhrase(m.r.gap_leader)}`;
        return (
          <circle key={`${m.r.competition_id}:${m.r.day}:${i}`} className={m.r.archive === "national" ? "pn" : "pi"}
            cx={X(m)} cy={y(m.score)} r={4.2} tabIndex={0} aria-label={label}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <title>{label}</title>
          </circle>
        );
      })}
      {shown && (() => {
        const px = X(shown);
        const py = y(shown.score);
        const led = gapPhrase(shown.r.gap_leader).startsWith("led by");
        const other = led ? "Runner-up" : "Leader";
        const roundsPart = shown.r.rounds > 1 ? ` (avg of ${shown.r.rounds} rounds)` : "";
        const line2 = `${other} ${fmtScore(shown.best)}${roundsPart} · top-8 average ${fmtScore(shown.top8)}`;
        // A rough 12px-type budget for a 300px-wide tooltip; past it the top-8 part gets its own line.
        const split = line2.length > 42;
        const tipW = 300;
        const tipH = 62 + (split ? 16 : 0);
        const gap = 10;
        const tipX = Math.min(Math.max(px - tipW / 2, M.l), W - M.r - tipW);
        const over = py - gap - tipH;
        const tipY = over < M.t ? py + gap : over;
        const name = shown.r.competition.length > 24 ? `${shown.r.competition.slice(0, 24)}…` : shown.r.competition;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>{fmtScore(shown.score)} · {gapPhrase(shown.r.gap_leader)}</text>
            {split ? (
              <>
                <text x={tipX + 10} y={tipY + 34}>{other} {fmtScore(shown.best)}{roundsPart}</text>
                <text x={tipX + 10} y={tipY + 50}>top-8 average {fmtScore(shown.top8)}</text>
                <text x={tipX + 10} y={tipY + 66}>{fmtDate(shown.r.day)} · {name}</text>
              </>
            ) : (
              <>
                <text x={tipX + 10} y={tipY + 34}>{line2}</text>
                <text x={tipX + 10} y={tipY + 50}>{fmtDate(shown.r.day)} · {name}</text>
              </>
            )}
          </g>
        );
      })()}
    </svg>
  );
}
