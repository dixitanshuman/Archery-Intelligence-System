import { useState } from "react";
import { currentTheme, setTheme, type Theme } from "../lib/theme";

export function ThemeSwitch() {
  const [theme, set] = useState<Theme>(currentTheme);
  const next: Theme = theme === "night" ? "light" : "night";
  return (
    <button type="button" className="icon-btn" aria-label={`Switch to ${next} mode`}
      onClick={() => { setTheme(next); set(next); }}>
      {theme === "night" ? "☀ Light" : "☾ Night"}
    </button>
  );
}
