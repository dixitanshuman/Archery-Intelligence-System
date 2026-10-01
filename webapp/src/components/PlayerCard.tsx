import { useId } from "react";
import { Link } from "react-router";
import { DASH, fmtArrow, fmtPct, fmtScore } from "../lib/format";
import type { PlayerCardRow } from "../types";
import { BullsMark } from "./Brand";

const TIER_LABEL: Record<PlayerCardRow["tier"], string> = {
  gold: "World #3 level", silver: "World #8 level", bronze: "World #32 level", iron: "Building",
};

const SPOKES = Array.from({ length: 24 }, (_, i) => (i * Math.PI) / 12);

/** The Indian flag at 3:2: saffron, white and green, and the Ashoka Chakra with its 24 spokes, with a light gloss. */
function Flag() {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  return (
    <svg className="pc-flag" viewBox="0 0 36 24" width="30" height="20" role="img" aria-label="India">
      <defs>
        <clipPath id={`fc${uid}`}><rect width="36" height="24" rx="2.2" /></clipPath>
        <linearGradient id={`fg${uid}`} x1="0" y1="0" x2="0.35" y2="1">
          <stop offset="0" stopColor="#FFFFFF" stopOpacity=".38" />
          <stop offset=".5" stopColor="#FFFFFF" stopOpacity="0" />
          <stop offset="1" stopColor="#000000" stopOpacity=".14" />
        </linearGradient>
      </defs>
      <g clipPath={`url(#fc${uid})`}>
        <rect width="36" height="8" fill="#FF9933" />
        <rect y="8" width="36" height="8" fill="#FFFFFF" />
        <rect y="16" width="36" height="8" fill="#138808" />
        <g transform="translate(18 12)" stroke="#06038D" fill="none">
          <circle r="3.5" strokeWidth=".55" />
          {SPOKES.map((a) => <line key={a} x1="0" y1="0" x2={(3.5 * Math.cos(a)).toFixed(2)} y2={(3.5 * Math.sin(a)).toFixed(2)} strokeWidth=".22" />)}
          <circle r=".7" fill="#06038D" stroke="none" />
        </g>
        <rect width="36" height="24" fill={`url(#fg${uid})`} />
      </g>
      <rect x=".3" y=".3" width="35.4" height="23.4" rx="2" fill="none" stroke="rgba(0,0,0,.25)" strokeWidth=".6" />
    </svg>
  );
}

/** The club badge: the VBF logo set in a medallion ringed with the card's metal. */
function Club() {
  return (
    <span className="pc-club" title="VBF squad">
      <img src="/brand/vbf-logo.jpg" alt="VBF squad" width={30} height={30} />
    </span>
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

/** The small card a line-up uses: rating, event, crest and name, in the same metal and blue. */
export function MiniCard({ c, role }: { c: PlayerCardRow; role?: string }) {
  return (
    <Link className={`pcard mini ${c.tier}`} to={`/archer/${c.id}?cat=${c.category}`}
      aria-label={`${c.name}, rating ${fmtScore(c.rating)}, ${c.label}`} title={`${c.name} · ${c.label} · rating ${fmtScore(c.rating)}`}>
      <span className="pc-body">
        <span className="pc-rays" aria-hidden="true" />
        <svg className="pc-trim" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">
          <polygon points="9,1.6 91,1.6 97.6,5.6 97.6,90.4 50,98.2 2.4,90.4 2.4,5.6" vectorEffect="non-scaling-stroke" />
        </svg>
        <span className="mc-top">
          <span className="mc-rate"><strong className="pc-overall">{c.overall}</strong><span className="pc-pos">{c.category}</span></span>
          {c.vbf && <Club />}
        </span>
        <span className={c.photo ? "mc-fig photo" : "mc-fig"}>{c.photo ? <img src={c.photo} alt="" /> : <Silhouette />}</span>
        <span className="mc-name">{c.name}</span>
        {role && <span className="mc-role">{role}</span>}
      </span>
    </Link>
  );
}

/** A player card in the style of a team-of-the-year card: the rating large, the frame its world level. */
export function PlayerCard({ c, onRemove }: { c: PlayerCardRow; onRemove?: () => void }) {
  const stats: [string, string, string][] = [
    [fmtScore(c.peak), "PEK", "Peak points: their best scores against the world benchmark"],
    [fmtScore(c.best), "BST", "Best score, last 12 months"],
    [fmtScore(c.consistency), "CON", "Consistency points: how their typical scores compare with the world benchmark"],
    [fmtArrow(c.arrow), "ARW", "Qualification arrow average, last 12 months"],
    [fmtScore(c.form), "FRM", "Form points: how their recent scores compare with the world benchmark"],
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
            {c.vbf ? <Club /> : c.state && <span className="pc-state">{c.state}</span>}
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
