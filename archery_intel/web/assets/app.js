/* India's Archery Intelligence System - the interface.
 *
 * A hash-routed single page. No build step and no framework, because the whole
 * thing runs from `python -m archery_intel` on a coach's laptop and a
 * toolchain would be one more thing to keep working.
 *
 * Two rules run through every view. Nothing is rendered without the sample it
 * rests on, so a win rate always arrives with its match count and a trend with
 * its rounds. And nothing is invented: a missing value renders as an em dash,
 * never as a zero or an average, because a coach reading a zero will believe
 * it. */

const api = async (path, params) => {
  const url = new URL(path, location.origin);
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, v);
  });
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
};

const el = document.getElementById("view");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* An em dash, never a zero: the difference between "we measured none" and
 * "we did not measure". */
const n = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v))
  ? "&mdash;" : Number(v).toFixed(d);
const int = (v) => (v === null || v === undefined) ? "&mdash;"
  : Number(v).toLocaleString();
const pct = (v) => (v === null || v === undefined) ? "&mdash;"
  : `${(v * 100).toFixed(0)}%`;
const signed = (v, d = 1) => (v === null || v === undefined) ? "&mdash;"
  : `<span class="${v > 0 ? "up" : v < 0 ? "down" : ""}">${v > 0 ? "+" : ""}${Number(v).toFixed(d)}</span>`;

const TAG = {
  "INTERNATIONAL READY": "ready",
  "INTERNATIONAL PROSPECT": "prospect",
  "HIGH POTENTIAL": "potential",
  "EMERGING": "potential",
  "RAPID IMPROVER": "improver",
  "ESTABLISHED": "plain",
  "PLATEAU": "plain",
  "DEVELOPMENT REQUIRED": "plain",
  "WATCHLIST": "watch",
};
const tag = (c) => c ? `<span class="tag ${TAG[c] || "plain"}">${esc(c)}</span>` : "";
const conf = (c) => c ? `<span class="conf ${esc(c)}">${esc(c)} evidence</span>` : "";

let FILTERS = null;
const options = (list, chosen, blank) =>
  [`<option value="">${blank}</option>`].concat(
    (list || []).map((v) => `<option value="${esc(v)}"${String(v) === String(chosen) ? " selected" : ""}>${esc(v)}</option>`)
  ).join("");

/* ---------------------------------------------------------------- home */

async function home() {
  const [o, b] = await Promise.all([api("/api/overview"), api("/api/leaderboards")]);
  const h = o.headline, a = o.archive;

  const stat = (v, k, s) => `<div class="card stat"><div class="v">${v}</div>
      <div class="k">${k}</div>${s ? `<div class="s">${s}</div>` : ""}</div>`;

  const rows = (list) => (list || []).length ? list.map((r) => `
      <tr onclick="location.hash='#/athlete/${esc(r.aai_id)}'">
        <td class="name">${esc(r.name)}</td>
        <td>${esc(r.category)}</td>
        <td class="num">${n(r.standard)}</td>
        <td class="num">${r.age ? n(r.age) : "&mdash;"}</td>
        <td class="num">${signed(r.development)}</td>
        <td>${tag(r.classification)}</td>
        <td class="num sample">${r.rounds}</td>
      </tr>`).join("") : `<tr><td colspan="7" class="empty">Nothing meets the threshold.</td></tr>`;

  const board = (title, note, list) => `
    <div class="card">
      <h2>${title}</h2><div class="note">${note}</div>
      <div class="wrap"><table>
        <thead><tr><th>Archer</th><th>Category</th><th class="num">Standard</th>
          <th class="num">Age</th><th class="num">Trend/yr</th><th>Status</th>
          <th class="num">Rounds</th></tr></thead>
        <tbody>${rows(list)}</tbody></table></div>
    </div>`;

  el.innerHTML = `
    <div class="head">
      <h1>India's Archery Intelligence System</h1>
      <div class="lede">Data-driven intelligence for Indian archery performance,
        development and talent identification.</div>
    </div>

    <div class="grid g4">
      ${stat(int(h.archers), "Indian archers", `${int(h.with_date_of_birth)} with a date of birth`)}
      ${stat(int(h.active), "Active", "shot within 18 months")}
      ${stat(int(h.juniors), "Under 21", `${int(h.seniors)} aged 21 and over`)}
      ${stat(int(h.international_athletes), "Have competed abroad", "linked to World Archery")}
    </div>

    <div class="grid g4" style="margin-top:14px">
      ${stat(int(a.national_competitions), "National competitions", `latest ${esc(a.latest_national || "")}`)}
      ${stat(int(a.international_competitions), "International competitions", "World Archery")}
      ${stat(int(a.qualification_rounds), "Qualification rounds", `${int(a.international_rounds)} international`)}
      ${stat(int(a.elimination_matches), "Elimination matches", `${int(a.international_matches)} international`)}
    </div>

    <div class="grid g2" style="margin-top:20px">
      ${board("International ready", "At or above the world top 10% for their category.", b.international_ready)}
      ${board("High potential", "Strong for their age and still climbing.", b.high_potential)}
      ${board("Fastest improvers", "Median pairwise slope, quoted only where an archer has 6+ rounds spanning a full year.", b.fastest_improvers)}
      ${board("Best under 21", "By talent index, which weights age-adjusted standard most.", b.best_young)}
    </div>

    <div class="head" style="margin-top:28px"><h1 style="font-size:16px">Top current performers</h1>
      <div class="lede">By current standard within each discipline.</div></div>
    <div class="grid g2">
      ${Object.entries(b.top_performers).map(([k, v]) => board(esc(k), "Highest current standard.", v)).join("")}
    </div>

    <div class="card" style="margin-top:20px">
      <h2>How archers are classified</h2>
      <div class="note">Analytical states, not permanent labels. They move as the archive grows.</div>
      ${o.classifications.map((c) => `<div class="kv"><span class="k">${tag(c.name)} ${esc(c.meaning)}</span>
        <span class="v">${int(c.count)}</span></div>`).join("")}
    </div>`;
}

/* ------------------------------------------------------------ athletes */

