import { scaleLinear, scaleUtc } from "d3-scale";
import { area, curveMonotoneX, line } from "d3-shape";
import { useEffect, useState } from "react";
import { MONTHS, fmtDate, fmtWhole } from "../lib/format";
import type { RatingHistoryPoint, WorldLine } from "../types";

const W = 760;
const H = 300;
const M = { l: 40, r: 96, t: 30, b: 30 };

// The same fixed marks as the rating card's bars: the benchmark points of the #32, #8 and #3 world lines.
const ANCHORS = [{ at: 50, label: "#32" }, { at: 75, label: "#8" }, { at: 90, label: "#3" }];

export const PARTS = [
  { key: "peak", name: "Peak" },
  { key: "consistency", name: "Consistency" },
  { key: "form", name: "Form" },
] as const;
type PartKey = (typeof PARTS)[number]["key"];
export type HistoryMeasure = "points" | "score";
type Series = { key: string; name: string; cls: string; get: (h: RatingHistoryPoint) => number | null };

/** The lines drawn: in points, the Rating (Final Points) and its three parts; in score, the 720 score behind each part. */
function seriesFor(measure: HistoryMeasure): Series[] {
  const parts: Series[] = PARTS.map((p) => ({
    key: p.key, name: p.name, cls: p.key,
    get: measure === "points" ? (h) => h[p.key] : (h) => h[`${p.key}_score` as `${PartKey}_score`] ?? null,
  }));
  return measure === "points"
    ? [{ key: "rating", name: "Rating", cls: "rating", get: (h) => h.final_points }, ...parts]
    : parts;
}

