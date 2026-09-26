import { createContext, useContext, useEffect, useId, useState, type ReactNode, type SVGProps } from "react";

/** A person drawn for each designation, shown in the photo circle until a portrait is saved: the
 *  same friendly figure for everyone (no guess at anyone's looks), dressed and equipped for the role,
 *  blinking and moving gently. Motion is SVG animation, left out under reduced motion. */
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

function Anim(props: SVGProps<SVGAnimateElement>) {
  return useContext(Motion) ? <animate repeatCount="indefinite" {...props} /> : null;
}
function AnimT(props: SVGProps<SVGAnimateTransformElement>) {
  return useContext(Motion) ? <animateTransform repeatCount="indefinite" {...props} /> : null;
}

const SKIN = "#C98E63";
const SKIN_SHADE = "#B07650";
const HAIR = "#2B2622";
const INK = "#1F2330";
const ORANGE = "#E85838";
const GOLD = "#F5C518";

function Target({ cx, cy, r }: { cx: number; cy: number; r: number }) {
  return (
    <g>
      {["#F4F1E8", "#1F2330", "#1E88E5", "#E53935", GOLD].map((fill, i) => (
        <circle key={fill} cx={cx} cy={cy} r={r * (1 - i * 0.2)} fill={fill} />
      ))}
    </g>
  );
}

type Headwear = "hair" | "cap" | "headset";

/** The figure: shoulders in the role's colours, neck, head, face and headwear. `chest` sits on the
 *  clothes; `behind` is drawn first (a quiver on the back); `face` adds to the face (glasses). */
function Figure({ shirt, headwear = "hair", behind, chest, face, blink }: {
  shirt: string; headwear?: Headwear; behind?: ReactNode; chest?: ReactNode; face?: ReactNode; blink: number;
}) {
  return (
    <>
      {behind}
      <path d="M11 90 C 11 70, 26 60, 44 60 C 62 60, 77 70, 77 90 Z" fill={shirt} />
      <rect x={39.5} y={46} width={9} height={15} rx={3} fill={SKIN_SHADE} />
      <path d="M38 60 L44 67 L50 60 Z" fill={SKIN_SHADE} />
      {chest}
      <g>
        <ellipse cx={31} cy={37} rx={2.6} ry={4} fill={SKIN} />
        <ellipse cx={57} cy={37} rx={2.6} ry={4} fill={SKIN} />
        <ellipse cx={44} cy={35} rx={13} ry={15} fill={SKIN} />
        {headwear === "cap" ? (
          <>
            <path d="M30.5 31 C 30.5 17, 57.5 17, 57.5 31 Z" fill="#F4F1E8" />
            <path d="M31 31 L57 31" stroke={ORANGE} strokeWidth={2.5} />
            <path d="M44 30 C 52 29, 60 30, 66 33 C 60 34.5, 52 34, 44 33 Z" fill="#E0DCCF" />
            <circle cx={44} cy={22.5} r={2.2} fill={ORANGE} />
          </>
        ) : (
          <path d="M30.5 34 C 29 21, 37 16.5, 45 17 C 53 17.5, 59 23, 57.5 34 C 55 28, 50 25, 44 25.5 C 38 25.5, 33 28.5, 30.5 34 Z" fill={HAIR} />
        )}
        {headwear === "headset" && (
          <>
            <path d="M29 36 C 29 16, 59 16, 59 36" fill="none" stroke={INK} strokeWidth={2.6} />
            <rect x={26.5} y={32} width={5.5} height={10} rx={2} fill={INK} />
            <rect x={56} y={32} width={5.5} height={10} rx={2} fill={INK} />
            <path d="M29.5 42 C 30 47, 34 49, 38.5 48.5" fill="none" stroke={INK} strokeWidth={1.6} />
            <circle cx={39} cy={48.4} r={1.8} fill={ORANGE} />
          </>
        )}
        <ellipse cx={39} cy={36} rx={1.5} ry={1.8} fill={INK}>
          <Anim attributeName="ry" values="1.8;1.8;0.2;1.8" keyTimes="0;0.93;0.96;1" dur="4.6s" begin={`${blink}s`} />
        </ellipse>
        <ellipse cx={49} cy={36} rx={1.5} ry={1.8} fill={INK}>
          <Anim attributeName="ry" values="1.8;1.8;0.2;1.8" keyTimes="0;0.93;0.96;1" dur="4.6s" begin={`${blink}s`} />
        </ellipse>
        <path d="M36.2 31.8 Q 39 30.6 41.6 31.6" fill="none" stroke={HAIR} strokeWidth={1.2} strokeLinecap="round" />
        <path d="M46.4 31.6 Q 49 30.6 51.8 31.8" fill="none" stroke={HAIR} strokeWidth={1.2} strokeLinecap="round" />
        <path d="M43.6 37.5 Q 44.6 40.5 43.2 41" fill="none" stroke={SKIN_SHADE} strokeWidth={1.1} strokeLinecap="round" />
        <path d="M39.6 43.6 Q 44 47.2 48.4 43.6" fill="none" stroke="#7A3E2A" strokeWidth={1.5} strokeLinecap="round" />
        {face}
        <AnimT attributeName="transform" type="translate" values="0 0;0 -0.8;0 0" dur="4s" begin={`${blink / 2}s`} />
      </g>
    </>
  );
}

