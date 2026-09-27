import { useSearchParams } from "react-router";
import { PlayerCards } from "../components/PlayerCards";
import { MedalRace } from "./MedalRace";

/** Fun analytics (beta): lighter tools over the same archive, one at a time. */
const TOOLS = [["race", "Medal race"], ["cards", "Player cards"]] as const;
type Tool = (typeof TOOLS)[number][0];

export function Fun() {
  const [params, setParams] = useSearchParams();
  const tool: Tool = TOOLS.find(([k]) => k === params.get("tool"))?.[0] ?? "race";
  const choose = (t: Tool) => setParams(t === "race" ? {} : { tool: t }, { replace: true });
  return (
    <>
      <section className="board-head">
        <h1>Fun analytics <span className="beta">beta</span></h1>
        <p>Lighter ways into the archive. The numbers are the same as everywhere else on the site; only the presentation plays.</p>
      </section>
      <div className="tabs fun-tools" role="tablist" aria-label="Fun analytics">
        {TOOLS.map(([k, label]) => (
          <button key={k} type="button" role="tab" className="pill" aria-selected={tool === k} aria-pressed={tool === k} onClick={() => choose(k)}>
            {label}
          </button>
        ))}
      </div>
      {tool === "race" ? <MedalRace embedded /> : <section className="row1"><div className="card"><PlayerCards /></div></section>}
    </>
  );
}
