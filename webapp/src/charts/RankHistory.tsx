import { scaleLinear, scaleUtc } from "d3-scale";
import { area, curveMonotoneX, line } from "d3-shape";
import { useState } from "react";
import { MONTHS, fmtDate, ordinal } from "../lib/format";
import { fmtRankPoints, type RankPoint } from "../lib/nationalRanking";

export type RankMeasure = "rank" | "points";

const time = (iso: string): number => {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};

/** The marks of a rank axis: first place at the top, then round numbers down to the lowest rank shown. */
export function rankTicks(worst: number, few = false): number[] {
  const step = [1, 2, 5, 10, 20, 25, 50, 100].find((s) => worst / s <= (few ? 2.5 : 5)) ?? 100;
  const out = [1];
  for (let v = step === 1 ? 2 : step; v <= worst; v += step) out.push(v);
  return out;
}

const monthYear = (t: Date): string => `${MONTHS[t.getUTCMonth()]} ${t.getUTCFullYear()}`;

/** An archer's national ranking in every monthly edition, first place at the top. The day they joined VBF is
 *  marked, and the line before it is drawn in grey, so what happened after joining stands out. `span` fixes the time axis,
 *  so a page of small charts lines up month under month. */
export function RankHistory({ history, joined = null, measure = "rank", compact = false, span, name }: {
  history: RankPoint[]; joined?: string | null; measure?: RankMeasure; compact?: boolean;
  span?: [string, string]; name: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const get = (p: RankPoint): number | null => (measure === "rank" ? p.rank : p.points);
  const shown = history.filter((p) => get(p) !== null);
  if (shown.length === 0) return <p className="empty">Not on the national ranking yet.</p>;

  const W = compact ? 340 : 760;
  const H = compact ? 150 : 300;
  const M = compact ? { l: 30, r: 40, t: 22, b: 22 } : { l: 40, r: 64, t: 30, b: 30 };
  const from = time(span?.[0] ?? history[0].edition);
  const to = time(span?.[1] ?? history[history.length - 1].edition);
  const pad = Math.max((to - from) * 0.02, 10 * 86_400_000);
  const x = scaleUtc().domain([new Date(from - pad), new Date(to + pad)]).range([M.l, W - M.r]);
  const values = shown.map((p) => get(p) as number);
  // Axis extents only: layout, not a statistic shown to anyone.
  const worst = Math.max(...values);
  const y = measure === "rank"
    ? scaleLinear().domain([1, Math.max(worst * 1.06, 5)]).range([M.t, H - M.b])
    : scaleLinear().domain([0, Math.max(...values) * 1.08]).range([H - M.b, M.t]);
  const ticks = measure === "rank" ? rankTicks(Math.max(worst, 5), compact) : y.ticks(compact ? 3 : 5);

  const at = (p: RankPoint): number => x(new Date(time(p.edition)));
  const joinT = joined ? time(joined) : null;
  const joinX = joinT !== null && joinT >= from && joinT <= to + pad ? x(new Date(joinT)) : null;
  const d = line<RankPoint>().curve(curveMonotoneX).defined((p) => get(p) !== null)
    .x(at).y((p) => y(get(p) as number))(history) ?? "";
  const wash = area<RankPoint>().curve(curveMonotoneX).defined((p) => get(p) !== null)
    .x(at).y0(H - M.b).y1((p) => y(get(p) as number))(history) ?? "";
  const uid = `nr-${name.replace(/[^A-Za-z0-9]/g, "")}-${measure}${compact ? "-s" : ""}`;
  const xs = history.map(at);
  const edges = xs.map((v, i) => [i === 0 ? M.l : (xs[i - 1] + v) / 2, i === xs.length - 1 ? W - M.r : (v + xs[i + 1]) / 2]);
  // A month on the list between two months off it has no line to belong to, so it gets a dot.
  const alone = history.filter((p, i) => get(p) !== null
    && (i === 0 || get(history[i - 1]) === null) && (i === history.length - 1 || get(history[i + 1]) === null));
  const last = shown[shown.length - 1];
  const say = (p: RankPoint): string => p.rank === null ? "not on the list"
    : `${ordinal(p.rank)} of ${p.of}, ${fmtRankPoints(p.points as number)} points`;
  const words = (p: RankPoint): string => measure === "rank" ? `#${p.rank}` : fmtRankPoints(p.points as number);
  const xTicks = compact ? [new Date(from), new Date((from + to) / 2), new Date(to)] : x.ticks(6);
  const labelLeft = joinX !== null && joinX > W - M.r - (compact ? 70 : 130);

  return (
    <svg className="chart nr" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`${name}: national ${measure === "rank" ? "ranking" : "ranking points"} from ${fmtDate(history[0].edition)} to ${fmtDate(last.edition)}, then ${say(last)}${joined ? `; joined VBF on ${fmtDate(joined)}` : ""}`}>
      <defs>
        <linearGradient id={`${uid}-w`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" className="rh-wash-top rh-wash-peak" />
          <stop offset="100%" className="rh-wash-bottom" />
        </linearGradient>
        <clipPath id={`${uid}-a`}><rect x={joinX ?? 0} y={0} width={W} height={H} /></clipPath>
        <clipPath id={`${uid}-b`}><rect x={0} y={0} width={joinX ?? 0} height={H} /></clipPath>
      </defs>
      {ticks.map((v) => (
        <g key={v}>
          <line className="gl rh-grid" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 6} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {xTicks.map((t, i) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 6}
          textAnchor={compact && i === 0 ? "start" : compact && i === 2 ? "end" : "middle"}>{monthYear(t)}</text>
      ))}
      <path className="rh-wash" d={wash} fill={`url(#${uid}-w)`} clipPath={`url(#${uid}-a)`} />
      {joinX !== null && <path className="nr-line nr-before" d={d} clipPath={`url(#${uid}-b)`} />}
      <path className="nr-line" d={d} clipPath={`url(#${uid}-a)`} />
      {alone.map((p) => <circle key={p.edition} className="nr-dot" cx={at(p)} cy={y(get(p) as number)} r={2.6} />)}
      {joinX !== null && (
        <g className="nr-join" pointerEvents="none">
          <line x1={joinX} x2={joinX} y1={M.t - 6} y2={H - M.b} />
          <text x={joinX + (labelLeft ? -5 : 5)} y={M.t - 9} textAnchor={labelLeft ? "end" : "start"}>
            Joined VBF{compact ? "" : ` · ${fmtDate(joined as string)}`}
          </text>
        </g>
      )}
      <g pointerEvents="none">
        <circle className="nr-dot" cx={at(last)} cy={y(get(last) as number)} r={3.4} />
        <text className="nr-end" x={at(last) + 8} y={y(get(last) as number) + 5}>{words(last)}</text>
      </g>
      {active !== null && active < history.length && (
        <g pointerEvents="none">
          <line className="rh-cursor" x1={xs[active]} x2={xs[active]} y1={M.t} y2={H - M.b} />
          {get(history[active]) !== null && <circle className="nr-dot" cx={xs[active]} cy={y(get(history[active]) as number)} r={3.6} />}
        </g>
      )}
      {history.map((p, i) => (
        <rect key={p.edition} className="rh-hit" x={edges[i][0]} y={M.t} width={Math.max(edges[i][1] - edges[i][0], 1)}
          height={H - M.b - M.t} tabIndex={compact ? undefined : 0} aria-label={`${fmtDate(p.edition)}: ${say(p)}`}
          onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
          onFocus={() => setActive(i)} onBlur={() => setActive(null)} />
      ))}
      {active !== null && active < history.length && (() => {
        const p = history[active];
        const tipW = compact ? 146 : 190;
        const tipX = xs[active] + 10 + tipW > W - 4 ? xs[active] - 10 - tipW : xs[active] + 10;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={M.t + 2} width={tipW} height={p.rank === null ? 38 : 54} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={M.t + 19}>{fmtDate(p.edition)}</text>
            {p.rank === null ? <text x={tipX + 10} y={M.t + 34}>Not on the list</text> : (
              <>
                <text x={tipX + 10} y={M.t + 34}>{ordinal(p.rank)} of {p.of}</text>
                <text x={tipX + 10} y={M.t + 49}>{fmtRankPoints(p.points as number)} points</text>
              </>
            )}
          </g>
        );
      })()}
    </svg>
  );
}
