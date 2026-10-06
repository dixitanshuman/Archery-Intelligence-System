import { useId, useState } from "react";
import { DASH, fmtGap, fmtScore } from "../lib/format";
import type { YearMean } from "../types";
import { Info } from "./Info";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** ▲ for a rise, ▼ for a fall, ▬ for level. */
export function trendGlyph(change: number): string {
  return change > 0 ? "▲" : change < 0 ? "▼" : "▬";
}

const WORD = { "▲": "up", "▼": "down", "▬": "level" } as const;

/** The glyph drawn small and beside the figure: in the display font it would otherwise stand taller than the number. */
function Glyph({ change }: { change: number }) {
  const g = trendGlyph(change);
  return <span className="tri" role="img" aria-label={WORD[g as keyof typeof WORD]}>{g}</span>;
}

/** What a year's change is measured against: "vs 2025", and when years in between had no rounds, which ones,
 *  so a gap year is seen and not assumed away. The first year has nothing before it. */
export function sinceNote(row: YearMean): string {
  if (row.since === null) return "first year on record";
  const empty = row.year - row.since - 1;
  if (empty <= 0) return `vs ${row.since}`;
  const span = empty === 1 ? `${row.since + 1}` : `${row.since + 1}–${row.year - 1}`;
  return `vs ${row.since} · no rounds in ${span}`;
}

/** The change in the most recent year's mean score, as the tile's headline: "▲ +12", or a dash with only one year. */
export function trendHeadline(latest: YearMean | undefined): string {
  if (!latest || latest.change === null) return DASH;
  return `${trendGlyph(latest.change)} ${fmtGap(latest.change)}`;
}

function sub(latest: YearMean | undefined): string {
  if (!latest) return "no counted round";
  const rounds = plural(latest.rounds, "round");
  if (latest.change === null) return `only ${latest.year} on record · ${rounds}`;
  return `${latest.year} ${sinceNote(latest)} · ${rounds}`;
}

/** The year-by-year list, newest first. Every year with a counted round is a row, thin years included. */
export function YearList({ yearly, id }: { yearly: YearMean[]; id?: string }) {
  return (
    <div className="pop" id={id} role="group" aria-label="Mean score by year">
      <table className="mini years">
        <thead><tr><th>Year</th><th className="n">Mean</th><th className="n">Rounds</th><th>Change</th></tr></thead>
        <tbody>
          {[...yearly].reverse().map((y) => (
            <tr key={y.year}>
              <th scope="row">{y.year}</th>
              <td className="n">{fmtScore(y.mean)}</td>
              <td className="n">{plural(y.rounds, "round")}</td>
              <td>
                {y.change === null ? <span className="dt">{sinceNote(y)}</span>
                  : <><b><Glyph change={y.change} />{fmtGap(y.change)}</b> <span className="dt">{sinceNote(y)}</span></>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The Trend tile: the latest year's change in the tile; the headline opens every year. The list floats under the tile
 *  so that opening it never moves the tiles around it. */
export function TrendTileView({ yearly, open, onToggle, onClose, listId }: {
  yearly: YearMean[]; open: boolean; onToggle: () => void; onClose?: () => void; listId?: string;
}) {
  const latest = yearly[yearly.length - 1];
  return (
    <div className={open ? "kpi-pop open" : "kpi-pop"} onKeyDown={(e) => { if (e.key === "Escape") onClose?.(); }}>
      <div className="kpi">
        <div className="k">Trend<Info id="trend" /></div>
        <div className="v">
          {yearly.length > 0
            ? <button type="button" className="v-btn" aria-expanded={open} aria-controls={listId} onClick={onToggle}
                title="Show every year">{latest.change === null ? DASH : <><Glyph change={latest.change} />{fmtGap(latest.change)}</>}<span className="caret" aria-hidden="true">{open ? "▴" : "▾"}</span></button>
            : DASH}
        </div>
        <div className="s">{sub(latest)}{yearly.length > 0 ? " · click for every year" : ""}</div>
      </div>
      {open && <YearList yearly={yearly} id={listId} />}
    </div>
  );
}

export function TrendTile({ yearly }: { yearly: YearMean[] }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return <TrendTileView yearly={yearly} open={open} onToggle={() => setOpen(!open)} onClose={() => setOpen(false)} listId={id} />;
}
