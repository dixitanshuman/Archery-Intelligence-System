import { createContext, useContext, useEffect, useState, type ReactElement, type SVGProps } from "react";

/** An archery scene for each designation, drawn in the photo circle until a portrait is saved.
 *  Motion is SVG animation, left out entirely when the viewer asks for reduced motion. */
export type AvatarKind =
  | "director" | "performance" | "procurement" | "coach" | "manager" | "data" | "talent"
  | "nutrition" | "psychology" | "medicine" | "physio" | "massage" | "admin" | "target";

const RULES: [RegExp, AvatarKind][] = [
  [/high performance director/i, "director"],
  [/performance manager/i, "performance"],
  [/procurement/i, "procurement"],
  [/coach/i, "coach"],
  [/data scientist/i, "data"],
  [/talent/i, "talent"],
  [/nutrition/i, "nutrition"],
  [/psycholog/i, "psychology"],
  [/medicine/i, "medicine"],
  [/physio/i, "physio"],
  [/masseu|massage/i, "massage"],
  [/admin/i, "admin"],
  [/manager/i, "manager"],
];

export function avatarFor(role: string): AvatarKind {
  return RULES.find(([pattern]) => pattern.test(role))?.[1] ?? "target";
}

const Motion = createContext(true);

function usePrefersMotion(): boolean {
  const query = typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  const [reduced, setReduced] = useState(query?.matches ?? false);
  useEffect(() => {
    if (!query) return;
    const on = () => setReduced(query.matches);
    query.addEventListener("change", on);
    return () => query.removeEventListener("change", on);
  }, [query]);
  return !reduced;
}

/** <animate>, or nothing under reduced motion. */
function Anim(props: SVGProps<SVGAnimateElement>) {
  return useContext(Motion) ? <animate repeatCount="indefinite" {...props} /> : null;
}
function AnimT(props: SVGProps<SVGAnimateTransformElement>) {
  return useContext(Motion) ? <animateTransform repeatCount="indefinite" {...props} /> : null;
}

const RING = ["#F4F1E8", "#1F2330", "#1E88E5", "#E53935", "#F5C518"];

function Target({ cx, cy, r }: { cx: number; cy: number; r: number }) {
  return (
    <g>
      {RING.map((fill, i) => (
        <circle key={fill} cx={cx} cy={cy} r={r * (1 - i * 0.2)} fill={fill} stroke={i === 1 ? "#F4F1E8" : "none"} strokeWidth={i === 1 ? 0.6 : 0} />
      ))}
    </g>
  );
}

/** An arrow with its point at (0,0), pointing along +x, tail at -len. */
function Arrow({ len, colour = "#F4F1E8" }: { len: number; colour?: string }) {
  return (
    <g>
      <line x1={-len} y1={0} x2={-3} y2={0} stroke={colour} strokeWidth={2} strokeLinecap="round" />
      <polygon points="0,0 -6,-3 -6,3" fill={colour} />
      <polygon points={`${-len},0 ${-len - 5},-4 ${-len + 3},0`} fill="#E53935" />
      <polygon points={`${-len},0 ${-len - 5},4 ${-len + 3},0`} fill="#E53935" />
    </g>
  );
}

function gear(cx: number, cy: number, outer: number, inner: number, teeth: number): string {
  const step = (Math.PI * 2) / (teeth * 2);
  const pts: string[] = [];
  for (let i = 0; i < teeth * 2; i++) {
    const r = i % 2 === 0 ? outer : inner;
    for (const k of [-0.42, 0.42]) {
      const a = i * step + k * step;
      pts.push(`${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`);
    }
  }
  return `M${pts.join(" L")} Z`;
}

