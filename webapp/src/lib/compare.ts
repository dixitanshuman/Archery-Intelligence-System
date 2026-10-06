/** Which side of a Compare row to highlight. Display only: it orders two published values,
 *  it never derives one. Ties, a missing side or a row without a direction pick neither. */
export type Direction = "high" | "low" | null;

export function betterSide(a: number | null | undefined, b: number | null | undefined,
  direction: Direction): "a" | "b" | null {
  if (!direction || a == null || b == null || a === b) return null;
  return (direction === "high" ? a > b : a < b) ? "a" : "b";
}
