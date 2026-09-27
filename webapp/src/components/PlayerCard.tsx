import { Link } from "react-router";
import { DASH, fmtArrow, fmtPct, fmtScore } from "../lib/format";
import type { PlayerCardRow } from "../types";
import { BullsMark } from "./Brand";
import { VbfMark } from "./VbfMark";

const TIER_LABEL: Record<PlayerCardRow["tier"], string> = {
  gold: "World #3 level", silver: "World #8 level", bronze: "World #32 level", iron: "Building",
};

/** The Indian flag, small: three bands and the chakra. */
function Flag() {
  return (
    <svg className="pc-flag" viewBox="0 0 30 20" width="26" height="17" aria-label="India">
      <rect width="30" height="20" fill="#FFFFFF" />
      <rect width="30" height="6.67" fill="#FF9933" />
      <rect y="13.33" width="30" height="6.67" fill="#138808" />
      <circle cx="15" cy="10" r="2.6" fill="none" stroke="#000080" strokeWidth="0.9" />
    </svg>
  );
}

/** Where the photo will go: an archer at full draw, until a portrait is saved. */
function Silhouette() {
  return (
    <svg className="pc-silhouette" viewBox="0 0 120 130" aria-hidden="true" focusable="false">
      <circle cx="74" cy="26" r="13" />
      <path d="M62 44 C 70 40, 84 40, 92 46 L 96 96 L 88 128 L 72 128 L 74 96 L 62 96 Z" />
      <path d="M64 54 L 18 52 L 18 60 L 64 64 Z" />
      <path d="M90 52 L 106 48 L 96 38 L 80 42 Z" />
      <path d="M22 14 Q 4 56 22 98" fill="none" strokeWidth="4" className="pc-bow" />
      <path d="M22 14 L 96 40 L 22 98" fill="none" strokeWidth="1.2" className="pc-string" />
    </svg>
  );
}

/** A player card in the style of a team-of-the-year card: the rating large, the frame its world level. */
export function PlayerCard({ c, onRemove }: { c: PlayerCardRow; onRemove?: () => void }) {
  const stats: [string, string, string][] = [
    [fmtScore(c.potential), "POT", "Potential points: their best 4 scores against the world benchmark"],
    [fmtScore(c.best), "BST", "Best score, last 12 months"],
    [fmtScore(c.average), "AVG", "Average points: all their scores in 2 years"],
    [fmtArrow(c.arrow), "ARW", "Qualification arrow average, last 12 months"],
    [fmtScore(c.form), "FRM", "Form points: their latest 4 scores"],
    [c.win !== null ? `${fmtPct(c.win)}%` : DASH, "WIN", "Elimination matches won"],
  ];
  return (
    <li className="pcard-slot">
      <Link className={`pcard ${c.tier}`} to={`/archer/${c.id}?cat=${c.category}`}
        aria-label={`${c.name}, rating ${fmtScore(c.rating)}, ${c.label}`}>
        <span className="pc-body">
          <span className="pc-rays" aria-hidden="true" />
          <span className="pc-shards" aria-hidden="true"><i /><i /><i /><i /><i /></span>
          {/* The inner trim follows the card's cut corners; a vector, so it stays sharp at any size. */}
          <svg className="pc-trim" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">
            <polygon points="9,1.6 91,1.6 97.6,5.6 97.6,90.4 50,98.2 2.4,90.4 2.4,5.6" vectorEffect="non-scaling-stroke" />
          </svg>
          <span className="pc-left">
            <strong className="pc-overall">{c.overall}</strong>
            <span className="pc-pos">{c.category}</span>
            <Flag />
            {c.vbf ? <VbfMark size={28} decorative /> : c.state && <span className="pc-state">{c.state}</span>}
          </span>
          <span className="pc-photo">{c.photo ? <img src={c.photo} alt="" /> : <Silhouette />}</span>
          <span className="pc-name" title={c.name}>{c.name}</span>
          <span className="pc-sub">{TIER_LABEL[c.tier]}{c.rank !== null ? ` · #${c.rank}` : ""}{c.age !== null ? ` · ${c.age}` : ""}</span>
          <span className="pc-stats">
            {stats.map(([v, k, t]) => <span key={k} className="pc-stat" title={t}><b>{v}</b><em>{k}</em></span>)}
          </span>
          <span className="pc-foot"><BullsMark size={18} /></span>
        </span>
      </Link>
      {onRemove && (
        <button type="button" className="pc-remove" onClick={onRemove} aria-label={`Remove ${c.name}'s card`} title="Remove this card">×</button>
      )}
    </li>
  );
}