async function athletes() {
  const q = Object.fromEntries(new URLSearchParams(location.hash.split("?")[1] || ""));
  if (!FILTERS) FILTERS = await api("/api/filters");

  el.innerHTML = `
    <div class="head"><h1>Athletes</h1>
      <div class="lede">Every Indian archer with results in the archive. Filters combine.</div></div>
    <form class="filters" id="f">
      <div class="fld"><label>Search</label><input type="search" name="search" value="${esc(q.search || "")}" placeholder="name or AAI id"></div>
      <div class="fld"><label>Bow</label><select name="bow_style">${options(FILTERS.bow_styles, q.bow_style, "Any")}</select></div>
      <div class="fld"><label>Gender</label><select name="gender">${options(FILTERS.genders, q.gender, "Any")}</select></div>
      <div class="fld"><label>Distance</label><select name="distance">${options(FILTERS.distances, q.distance, "Any")}</select></div>
      <div class="fld"><label>Status</label><select name="classification">${options(FILTERS.classifications, q.classification, "Any")}</select></div>
      <div class="fld"><label>Age from</label><input type="number" name="min_age" step="0.5" value="${esc(q.min_age || "")}" style="min-width:80px"></div>
      <div class="fld"><label>to</label><input type="number" name="max_age" step="0.5" value="${esc(q.max_age || "")}" style="min-width:80px"></div>
      <div class="fld"><label>Standard &ge;</label><input type="number" name="min_standard" value="${esc(q.min_standard || "")}" style="min-width:90px"></div>
      <div class="fld"><label>Improving &ge;</label><input type="number" name="min_development" step="0.5" value="${esc(q.min_development || "")}" style="min-width:90px"></div>
      <button class="btn" type="submit">Apply</button>
      <button class="btn ghost" type="button" onclick="location.hash='#/athletes'">Clear</button>
    </form>
    <div id="results" class="loading">Filtering&hellip;</div>`;

  document.getElementById("f").onsubmit = (e) => {
    e.preventDefault();
    const data = new FormData(e.target);
    const p = new URLSearchParams();
    for (const [k, v] of data.entries()) if (v) p.set(k, v);
    location.hash = `#/athletes?${p}`;
  };

  const d = await api("/api/athletes", { ...q, limit: 300 });
  document.getElementById("results").outerHTML = `
    <div class="card" id="results">
      <h2>${int(d.total)} matching ${d.total === 1 ? "entry" : "entries"}</h2>
      <div class="note">One row per archer per category &mdash; scores are only
        comparable within a bow style, gender and distance. Click a row for the profile.</div>
      <div class="scroll"><table>
        <thead><tr><th>Archer</th><th>Category</th><th class="num">Age</th>
          <th class="num">Standard</th><th class="num">Best</th>
          <th class="num">Natl %ile</th><th class="num">Age %ile</th>
          <th class="num">Trend/yr</th><th class="num">Rounds</th>
          <th class="num">Matches</th><th>Status</th></tr></thead>
        <tbody>${d.rows.map((r) => `
          <tr onclick="location.hash='#/athlete/${esc(r.aai_id)}'">
            <td class="name">${esc(r.name)}<div class="sample">${esc(r.state || "")}</div></td>
            <td>${esc(r.category)}</td>
            <td class="num">${r.age ? n(r.age) : "&mdash;"}</td>
            <td class="num"><b>${n(r.standard)}</b></td>
            <td class="num">${int(r.best)}</td>
            <td class="num">${n(r.national_percentile)}</td>
            <td class="num">${n(r.age_percentile)}</td>
            <td class="num">${signed(r.development)}</td>
            <td class="num sample">${r.rounds}</td>
            <td class="num sample">${r.matches || "&mdash;"}</td>
            <td>${tag(r.classification)}</td>
          </tr>`).join("") || `<tr><td colspan="11" class="empty">No archer matches these filters.</td></tr>`}
        </tbody></table></div>
    </div>`;
}

/* ------------------------------------------------------------- athlete */

function sparkline(rounds, width = 560, height = 130) {
  if (!rounds || rounds.length < 2) return `<div class="empty">Not enough rounds to plot.</div>`;
  const pad = { l: 40, r: 12, t: 12, b: 24 };
  const xs = rounds.map((r) => new Date(r.date).getTime());
  const ys = rounds.map((r) => r.total);
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  const lo = Math.min(...ys) - 6, hi = Math.max(...ys) + 6;
  const px = (v) => pad.l + (x1 === x0 ? 0 : (v - x0) / (x1 - x0)) * (width - pad.l - pad.r);
  const py = (v) => height - pad.b - (hi === lo ? 0 : (v - lo) / (hi - lo)) * (height - pad.t - pad.b);

  const path = rounds.map((r, i) => `${i ? "L" : "M"}${px(new Date(r.date).getTime()).toFixed(1)},${py(r.total).toFixed(1)}`).join("");
  const dots = rounds.map((r) => `<circle class="dot ${r.archive === "International" ? "pt-intl" : "pt"}"
      cx="${px(new Date(r.date).getTime()).toFixed(1)}" cy="${py(r.total).toFixed(1)}" r="3">
      <title>${esc(r.competition)}\n${esc(r.date)} — ${r.total}${r.rank ? ` (rank ${r.rank}${r.entries ? ` of ${r.entries}` : ""})` : ""}</title></circle>`).join("");
  const ticks = [lo, (lo + hi) / 2, hi].map((v) => `
      <line class="grid-line" x1="${pad.l}" y1="${py(v)}" x2="${width - pad.r}" y2="${py(v)}"/>
      <text x="${pad.l - 6}" y="${py(v) + 3}" text-anchor="end">${v.toFixed(0)}</text>`).join("");

  return `<svg class="chart" viewBox="0 0 ${width} ${height}">
      ${ticks}<path class="line-me" d="${path}"/>${dots}
      <text x="${pad.l}" y="${height - 6}">${esc(rounds[0].date)}</text>
      <text x="${width - pad.r}" y="${height - 6}" text-anchor="end">${esc(rounds.at(-1).date)}</text>
    </svg>
    <div class="legend"><span class="k"><span class="sw" style="background:var(--accent)"></span>score</span>
      <span class="k"><span class="sw" style="background:var(--world)"></span>international round</span></div>`;
}

function meters(components) {
  return components.map((c) => `
    <div class="meter">
      <div class="row"><span class="lbl">${esc(c.label)}</span>
        <span class="val">${c.score === null ? "not measured" : n(c.score, 0)}</span></div>
      <div class="track"><div class="fill" style="width:${c.score === null ? 0 : c.score}%;
        ${c.score === null ? "background:var(--line)" : ""}"></div></div>
      <div class="why">${esc(c.detail)} <span class="sample">&middot; weight ${(c.weight * 100).toFixed(0)}%</span></div>
    </div>`).join("");
}

