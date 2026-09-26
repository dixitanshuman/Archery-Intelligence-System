import { Link } from "react-router";
import { APP_TITLE } from "../../netlify/lib/brand";

/** The BullsAi mark in VBF colours: the vector of `webapp logo/bullsai-vbf-mark.svg`. Its navy ring,
 *  white gap and arrow take their colours from CSS (.bm-ring, .bm-gap, .bm-ink), so the same mark
 *  turns white-on-dark in the header and on the night theme. */
export function BullsMark({ size = 30 }: { size?: number }) {
  return (
    <svg className="bm" width={size} height={size} viewBox="0 0 100 100" aria-hidden="true" focusable="false">
      <path d="M32.1 93.5 A34 34 0 1 1 67.4 43" fill="none" stroke="#E85838" strokeWidth={9} />
      <path d="M70.6 50.5 A34 34 0 0 1 71.3 55" fill="none" stroke="#E85838" strokeWidth={9} />
      <circle className="bm-ring" cx={38} cy={60} r={24} />
      <circle className="bm-gap" cx={38} cy={60} r={17} />
      <circle cx={38} cy={60} r={11} fill="#F5A70F" />
      <rect x={74} y={58} width={6} height={12} fill="#E85838" />
      <rect x={82} y={52} width={6} height={18} fill="#E85838" />
      <rect x={90} y={44} width={6} height={26} fill="#E85838" />
      <line className="bm-shaft" x1={38} y1={60} x2={76} y2={22} strokeWidth={4} strokeLinecap="round" />
      <polygon className="bm-ink" points="66.3,31.7 76.2,21.8 83,24 72.5,34.5" />
      <polygon className="bm-ink" points="66.3,31.7 76.2,21.8 74,15 63.5,25.5" />
    </svg>
  );
}

export function Brand() {
  return (
    <Link to="/" className="brand" aria-label={`${APP_TITLE}, home`}>
      <BullsMark />
      <span className="bn">Bulls<b>Ai</b></span>
      <small>VBF</small>
    </Link>
  );
}
