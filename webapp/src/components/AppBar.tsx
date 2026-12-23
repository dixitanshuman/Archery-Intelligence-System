import { NavLink } from "react-router";
import { fmtDayMonth } from "../lib/format";
import { Brand } from "./Brand";
import { SearchBox } from "./SearchBox";
import { ThemeSwitch } from "./ThemeSwitch";

export function AppBar({ expiresAt, testing }: { expiresAt: string | null; testing: boolean }) {
  return (
    <header className="bar">
      <Brand />
      <nav className="nav" aria-label="Main">
        <NavLink to="/" end>Home</NavLink>
        <NavLink to="/leaderboards">Leaderboards</NavLink>
        <NavLink to="/national-ranking">National ranking</NavLink>
        <NavLink to="/compare">Compare</NavLink>
        <NavLink to="/squad">Squad</NavLink>
        <NavLink to="/talent">Talent ID</NavLink>
        <NavLink to="/competitions">Competitions</NavLink>
        <NavLink to="/method">How we measure</NavLink>
        <NavLink to="/team">Team</NavLink>
        <NavLink to="/fun">Funlytics <span className="beta">beta</span></NavLink>
      </nav>
      <div className="bar-tools">
        <SearchBox />
        <ThemeSwitch />
        {testing ? (
          <span className="session" title="Sign-in is switched off on this machine for testing">
            <i />Sign-in off · local testing
          </span>
        ) : expiresAt && (
          <span className="session" title="Sessions last 30 days from sign-in">
            <i />Session ends {fmtDayMonth(expiresAt)}
          </span>
        )}
      </div>
    </header>
  );
}
