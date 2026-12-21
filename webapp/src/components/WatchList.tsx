import { Link } from "react-router";
import { fmtDate, fmtGap, fmtScore } from "../lib/format";
import type { WatchItem, WatchList as Watch } from "../types";
import { Info } from "./Info";

const ICON: Record<WatchItem["kind"], string> = { dipping: "▼", inactive: "⏸", pb: "★", near_level: "◎", in_form: "▲" };

function note(w: WatchItem) {
  switch (w.kind) {
    case "dipping": return <>form <b>{fmtGap(w.rise)}</b> against their Consistency</>;
    case "inactive": return <>no competition for <b>{w.days}</b> days, since {fmtDate(w.last!)}</>;
    case "pb": return <>personal best <b>{fmtScore(w.score)}</b> at {w.competition}, {fmtDate(w.day!)}</>;
    case "near_level": return <><b>{fmtScore(w.short)}</b> short of {w.level_label} level (rating {fmtScore(w.rating)})</>;
    case "in_form": return <>form <b>{fmtGap(w.rise)}</b> against their Consistency</>;
  }
}

/** One archer's card: their name once, then every note about them, each with its event. */
function Card({ items }: { items: WatchItem[] }) {
  const w = items[0];
  const cat = items.find((x) => x.category)?.category;
  return (
    <li className={`watch-item ${w.kind}`}>
      <span className="wi-icon" aria-hidden="true">{ICON[w.kind]}</span>
      <span className="wi-body">
        <Link to={cat ? `/archer/${w.id}?cat=${cat}` : `/archer/${w.id}`}>{w.name}</Link>
        {items.map((x, i) => (
          <span key={i} className={`wi-line ${x.kind}`}>
            {items.length > 1 && <i aria-hidden="true">{ICON[x.kind]}</i>}
            <span className="wi-text">{note(x)}{x.label && <span className="muted"> · {x.label}</span>}</span>
          </span>
        ))}
      </span>
    </li>
  );
}

const ORDER: WatchItem["kind"][] = ["pb", "near_level", "in_form", "dipping", "inactive"];

/** The items gathered per archer, in the order each archer first appears, each archer's notes in a fixed order. */
export function byArcher(items: WatchItem[]): WatchItem[][] {
  const groups = new Map<string, WatchItem[]>();
  for (const w of items) groups.set(w.id, [...(groups.get(w.id) ?? []), w]);
  return [...groups.values()].map((g) => [...g].sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind)));
}

/** Good news split in two: the exceptional (a personal best lately, with the rest of their good news on the same
 *  card) and everyone else's good news. Each archer is on one card, in one of the two. */
export function splitGood(good: WatchItem[]): { exceptional: WatchItem[][]; rest: WatchItem[][] } {
  const stars = new Set(good.filter((w) => w.kind === "pb").map((w) => w.id));
  const cards = byArcher(good);
  return { exceptional: cards.filter((c) => stars.has(c[0].id)), rest: cards.filter((c) => !stars.has(c[0].id)) };
}

function Strip({ title, tone, cards, empty }: { title: string; tone: string; cards: WatchItem[][]; empty: string }) {
  return (
    <div>
      <h4 className={`watch-h ${tone}`}>{title} · {cards.length}</h4>
      {cards.length === 0 ? <p className="empty">{empty}</p>
        : <ul className="watch-list">{cards.map((c) => <Card key={c[0].id} items={c} />)}</ul>}
    </div>
  );
}

/** Needs attention, the exceptional, then the rest of the good news: one card per archer in each. */
export function WatchList({ watch }: { watch: Watch }) {
  const t = watch.thresholds;
  const good = splitGood(watch.good);
  return (
    <div className="watch">
      <Strip title="Needs attention" tone="attention" cards={byArcher(watch.attention)} empty="Nothing: no dips, no long absences." />
      <Strip title="Exceptional" tone="star" cards={good.exceptional} empty={`No personal best in the last ${t.pb_days} days.`} />
      <Strip title="Good news" tone="good" cards={good.rest} empty="Nothing new yet." />
      <p className="sub watch-key">
        ▼ form {fmtGap(t.dip)} or lower against their Consistency · ⏸ no competition in {t.inactive_days}+ days · ★ personal best in
        the last {t.pb_days} days · ◎ within {t.near} of the next world level · ▲ form {fmtGap(t.in_form)} or more<Info id="watch" />
      </p>
    </div>
  );
}