async function athlete(id) {
  el.innerHTML = `<div class="loading">Loading archer&hellip;</div>`;
  const [a, m] = await Promise.all([
    api(`/api/athlete/${encodeURIComponent(id)}`),
    api(`/api/athlete/${encodeURIComponent(id)}/matches`),
  ]);

  const cats = a.categories.map((c) => {
    const t = c.talent, b = c.benchmarks, mp = c.match_play;
    return `
    <div class="card" style="margin-top:16px">
      <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px;align-items:baseline">
        <h2 style="font-size:15px">${esc(c.category)} <span class="sample">${esc(c.age_level || "")}</span></h2>
        <div>${tag(t.classification)} ${conf(t.confidence)}</div>
      </div>
      ${t.reasons.length ? `<div class="note">${esc(t.reasons.join(" "))}</div>` : ""}

      <div class="grid g4" style="margin-top:12px">
        <div class="card stat"><div class="v">${n(c.standard)}</div><div class="k">Current standard</div>
          <div class="s">recent 4 ${n(c.recent_four)} &middot; ${c.rounds} rounds</div></div>
        <div class="card stat"><div class="v">${int(c.best)}</div><div class="k">Personal best</div>
          <div class="s">best 4 ${n(c.best_four)}</div></div>
        <div class="card stat"><div class="v">${n(c.national_percentile, 0)}</div><div class="k">National percentile</div>
          <div class="s">age percentile ${n(c.age_percentile, 0)}</div></div>
        <div class="card stat"><div class="v">${t.index === null ? "&mdash;" : n(t.index, 0)}</div><div class="k">Talent index</div>
          <div class="s">${(t.coverage * 100).toFixed(0)}% of weighting measurable</div></div>
      </div>

      <div class="grid g2" style="margin-top:14px">
        <div class="card">
          <h2>Development</h2>
          <div class="note">${c.development.meaningful
            ? `Median pairwise slope over ${c.development.rounds} rounds and ${n(c.development.months, 0)} months.`
            : `A per-year rate needs 6 rounds spanning a full year; this record has ${c.development.rounds} over ${n(c.development.months, 0)} months, so only the change actually observed is shown.`}</div>
          ${sparkline(c.rounds_list)}
          <div class="kv"><span class="k">Trend</span><span class="v">${c.development.meaningful ? signed(c.development.slope_per_year) + " / year" : "not quotable"}</span></div>
          <div class="kv"><span class="k">Observed change, first to last</span><span class="v">${signed(c.development.change_observed)} <span class="sample">over ${n(c.development.months, 0)} months</span></span></div>
          <div class="kv"><span class="k">Fit quality (r&sup2;)</span><span class="v">${n(c.development.r_squared, 2)}</span></div>
          <div class="kv"><span class="k">Change, last 12 months</span><span class="v">${signed(c.development.change_12m)}</span></div>
          <div class="kv"><span class="k">Change, last 24 months</span><span class="v">${signed(c.development.change_24m)}</span></div>
          <div class="kv"><span class="k">Form against own best</span><span class="v">${signed(c.form_index)}</span></div>
        </div>

        <div class="card">
          <h2>Talent index &mdash; how it is built</h2>
          <div class="note">Every component and its weight. Unmeasured components
            are excluded and their weight shared out, not counted as zero.</div>
          ${meters(t.components)}
        </div>
      </div>

      <div class="grid g2" style="margin-top:14px">
        <div class="card">
          <h2>Benchmarks</h2>
          <div class="note">Against the whole international field for this category.</div>
          <div class="kv"><span class="k">This archer</span><span class="v">${n(c.standard)}</span></div>
          <div class="kv"><span class="k">National median</span><span class="v">${n(b.national_median)}</span></div>
          <div class="kv"><span class="k">National 90th</span><span class="v">${n(b.national_p90)}</span></div>
          <div class="kv"><span class="k">International median</span><span class="v">${n(b.international_median)}</span></div>
          <div class="kv"><span class="k">International 75th</span><span class="v">${n(b.international_p75)}</span></div>
          <div class="kv"><span class="k">World top 10%</span><span class="v">${n(b.international_p90)}</span></div>
          <div class="kv"><span class="k">Gap to world top 10%</span><span class="v">${signed(b.gap_to_world_top)}</span></div>
        </div>

        <div class="card">
          <h2>Match play</h2>
          <div class="note">Elimination record in this discipline.
            ${mp.matches ? `${mp.matches} matches on record.` : "No matches on record."}</div>
          <div class="kv"><span class="k">Record</span><span class="v">${mp.wins}W &ndash; ${mp.losses}L</span></div>
          <div class="kv"><span class="k">Win rate</span><span class="v">${pct(mp.win_rate)} <span class="sample">${mp.matches} matches</span></span></div>
          <div class="kv"><span class="k">Close matches</span><span class="v">${pct(mp.close_win_rate)} <span class="sample">${mp.close_matches} of them</span></span></div>
          <div class="kv"><span class="k">Shoot-offs won</span><span class="v">${pct(mp.shoot_off_rate)} <span class="sample">${mp.shoot_offs} shot</span></span></div>
          <div class="kv"><span class="k">Best finish</span><span class="v">${mp.best_finish ? `#${mp.best_finish}` : "&mdash;"}</span></div>
          <div class="kv"><span class="k">Medals</span><span class="v">${Object.entries(mp.medals || {}).map(([k, v]) => `${v} ${k.toLowerCase()}`).join(", ") || "&mdash;"}</span></div>
          <div class="kv"><span class="k">Seed to finish</span><span class="v">${signed(mp.rank_conversion)} <span class="sample">places, ${mp.conversions || 0} competitions</span></span></div>
          <div class="kv"><span class="k">Consistency</span><span class="v">${n(c.consistency.index, 0)} <span class="sample">${n(c.consistency.cv, 2)}% variation</span></span></div>
        </div>
      </div>
    </div>`;
  }).join("");

  const opp = m.opponents.slice(0, 12).map((o) => `
    <tr><td class="name">${esc(o.opponent)}</td>
      <td class="num">${o.meetings}</td><td class="num">${o.wins}</td>
      <td class="num">${o.losses}</td><td class="num">${pct(o.win_rate)}</td>
      <td class="sample">${esc(o.last || "")}</td></tr>`).join("");

  el.innerHTML = `
    <div class="crumb"><a href="#/athletes">Athletes</a> / ${esc(a.name)}</div>
    <div class="head">
      <h1>${esc(a.name)}</h1>
      <div class="lede">${esc(a.aai_id)} &middot; ${esc(a.state || "state not recorded")}
        &middot; ${a.age ? `age ${n(a.age)}` : "date of birth not recorded"}
        &middot; ${a.categories.length} ${a.categories.length === 1 ? "category" : "categories"}</div>
    </div>
    ${cats}
    <div class="card" style="margin-top:16px">
      <h2>Opponents</h2>
      <div class="note">Everyone this archer has met, most frequent first.
        ${m.most_losses.length ? `Most losses to <b>${esc(m.most_losses[0].opponent)}</b>
          (${m.most_losses[0].losses} of ${m.most_losses[0].meetings} meetings).` : ""}</div>
      <div class="wrap"><table>
        <thead><tr><th>Opponent</th><th class="num">Met</th><th class="num">W</th>
          <th class="num">L</th><th class="num">Win rate</th><th>Last</th></tr></thead>
        <tbody>${opp || `<tr><td colspan="6" class="empty">No matches on record.</td></tr>`}</tbody>
      </table></div>
    </div>`;
}

/* -------------------------------------------------------------- talent */

async function talent() {
  const q = Object.fromEntries(new URLSearchParams(location.hash.split("?")[1] || ""));
  if (!FILTERS) FILTERS = await api("/api/filters");
  el.innerHTML = `
    <div class="head"><h1>Talent identification</h1>
      <div class="lede">A multidimensional indicator of current performance, development
        and future potential &mdash; not a prediction. Every index opens into its parts.</div></div>
    <form class="filters" id="f">
      <div class="fld"><label>Bow</label><select name="bow_style">${options(FILTERS.bow_styles, q.bow_style, "Any")}</select></div>
      <div class="fld"><label>Gender</label><select name="gender">${options(FILTERS.genders, q.gender, "Any")}</select></div>
      <div class="fld"><label>Age from</label><input type="number" name="min_age" step="0.5" value="${esc(q.min_age || "")}" style="min-width:80px"></div>
      <div class="fld"><label>to</label><input type="number" name="max_age" step="0.5" value="${esc(q.max_age || "")}" style="min-width:80px"></div>
      <div class="fld"><label>Min rounds</label><input type="number" name="min_rounds" value="${esc(q.min_rounds || 4)}" style="min-width:80px"></div>
      <button class="btn" type="submit">Apply</button>
    </form>
    <div id="out" class="loading">Scoring&hellip;</div>`;

  document.getElementById("f").onsubmit = (e) => {
    e.preventDefault();
    const p = new URLSearchParams();
    for (const [k, v] of new FormData(e.target).entries()) if (v) p.set(k, v);
    location.hash = `#/talent?${p}`;
  };

  const d = await api("/api/talent", { ...q, limit: 250 });
  document.getElementById("out").outerHTML = `
    <div id="out">
      ${talentMap(d.rows)}
      <div class="card" style="margin-top:14px">
        <h2>${int(d.total)} archers scored</h2>
        <div class="note">Weighting: ${Object.entries(d.weights)
          .map(([k, v]) => `${esc(k.replace(/_/g, " "))} ${(v * 100).toFixed(0)}%`).join(" &middot; ")}.
          Click a row for the full breakdown.</div>
        <div class="scroll"><table>
          <thead><tr><th class="num">Index</th><th>Archer</th><th>Category</th>
            <th class="num">Age</th><th class="num">Standard</th>
            <th class="num">Age %ile</th><th class="num">Trend/yr</th>
            <th>Status</th><th>Evidence</th></tr></thead>
          <tbody>${d.rows.map((r) => `
            <tr onclick="location.hash='#/athlete/${esc(r.aai_id)}'">
              <td class="num"><b style="color:var(--gold)">${n(r.talent_index, 0)}</b></td>
              <td class="name">${esc(r.name)}</td>
              <td>${esc(r.category)}</td>
              <td class="num">${r.age ? n(r.age) : "&mdash;"}</td>
              <td class="num">${n(r.standard)}</td>
              <td class="num">${n(r.age_percentile, 0)}<div class="sample">${
                r.age_percentile_pool === "national" ? "vs India" :
                r.age_percentile_pool ? "vs world" : ""}</div></td>
              <td class="num">${signed(r.development)}</td>
              <td>${tag(r.classification)}</td>
              <td>${conf(r.confidence)}</td>
            </tr>`).join("")}</tbody>
        </table></div>
      </div>
    </div>`;
}

function talentMap(rows, width = 900, height = 380) {
  const pts = rows.filter((r) => r.standard !== null && r.development !== null);
  if (pts.length < 5) return "";
  const pad = { l: 54, r: 16, t: 16, b: 40 };
  const xs = pts.map((p) => p.standard), ys = pts.map((p) => p.development);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const y0 = Math.min(...ys), y1 = Math.max(...ys);
  const px = (v) => pad.l + (v - x0) / (x1 - x0 || 1) * (width - pad.l - pad.r);
  const py = (v) => height - pad.b - (v - y0) / (y1 - y0 || 1) * (height - pad.t - pad.b);
  const mx = px((x0 + x1) / 2), my = py(0 > y0 && 0 < y1 ? 0 : (y0 + y1) / 2);

  return `<div class="card">
    <h2>Talent map</h2>
    <div class="note">Current standard against development rate. Upper right is
      strong and still climbing; upper left is improving from a lower base and is
      where a scout looks for athletes rankings miss. Only archers with a fittable
      trend appear.</div>
    <svg class="chart" viewBox="0 0 ${width} ${height}">
      <line class="axis" x1="${pad.l}" y1="${height - pad.b}" x2="${width - pad.r}" y2="${height - pad.b}"/>
      <line class="axis" x1="${pad.l}" y1="${pad.t}" x2="${pad.l}" y2="${height - pad.b}"/>
      <line class="grid-line" x1="${mx}" y1="${pad.t}" x2="${mx}" y2="${height - pad.b}"/>
      <line class="grid-line" x1="${pad.l}" y1="${my}" x2="${width - pad.r}" y2="${my}"/>
      <text x="${mx + 8}" y="${pad.t + 12}">priority talent</text>
      <text x="${pad.l + 8}" y="${pad.t + 12}">emerging</text>
      <text x="${mx + 8}" y="${height - pad.b - 8}">established / plateau</text>
      ${pts.map((p) => `<circle class="dot" cx="${px(p.standard).toFixed(1)}" cy="${py(p.development).toFixed(1)}"
        r="${p.age && p.age < 21 ? 5 : 3.5}"
        fill="${p.classification === "INTERNATIONAL READY" ? "var(--ready)"
          : p.classification === "HIGH POTENTIAL" ? "var(--gold)"
          : p.classification === "RAPID IMPROVER" ? "var(--world)" : "#6b7280"}"
        opacity=".85" onclick="location.hash='#/athlete/${esc(p.aai_id)}'">
        <title>${esc(p.name)} — ${esc(p.category)}\nstandard ${n(p.standard)}, ${signed(p.development).replace(/<[^>]+>/g, "")}/yr, age ${n(p.age)}\n${esc(p.classification)}</title></circle>`).join("")}
      <text x="${(width) / 2}" y="${height - 8}" text-anchor="middle">current standard &rarr;</text>
      <text x="14" y="${height / 2}" transform="rotate(-90 14 ${height / 2})" text-anchor="middle">development, points per year &rarr;</text>
    </svg>
    <div class="legend">
      <span class="k"><span class="sw" style="background:var(--ready)"></span>international ready</span>
      <span class="k"><span class="sw" style="background:var(--gold)"></span>high potential</span>
      <span class="k"><span class="sw" style="background:var(--world)"></span>rapid improver</span>
      <span class="k">larger dot = under 21</span>
    </div></div>`;
}

