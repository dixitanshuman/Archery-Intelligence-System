import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { useDoc } from "../lib/api";
import { fmtScore } from "../lib/format";
import type { CardsDoc, PlayerCardRow } from "../types";
import { Info } from "./Info";
import { PlayerCard } from "./PlayerCard";
import { VbfMark } from "./VbfMark";

/** Cards whose name or AAI id contain every word typed, best rated first. */
export function findCards(cards: PlayerCardRow[], query: string, limit = 8): PlayerCardRow[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  return cards.filter((c) => words.every((w) => c.name.toLowerCase().includes(w) || c.id.toLowerCase().includes(w))).slice(0, limit);
}

/** The chosen cards: the ids in the address, or the VBF squad when none are chosen. */
export function chosenCards(cards: PlayerCardRow[], ids: string[] | null): PlayerCardRow[] {
  if (ids === null) return cards.filter((c) => c.vbf);
  const byId = new Map(cards.map((c) => [c.id, c]));
  return ids.map((id) => byId.get(id)).filter((c): c is PlayerCardRow => c !== undefined);
}

export function PlayerCards() {
  const { data, error, loading } = useDoc<CardsDoc>("page", "cards");
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const raw = params.get("cards");
  const ids = raw === null ? null : raw.split(",").filter(Boolean);
  const cards = data?.cards ?? [];
  const chosen = useMemo(() => chosenCards(cards, ids), [cards, raw]);
  const matches = useMemo(() => findCards(cards, query), [cards, query]);

  if (loading) return <div className="loading">Loading the cards…</div>;
  if (error || !data) return <div className="problem">The cards couldn't be loaded. Try again in a minute.</div>;

  const setIds = (next: string[] | null) => {
    const p = new URLSearchParams(params);
    if (next === null) p.delete("cards"); else p.set("cards", next.join(","));
    setParams(p, { replace: true });
  };
  const current = chosen.map((c) => c.id);
  const add = (c: PlayerCardRow) => { if (!current.includes(c.id)) setIds([c.id, ...current]); setQuery(""); setActive(0); };
  const remove = (id: string) => setIds(current.filter((x) => x !== id));
  const isSquad = ids === null;

  return (
    <>
      <p className="fun-lede">
        A card for every rated archer: the big number is their BullsAi rating in their main event, the metal the world level it
        reaches, and the six stats come straight from their page.<Info id="player-cards" />
      </p>
      <div className="pc-picker">
        <div className="search pc-search">
          <input type="search" value={query} placeholder="Add a card: name or AAI id" aria-label="Add a player card"
            role="combobox" aria-expanded={matches.length > 0} aria-controls="pc-results" aria-autocomplete="list"
            onChange={(e) => { setQuery(e.target.value); setActive(0); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(i + 1, matches.length - 1)); }
              else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
              else if (e.key === "Enter" && matches[active]) add(matches[active]);
              else if (e.key === "Escape") setQuery("");
            }} />
          {matches.length > 0 && (
            <ul id="pc-results" role="listbox">
              {matches.map((c, i) => (
                <li key={c.id} role="presentation">
                  <button type="button" role="option" aria-selected={i === active} onMouseDown={(e) => e.preventDefault()} onClick={() => add(c)}>
                    <span>{c.name}{c.vbf && <VbfMark size={14} />}</span>
                    <small>{c.category} · {fmtScore(c.rating)}{current.includes(c.id) ? " · shown" : ""}</small>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <button type="button" className="pill" aria-pressed={isSquad} onClick={() => setIds(null)}>VBF squad</button>
        <button type="button" className="pill" onClick={() => setIds([])} disabled={chosen.length === 0}>Clear all</button>
        <span className="pc-count">{chosen.length} card{chosen.length === 1 ? "" : "s"}{isSquad ? " · the VBF squad" : ""}</span>
      </div>
      {chosen.length === 0
        ? <p className="empty">No cards yet: search above to add an archer, or show the VBF squad.</p>
        : <ul className="pcards">{chosen.map((c) => <PlayerCard key={c.id} c={c} onRemove={() => remove(c.id)} />)}</ul>}
      <p className="sub pc-key">
        <span className="pk gold" />World #3 level (90+) <span className="pk silver" />World #8 (75+) <span className="pk bronze" />World #32 (50+)
        <span className="pk iron" />Below · PEK CON FRM: the rating's points · BST: best score, 12 months · ARW: qualification arrow average · WIN: eliminations won
      </p>
    </>
  );
}
