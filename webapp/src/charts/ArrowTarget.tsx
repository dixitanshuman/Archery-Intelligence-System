import { DASH, fmtArrow } from "../lib/format";
import type { ArrowBenchmark } from "../types";

const C = 100;
const W = 18;
const RINGS: [number, string][] = [[6, "#1C9BD8"], [7, "#E5322D"], [8, "#E5322D"], [9, "#FFD23F"], [10, "#FFD23F"]];
const EDGE = RINGS.length * W;

/** Places an average on the face: a ring's middle is its value, so 9.5 sits on the 9/10 line. */
function Marker({ value, degrees, letter }: { value: number | null; degrees: number; letter: string }) {
  if (value === null) return null;
  const r = Math.min(Math.max(0, (10.5 - value) * W), EDGE);
  const a = (degrees * Math.PI) / 180;
  const x = C + r * Math.cos(a);
  const y = C + r * Math.sin(a);
  return (
    <g>
      <circle cx={x} cy={y} r={9} fill="#0B0F1A" stroke="#fff" strokeWidth={2} />
      <text x={x} y={y + 3.5} textAnchor="middle" fontSize={9.5} fontWeight={800} fill="#fff">{letter}</text>
    </g>
  );
}

function Entry({ letter, value, label }: { letter: string; value: number | null; label: string }) {
  return (
    <div>
      <b className="m" style={value === null ? { opacity: 0.35 } : undefined}>{letter}</b>
      <span className={value === null ? "na" : undefined}><strong>{fmtArrow(value)}</strong>{label}</span>
    </div>
  );
}

export function ArrowTarget({ qual, roundRobin, matches, setOnly, benchmarks = [] }: {
  qual: number | null; roundRobin: number | null; matches: number | null; setOnly: number; benchmarks?: ArrowBenchmark[];
}) {
  return (
    <div className="tgt-wrap">
    <div className="tgt">
      <svg viewBox="0 0 200 200" width="200" height="200" role="img" aria-label="Arrow averages placed on the target face">
        {RINGS.map(([k, colour]) => <circle key={k} cx={C} cy={C} r={(11 - k) * W} fill={colour} stroke="rgba(0,0,0,.28)" />)}
        <circle cx={C} cy={C} r={W / 2} fill="none" stroke="rgba(0,0,0,.28)" />
        {[6, 7, 8, 9].map((k) => (
          <text key={k} x={C - (10.5 - k) * W} y={C + 4} textAnchor="middle" fontSize={10} fontWeight={700}
            fill={k >= 9 ? "#5a4700" : "#fff"}>{k}</text>
        ))}
        <Marker value={qual} degrees={-55} letter="Q" />
        <Marker value={roundRobin} degrees={35} letter="R" />
        <Marker value={matches} degrees={125} letter="E" />
      </svg>
      <div className="tlist">
        <Entry letter="Q" value={qual} label="Qualification · last 12 months" />
        <Entry letter="R" value={roundRobin} label="Round robin" />
        <Entry letter="E" value={matches} label="Elimination matches" />
        {setOnly > 0 && (
          <div>
            <b className="m" style={{ opacity: 0.35 }}>N</b>
            <span className="na"><strong>{DASH}</strong>
              {setOnly} match{setOnly === 1 ? "" : "es"} with set points only, so no arrow scores</span>
          </div>
        )}
      </div>
    </div>
      {benchmarks.length > 0 && (
        <table className="mini bench-table">
          <caption>Against the medallists, at their championship</caption>
          <thead><tr><th scope="col" /><th scope="col" className="n">Qualification</th><th scope="col" className="n">Elimination</th></tr></thead>
          <tbody>
            <tr className="bench-me"><th scope="row">This archer</th><td className="n">{fmtArrow(qual)}</td><td className="n">{fmtArrow(matches)}</td></tr>
            {benchmarks.map((b) => (
              <tr key={b.short} title={b.medallists.map((m) => `${m.medal} · ${m.name}: ${fmtArrow(m.qual)} / ${fmtArrow(m.elim)}`).join("\n")}>
                <th scope="row">{b.label} medallists</th><td className="n">{fmtArrow(b.qual)}</td><td className="n">{fmtArrow(b.elim)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