/* ------------------------------------------------------------- pathway */

async function pathway() {
  const q = Object.fromEntries(new URLSearchParams(location.hash.split("?")[1] || ""));
  const bow = q.bow_style || "Recurve", sex = q.gender || "Male";
  const dist = q.distance || (bow === "Compound" ? 50 : 70);
  const d = await api("/api/age-curve", { bow_style: bow, gender: sex, distance: dist });

  const width = 940, height = 420, pad = { l: 56, r: 20, t: 18, b: 44 };
  const curve = d.curve.filter((c) => c.international_median || c.national_median);
  const all = curve.flatMap((c) => [c.international_p90, c.international_median,
    c.national_median, c.national_p90]).filter((v) => v !== null);
  const pts = d.athletes.filter((a) => a.age && a.standard);
  const lo = Math.min(...all, ...pts.map((p) => p.standard)) - 10;
  const hi = Math.max(...all, ...pts.map((p) => p.standard)) + 10;
  const ages = curve.map((c) => c.age);
  const a0 = Math.min(...ages, ...pts.map((p) => p.age));
  const a1 = Math.max(...ages, ...pts.map((p) => p.age));
  const px = (v) => pad.l + (v - a0) / (a1 - a0 || 1) * (width - pad.l - pad.r);
  const py = (v) => height - pad.b - (v - lo) / (hi - lo || 1) * (height - pad.t - pad.b);
  const line = (key, cls) => {
    const seg = curve.filter((c) => c[key] !== null);
    if (seg.length < 2) return "";
    return `<path class="${cls}" d="${seg.map((c, i) => `${i ? "L" : "M"}${px(c.age).toFixed(1)},${py(c[key]).toFixed(1)}`).join("")}"/>`;
  };

  el.innerHTML = `
    <div class="head"><h1>Age and pathway</h1>
      <div class="lede">Where an archer sits against the field of their own age.
        The reference curves are built from every round in the archive, so they
        thin out at ages few archers compete at &mdash; the sample is on each point.</div></div>
    <form class="filters" id="f">
      <div class="fld"><label>Bow</label><select name="bow_style">${options(["Recurve", "Compound"], bow, "")}</select></div>
      <div class="fld"><label>Gender</label><select name="gender">${options(["Male", "Female"], sex, "")}</select></div>
      <div class="fld"><label>Distance</label><select name="distance">${options([50, 60, 70], dist, "")}</select></div>
      <button class="btn" type="submit">Show</button>
    </form>
    <div class="card">
      <h2>${esc(d.category)}</h2>
      <div class="note">Each dot is an Indian archer with four or more rounds, placed at
        their current age and standard. Click one to open their profile.</div>
      <svg class="chart" viewBox="0 0 ${width} ${height}">
        ${[lo, (lo + hi) / 2, hi].map((v) => `<line class="grid-line" x1="${pad.l}" y1="${py(v)}" x2="${width - pad.r}" y2="${py(v)}"/>
          <text x="${pad.l - 8}" y="${py(v) + 3}" text-anchor="end">${v.toFixed(0)}</text>`).join("")}
        ${ages.filter((_, i) => i % 2 === 0).map((a) => `<text x="${px(a)}" y="${height - pad.b + 15}" text-anchor="middle">${a}</text>`).join("")}
        ${line("international_p90", "line-world")}
        ${line("international_median", "line-world")}
        ${line("national_median", "line-nat")}
        ${pts.map((p) => `<circle class="dot" cx="${px(p.age).toFixed(1)}" cy="${py(p.standard).toFixed(1)}" r="4"
          fill="${p.classification === "INTERNATIONAL READY" ? "var(--ready)" : p.age < 21 ? "var(--gold)" : "var(--accent)"}"
          opacity=".8" onclick="location.hash='#/athlete/${esc(p.aai_id)}'">
          <title>${esc(p.name)} — age ${n(p.age)}, ${n(p.standard)}\n${esc(p.classification)} (${p.rounds} rounds)</title></circle>`).join("")}
        <text x="${width / 2}" y="${height - 8}" text-anchor="middle">age &rarr;</text>
      </svg>
      <div class="legend">
        <span class="k"><span class="sw" style="background:var(--world)"></span>international median &amp; top 10%</span>
        <span class="k"><span class="sw" style="background:var(--muted)"></span>national median</span>
        <span class="k"><span class="sw" style="background:var(--gold)"></span>Indian archer under 21</span>
        <span class="k"><span class="sw" style="background:var(--accent)"></span>Indian archer 21+</span>
      </div>
    </div>`;

  document.getElementById("f").onsubmit = (e) => {
    e.preventDefault();
    const p = new URLSearchParams();
    for (const [k, v] of new FormData(e.target).entries()) if (v) p.set(k, v);
    location.hash = `#/pathway?${p}`;
  };
}

