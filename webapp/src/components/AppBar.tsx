import { NavLink } from "react-router";
import { fmtDayMonth } from "../lib/format";
import { Brand } from "./Brand";
import { SearchBox } from "./SearchBox";
import { ThemeSwitch } from "./ThemeSwitch";

export function AppBar({ expiresAt }: { expiresAt: string }) {
  return (
    <header className="bar">
      <Brand />
      <nav className="nav" aria-label="Main">
        <NavLink to="/" end>Home</NavLink>
      </nav>
      <div className="bar-tools">
        <SearchBox />
        <ThemeSwitch />
        <span className="session" title="Sessions last 30 days from sign-in">
          <i />Session ends {fmtDayMonth(expiresAt)}
        </span>
      </div>
    </header>
  );
}
