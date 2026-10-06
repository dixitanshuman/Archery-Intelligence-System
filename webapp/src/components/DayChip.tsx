import { Link } from "react-router";
import { fmtGap } from "../lib/format";
import type { DayBand } from "../types";

export const BAND_CLASS: Record<DayBand, string> = {
  "Very tough": "vtough", Tough: "tough", Typical: "typical", Kind: "kind", "Very kind": "vkind",
};

/** How hard a day was: its word, and the field's points against its usual level. */
export function DayChip({ band, index, to }: { band: DayBand | null | undefined; index: number | null | undefined; to?: string }) {
  if (!band || index == null) return null;
  const chip = (
    <span className={`daychip ${BAND_CLASS[band]}`} title={`The field shot ${fmtGap(index)} points against its usual level`}>
      {band} <b>{fmtGap(index)}</b>
    </span>
  );
  return to ? <Link className="daychip-link" to={to}>{chip}</Link> : chip;
}