/* ---------------------------------------------------------- benchmarks */

async function benchmarks() {
  const d = await api("/api/benchmarks");
  el.innerHTML = `
    <div class="head"><h1>Benchmarks</h1>
      <div class="lede">What a score is worth, by category. The international columns
        are the whole World Archery field &mdash; every nation, not India's results abroad.</div></div>
    <div class="card">
      <h2>National against international</h2>
      <div class="note">"Clearing" counts Indian archers with four or more rounds whose
        current standard reaches that bar.</div>
      <div class="wrap"><table>
        <thead><tr><th>Category</th><th class="num">Indian archers</th>
          <th class="num">Natl median</th><th class="num">Natl 90th</th>
          <th class="num">Intl median</th><th class="num">Intl 75th</th>
          <th class="num">World top 10%</th><th class="num">World top 5%</th>
          <th class="num">Clearing 75th</th><th class="num">Clearing top 10%</th></tr></thead>
        <tbody>${d.categories.map((c) => `
          <tr><td class="name">${esc(c.category)}<div class="sample">${int(c.international_rounds)} international rounds</div></td>
            <td class="num">${int(c.indian_archers)}</td>
            <td class="num">${n(c.national.median, 0)}</td>
            <td class="num">${n(c.national.p90, 0)}</td>
            <td class="num">${n(c.international.median, 0)}</td>
            <td class="num">${n(c.international.p75, 0)}</td>
            <td class="num"><b style="color:var(--world)">${n(c.international.p90, 0)}</b></td>
            <td class="num">${n(c.international.p95, 0)}</td>
            <td class="num">${int(c.clears.p75.indian_archers)}</td>
            <td class="num"><b>${int(c.clears.p90.indian_archers)}</b></td>
          </tr>`).join("")}</tbody>
      </table></div>
    </div>`;
}

/* ----------------------------------------------------------------- h2h */

