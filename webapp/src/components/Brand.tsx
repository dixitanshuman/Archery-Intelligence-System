import { Link } from "react-router";
import { APP_TITLE } from "../../netlify/lib/brand";

/* The BullsAi logo (approved 2026-09-27): BULLS, a drawn recurve bow standing in for the proofreader's
 * caret, a bullseye holding the silent A in its gold, and the I. It is said "Bulls-eye". The geometry
 * matches the files in `webapp logo/bullsai-bow-*`. Colours that change with the background come from
 * CSS: .wm-bulls (the letters), .wm-bow (the bow), .wm-arw (the arrow), .wm-core (the target's dark ring). */

const ORANGE = "#E85838";
const GOLD = "#F5A70F";
const NAVY = "#0A1F4D";
const DISP = "'Saira Condensed', 'Barlow Condensed', sans-serif";

/** A bullseye with the silent A in the gold; r is the outer radius (23 in the wordmark). */
function Target({ cx, cy, r = 23, outer = true, core }: { cx: number; cy: number; r?: number; outer?: boolean; core?: string }) {
  return (
    <g transform={`translate(${cx} ${cy}) scale(${r / 23})`}>
      {outer && <circle r={23} fill={ORANGE} />}
      <circle r={18.5} fill="#FFFFFF" />
      <circle r={14.5} className={core ? undefined : "wm-core"} fill={core} />
      <circle r={10.5} fill={GOLD} />
      <text y={5.6} fontFamily={DISP} fontWeight={800} fontSize={15} fill={NAVY} opacity={0.45} textAnchor="middle">A</text>
    </g>
  );
}

/** The recurve bow in a 60 x 112 box: riser at the caret's point, drawn string, arrow aimed up. */
function Bow({ x, y, s, bow, arrow, fletch = ORANGE }: { x: number; y: number; s: number; bow?: string; arrow?: string; fletch?: string }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} className={bow ? undefined : "wm-bow"} style={bow ? { color: bow } : undefined}>
      <path d="M5 71 L30 93 L55 71" fill="none" stroke="currentColor" strokeWidth={1.3} />
      <path d="M25.5 45 C22 55 16 64 10 69 C7.5 71 5.5 71 4.2 69.2" fill="none" stroke="currentColor" strokeWidth={4.6} strokeLinecap="round" />
      <path d="M34.5 45 C38 55 44 64 50 69 C52.5 71 54.5 71 55.8 69.2" fill="none" stroke="currentColor" strokeWidth={4.6} strokeLinecap="round" />
      <path d="M23 46.5 L30 31 L37 46.5 L33.6 48.5 L30 41.5 L26.4 48.5 Z" fill="currentColor" stroke="currentColor" strokeWidth={1.5} strokeLinejoin="round" />
      <g className={arrow ? undefined : "wm-arw"} style={arrow ? { color: arrow } : undefined}>
        <line x1={30} y1={99} x2={30} y2={9} stroke="currentColor" strokeWidth={2.4} />
        <path d="M25.6 12 L30 2 L34.4 12 Z" fill="currentColor" />
      </g>
      <path d="M30 101 L24.5 110 L30 106 L35.5 110 Z M30 94 L25 102 L30 99 L35 102 Z" fill={fletch} />
    </g>
  );
}

function LetterI({ x, y, s, fill }: { x: number; y: number; s: number; fill: string }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} fill={fill}>
      <rect width={48} height={13} />
      <rect x={16.5} width={15} height={84} />
      <rect y={71} width={48} height={13} />
    </g>
  );
}

/** The wordmark's parts in its 330 x 176 box. */
function WordmarkParts() {
  return (
    <>
      <text className="wm-bulls" x={14} y={142} fontFamily={DISP} fontWeight={800} fontSize={98} textLength={198} lengthAdjust="spacingAndGlyphs">BULLS</text>
      <Target cx={234} cy={31} />
      <Bow x={206} y={60} s={56 / 60} />
      <LetterI x={264} y={58} s={1} fill={ORANGE} />
    </>
  );
}

/** The orange monogram. Below 48 px the simple cut drops the A, the string and the arrow, which blur at tab size. */
export function BullsMark({ size = 30 }: { size?: number }) {
  return (
    <svg className="bm" width={size} height={size} viewBox="0 0 100 100" aria-hidden="true" focusable="false">
      <rect x={1} y={1} width={98} height={98} rx={22} fill={ORANGE} />
      {size >= 48 ? (
        <>
          <Target cx={31} cy={23} r={(16.5 * 23) / 18.5} outer={false} core={NAVY} />
          <Bow x={14.4} y={36} s={0.5536} bow="#FFFFFF" arrow={NAVY} fletch={NAVY} />
          <LetterI x={58} y={24.75} s={0.625} fill={NAVY} />
        </>
      ) : (
        <>
          <circle cx={32} cy={28} r={21} fill="#FFFFFF" />
          <circle cx={32} cy={28} r={11.5} fill={GOLD} />
          <path d="M13 88 C18 84 26 74 32 60 C38 74 46 84 51 88" fill="none" stroke="#FFFFFF" strokeWidth={9} strokeLinecap="round" strokeLinejoin="round" />
          <rect x={60} y={14} width={28} height={13} fill={NAVY} />
          <rect x={67} y={14} width={14} height={72} fill={NAVY} />
          <rect x={60} y={73} width={28} height={13} fill={NAVY} />
        </>
      )}
    </svg>
  );
}

/** BULLS, the bow-caret, the bullseye and the I. */
export function Wordmark({ height = 44 }: { height?: number }) {
  return (
    <svg className="wm" height={height} width={(height * 330) / 176} viewBox="0 0 330 176" aria-hidden="true" focusable="false">
      <WordmarkParts />
    </svg>
  );
}

/** VBF'S over the wordmark: the sign-in card. */
export function Lockup({ width = 300 }: { width?: number }) {
  return (
    <svg className="wm" width={width} height={(width * 206) / 330} viewBox="0 0 330 206" aria-hidden="true" focusable="false">
      <text className="wm-vbf" x={16} y={28} fontFamily="Inter, sans-serif" fontWeight={800} fontSize={19} letterSpacing={5}>VBF'S</text>
      <g transform="translate(0 30)"><WordmarkParts /></g>
    </svg>
  );
}

export function Brand() {
  return (
    <Link to="/" className="brand" aria-label={`${APP_TITLE}, home`}>
      <BullsMark />
      <Wordmark />
      <small>VBF</small>
    </Link>
  );
}
