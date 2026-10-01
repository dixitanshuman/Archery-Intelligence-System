import { Link } from "react-router";
import { fmtDate, fmtGap, fmtScore } from "../lib/format";
import type { WatchItem, WatchList as Watch } from "../types";
import { Info } from "./Info";

const ICON: Record<WatchItem["kind"], string> = { dipping: "▼", inactive: "⏸", pb: "★", near_level: "◎", in_form: "▲" };

function Item({ w }: { w: WatchItem }) {
  const who = <Link to={w.category ? `/archer/${w.id}?cat=${w.category}` : `/archer/${w.id}`}>{w.name}</Link>;
  const where = w.label ? <span className="muted"> · {w.label}</span> : null;
  let text;
  switch (w.kind) {
    case "dipping": text = <>form <b>{fmtGap(w.rise)}</b> against their Consistency</>; break;
    case "inactive": text = <>no competition for <b>{w.days}</b> days, since {fmtDate(w.last!)}</>; break;
    case "pb": text = <>personal best <b>{fmtScore(w.score)}</b> at {w.competition}, {fmtDate(w.day!)}</>; break;
    case "near_level": text = <><b>{fmtScore(w.short)}</b> short of {w.level_label} level (rating {fmtScore(w.rating)})</>; break;
    case "in_form": text = <>form <b>{fmtGap(w.rise)}</b> against their Consistency</>; break;
  }
  return (
    <li className={`watch-item ${w.kind}`}>
      <span className="wi-icon" aria-hidden="true">{ICON[w.kind]}</span>
      <span>{who}{where}<br /><span className="wi-text">{text}</span></span>
    </li>
  );
}

/** Needs attention on one side, good news on the other. */
export function WatchList({ watch }: { watch: Watch }) {
  const t = watch.thresholds;
  return (
    <div className="watch">
      <div>
        <h4 className="watch-h attention">Needs attention · {watch.attention.length}</h4>
        {watch.attention.length === 0 ? <p className="empty">Nothing: no dips, no long absences.</p>
          : <ul className="watch-list">{watch.attention.map((w, i) => <Item key={`${w.kind}:${w.id}:${w.category}:${i}`} w={w} />)}</ul>}
      </div>
      <div>
        <h4 className="watch-h good">Good news · {watch.good.length}</h4>
        {watch.good.length === 0 ? <p className="empty">Nothing new yet.</p>
          : <ul className="watch-list">{watch.good.map((w, i) => <Item key={`${w.kind}:${w.id}:${w.category}:${i}`} w={w} />)}</ul>}
      </div>
      <p className="sub watch-key">
        ▼ form {fmtGap(t.dip)} or lower against their Consistency · ⏸ no competition in {t.inactive_days}+ days · ★ personal best in
        the last {t.pb_days} days · ◎ within {t.near} of the next world level · ▲ form {fmtGap(t.in_form)} or more<Info id="watch" />
      </p>
    </div>
  );
}