async function h2h() {
  const q = Object.fromEntries(new URLSearchParams(location.hash.split("?")[1] || ""));
  el.innerHTML = `
    <div class="head"><h1>Head to head</h1>
      <div class="lede">Two archers side by side, with every meeting between them.
        Type a name &mdash; an AAI id works too.</div></div>
    <form class="filters" id="f">
      <div class="fld"><label>Archer A</label>
        <input name="a" id="ia" value="${esc(q.a || "")}" placeholder="name or AAI id"
          autocomplete="off" list="la"><datalist id="la"></datalist></div>
      <div class="fld"><label>Archer B</label>
        <input name="b" id="ib" value="${esc(q.b || "")}" placeholder="name or AAI id"
          autocomplete="off" list="lb"><datalist id="lb"></datalist></div>
      <button class="btn" type="submit">Compare</button>
    </form>
    <div id="out"></div>`;

  /* Suggestions as they type. The datalist is native, so there is no popup to
     position and no keyboard handling to get wrong. */
  const suggest = async (input, list) => {
    const text = input.value.trim();
    if (text.length < 2) return;
    try {
      const d = await api("/api/search", { q: text, limit: 12 });
      document.getElementById(list).innerHTML = d.rows.map((r) =>
        `<option value="${esc(r.name)}">${esc(r.aai_id)} &middot; ${esc(r.category)}` +
        `${r.standard ? ` &middot; ${n(r.standard)}` : ""}</option>`).join("");
    } catch (e) { /* leave the previous suggestions alone */ }
  };
  let timer;
  for (const [id, list] of [["ia", "la"], ["ib", "lb"]]) {
    document.getElementById(id).addEventListener("input", (e) => {
      clearTimeout(timer);
      timer = setTimeout(() => suggest(e.target, list), 180);
    });
  }

  document.getElementById("f").onsubmit = (e) => {
    e.preventDefault();
    const p = new URLSearchParams();
    for (const [k, v] of new FormData(e.target).entries()) if (v) p.set(k, v);
    location.hash = `#/h2h?${p}`;
  };

  if (!q.a || !q.b) {
    document.getElementById("out").innerHTML =
      `<div class="empty">Enter two archers to compare.</div>`;
    return;
  }

  let d;
  try { d = await api("/api/head-to-head", q); }
  catch (err) {
    document.getElementById("out").innerHTML = `<div class="empty">${esc(err.message)}</div>`;
    return;
  }

  /* An ambiguous name is put back to the reader rather than guessed at. */
  if (d.needs) {
    document.getElementById("out").innerHTML = `
      <div class="card"><h2>${esc(d.message)}</h2>
        <div class="note">Pick the archer you meant.</div>
        ${(d.candidates || []).map((c) => `
          <div class="kv"><span class="k">${esc(c.name)}
            <span class="sample">${esc(c.aai_id)}${c.state ? ` &middot; ${esc(c.state)}` : ""}
            &middot; ${esc((c.categories || []).join(", "))}</span></span>
            <span class="v"><button class="btn ghost" onclick="
              (function(){const p=new URLSearchParams(location.hash.split('?')[1]||'');
              p.set('${esc(d.needs)}','${esc(c.aai_id)}');location.hash='#/h2h?'+p;})()
            ">Use</button></span></div>`).join("")}
      </div>`;
    return;
  }

  const side = (who) => `<div class="card">
    <h2>${esc(who.name || who.aai_id)}</h2>
    <div class="note">${esc(who.aai_id)}</div>
    ${who.categories.map((c) => `
      <div class="kv"><span class="k">${esc(c.category)}</span>
        <span class="v">${n(c.standard)} <span class="sample">${c.rounds} rounds</span></span></div>
      <div class="kv"><span class="k">&nbsp;&nbsp;age ${c.age ? n(c.age) : "&mdash;"},
        national ${n(c.national_percentile, 0)}%ile</span>
        <span class="v">${tag(c.classification)}</span></div>`).join("")}</div>`;

  document.getElementById("out").innerHTML = `
    <div class="grid g2">${side(d.a)}${side(d.b)}</div>
    <div class="card" style="margin-top:14px">
      <h2>Meetings</h2>
      <div class="note">${d.record.meetings
        ? `${d.record.meetings} meetings &mdash; ${esc(d.a.name)} won ${d.record.wins}, lost ${d.record.losses}.`
        : "These two have not met in the archive."}</div>
      ${d.meetings.length ? `<div class="wrap"><table>
        <thead><tr><th>Competition</th><th>Date</th><th>Round</th>
          <th class="num">Score</th><th>Result</th></tr></thead>
        <tbody>${d.meetings.map((m) => `<tr>
          <td>${esc(m.competition_name)}</td><td class="sample">${esc(m.competition_date || "")}</td>
          <td>${esc(m.round)}</td>
          <td class="num">${m.score_for ?? "&mdash;"}&ndash;${m.score_against ?? "&mdash;"}</td>
          <td class="${m.won ? "up" : "down"}">${m.won === null ? "&mdash;" : m.won ? "won" : "lost"}</td>
        </tr>`).join("")}</tbody></table></div>` : ""}
    </div>`;
}

/* -------------------------------------------------------- competitions */

async function competitions() {
  const d = await api("/api/competitions");
  const table = (rows, cols) => `<div class="scroll"><table>
    <thead><tr>${cols.map((c) => `<th class="${c.num ? "num" : ""}">${c.label}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td class="${c.num ? "num" : ""}">${c.get(r)}</td>`).join("")}</tr>`).join("")}</tbody>
  </table></div>`;

  el.innerHTML = `
    <div class="head"><h1>Competitions</h1>
      <div class="lede">Both archives. National results are hand-verified;
        international results come from World Archery.</div></div>
    <div class="card"><h2>National &mdash; ${d.national.length}</h2>
      <div class="note">Every competition extracted and corrected in this project.</div>
      ${table(d.national, [
        { label: "Competition", get: (r) => `<span class="name">${esc(r.name)}</span>` },
        { label: "Date", get: (r) => `<span class="sample">${esc(r.comp_date || "")}</span>` },
        { label: "Venue", get: (r) => esc(r.venue || "") },
        { label: "Type", get: (r) => esc(r.competition_type || "") },
        { label: "Events", num: true, get: (r) => r.events },
        { label: "Entries", num: true, get: (r) => int(r.entries) },
        { label: "Matches", num: true, get: (r) => int(r.matches) },
      ])}</div>
    <div class="card" style="margin-top:14px"><h2>International &mdash; most recent 120</h2>
      ${table(d.international, [
        { label: "Competition", get: (r) => `<span class="name">${esc(r.name)}</span>` },
        { label: "Date", get: (r) => `<span class="sample">${esc(r.start_date || "")}</span>` },
        { label: "Place", get: (r) => esc([r.place, r.country].filter(Boolean).join(", ")) },
        { label: "Level", get: (r) => esc(r.level || "") },
        { label: "Events", num: true, get: (r) => r.events },
        { label: "Entries", num: true, get: (r) => int(r.entries) },
      ])}</div>`;
}

/* ------------------------------------------------------------ insights */

async function insights() {
  const d = await api("/api/insights", { limit: 40 });
  el.innerHTML = `
    <div class="head"><h1>Insights</h1>
      <div class="lede">Generated from the archive, not written. Each one names the
        evidence behind it.</div></div>
    <div class="card">
      ${d.insights.map((i) => `
        <div class="insight" onclick="location.hash='#/athlete/${esc(i.aai_id)}'" style="cursor:pointer">
          <div class="h">${esc(i.headline)}</div>
          <div class="d">${esc(i.detail)}</div>
        </div>`).join("") || `<div class="empty">Nothing stands out.</div>`}
    </div>`;
}

/* ----------------------------------------------------------------- ask */

async function ask() {
  el.innerHTML = `
    <div class="head"><h1>Archery AI</h1>
      <div class="lede">Ask in plain language. Every answer is computed from the
        database and shows the query it ran and the rows it used.</div></div>
    <div class="card">
      <form class="ask" id="q">
        <input name="question" placeholder="Which compound women under 21 are closest to international standard?" autofocus>
        <button class="btn" type="submit">Ask</button>
      </form>
      <div class="suggest" id="s"></div>
      <div id="a"></div>
    </div>`;

  const examples = [
    "Who are India's fastest improving junior recurve archers?",
    "Which compound women under 21 are closest to international standard?",
    "Which archers improved by more than 10 points in the last year?",
    "Which athletes have strong qualification but weak elimination?",
    "Show me athletes aged 17 to 20 scoring above 660",
    "Who is closest to world top 10% in recurve men?",
  ];
  document.getElementById("s").innerHTML = examples
    .map((e) => `<button type="button">${esc(e)}</button>`).join("");
  document.getElementById("s").onclick = (ev) => {
    if (ev.target.tagName !== "BUTTON") return;
    document.querySelector("#q input").value = ev.target.textContent;
    document.getElementById("q").requestSubmit();
  };

  document.getElementById("q").onsubmit = async (e) => {
    e.preventDefault();
    const question = new FormData(e.target).get("question");
    const box = document.getElementById("a");
    box.innerHTML = `<div class="loading">Working it out&hellip;</div>`;
    const d = await api("/api/ask", { q: question });
    box.innerHTML = `
      <div class="insight" style="margin-top:14px">
        <div class="h">${esc(d.answer)}</div>
        <div class="d">${esc(d.method)}</div>
      </div>
      ${(d.opponents || []).length ? `<div class="wrap"><table>
        <thead><tr><th>Opponent</th><th class="num">Met</th><th class="num">W</th>
          <th class="num">L</th><th class="num">Win rate</th><th>Last meeting</th></tr></thead>
        <tbody>${d.opponents.map((o) => `<tr>
          <td class="name">${esc(o.opponent)}</td>
          <td class="num">${o.meetings}</td><td class="num">${o.wins}</td>
          <td class="num">${o.losses}</td>
          <td class="num">${pct(o.wins + o.losses ? o.wins / (o.wins + o.losses) : null)}</td>
          <td class="sample">${esc(o.last || "")}${o.last_score ? ` &middot; ${esc(o.last_score)}` : ""}</td>
        </tr>`).join("")}</tbody></table></div>` : ""}
      ${d.rows.length ? `<div class="wrap"><table>
        <thead><tr><th>Archer</th><th>Category</th><th class="num">Age</th>
          <th class="num">Standard</th><th class="num">Trend/yr</th>
          <th class="num">Age %ile</th><th>Status</th><th class="num">Rounds</th></tr></thead>
        <tbody>${d.rows.map((r) => `<tr onclick="location.hash='#/athlete/${esc(r.aai_id)}'">
          <td class="name">${esc(r.name)}</td><td>${esc(r.category)}</td>
          <td class="num">${r.age ? n(r.age) : "&mdash;"}</td>
          <td class="num">${n(r.standard)}</td><td class="num">${signed(r.development)}</td>
          <td class="num">${n(r.age_percentile, 0)}</td>
          <td>${tag(r.classification)}</td><td class="num sample">${r.rounds}</td>
        </tr>`).join("")}</tbody></table></div>` : `<div class="empty">Nothing in the archive matches that.</div>`}`;
  };
}

/* ------------------------------------------------------- elite pathway */

async function olympic() {
  const q = Object.fromEntries(new URLSearchParams(location.hash.split("?")[1] || ""));
  const bow = q.bow_style || "Recurve";
  const sex = q.gender || "Male";
  const dist = q.distance || (bow === "Compound" ? 50 : 70);

  el.innerHTML = `
    <div class="head"><h1>Elite pathway</h1>
      <div class="lede">Where Olympic medalists were at each age, and how an
        Indian archer compares against them at the same age.</div></div>
    <form class="filters" id="f">
      <div class="fld"><label>Bow</label><select name="bow_style">${options(["Recurve", "Compound"], bow, "")}</select></div>
      <div class="fld"><label>Gender</label><select name="gender">${options(["Male", "Female"], sex, "")}</select></div>
      <div class="fld"><label>Distance</label><select name="distance">${options([50, 60, 70], dist, "")}</select></div>
      <div class="fld"><label>Compare an archer</label>
        <input name="archer" id="ia" value="${esc(q.archer || "")}"
          placeholder="name or AAI id" autocomplete="off" list="la">
        <datalist id="la"></datalist></div>
      <div class="fld"><label>Show</label><select name="medalists_only">
        <option value="true"${q.medalists_only !== "false" ? " selected" : ""}>Medalists only</option>
        <option value="false"${q.medalists_only === "false" ? " selected" : ""}>All Olympians</option>
      </select></div>
      <button class="btn" type="submit">Draw</button>
    </form>
    <div id="out" class="loading">Reading careers&hellip;</div>`;

  let timer;
  document.getElementById("ia").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (e.target.value.trim().length < 2) return;
      try {
        const d = await api("/api/search", { q: e.target.value.trim(), limit: 12 });
        document.getElementById("la").innerHTML = d.rows.map((r) =>
          `<option value="${esc(r.name)}">${esc(r.aai_id)} &middot; ${esc(r.category)}</option>`).join("");
      } catch (err) { /* keep the last suggestions */ }
    }, 180);
  });

  document.getElementById("f").onsubmit = (e) => {
    e.preventDefault();
    const p = new URLSearchParams();
    for (const [k, v] of new FormData(e.target).entries()) if (v) p.set(k, v);
    location.hash = `#/olympic?${p}`;
  };

  const d = await api("/api/pathway/olympic", {
    bow_style: bow, gender: sex, distance: dist,
    archer: q.archer, medalists_only: q.medalists_only || "true",
  });
  document.getElementById("out").outerHTML = `<div id="out">${pathwayChart(d)}</div>`;
}

