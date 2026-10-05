import { useState } from "react";
import { fmtScore } from "../lib/format";
import type { AgePoint, ChampionBand } from "../types";

type Pt = [number, number];

/** A Catmull-Rom spline through the points, as cubic Béziers: smooth, and through every point. */
export function splinePath(pts: Pt[]): string {
  if (pts.length === 0) return "";
  if (pts.length === 1) return `M${pts[0][0]},${pts[0][1]}`;
  let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] ?? pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] ?? p2;
    const c1: Pt = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2: Pt = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    d += ` C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`;
  }
  return d;
}

/** Which championship a set of medallists won at: Olympic, World, or (for the junior bands) World Youth. */
export function championKind(set: { olympic: boolean; source: string | null }): string {
  return set.olympic ? "Olympic" : /youth/i.test(set.source ?? "") ? "World Youth" : "World";
}

const MEDAL_CLASS: Record<string, string> = { Gold: "gold", Silver: "silver", Bronze: "bronze" };

type Series = { name: string; curve: AgePoint[]; points: { age: number; score: number }[] };

/** Compare: two archers' scores by age, each averaged per year of age and drawn as a spline. */
export function AgeDuo({ a, b }: { a: Series; b: Series }) {
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const all = [...a.curve, ...a.points, ...b.curve, ...b.points];
  const ages = all.map((p) => p.age), scores = all.map((p) => p.score);
  const x0 = Math.floor(Math.min(...ages)) - 0.5, x1 = Math.ceil(Math.max(...ages)) + 0.5;
  const y0 = Math.floor(Math.min(...scores) / 10) * 10 - 5, y1 = Math.min(720, Math.ceil(Math.max(...scores) / 10) * 10 + 5);
  const W = 900, H = 300, L = 46, R = 110, T = 12, B = 30;
  const sx = (v: number) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
  const sy = (s: number) => T + (1 - (s - y0) / (y1 - y0)) * (H - T - B);
  const years: number[] = [];
  for (let v = Math.ceil(x0); v <= x1; v++) years.push(v);
  const yTicks: number[] = [];
  for (let s = Math.ceil(y0 / 10) * 10; s <= y1; s += 10) yTicks.push(s);
  const step = yTicks.length > 8 ? 2 : 1;
  const show = (e: React.MouseEvent, text: string) => {
    const box = (e.currentTarget as SVGElement).ownerSVGElement!.getBoundingClientRect();
    setHover({ x: e.clientX - box.left, y: e.clientY - box.top, text });
  };
  const series = [{ s: a, cls: "duo-a" }, { s: b, cls: "duo-b" }];
  return (
    <div className="chart-wrap age-wrap" onMouseLeave={() => setHover(null)}>
      <svg className="age-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${a.name} and ${b.name}: qualification score by age`}>
        {yTicks.filter((_, i) => i % step === 0).map((s) => (
          <g key={s}><line x1={L} x2={W - R} y1={sy(s)} y2={sy(s)} className="tc-grid" />
            <text x={L - 6} y={sy(s) + 4} textAnchor="end" className="tc-label">{s}</text></g>
        ))}
        {years.map((v) => <text key={v} x={sx(v)} y={H - 8} textAnchor="middle" className="tc-label">{v}</text>)}
        <text x={W - R} y={H - 8} textAnchor="end" className="tc-label">age</text>
        {series.map(({ s, cls }) => (
          <g key={cls} className={cls}>
            {s.points.map((p, i) => <circle key={i} cx={sx(p.age)} cy={sy(p.score)} r={2.4} className="duo-raw" />)}
            <path d={splinePath(s.curve.map((p) => [sx(p.age), sy(p.score)] as Pt))} className="duo-line" />
            {s.curve.map((p) => (
              <circle key={p.age} cx={sx(p.age)} cy={sy(p.score)} r={5} className="duo-dot"
                onMouseMove={(e) => show(e, `${s.name} · age ${Math.floor(p.age)} · ${fmtScore(p.score)} (mean of ${p.n})`)} />
            ))}
            {s.curve.length > 0 && (
              <text x={sx(s.curve[s.curve.length - 1].age) + 9} y={sy(s.curve[s.curve.length - 1].score) + 4} className="duo-name">
                {s.name.split(" ").slice(-1)[0]}
              </text>
            )}
          </g>
        ))}
      </svg>
      {hover && <div className="chart-tip" style={{ left: hover.x, top: hover.y }}>{hover.text}</div>}
    </div>
  );
}

