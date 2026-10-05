/** Presentation only. Nothing here derives a statistic; it formats one Python computed. */
export const DASH = "—";
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const missing = (v: number | null | undefined): v is null | undefined => v === null || v === undefined;

export function fmtScore(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  return Number.isInteger(v) ? String(v) : v.toFixed(1);
}

export const fmtPct = fmtScore;

export function fmtArrow(v: number | null | undefined): string {
  return missing(v) ? DASH : v.toFixed(2);
}

/** A signed gap: "+4", "0", "−9" (a true minus sign), one decimal when not whole. */
export function fmtGap(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  const text = fmtScore(Math.abs(v));
  if (text === "0" || text === "0.0") return "0";
  return `${v > 0 ? "+" : "−"}${text}`;
}

/** A whole number for a dense table: .5 rounds away from zero, so -64.5 is -65 as 64.5 is 65 (Math.round would
 *  give -64). Display only. A value that rounds to nothing is "0", never "-0". With `signed`, a positive reads "+4". */
export function fmtWhole(v: number | null | undefined, signed = false): string {
  if (missing(v)) return DASH;
  const magnitude = Math.abs(v);
  const floor = Math.floor(magnitude);
  const whole = magnitude - floor >= 0.5 ? floor + 1 : floor;
  if (whole === 0) return "0";
  return `${v < 0 ? "−" : signed ? "+" : ""}${whole}`;
}

/** A gap to the leader in words: "led by 3", "tied for the lead", "10.3 behind the leader". */
export function gapPhrase(v: number | null | undefined): string {
  if (missing(v)) return DASH;
  const text = fmtScore(Math.abs(v));
  if (text === "0" || text === "0.0") return "tied for the lead";
  return v > 0 ? `led by ${text}` : `${text} behind the leader`;
}

export function fmtDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

export function fmtDayMonth(isoDateTime: string): string {
  const d = new Date(isoDateTime);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

export function ordinal(n: number): string {
  const teen = n % 100 >= 11 && n % 100 <= 13;
  const suffix = teen ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
  return `${n}${suffix}`;
}

export function safeNext(raw: string | null): string {
  return raw && raw.startsWith("/") && !raw.startsWith("//") && !raw.includes("\\") ? raw : "/";
}

/** A world line's label as every place that draws one prints it: "#1", "#3", "#8", "#32". The publisher names the
 *  first line "World #1"; the "World" is dropped so the four read alike, whatever it is called there. */
export function worldLineLabel(label: string): string {
  return label.replace(/^World\s+/, "");
}

/** Which band of the fixed benchmark anchors (50/75/90/100) a rating falls in. */
export function worldLevel(points: number): string {
  if (points >= 100) return "At the world #1 level";
  if (points >= 90) return "Between world #3 and #1 level";
  if (points >= 75) return "Between world #8 and #3 level";
  if (points >= 50) return "Between world #32 and #8 level";
  return "Below the world #32 level";
}

const ROUND_LABELS: Record<string, string> = {
  R128: "Round of 128", R64: "Round of 64", R32: "Round of 32", R16: "Round of 16",
  Quarter: "Quarter-final", Semi: "Semi-final", Final: "Final", "3rd-4th": "Bronze match",
};

/** A bracket round as staff say it; place matches and the lower bracket keep their own names. */
export function roundLabel(round: string): string {
  return ROUND_LABELS[round] ?? round;
}
