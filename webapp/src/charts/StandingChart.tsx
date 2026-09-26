import { scaleBand, scaleLinear } from "d3-scale";
import { fmtScore, ordinal } from "../lib/format";
import type { Standing } from "../types";

const W = 460;
const H = 200;
const M = { l: 30, r: 8, t: 10, b: 26 };

/** The latest season's national field: how many archers' season bests fell in each 10-point band. */
export function StandingChart({ standing }: { standing: Standing }) {
  const latest = standing.seasons[0];
  const x = scaleBand<number>().domain(standing.bins.map((b) => b.lo)).range([M.l, W - M.r]).padding(0.15);
  // Axis extent and label spacing only: layout, not a statistic shown to anyone.
  const y = scaleLinear().domain([0, Math.max(1, ...standing.bins.map((b) => b.n))]).nice().range([H - M.b, M.t]);
  const every = Math.max(1, Math.ceil(standing.bins.length / 7));
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
      aria-label={`${latest.season} national field: ${ordinal(latest.rank)} of ${latest.of}, season best ${fmtScore(latest.best)}`}>
      {y.ticks(4).map((v) => (
        <g key={v}>
          <line className="gl" x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} />
          <text className="ax" x={M.l - 6} y={y(v) + 4} textAnchor="end">{v}</text>
        </g>
      ))}
      {standing.bins.map((b, i) => (
        <g key={b.lo}>
          <rect className={b.lo === standing.mine ? "sb me" : "sb"} x={x(b.lo) ?? 0} width={x.bandwidth()}
            y={y(b.n)} height={H - M.b - y(b.n)}>
            <title>{`Season bests from ${b.lo}: ${b.n} archer${b.n === 1 ? "" : "s"}`}</title>
          </rect>
          {i % every === 0 && (
            <text className="ax" x={(x(b.lo) ?? 0) + x.bandwidth() / 2} y={H - 8} textAnchor="middle">{b.lo}</text>
          )}
        </g>
      ))}
    </svg>
  );
}
