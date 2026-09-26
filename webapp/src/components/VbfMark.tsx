import { useState } from "react";

/** The Vijayi Bharat mark beside a squad member. Until webapp/public/brand/vbf-logo.png is in
 *  place it falls back to the text "VBF", so nothing breaks. `decorative` when the words
 *  "VBF squad" already sit beside it, so a screen reader doesn't hear them twice. */
export function VbfMark({ size = 18, decorative = false }: { size?: number; decorative?: boolean }) {
  const [failed, setFailed] = useState(false);
  if (failed) return decorative ? null : <span className="tag vbf">VBF</span>;
  return (
    <img className="vbf-mark" src="/brand/vbf-logo.png" width={size} height={size}
      alt={decorative ? "" : "VBF squad"} title="VBF squad" onError={() => setFailed(true)} />
  );
}
