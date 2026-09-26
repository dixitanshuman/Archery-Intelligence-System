import { useState } from "react";
import { currentTheme, setTheme, type Theme } from "../lib/theme";

/** Light on one side, Night on the other, and between them an arrow: a target slides along the
 *  shaft to the chosen side. Either word or the arrow itself switches. */
export function ThemeSwitch() {
  const [theme, set] = useState<Theme>(currentTheme);
  const choose = (t: Theme) => { if (t !== theme) { setTheme(t); set(t); } };
  const next: Theme = theme === "night" ? "light" : "night";
  return (
    <div className="tswitch" role="group" aria-label="Colour theme">
      <button type="button" className="ts-side" aria-pressed={theme === "light"} onClick={() => choose("light")}>☀ Light</button>
      <button type="button" className="ts-track" data-side={theme} aria-label={`Switch to ${next} mode`} onClick={() => choose(next)}>
        <svg className="ts-arrow" viewBox="0 0 64 20" aria-hidden="true" focusable="false">
          <line x1={9} y1={10} x2={55} y2={10} />
          <polygon className="ts-vane" points="4,5 12,10 4,10" />
          <polygon className="ts-vane" points="4,15 12,10 4,10" />
          <polygon className="ts-point" points="61,10 54,6.5 54,13.5" />
        </svg>
        <svg className="ts-knob" viewBox="0 0 20 20" aria-hidden="true" focusable="false">
          <circle cx={10} cy={10} r={9.5} fill="#F4F1E8" />
          <circle cx={10} cy={10} r={7.6} fill="#1F2330" />
          <circle cx={10} cy={10} r={5.8} fill="#1E88E5" />
          <circle cx={10} cy={10} r={4} fill="#E85838" />
          <circle cx={10} cy={10} r={2.2} fill="#F5C518" />
        </svg>
      </button>
      <button type="button" className="ts-side" aria-pressed={theme === "night"} onClick={() => choose("night")}>☾ Night</button>
    </div>
  );
}