export function AgeCurve({ name, curve, points, champions }: {
  name: string; curve: AgePoint[]; points: { age: number; score: number }[]; champions: Pick<ChampionBand, "source" | "year" | "olympic" | "medallists">;
}) {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const lines = champions.medallists.filter((m) => !hidden.has(m.name));
  const all = [...curve, ...points, ...lines.flatMap((m) => m.curve)];
  const ages = all.map((p) => p.age), scores = all.map((p) => p.score);
  const x0 = Math.floor(Math.min(...ages)) - 0.5, x1 = Math.ceil(Math.max(...ages)) + 0.5;
  const y0 = Math.floor(Math.min(...scores) / 10) * 10 - 5, y1 = Math.min(720, Math.ceil(Math.max(...scores) / 10) * 10 + 5);
  const W = 900, H = 330, L = 46, R = 130, T = 12, B = 30;
  const sx = (a: number) => L + ((a - x0) / (x1 - x0)) * (W - L - R);
  const sy = (s: number) => T + (1 - (s - y0) / (y1 - y0)) * (H - T - B);
  const years: number[] = [];
  for (let a = Math.ceil(x0); a <= x1; a++) years.push(a);
  const yTicks: number[] = [];
  for (let s = Math.ceil(y0 / 10) * 10; s <= y1; s += 10) yTicks.push(s);
  const step = yTicks.length > 8 ? 2 : 1;
  const show = (e: React.MouseEvent, text: string) => {
    const box = (e.currentTarget as SVGElement).ownerSVGElement!.getBoundingClientRect();
    setHover({ x: e.clientX - box.left, y: e.clientY - box.top, text });
  };
  const toggle = (n: string) => setHidden((h) => { const next = new Set(h); if (next.has(n)) next.delete(n); else next.add(n); return next; });

  return (
    <>
      <div className="chart-wrap age-wrap" onMouseLeave={() => setHover(null)}>
        <svg className="age-chart" viewBox={`0 0 ${W} ${H}`} role="img"
          aria-label={`${name}'s qualification scores by age against ${champions.source} medallists`}>
          {yTicks.filter((_, i) => i % step === 0).map((s) => (
            <g key={s}><line x1={L} x2={W - R} y1={sy(s)} y2={sy(s)} className="tc-grid" />
              <text x={L - 6} y={sy(s) + 4} textAnchor="end" className="tc-label">{s}</text></g>
          ))}
          {years.map((a) => <text key={a} x={sx(a)} y={H - 8} textAnchor="middle" className="tc-label">{a}</text>)}
          <text x={W - R} y={H - 8} textAnchor="end" className="tc-label">age</text>
          {lines.map((m) => {
            const pts = m.curve.map((p) => [sx(p.age), sy(p.score)] as Pt);
            const end = pts[pts.length - 1];
            return (
              <g key={m.name} className={`champ ${MEDAL_CLASS[m.medal] ?? ""}`}>
                <path d={splinePath(pts)} className="champ-line" />
                {m.curve.map((p) => (
                  <circle key={p.age} cx={sx(p.age)} cy={sy(p.score)} r={4} className="champ-dot"
                    onMouseMove={(e) => show(e, `${m.name} · age ${Math.floor(p.age)} · ${fmtScore(p.score)} (mean of ${p.n})`)} />
                ))}
                <text x={end[0] + 8} y={end[1] + 4} className="champ-name">{m.name.split(" ").slice(-1)[0]}</text>
              </g>
            );
          })}
          {points.map((p, i) => <circle key={i} cx={sx(p.age)} cy={sy(p.score)} r={2.6} className="me-raw" />)}
          {curve.length > 0 && (
            <g className="me">
              <path d={splinePath(curve.map((p) => [sx(p.age), sy(p.score)] as Pt))} className="me-line" />
              {curve.map((p) => (
                <circle key={p.age} cx={sx(p.age)} cy={sy(p.score)} r={5.5} className="me-dot"
                  onMouseMove={(e) => show(e, `${name} · age ${Math.floor(p.age)} · ${fmtScore(p.score)} (mean of ${p.n})`)} />
              ))}
              <text x={sx(curve[curve.length - 1].age) + 9} y={sy(curve[curve.length - 1].score) + 4} className="me-name">{name.split(" ").slice(-1)[0]}</text>
            </g>
          )}
        </svg>
        {hover && <div className="chart-tip" style={{ left: hover.x, top: hover.y }}>{hover.text}</div>}
      </div>
      <div className="legend age-legend">
        <span className="me-key"><i className="lg-line" />{name}</span>
        {champions.medallists.map((m) => (
          <button key={m.name} type="button" className={`champ-key ${MEDAL_CLASS[m.medal] ?? ""}`} aria-pressed={!hidden.has(m.name)}
            onClick={() => toggle(m.name)} title="Show or hide this medallist">
            <i />{m.name} ({m.noc}) · {championKind(champions)} {m.medal.toLowerCase()} {champions.year} · born {m.born.slice(0, 4)}
          </button>
        ))}
      </div>
    </>
  );
}