function pathwayChart(d, width = 940, height = 460) {
  const pad = { l: 58, r: 20, t: 18, b: 46 };
  const mine = (d.archer && d.archer.points) ? d.archer.points : [];
  const all = d.lines.flatMap((l) => l.points).concat(mine);
  if (!all.length) {
    return `<div class="card"><div class="empty">No careers to draw for
      ${esc(d.category)}. Olympic archery is recurve only, so compound has no
      medalist pathway.</div></div>`;
  }

  const ages = all.map((p) => p.age), scores = all.map((p) => p.score);
  const a0 = Math.floor(Math.min(...ages)) - 1, a1 = Math.ceil(Math.max(...ages)) + 1;
  const lo = Math.min(...scores) - 8, hi = Math.max(...scores) + 8;
  const px = (v) => pad.l + (v - a0) / (a1 - a0 || 1) * (width - pad.l - pad.r);
  const py = (v) => height - pad.b - (v - lo) / (hi - lo || 1) * (height - pad.t - pad.b);

  /* The band first, so every line sits on top of it. */
  let band = "";
  if (d.band.length > 1) {
    const top = d.band.map((b) => `${px(b.age).toFixed(1)},${py(b.high).toFixed(1)}`);
    const bottom = d.band.slice().reverse()
      .map((b) => `${px(b.age).toFixed(1)},${py(b.low).toFixed(1)}`);
    band = `<polygon class="band" points="${top.concat(bottom).join(" ")}"/>
      <path class="line-world" d="${d.band.map((b, i) =>
        `${i ? "L" : "M"}${px(b.age).toFixed(1)},${py(b.median).toFixed(1)}`).join("")}"/>`;
  }

  const medalColour = { Gold: "#c9b26c", Silver: "#9aa0ab", Bronze: "#a06a3c" };
  const careers = d.lines.map((l) => {
    const path = l.points.map((p, i) =>
      `${i ? "L" : "M"}${px(p.age).toFixed(1)},${py(p.score).toFixed(1)}`).join("");
    const colour = medalColour[l.medal] || "#4b5563";
    return `<path d="${path}" fill="none" stroke="${colour}" stroke-width="1.2"
      opacity=".55"><title>${esc(l.name)} (${esc(l.noc)})${
        l.medal ? ` — Olympic ${l.medal.toLowerCase()}` : ""} · ${l.rounds} rounds</title></path>`;
  }).join("");

  const archerPath = mine.length ? `
    <path d="${mine.map((p, i) => `${i ? "L" : "M"}${px(p.age).toFixed(1)},${py(p.score).toFixed(1)}`).join("")}"
      fill="none" stroke="var(--accent)" stroke-width="2.5"/>
    ${mine.map((p) => `<circle class="dot" cx="${px(p.age).toFixed(1)}" cy="${py(p.score).toFixed(1)}"
      r="3.5" fill="var(--accent)"><title>${esc(d.archer.name)} — age ${n(p.age)}, ${p.score}
${esc(p.competition || p.date)}</title></circle>`).join("")}` : "";

  const ticks = [lo, (lo + hi) / 2, hi].map((v) =>
    `<line class="grid-line" x1="${pad.l}" y1="${py(v)}" x2="${width - pad.r}" y2="${py(v)}"/>
     <text x="${pad.l - 8}" y="${py(v) + 3}" text-anchor="end">${v.toFixed(0)}</text>`).join("");
  const years = [];
  for (let a = Math.ceil(a0); a <= a1; a += 2) years.push(a);

  const problem = d.archer && d.archer.error;
  return `
    <div class="card">
      <h2>${esc(d.category)} &mdash; ${d.lines.length} ${d.medalists_only ? "medalist" : "Olympian"} careers</h2>
      <div class="note">${esc(d.note)}</div>
      ${problem ? `<div class="callout info" style="margin:10px 0"><p>
        ${esc(d.archer.name || d.archer.aai_id)}: ${esc(d.archer.error)}.</p></div>` : ""}
      <svg class="chart" viewBox="0 0 ${width} ${height}">
        ${ticks}
        ${years.map((a) => `<text x="${px(a)}" y="${height - pad.b + 16}" text-anchor="middle">${a}</text>`).join("")}
        ${band}${careers}${archerPath}
        <text x="${width / 2}" y="${height - 8}" text-anchor="middle">age &rarr;</text>
        <text x="14" y="${height / 2}" transform="rotate(-90 14 ${height / 2})"
          text-anchor="middle">qualification score &rarr;</text>
      </svg>
      <div class="legend">
        <span class="k"><span class="sw" style="background:#c9b26c"></span>Olympic gold</span>
        <span class="k"><span class="sw" style="background:#9aa0ab"></span>silver</span>
        <span class="k"><span class="sw" style="background:#a06a3c"></span>bronze</span>
        <span class="k"><span class="sw" style="background:var(--world)"></span>their median at each age</span>
        ${mine.length ? `<span class="k"><span class="sw" style="background:var(--accent);height:3px"></span>${esc(d.archer.name)}</span>` : ""}
      </div>
    </div>
    ${mine.length ? pathwayGap(d) : ""}
    <div class="card" style="margin-top:14px">
      <h2>The careers drawn</h2>
      <div class="note">Each line is one archer, every qualification round they
        shot in this category, placed at the age they shot it.</div>
      <div class="wrap"><table>
        <thead><tr><th>Archer</th><th>Nation</th><th>Best Olympic finish</th>
          <th class="num">Rounds</th><th class="num">Age range</th>
          <th class="num">Best score</th></tr></thead>
        <tbody>${d.lines.map((l) => {
          const ages = l.points.map((p) => p.age);
          return `<tr><td class="name">${esc(l.name)}</td><td>${esc(l.noc)}</td>
            <td>${l.medal ? tag(l.medal.toUpperCase() === "GOLD" ? "INTERNATIONAL READY" : "") .replace(/INTERNATIONAL READY/, esc(l.medal)) : `#${l.best_position}`}</td>
            <td class="num sample">${l.rounds}</td>
            <td class="num">${n(Math.min(...ages), 0)}&ndash;${n(Math.max(...ages), 0)}</td>
            <td class="num">${Math.max(...l.points.map((p) => p.score))}</td></tr>`;
        }).join("")}</tbody></table></div>
    </div>`;
}