const SCENES: Record<AvatarKind, () => ReactElement> = {
  // The director: the arrow finds the gold, under three rank chevrons.
  director: () => (
    <>
      <polyline points="34,22 44,15 54,22" className="av-gold-line" />
      <polyline points="34,29 44,22 54,29" className="av-gold-line" />
      <Target cx={46} cy={54} r={22} />
      <g transform="translate(46 54) rotate(-18)">
        <g>
          <Arrow len={32} />
          <AnimT attributeName="transform" type="translate" values="-46 0;0 0;0 0" keyTimes="0;0.25;1" dur="3.2s" />
          <Anim attributeName="opacity" values="0;1;1" keyTimes="0;0.2;1" dur="3.2s" />
        </g>
      </g>
    </>
  ),
  // Performance: bars rising over a baseline, and a trend arrow climbing past them.
  performance: () => (
    <>
      <line x1={16} y1={70} x2={72} y2={70} className="av-line" />
      {[[24, 14, "#1E88E5", 0], [38, 24, "#E53935", 0.2], [52, 36, "#F5C518", 0.4]].map(([x, h, fill, delay]) => (
        <rect key={String(x)} x={Number(x)} y={70 - Number(h)} width={10} height={Number(h)} rx={1.5} fill={String(fill)}>
          <Anim attributeName="height" values={`0;${h};${h}`} keyTimes="0;0.35;1" dur="3s" begin={`${delay}s`} />
          <Anim attributeName="y" values={`70;${70 - Number(h)};${70 - Number(h)}`} keyTimes="0;0.35;1" dur="3s" begin={`${delay}s`} />
        </rect>
      ))}
      <g transform="translate(72 20) rotate(-38)"><Arrow len={50} /></g>
    </>
  ),
  // Procurement: a stocked quiver whose arrows lift in turn, and a bow beside it.
  procurement: () => (
    <>
      <path d="M20 16 Q 6 44 20 72" className="av-bow" />
      <line x1={20} y1={16} x2={20} y2={72} className="av-string" />
      <g transform="rotate(12 48 56)">
        {[40, 48, 56].map((x, i) => (
          <g key={x}>
            <line x1={x} y1={20} x2={x} y2={46} stroke="#F4F1E8" strokeWidth={2} />
            <polygon points={`${x},18 ${x - 4},26 ${x},23`} fill={["#E53935", "#1E88E5", "#F5C518"][i]} />
            <polygon points={`${x},18 ${x + 4},26 ${x},23`} fill={["#E53935", "#1E88E5", "#F5C518"][i]} />
            <AnimT attributeName="transform" type="translate" values="0 0;0 -5;0 0" dur="2.4s" begin={`${i * 0.4}s`} />
          </g>
        ))}
        <rect x={34} y={40} width={28} height={36} rx={6} fill="#8D5A2B" stroke="#5E3A1B" strokeWidth={1.5} />
        <line x1={38} y1={48} x2={58} y2={48} stroke="#5E3A1B" strokeWidth={1.5} />
      </g>
    </>
  ),
  // The coach: a full draw and release, with the whistle close by.
  coach: () => (
    <>
      <path d="M34 12 Q 12 44 34 76" className="av-bow" />
      <polyline points="34,12 34,44 34,76" className="av-string">
        <Anim attributeName="points" values="34,12 34,44 34,76;34,12 58,44 34,76;34,12 58,44 34,76;34,12 34,44 34,76;34,12 34,44 34,76"
          keyTimes="0;0.45;0.65;0.7;1" dur="3.2s" />
      </polyline>
      <g transform="translate(6 44) rotate(180)">
        <g>
          <Arrow len={30} />
          <AnimT attributeName="transform" type="translate" values="0 0;-24 0;-24 0;60 0;60 0" keyTimes="0;0.45;0.65;0.75;1" dur="3.2s" />
          <Anim attributeName="opacity" values="1;1;1;0;0" keyTimes="0;0.45;0.65;0.75;1" dur="3.2s" />
        </g>
      </g>
      <path d="M62 56 C 66 48, 76 50, 76 58" className="av-line" />
      <circle cx={66} cy={66} r={7} fill="#F5C518" />
      <rect x={66} y={58} width={12} height={6} rx={2} fill="#F5C518" />
      <circle cx={66} cy={66} r={2.4} fill="#1F2330" />
    </>
  ),
  // The sports manager: a clipboard of mini targets, each ticked off in turn.
  manager: () => (
    <>
      <rect x={20} y={16} width={48} height={60} rx={5} fill="#F4F1E8" stroke="#8B93A7" strokeWidth={1.5} />
      <rect x={34} y={11} width={20} height={9} rx={2.5} fill="#8B93A7" />
      {[32, 46, 60].map((y, i) => (
        <g key={y}>
          <Target cx={30} cy={y} r={5} />
          <line x1={40} y1={y} x2={60} y2={y} stroke="#8B93A7" strokeWidth={2} strokeLinecap="round" />
          <polyline points={`${50},${y - 1} ${54},${y + 3} ${62},${y - 6}`} fill="none" stroke="#2E9E5B" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" opacity={0}>
            <Anim attributeName="opacity" values="0;0;1;1;0" keyTimes={`0;${0.1 + i * 0.2};${0.15 + i * 0.2};0.9;1`} dur="3.6s" />
          </polyline>
        </g>
      ))}
    </>
  ),
  // The data scientist: arrow holes land in a group, and the group's spread is drawn round them.
  data: () => (
    <>
      <Target cx={44} cy={44} r={32} />
      {[[46, 41], [41, 47], [49, 48], [43, 43], [47, 45], [40, 40]].map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r={2.5} fill="#111" stroke="#F4F1E8" strokeWidth={0.8} opacity={0}>
          <Anim attributeName="opacity" values="0;0;1;1;0" keyTimes={`0;${0.08 * i};${0.08 * i + 0.04};0.9;1`} dur="4s" />
        </circle>
      ))}
      <circle cx={44.3} cy={44} r={9} fill="none" stroke="#F4F1E8" strokeWidth={1.2} strokeDasharray="2 2" opacity={0}>
        <Anim attributeName="opacity" values="0;0;1;1;0" keyTimes="0;0.5;0.56;0.9;1" dur="4s" />
      </circle>
      <line x1={12} y1={44} x2={76} y2={44} stroke="#F4F1E8" strokeWidth={0.6} strokeDasharray="1.5 2.5" opacity={0.7} />
      <line x1={44} y1={12} x2={44} y2={76} stroke="#F4F1E8" strokeWidth={0.6} strokeDasharray="1.5 2.5" opacity={0.7} />
    </>
  ),
  // Talent identification: a magnifier sweeping a row of rising stars.
  talent: () => (
    <>
      <Target cx={44} cy={24} r={10} />
      {[22, 44, 66].map((x) => (
        <polygon key={x} points={star(x, 60, 7, 3)} fill={x === 44 ? "#F5C518" : "#8B93A7"} />
      ))}
      <g>
        <circle cx={44} cy={58} r={12} fill="rgba(255,255,255,.12)" stroke="#F5C518" strokeWidth={3} />
        <line x1={53} y1={67} x2={62} y2={76} stroke="#F5C518" strokeWidth={4} strokeLinecap="round" />
        <AnimT attributeName="transform" type="translate" values="-22 0;0 0;22 0;0 0;-22 0" dur="5s" />
      </g>
    </>
  ),
  // The nutritionist: William Tell's apple, and the arrow that finds it.
  nutrition: () => (
    <>
      <g>
        <path d="M44 30 C 30 22, 16 34, 22 52 C 26 66, 38 72, 44 68 C 50 72, 62 66, 66 52 C 72 34, 58 22, 44 30 Z" fill="#E53935" />
        <path d="M44 30 C 45 25, 45 22, 47 18" stroke="#6D4C2F" strokeWidth={2.5} fill="none" strokeLinecap="round" />
        <ellipse cx={53} cy={21} rx={7} ry={3.5} fill="#43A047" transform="rotate(-25 53 21)" />
        <ellipse cx={34} cy={40} rx={4} ry={7} fill="rgba(255,255,255,.25)" transform="rotate(20 34 40)" />
        <AnimT attributeName="transform" type="rotate" values="0 44 50;0 44 50;-7 44 50;4 44 50;0 44 50;0 44 50" keyTimes="0;0.3;0.38;0.46;0.54;1" dur="3.4s" />
      </g>
      <g transform="translate(48 49)">
        <g>
          <Arrow len={36} />
          <AnimT attributeName="transform" type="translate" values="-60 0;0 0;0 0" keyTimes="0;0.3;1" dur="3.4s" />
          <Anim attributeName="opacity" values="0;1;1" keyTimes="0;0.15;1" dur="3.4s" />
        </g>
      </g>
    </>
  ),
  // The psychologist: a target held in mind, with focus radiating out.
  psychology: () => (
    <>
      <path d="M30 76 L30 62 C 20 56, 17 42, 23 31 C 29 18, 50 13, 61 23 C 67 29, 67 37, 65 42 L 71 50 L 65 52 L 65 58 C 65 62, 61 64, 55 63 L 53 76 Z"
        fill="rgba(139,147,167,.35)" stroke="#8B93A7" strokeWidth={1.5} />
      <Target cx={42} cy={37} r={11} />
      <circle cx={42} cy={37} r={11} fill="none" stroke="#F5C518" strokeWidth={1.5}>
        <Anim attributeName="r" values="11;21" dur="2.4s" />
        <Anim attributeName="opacity" values="0.9;0" dur="2.4s" />
      </circle>
    </>
  ),
  // Integrative medicine: a green cross with the gold at its heart, over a steady pulse.
  medicine: () => (
    <>
      <path d="M38 14 h12 v14 h14 v12 h-14 v14 h-12 v-14 h-14 v-12 h14 Z" fill="#43A047" />
      <Target cx={44} cy={34} r={5} />
      <polyline points="8,66 24,66 29,58 34,74 40,50 45,66 56,66 60,61 64,66 80,66" fill="none" stroke="#F5C518" strokeWidth={2.5}
        strokeLinejoin="round" strokeLinecap="round" strokeDasharray="110" strokeDashoffset="110">
        <Anim attributeName="stroke-dashoffset" values="110;0;-110" dur="2.6s" />
      </polyline>
    </>
  ),
  // The physiotherapist: an archer at full draw, with the working joints pulsing.
  physio: () => (
    <>
      <path d="M30 14 Q 16 36 30 58" className="av-bow" />
      <polyline points="30,14 61,31 30,58" className="av-string" />
      <g className="av-figure">
        <circle cx={58} cy={24} r={6} />
        <line x1={58} y1={31} x2={58} y2={60} />
        <line x1={58} y1={60} x2={50} y2={78} />
        <line x1={58} y1={60} x2={66} y2={78} />
        <line x1={58} y1={36} x2={30} y2={36} />
        <polyline points="58,36 71,34 61,31" fill="none" />
      </g>
      {[[58, 36, 0], [71, 34, 0.6]].map(([x, y, d]) => (
        <circle key={`${x}`} cx={x} cy={y} r={4} fill="none" stroke="#F5C518" strokeWidth={1.8}>
          <Anim attributeName="r" values="3;9" dur="1.8s" begin={`${d}s`} />
          <Anim attributeName="opacity" values="1;0" dur="1.8s" begin={`${d}s`} />
        </circle>
      ))}
    </>
  ),
  // The masseur: an archer's shoulders from behind, eased by pressure that ripples out.
  massage: () => (
    <>
      <circle cx={44} cy={26} r={10} fill="rgba(139,147,167,.55)" />
      <path d="M12 80 C 12 54, 27 42, 44 42 C 61 42, 76 54, 76 80 Z" fill="rgba(139,147,167,.4)" />
      <line x1={44} y1={46} x2={44} y2={80} stroke="rgba(139,147,167,.6)" strokeWidth={1.5} />
      {[[30, 54, 0], [58, 54, 0.8]].map(([x, y, d]) => (
        <g key={`${x}`}>
          <circle cx={x} cy={y} r={5.5} fill="#F5C518">
            <AnimT attributeName="transform" type="translate" values="0 0;0 2.5;0 0" dur="1.6s" begin={`${d}s`} />
          </circle>
          <circle cx={x} cy={y} r={6} fill="none" stroke="#F5C518" strokeWidth={1.4}>
            <Anim attributeName="r" values="6;14" dur="1.6s" begin={`${d}s`} />
            <Anim attributeName="opacity" values="0.9;0" dur="1.6s" begin={`${d}s`} />
          </circle>
        </g>
      ))}
    </>
  ),
  // Admin operations: the gear that keeps everything turning, with the target at its centre.
  admin: () => (
    <>
      <path d={gear(44, 44, 30, 23, 10)} fill="#8B93A7">
        <AnimT attributeName="transform" type="rotate" values="0 44 44;360 44 44" dur="9s" />
      </path>
      <circle cx={44} cy={44} r={17} fill="var(--field)" />
      <Target cx={44} cy={44} r={13} />
    </>
  ),
  target: () => <Target cx={44} cy={44} r={30} />,
};

function star(cx: number, cy: number, outer: number, inner: number): string {
  return Array.from({ length: 10 }, (_, i) => {
    const r = i % 2 === 0 ? outer : inner;
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    return `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
  }).join(" ");
}

export function RoleAvatar({ role }: { role: string }) {
  const motion = usePrefersMotion();
  const Scene = SCENES[avatarFor(role)];
  return (
    <Motion.Provider value={motion}>
      <svg className="face avatar" viewBox="0 0 88 88" width={88} height={88} aria-hidden="true" focusable="false">
        <circle cx={44} cy={44} r={44} className="av-bg" />
        <Scene />
      </svg>
    </Motion.Provider>
  );
}