const SCENES: Record<AvatarKind, (blink: number) => ReactNode> = {
  // The director: a suit, an orange tie, and a target pin that catches the light.
  director: (blink) => (
    <Figure shirt="#22324F" blink={blink} chest={<>
      <path d="M36.5 60 L44 75 L51.5 60 Z" fill="#F4F1E8" />
      <path d="M42.4 61 H45.6 L46.6 64.5 L44 78 L41.4 64.5 Z" fill={ORANGE} />
      <path d="M36.5 60 L41 70 M51.5 60 L47 70" stroke="#16223A" strokeWidth={1.5} />
      <Target cx={60} cy={72} r={3.6} />
      <circle cx={58.8} cy={70.6} r={1.1} fill="#fff" opacity={0}>
        <Anim attributeName="opacity" values="0;0;1;0" keyTimes="0;0.8;0.88;1" dur="3.5s" />
      </circle>
    </>} />
  ),
  // The performance manager: a tablet whose bars rise.
  performance: (blink) => (
    <Figure shirt="#1E88E5" blink={blink} chest={
      <g transform="rotate(-8 62 75)">
        <rect x={50} y={64} width={24} height={17} rx={2.5} fill={INK} stroke="#8B93A7" strokeWidth={1} />
        {[[54, 5], [60, 8], [66, 11]].map(([x, h], i) => (
          <rect key={x} x={x} y={78 - h} width={4} height={h} fill={[ORANGE, GOLD, "#43A047"][i]}>
            <Anim attributeName="height" values={`0;${h};${h}`} keyTimes="0;0.3;1" dur="3s" begin={`${i * 0.2}s`} />
            <Anim attributeName="y" values={`78;${78 - h};${78 - h}`} keyTimes="0;0.3;1" dur="3s" begin={`${i * 0.2}s`} />
          </rect>
        ))}
        <circle cx={51} cy={80} r={3} fill={SKIN} />
      </g>
    } />
  ),
  // Procurement: a quiver on the back, its arrows lifting in turn, and a bow in hand.
  procurement: (blink) => (
    <Figure shirt="#5D7A5A" blink={blink}
      behind={
        <g>
          {[62, 66, 70].map((x, i) => (
            <g key={x}>
              <line x1={x - 6} y1={70} x2={x} y2={48} stroke="#F4F1E8" strokeWidth={1.8} />
              <polygon points={`${x},46 ${x - 3},52 ${x + 0.5},50.5`} fill={[ORANGE, "#1E88E5", GOLD][i]} />
              <polygon points={`${x},46 ${x + 3.5},51 ${x + 0.5},50.5`} fill={[ORANGE, "#1E88E5", GOLD][i]} />
              <AnimT attributeName="transform" type="translate" values="0 0;0 -3;0 0" dur="2.4s" begin={`${i * 0.4}s`} />
            </g>
          ))}
        </g>
      }
      chest={<>
        <path d="M28 62 L60 90" stroke="#6D4C2F" strokeWidth={4.5} />
        <path d="M20 58 Q 9 74 20 90" fill="none" stroke="#C9A36B" strokeWidth={3.5} strokeLinecap="round" />
        <line x1={20} y1={58} x2={20} y2={90} stroke="#F4F1E8" strokeWidth={0.9} />
        <circle cx={15.5} cy={74} r={3} fill={SKIN} />
      </>} />
  ),
  // The coach: a VBF-orange tracksuit and cap, and a whistle swinging on its lanyard.
  coach: (blink) => (
    <Figure shirt={ORANGE} headwear="cap" blink={blink} chest={<>
      <line x1={44} y1={67} x2={44} y2={90} stroke="#F4F1E8" strokeWidth={1.4} />
      <path d="M22 72 L30 64 M66 72 L58 64" stroke="#F4F1E8" strokeWidth={2} strokeLinecap="round" />
      <g>
        <path d="M39 61 Q 44 72 49 61" fill="none" stroke="#F4F1E8" strokeWidth={1.2} />
        <g transform="translate(44 71)">
          <rect x={-3} y={0} width={9} height={4.5} rx={1.5} fill={GOLD} />
          <circle cx={-1} cy={3.5} r={3.4} fill={GOLD} />
          <circle cx={-1} cy={3.5} r={1.1} fill={INK} />
        </g>
        <AnimT attributeName="transform" type="rotate" values="-7 44 61;7 44 61;-7 44 61" dur="2.2s" />
      </g>
    </>} />
  ),
  // The sports manager: a clipboard of mini targets, ticked off one by one.
  manager: (blink) => (
    <Figure shirt="#00897B" blink={blink} chest={
      <g>
        <rect x={50} y={62} width={20} height={26} rx={2.5} fill="#F4F1E8" stroke="#8B93A7" strokeWidth={1} />
        <rect x={55.5} y={60} width={9} height={4} rx={1.5} fill="#8B93A7" />
        {[69, 76, 83].map((y, i) => (
          <g key={y}>
            <Target cx={54.5} cy={y} r={2.4} />
            <line x1={58.5} y1={y} x2={66.5} y2={y} stroke="#8B93A7" strokeWidth={1.4} strokeLinecap="round" />
            <polyline points={`${61},${y - 0.5} ${63},${y + 1.5} ${67.5},${y - 3}`} fill="none" stroke="#2E9E5B" strokeWidth={1.8}
              strokeLinecap="round" strokeLinejoin="round" opacity={0}>
              <Anim attributeName="opacity" values="0;0;1;1;0" keyTimes={`0;${0.1 + i * 0.2};${0.14 + i * 0.2};0.9;1`} dur="3.6s" />
            </polyline>
          </g>
        ))}
        <circle cx={51} cy={80} r={3} fill={SKIN} />
      </g>
    } />
  ),
  // The data scientist: glasses, and a laptop whose target fills with a grouping.
  data: (blink) => (
    <Figure shirt="#37474F" blink={blink}
      face={<>
        <circle cx={39} cy={36} r={4.6} fill="rgba(255,255,255,.14)" stroke={INK} strokeWidth={1.5} />
        <circle cx={49} cy={36} r={4.6} fill="rgba(255,255,255,.14)" stroke={INK} strokeWidth={1.5} />
        <line x1={43.6} y1={35.6} x2={44.4} y2={35.6} stroke={INK} strokeWidth={1.5} />
      </>}
      chest={<>
        <path d="M34 62 Q 36 66 37 70 M54 62 Q 52 66 51 70" stroke="#F4F1E8" strokeWidth={1} fill="none" />
        <rect x={27} y={68} width={34} height={20} rx={2.5} fill={INK} stroke="#8B93A7" strokeWidth={1} />
        <Target cx={44} cy={78} r={7.5} />
        {[[45, 77], [42.6, 79], [46.2, 79.4], [43.6, 76.6], [44.8, 80]].map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={0.9} fill="#111" stroke="#fff" strokeWidth={0.3} opacity={0}>
            <Anim attributeName="opacity" values="0;0;1;1;0" keyTimes={`0;${0.1 * i};${0.1 * i + 0.04};0.9;1`} dur="4s" />
          </circle>
        ))}
        <path d="M22 88 H66 L63 90 H25 Z" fill="#8B93A7" />
      </>} />
  ),
  // Talent identification: a magnifying glass held up, searching.
  talent: (blink) => (
    <Figure shirt="#6A4C93" blink={blink} chest={
      <g>
        <line x1={62} y1={76} x2={70} y2={86} stroke="#6D4C2F" strokeWidth={4} strokeLinecap="round" />
        <circle cx={58} cy={70} r={8.5} fill="rgba(255,255,255,.2)" stroke={GOLD} strokeWidth={2.6} />
        <polygon points={star(58, 70, 4, 1.8)} fill={GOLD} />
        <circle cx={66} cy={82} r={3} fill={SKIN} />
        <AnimT attributeName="transform" type="translate" values="0 0;-4 -2;0 0;2 -1;0 0" dur="4s" />
      </g>
    } />
  ),
  // The nutritionist: an apple tossed and caught.
  nutrition: (blink) => (
    <Figure shirt="#43A047" blink={blink} chest={<>
      <circle cx={60} cy={82} r={3.2} fill={SKIN} />
      <g>
        <path d="M60 70 C 54 66, 49 71, 51.5 77 C 53 81, 57 82, 60 80.5 C 63 82, 67 81, 68.5 77 C 71 71, 66 66, 60 70 Z" fill="#E53935" />
        <path d="M60 70 C 60.5 67.5, 61 66, 62 64.5" stroke="#6D4C2F" strokeWidth={1.4} fill="none" strokeLinecap="round" />
        <ellipse cx={64.5} cy={65.5} rx={3} ry={1.5} fill="#2E7D32" transform="rotate(-25 64.5 65.5)" />
        <AnimT attributeName="transform" type="translate" values="0 0;0 -9;0 0;0 0" keyTimes="0;0.3;0.6;1" dur="2.6s" />
      </g>
    </>} />
  ),
  // The psychologist: a calm focus, a target held in a thought.
  psychology: (blink) => (
    <Figure shirt="#8E3B46" blink={blink} chest={<>
      <path d="M36 61 L44 70 L52 61" fill="none" stroke="#F4F1E8" strokeWidth={1.4} />
      <g>
        <circle cx={62} cy={29} r={1.3} fill="#F4F1E8" />
        <circle cx={66} cy={23} r={2.2} fill="#F4F1E8" />
        <circle cx={74} cy={14} r={9} fill="#F4F1E8" />
        <Target cx={74} cy={14} r={5.5} />
        <Anim attributeName="opacity" values="0.55;1;0.55" dur="3s" />
      </g>
    </>} />
  ),
  // Integrative medicine: a white coat, a stethoscope and a leaf.
  medicine: (blink) => (
    <Figure shirt="#F4F1E8" blink={blink} chest={<>
      <path d="M37 60 L44 72 L51 60 Z" fill="#43A047" />
      <path d="M37 60 L42 76 M51 60 L46 76" stroke="#C9C4B5" strokeWidth={1.4} />
      <path d="M37.5 62 Q 33 75 41 80 Q 49 83 52 74" fill="none" stroke="#5F6B7A" strokeWidth={1.8} />
      <circle cx={52} cy={72.5} r={2.6} fill="#5F6B7A" />
      <g>
        <path d="M60 76 C 60 70, 66 67, 70 67 C 70 72, 66 77, 60 76 Z" fill="#43A047" />
        <path d="M60 76 L67 69.5" stroke="#2E7D32" strokeWidth={0.9} />
        <AnimT attributeName="transform" type="rotate" values="-6 60 76;6 60 76;-6 60 76" dur="3s" />
      </g>
    </>} />
  ),
  // The physiotherapist: a polo with a cross, and the shoulder they're easing.
  physio: (blink) => (
    <Figure shirt="#1565C0" blink={blink} chest={<>
      <path d="M38 60 L44 64 L50 60 L48 66 L44 64 L40 66 Z" fill="#F4F1E8" />
      <path d="M55 70 h4 v-4 h3 v4 h4 v3 h-4 v4 h-3 v-4 h-4 Z" fill="#F4F1E8" />
      <circle cx={22} cy={70} r={4} fill="none" stroke={GOLD} strokeWidth={1.8}>
        <Anim attributeName="r" values="3;10" dur="1.8s" />
        <Anim attributeName="opacity" values="1;0" dur="1.8s" />
      </circle>
    </>} />
  ),
  // The masseur: a towel over the shoulder, and hands that ease the knots.
  massage: (blink) => (
    <Figure shirt="#6D4C41" blink={blink} chest={<>
      <path d="M15 76 C 20 66, 28 61, 34 61 L 32 90 L 22 90 Z" fill="#F4F1E8" />
      <path d="M17 80 C 21 71, 27 66, 33 65" stroke={ORANGE} strokeWidth={1.6} fill="none" />
      {[[56, 70, 0], [64, 76, 0.7]].map(([x, y, d]) => (
        <g key={x}>
          <circle cx={x} cy={y} r={3.4} fill={SKIN}>
            <AnimT attributeName="transform" type="translate" values="0 0;0 2;0 0" dur="1.4s" begin={`${d}s`} />
          </circle>
          <circle cx={x} cy={y} r={4} fill="none" stroke={GOLD} strokeWidth={1.2}>
            <Anim attributeName="r" values="4;9" dur="1.4s" begin={`${d}s`} />
            <Anim attributeName="opacity" values="0.9;0" dur="1.4s" begin={`${d}s`} />
          </circle>
        </g>
      ))}
    </>} />
  ),
  // Admin operations: a headset, and the gear that keeps things turning.
  admin: (blink) => (
    <Figure shirt="#546E7A" headwear="headset" blink={blink} chest={
      <g>
        <path d={gear(60, 76, 9, 6.8, 8)} fill="#C9CED8">
          <AnimT attributeName="transform" type="rotate" values="0 60 76;360 60 76" dur="8s" />
        </path>
        <circle cx={60} cy={76} r={4.5} fill="#546E7A" />
        <Target cx={60} cy={76} r={3.4} />
      </g>
    } />
  ),
  target: (blink) => <Figure shirt="#546E7A" blink={blink} />,
};

function star(cx: number, cy: number, outer: number, inner: number): string {
  return Array.from({ length: 10 }, (_, i) => {
    const r = i % 2 === 0 ? outer : inner;
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    return `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
  }).join(" ");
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

const ORDER = Object.keys(SCENES);

export function RoleAvatar({ role }: { role: string }) {
  const motion = usePrefersMotion();
  const kind = avatarFor(role);
  const clip = `av-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  // Stagger the blinks so a row of cards doesn't blink in unison.
  const blink = (ORDER.indexOf(kind) * 0.7) % 4.6;
  return (
    <Motion.Provider value={motion}>
      <svg className="face avatar" viewBox="0 0 88 88" width={88} height={88} aria-hidden="true" focusable="false">
        <defs><clipPath id={clip}><circle cx={44} cy={44} r={44} /></clipPath></defs>
        <g clipPath={`url(#${clip})`}>
          <circle cx={44} cy={44} r={44} className="av-bg" />
          {SCENES[kind](blink)}
        </g>
      </svg>
    </Motion.Provider>
  );
}