function pathwayGap(d) {
  /* Where the archer sits against the medalist band at their own age. */
  const points = d.archer.points;
  const latest = points[points.length - 1];
  const band = d.band.find((b) => b.age === Math.floor(latest.age));
  if (!band) {
    return `<div class="card" style="margin-top:14px">
      <div class="note">No medalist was this age in the archive, so there is
        nothing to compare ${esc(d.archer.name)} against at ${n(latest.age)}.</div></div>`;
  }
  const gap = latest.score - band.median;
  return `<div class="card" style="margin-top:14px">
    <h2>${esc(d.archer.name)} against the pathway</h2>
    <div class="note">At their most recent round, aged ${n(latest.age)}.</div>
    <div class="grid g4">
      <div class="card stat"><div class="v">${latest.score}</div><div class="k">Their score</div>
        <div class="s">${esc(latest.date)}</div></div>
      <div class="card stat"><div class="v">${band.median}</div><div class="k">Medalist median at ${band.age}</div>
        <div class="s">${band.n} rounds by medalists that age</div></div>
      <div class="card stat"><div class="v">${gap > 0 ? "+" : ""}${gap.toFixed(0)}</div>
        <div class="k">Difference</div><div class="s">${gap >= 0 ? "above" : "below"} the median</div></div>
      <div class="card stat"><div class="v">${band.low}&ndash;${band.high}</div>
        <div class="k">Their range at ${band.age}</div><div class="s">10th to 90th percentile</div></div>
    </div>
    <div class="callout info" style="margin-top:12px"><p>This says where these
      archers were at this age. It is not a forecast: matching the band does not
      make an Olympian, and sitting below it does not rule one out.</p></div>
  </div>`;
}

/* --------------------------------------------------------------- route */

const ROUTES = [
  [/^\/$/, home],
  [/^\/athletes/, athletes],
  [/^\/athlete\/(.+)$/, (m) => athlete(decodeURIComponent(m[1]))],
  [/^\/talent/, talent],
  [/^\/pathway/, pathway],
  [/^\/olympic/, olympic],
  [/^\/benchmarks/, benchmarks],
  [/^\/h2h/, h2h],
  [/^\/competitions/, competitions],
  [/^\/insights/, insights],
  [/^\/ask/, ask],
];

async function route() {
  const path = (location.hash.slice(1) || "/").split("?")[0];
  document.querySelectorAll("#nav a").forEach((a) => {
    const r = a.dataset.route;
    a.classList.toggle("on", r === "/" ? path === "/" : path.startsWith(r));
  });
  for (const [re, fn] of ROUTES) {
    const m = path.match(re);
    if (m) {
      try { await fn(m); }
      catch (err) {
        el.innerHTML = `<div class="empty">Something went wrong.<br><span class="sample">${esc(err.message)}</span></div>`;
      }
      window.scrollTo(0, 0);
      return;
    }
  }
  el.innerHTML = `<div class="empty">No such page.</div>`;
}

window.addEventListener("hashchange", route);
route();