function utc(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

/** The rating and its parts as they stood at each quarter end, with today's rating as the last point.
 *  `measure` picks the scale: benchmark points (with the Rating itself), or the 720 score behind each part. */
export function RatingHistory({ history, measure = "points", worldLines = [], hidden = [], joined = null }: {
  history: RatingHistoryPoint[]; measure?: HistoryMeasure; worldLines?: WorldLine[];
  /** Line keys switched off in the legend: rating, peak, consistency, form. */
  hidden?: string[];
  /** VBF squad members only: the day they joined VBF, marked on the timeline when it falls inside it. */
  joined?: string | null;
}) {
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => { setActive(null); }, [history, measure]);
  const series = seriesFor(measure).filter((s) => !hidden.includes(s.key));
  if (series.length === 0) return <p className="empty">Every line is switched off: pick one above to show it.</p>;
  const drawn = series.filter((s) => history.some((h) => s.get(h) !== null));
  if (history.length < 2 || drawn.length === 0) {
    return <p className="empty">{history.length >= 2 && measure === "score"
      ? "No scores in this history yet: they appear after the next publish."
      : "Not enough rated history yet: the line needs at least two quarters with a rating."}</p>;
  }

  // Axis extents only: layout, not a statistic shown to anyone.
  const values = history.flatMap((h) => drawn.map((s) => s.get(h))).filter((v): v is number => v !== null);
  const points = measure === "points";
  const marks = points
    ? ANCHORS.map((a) => ({ at: a.at, label: a.label }))
    : worldLines.map((w) => ({ at: w.score, label: w.label.replace(/^World /, "") }));
  let lo = Math.floor((Math.min(...values) - 5) / 10) * 10;
  let hi = Math.ceil((Math.max(...values) + 5) / 10) * 10;
  // Benchmark points top out at 100, so the points view always runs to exactly 100.
  if (points) { lo = Math.max(0, Math.min(lo, 40)); hi = 100; }
  const times = history.map((h) => utc(h.day).getTime());
  const pad = Math.max((Math.max(...times) - Math.min(...times)) * 0.03, 10 * 86_400_000);
  const x = scaleUtc().domain([new Date(Math.min(...times) - pad), new Date(Math.max(...times) + pad)]).range([M.l, W - M.r]);
  const y = scaleLinear().domain([lo, hi]).range([H - M.b, M.t]).clamp(true);
  const path = (s: Series) => line<RatingHistoryPoint>()
    .curve(curveMonotoneX)
    .defined((h) => s.get(h) !== null)
    .x((h) => x(utc(h.day)))
    .y((h) => y(s.get(h) as number))(history) ?? "";
  // A soft wash under the first line drawn (the Rating, in points), fading to nothing at the axis.
  const lead = drawn[0];
  const wash = area<RatingHistoryPoint>().curve(curveMonotoneX)
    .defined((h) => lead.get(h) !== null)
    .x((h) => x(utc(h.day))).y0(H - M.b).y1((h) => y(lead.get(h) as number))(history) ?? "";
  const gradId = `rh-wash-${measure}`;
  // Each point owns the strip of the chart halfway to its neighbours, so hovering anywhere near a day picks it.
  const xs = history.map((h) => x(utc(h.day)));
  const edges = xs.map((v, i) => [i === 0 ? M.l : (xs[i - 1] + v) / 2, i === xs.length - 1 ? W - M.r : (v + xs[i + 1]) / 2]);
  const last = history[history.length - 1];
  const summary = drawn.map((s) => `${s.name} ${fmtWhole(s.get(last))}`).join(", ");
  const unit = points ? "points" : "scores";
  // Runs of quarters at one age level: a label over each, and a divider where the level changed.
  const levels: { level: string; from: number; to: number }[] = [];
  history.forEach((h, i) => {
    const level = h.level ?? null;
    const run = levels[levels.length - 1];
    if (level === null) return;
    if (run && run.level === level && run.to === i - 1) run.to = i;
    else levels.push({ level, from: i, to: i });
  });

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`${drawn.map((s) => s.name).join(", ")} ${unit} from ${fmtDate(history[0].day)} to ${fmtDate(last.day)}; now ${summary}`}>
      {y.ticks(5).map((v) => (
        <g key={v}>
          <line className="gl rh-grid" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {x.ticks(5).map((t) => (
        <text key={t.getTime()} className="ax" x={x(t)} y={H - 8} textAnchor="middle">{MONTHS[t.getUTCMonth()]} {t.getUTCFullYear()}</text>
      ))}
      {marks.filter((a) => a.at >= lo && a.at <= hi).map((a) => (
        <g key={a.label}>
          <line className="rh-mark" x1={M.l} x2={W - M.r} y1={y(a.at)} y2={y(a.at)} />
          <text className="wt rh-mark-t" x={M.l + 6} y={y(a.at) - 5}>{a.label}</text>
        </g>
      ))}
      <defs>
        <linearGradient id={gradId} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" className={`rh-wash-top rh-wash-${lead.cls}`} />
          <stop offset="100%" className="rh-wash-bottom" />
        </linearGradient>
      </defs>
      <path className="rh-wash" d={wash} fill={`url(#${gradId})`} />
      {levels.map((run, k) => {
        const x0 = edges[run.from][0];
        const x1 = edges[run.to][1];
        return (
          <g key={`${run.level}:${run.from}`} className="rh-level">
            {k > 0 && <line className="rh-level-div" x1={x0} x2={x0} y1={M.t - 14} y2={H - M.b} />}
            <text className="rh-level-t" x={(x0 + x1) / 2} y={M.t - 12} textAnchor="middle">{run.level}</text>
          </g>
        );
      })}
      {(() => {
        if (!joined) return null;
        const t = utc(joined).getTime();
        const [d0, d1] = x.domain().map((d) => d.getTime());
        if (t < d0 || t > d1) return null;
        const jx = x(new Date(t));
        const left = jx > (M.l + W - M.r) / 2;
        return (
          <g className="rh-join" pointerEvents="none">
            <line x1={jx} x2={jx} y1={M.t} y2={H - M.b} />
            <text x={jx + (left ? -6 : 6)} y={H - M.b - 8} textAnchor={left ? "end" : "start"}>Joined VBF · {fmtDate(joined)}</text>
          </g>
        );
      })()}
      {active !== null && active < history.length && (
        <line className="rh-cursor" x1={xs[active]} x2={xs[active]} y1={M.t} y2={H - M.b} />
      )}
      {drawn.map((s) => <path key={s.key} className={`rh-${s.cls}`} d={path(s)} />)}
      {active !== null && drawn.map((s) => {
        const v = s.get(history[active]);
        return v === null ? null : (
          <circle key={`a:${s.key}`} className={`rh-dot rh-dot-${s.cls}`} cx={xs[active]} cy={y(v)} r={3.6} pointerEvents="none" />
        );
      })}
      {(() => {
        // The latest value of each line, labelled at its end; labels are nudged apart so none overlap.
        const ends = drawn.map((s) => {
          let i = history.length - 1;
          while (i >= 0 && s.get(history[i]) === null) i -= 1;
          return i < 0 ? null : { s, i, v: s.get(history[i]) as number };
        }).filter((e): e is { s: Series; i: number; v: number } => e !== null)
          .map((e) => ({ ...e, ly: y(e.v) })).sort((a, b) => a.ly - b.ly);
        for (let k = 1; k < ends.length; k += 1) ends[k].ly = Math.max(ends[k].ly, ends[k - 1].ly + 14);
        return ends.map((e) => (
          <g key={`end:${e.s.key}`} pointerEvents="none">
            <circle className={`rh-dot rh-dot-${e.s.cls}`} cx={xs[e.i]} cy={y(e.v)} r={3} />
            <text className={`rh-end rh-end-${e.s.cls}`} x={W - M.r + 10} y={e.ly + 4}>
              <tspan className="rh-end-v">{fmtWhole(e.v)}</tspan> {e.s.name}
            </text>
          </g>
        ));
      })()}
      {history.map((h, i) => {
        const label = `${fmtDate(h.day)}${h.level ? ` (${h.level})` : ""}: ${series.map((s) => `${s.name} ${fmtWhole(s.get(h))}`).join(", ")}`;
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
        const tipW = 220;
        const tipH = 38 + series.length * 16;
        const px = xs[active as number];
        const tipX = px + 12 + tipW > W - M.r ? px - 12 - tipW : px + 12;
        const tipY = M.t + 4;
        const isToday = active === history.length - 1;
        return (
          <g className="tip" pointerEvents="none">
            <rect x={tipX} y={tipY} width={tipW} height={tipH} rx={6} />
            <text className="tip-strong" x={tipX + 10} y={tipY + 18}>
              {fmtDate(h.day)}{isToday ? " · now" : ""}{h.level ? ` · ${h.level}` : ""}
            </text>
            {series.map((s, k) => (
              <text key={s.key} x={tipX + 10} y={tipY + 36 + k * 16}>{s.name} {fmtWhole(s.get(h))}</text>
            ))}
          </g>
        );
      })()}
    </svg>
  );
}
