"""One page per squad member, printed from HTML.

The palette, typography and page geometry are Rita Reporter's, taken from
`reporting.render` and `reporting.charts` rather than restated, so the two
documents look like they came from the same desk. Where a number is missing it
renders as an em dash: a zero would be a claim, and "no evidence" is not the
same claim as "none".

**Everything is one self-contained HTML file.** Headless Chrome prints it from
a temporary location, so a linked stylesheet or image would resolve to nothing
and print blank. The logo is a data URI for the same reason.
"""

from __future__ import annotations

from datetime import date
from html import escape

from reporting.branding import Brand
from vbf_dossier.data import Dossier, Segment

__all__ = ["build_document"]

# Rita's palette, unchanged. Coral is sampled from the Vijayi Bharat logo.
INK, SECONDARY, MUTED = "#2f2c26", "#5b564c", "#8d8677"
RULE, AXIS, PANEL = "#e8e3d6", "#c9c1ad", "#faf7ef"
GOLD, GOLD_SOFT = "#c9b26c", "#f4efe1"
ACCENT, ACCENT_SOFT = "#ee5e3b", "#fdeee9"
HISTORY, BENCH = "#2a78d6", "#1baf7a"
GOOD, WARN, BAD = "#0ca30c", "#fab219", "#d03b3b"

#: Classification -> the colour it is printed in. Anything unlisted is ink.
_TONE = {
    "INTERNATIONAL READY": GOOD,
    "INTERNATIONAL PROSPECT": GOOD,
    "RAPID IMPROVER": BENCH,
    "ESTABLISHED": HISTORY,
    "WATCHLIST": WARN,
    "DEVELOPMENT REQUIRED": WARN,
    "INSUFFICIENT DATA": MUTED,
}


def _n(value, digits: int = 0, dash: str = "—") -> str:
    """A number, or an em dash. Never a zero standing in for absence."""
    if value is None:
        return dash
    return f"{value:.{digits}f}"


# ---------------------------------------------------------------------------
# The progression chart
# ---------------------------------------------------------------------------


def progression_chart(segment: Segment, width: int = 322, height: int = 96) -> str:
    """Qualification totals over time, against the world benchmark.

    The x axis is *time*, not round number: an archer who shot eight rounds in
    one month and two the next year has a shape that a round-index axis would
    flatten into a straight line and misrepresent as steady progress.
    """
    rounds = sorted(segment.profile.rounds, key=lambda r: r.day)
    if not rounds:
        return _empty_chart("No qualification round on record", width, height)

    left, right, top, bottom = 34, width - 8, 10, height - 16
    days = [r.day.toordinal() for r in rounds]
    totals = [float(r.total) for r in rounds]

    # The band always includes the world benchmark when it is near, so the
    # reader can see the gap rather than infer it from two separate numbers.
    candidates = list(totals)
    bench = segment.world_top
    if bench is not None and min(totals) - 40 <= bench <= max(totals) + 60:
        candidates.append(bench)
    lo, hi = min(candidates), max(candidates)
    pad = max(8.0, (hi - lo) * 0.18)
    lo, hi = lo - pad, hi + pad
    span = hi - lo or 1.0

    day_lo, day_hi = min(days), max(days)
    day_span = (day_hi - day_lo) or 1

    def px(day: int) -> float:
        return left + (day - day_lo) / day_span * (right - left)

    def py(total: float) -> float:
        return bottom - (total - lo) / span * (bottom - top)

    parts: list[str] = []

    # Horizontal guides at the extremes only: three gridlines on a 96px chart
    # is clutter, and the numbers that matter are printed beside it anyway.
    for value in (lo + span * 0.5,):
        y = py(value)
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
            f'stroke="{RULE}" stroke-width="1"/>')
        parts.append(
            f'<text x="{left - 5}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-size="7" fill="{MUTED}">{value:.0f}</text>')

    if bench is not None and lo <= bench <= hi:
        y = py(bench)
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
            f'stroke="{BENCH}" stroke-width="1.2" stroke-dasharray="3 2.5"/>')
        parts.append(
            f'<text x="{right}" y="{y - 3:.1f}" text-anchor="end" font-size="6.8" '
            f'fill="{BENCH}">world top 10% {bench:.0f}</text>')

    # The archer's own level, so a single good day reads as a single good day.
    headline = segment.profile.level.headline
    if headline is not None and lo <= headline <= hi:
        y = py(headline)
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
            f'stroke="{ACCENT}" stroke-width="1" opacity="0.45"/>')

    points = " ".join(f"{px(d):.1f},{py(t):.1f}" for d, t in zip(days, totals))
    parts.append(
        f'<polyline points="{points}" fill="none" stroke="{HISTORY}" '
        f'stroke-width="1.5" stroke-linejoin="round"/>')

    for rnd, d, t in zip(rounds, days, totals):
        international = rnd.archive.casefold() == "international"
        parts.append(
            f'<circle cx="{px(d):.1f}" cy="{py(t):.1f}" r="{2.9 if international else 2.2}" '
            f'fill="{ACCENT if international else HISTORY}" '
            f'stroke="#ffffff" stroke-width="1"/>')

    parts.append(
        f'<line x1="{left}" y1="{bottom + 1}" x2="{right}" y2="{bottom + 1}" '
        f'stroke="{AXIS}" stroke-width="1"/>')
    first, last = rounds[0].day, rounds[-1].day
    parts.append(f'<text x="{left}" y="{height - 4}" font-size="6.8" '
                 f'fill="{MUTED}">{first:%b %Y}</text>')
    if (last - first).days > 60:
        parts.append(f'<text x="{right}" y="{height - 4}" text-anchor="end" '
                     f'font-size="6.8" fill="{MUTED}">{last:%b %Y}</text>')

    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" xmlns="http://www.w3.org/2000/svg">'
            + "".join(parts) + "</svg>")


def _empty_chart(message: str, width: int, height: int) -> str:
    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'xmlns="http://www.w3.org/2000/svg">'
            f'<text x="{width/2}" y="{height/2}" text-anchor="middle" '
            f'font-size="8" fill="{MUTED}">{escape(message)}</text></svg>')


def index_dial(score: float | None, size: int = 62) -> str:
    """The composite as a ring. A missing index draws an empty ring, not a nought."""
    r = size / 2 - 5
    cx = cy = size / 2
    circumference = 2 * 3.14159265 * r
    if score is None:
        return (f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" '
                f'xmlns="http://www.w3.org/2000/svg">'
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{RULE}" '
                f'stroke-width="5"/>'
                f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="13" '
                f'fill="{MUTED}">—</text></svg>')
    filled = circumference * min(max(score, 0), 100) / 100
    colour = GOOD if score >= 65 else (GOLD if score >= 50 else WARN)
    return (f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" '
            f'xmlns="http://www.w3.org/2000/svg">'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{RULE}" '
            f'stroke-width="5"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{colour}" '
            f'stroke-width="5" stroke-linecap="round" '
            f'stroke-dasharray="{filled:.2f} {circumference:.2f}" '
            f'transform="rotate(-90 {cx} {cy})"/>'
            f'<text x="{cx}" y="{cy + 5}" text-anchor="middle" font-size="16" '
            f'font-weight="600" fill="{INK}">{score:.0f}</text></svg>')


def component_bars(segment: Segment) -> str:
    """The seven parts behind the index, so a coach can disagree with it."""
    if not segment.talent.components:
        return ""
    rows = []
    for c in segment.talent.components:
        score = c.score if c.score is not None else 0
        colour = GOOD if score >= 65 else (GOLD if score >= 45 else WARN)
        rows.append(
            f'<div class="cmp"><span class="cmp-l">{escape(c.label)}</span>'
            f'<span class="cmp-bar"><i style="width:{min(score,100):.0f}%;'
            f'background:{colour}"></i></span>'
            f'<span class="cmp-v">{_n(c.score)}</span></div>')
    return f'<div class="cmps">{"".join(rows)}</div>'


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------


#: Chart, dial and block scale by how many sections share the page. A squad
#: member with one section would otherwise leave two thirds of an A4 blank,
#: and one with three would crowd it. The tiers are chosen so that every page
#: is filled to roughly the same depth whatever the archer's history.
_TIERS = {
    1: {"chart": (468, 232), "dial": 92},
    2: {"chart": (402, 150), "dial": 76},
    3: {"chart": (322, 96),  "dial": 62},
}



def rounds_table(segment: Segment, limit: int = 12) -> str:
    """The rounds themselves, most recent first.

    Shown only where the page has room for it. A coach checking a level
    estimate wants to know which competitions produced it, and a table of the
    actual rounds answers that in a way no summary statistic can. The
    competition is named rather than counted, because "18 competitions" and
    "18 competitions, of which the best four were all last spring" are
    different facts.
    """
    rounds = sorted(segment.profile.rounds, key=lambda r: r.day, reverse=True)
    if not rounds:
        return ""
    shown = rounds[:limit]
    body = []
    for r in shown:
        placing = (f"{r.rank}/{r.entries}" if r.rank and r.entries
                   else (str(r.rank) if r.rank else "—"))
        tag = ('<i class="intl-tag">INT</i>'
               if r.archive.casefold() == "international" else "")
        body.append(
            f"<tr><td class=\"d\">{r.day:%d %b %y}</td>"
            f"<td class=\"c\">{escape(r.competition[:52])}{tag}</td>"
            f"<td class=\"s\">{r.total}</td>"
            f"<td class=\"p\">{placing}</td></tr>")
    more = ""
    if len(rounds) > limit:
        more = (f'<div class="tbl-more">and {len(rounds) - limit} earlier '
                f'round(s) not listed</div>')
    return (f'<div class="tbl"><div class="tbl-h">Every round in this section, '
            f'most recent first</div><table>'
            f'<thead><tr><th>Date</th><th>Competition</th><th>Score</th>'
            f'<th>Place</th></tr></thead><tbody>{"".join(body)}</tbody></table>'
            f'{more}</div>')


def segment_block(segment: Segment, sections: int = 3) -> str:
    tier = _TIERS.get(sections, _TIERS[3])
    p, t, s = segment.profile, segment.talent, segment.stats
    tone = _TONE.get(t.classification, INK)

    level = p.level
    dev = p.development
    trend = ("—" if dev.slope_per_year is None
             else f"{dev.slope_per_year:+.0f} pts/yr")
    trend_note = (f"over {dev.months:.0f} months" if dev.months else
                  "not enough history")

    form = p.form
    form_txt = "—" if form.index is None else f"{form.index:+.1f}"

    gap = None
    if level.headline is not None and segment.world_top is not None:
        gap = level.headline - segment.world_top

    # Match play. Recurve set-point brackets cannot yield an arrow average,
    # so the source of the number is always named beside it.
    aa = ("—" if s.arrow_average is None
          else f"{s.arrow_average:.2f}")
    aa_note = (f"round robin, {s.rr_matches} match(es)" if s.rr_matches
               else "no round robin on record")

    win = "—" if s.win_rate is None else f"{s.win_rate:.0f}%"
    win_note = (f"{s.wins}W–{s.losses}L in {s.matches} match(es)"
                if s.matches else "no bracket match on record")

    return f"""
    <section class="seg">
      <div class="seg-head">
        <h3>{escape(segment.title)}</h3>
        <div class="seg-prov">{segment.rounds} rounds · {segment.competitions}
          competitions · {escape(segment.span)}</div>
        <div class="seg-class" style="color:{tone}">{escape(t.classification)}</div>
      </div>

      <div class="seg-body">
        <div class="seg-chart">
          {progression_chart(segment, *tier["chart"])}
          <div class="chartkey">
            <span><i class="d hist"></i>national</span>
            <span><i class="d intl"></i>international</span>
            <span><i class="d benchline"></i>world top 10%</span>
          </div>
        </div>

        <div class="seg-index">
          {index_dial(t.index, tier["dial"])}
          <div class="idx-cap">Index / 100</div>
          <div class="idx-conf">{escape(t.confidence)} confidence</div>
        </div>

        <div class="seg-stats">
          <div class="stat"><b>{_n(level.headline, 1)}</b><span>Level estimate</span></div>
          <div class="stat"><b>{_n(level.best)}</b><span>Best round</span></div>
          <div class="stat"><b>{form_txt}</b><span>Form vs best-4</span></div>
          <div class="stat"><b>{trend}</b><span>Trend · {escape(trend_note)}</span></div>
          <div class="stat"><b>{'—' if gap is None else f'{gap:+.0f}'}</b>
            <span>vs world top 10%</span></div>
          <div class="stat"><b>{_n(p.consistency.sd, 1)}</b><span>Round-to-round SD</span></div>
        </div>
      </div>

      <div class="seg-foot">
        {component_bars(segment)}
        <div class="match">
          <div class="m"><b>{win}</b><span>Bracket win rate<br><em>{escape(win_note)}</em></span></div>
          <div class="m"><b>{aa}</b><span>Arrow average<br><em>{escape(aa_note)}</em></span></div>
          <div class="m"><b>{s.shoot_offs or '—'}</b><span>Shoot-offs<br>
            <em>{s.rr_won}/{s.rr_matches} round robin won</em></span></div>
        </div>
      </div>
      {rounds_table(segment, 14 if sections == 1 else 5) if sections <= 2 else ""}
    </section>"""


def dossier_page(dossier: Dossier, brand: Brand) -> str:
    if not dossier.has_data:
        body = (f'<div class="nodata"><h3>No results on file</h3>'
                f'<p>{escape(dossier.absent_reason)}</p>'
                f'<p class="nodata-note">The registration number is on the squad '
                f'roster and resolves to a person in the archive, but no '
                f'competition result is filed against it. This is an identity '
                f'question for the federation, not an absence of performance: '
                f'it is left unresolved here rather than guessed at.</p></div>')
    else:
        n = len(dossier.segments)
        body = "".join(segment_block(s, n) for s in dossier.segments)

    bows = " · ".join(dossier.bow_styles) or "—"
    intl = (f"{dossier.international_rounds} international"
            if dossier.international_rounds else "no international round")

    tier_class = f"n{len(dossier.segments) or 1}"
    return f"""
  <article class="page {tier_class}">
    <header class="ph">
      <div class="ph-id">
        <h2>{escape(dossier.name)}</h2>
        <div class="ph-meta">{escape(dossier.aai_id)} · {escape(dossier.state)}
          · {escape(dossier.gender)}{f' · age {dossier.age}' if dossier.age else ''}
          · {escape(bows)}</div>
      </div>
      <div class="ph-prov">
        <b>{dossier.total_competitions}</b> competitions ·
        <b>{dossier.total_rounds}</b> qualification rounds · {escape(intl)}
      </div>
    </header>
    {body}
    <footer class="pf">Vijayi Bharat · {escape(brand.byline)}</footer>
  </article>"""


# ---------------------------------------------------------------------------
# The document
# ---------------------------------------------------------------------------


def cover_page(dossiers: list[Dossier], brand: Brand, today: date,
               skipped: list[Dossier] | None = None) -> str:
    skipped = skipped or []
    competitions = len({r.competition for d in dossiers
                        for s in d.segments for r in s.profile.rounds})
    rounds = sum(d.total_rounds for d in dossiers)
    logo = (f'<img class="cv-logo" src="{brand.logo_uri}" alt="">'
            if brand.has_logo else "")
    omission = ""
    if skipped:
        names = ", ".join(f"{d.name} ({d.aai_id})" for d in skipped)
        omission = (
            f" {len(skipped)} squad member(s) have no result filed anywhere in "
            f"the archive and are not given a page: {escape(names)}. The "
            f"registration number resolves to a person, so this is an identity "
            f"question rather than an absence of performance, and it is left "
            f"open rather than guessed at.")
    return f"""
  <article class="page cover">
    {logo}
    <div class="cv-org">{escape(brand.long_name)}</div>
    <h1>Squad Performance Dossiers</h1>
    <div class="cv-sub">Individual athlete records, national and international</div>
    <div class="cv-for">Prepared for coaching staff, the High Performance
      Director and management</div>
    <div class="cv-rule"></div>
    <div class="cv-figs">
      <div><b>{len(dossiers)}</b><span>squad members</span></div>
      <div><b>{competitions}</b><span>competitions</span></div>
      <div><b>{rounds}</b><span>qualification rounds</span></div>
    </div>
    <div class="cv-note">
      One page per athlete. Where an athlete has competed in more than one age
      section, each section is reported separately: a Sub Junior 60 m round and
      a Junior 70 m round are different events and averaging them would
      describe neither. Every figure carries the sample it rests on, and a
      quantity that cannot be computed is printed as an em dash rather than a
      zero.{omission}
    </div>
    <div class="cv-by">
      <div class="cv-by-l">Prepared and analysed by</div>
      <div class="cv-by-n">{escape(brand.analyst_name)}</div>
      <div class="cv-by-r">{escape(brand.analyst_role)}</div>
    </div>
    <div class="cv-date">{today:%d %B %Y}</div>
  </article>"""


def build_document(dossiers: list[Dossier], brand: Brand,
                   today: date | None = None,
                   skipped: list[Dossier] | None = None) -> str:
    today = today or date.today()
    pages = [cover_page(dossiers, brand, today, skipped)]
    pages += [dossier_page(d, brand) for d in dossiers]
    return _SHELL.format(css=_CSS, body="".join(pages))


_CSS = f"""
@page {{ size: A4; margin: 12mm 11mm 10mm 11mm; }}
@page :first {{ margin: 0; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; color: {INK}; background: #fff;
  font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
  font-size: 9pt; line-height: 1.35;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}}
.page {{ page-break-after: always; position: relative; }}
.page:last-child {{ page-break-after: auto; }}

/* ---- cover ---- */
.cover {{
  height: 297mm; padding: 30mm 22mm 18mm; text-align: center;
  background: linear-gradient(158deg, #d8c584 0%, {GOLD} 46%, #b7a05c 100%);
  color: #2b2519;
}}
.cv-logo {{ height: 26mm; margin-bottom: 8mm; }}
.cv-org {{ font-size: 9.5pt; letter-spacing: 2.2px; text-transform: uppercase; }}
.cover h1 {{ font-size: 27pt; margin: 5mm 0 2mm; letter-spacing: -.6px; }}
.cv-sub {{ font-size: 11pt; color: #4a4438; }}
.cv-for {{ font-size: 8.4pt; color: #5b5342; margin-top: 2.5mm;
  letter-spacing: .3px; }}
.cv-rule {{ width: 34mm; height: 2px; background: #2b2519; margin: 8mm auto; opacity: .5; }}
.cv-figs {{ display: flex; justify-content: center; gap: 16mm; margin: 8mm 0; }}
.cv-figs b {{ display: block; font-size: 20pt; letter-spacing: -.5px; }}
.cv-figs span {{ font-size: 7.6pt; text-transform: uppercase; letter-spacing: 1.1px; color: #5b5342; }}
.cv-note {{
  max-width: 118mm; margin: 6mm auto 0; font-size: 9pt; line-height: 1.6;
  color: #4a4438; text-align: left;
}}
.cv-by {{ margin-top: 16mm; }}
.cv-by-l {{ font-size: 7.6pt; letter-spacing: 1.6px; text-transform: uppercase; color: #5b5342; }}
.cv-by-n {{ font-size: 15pt; font-weight: 600; margin-top: 1.4mm; }}
.cv-by-r {{ font-size: 9pt; color: #5b5342; }}
.cv-date {{ position: absolute; bottom: 16mm; left: 0; right: 0; font-size: 8.4pt; color: #5b5342; }}

/* ---- page header ---- */
.ph {{
  display: flex; justify-content: space-between; align-items: flex-end;
  border-bottom: 2px solid {GOLD}; padding-bottom: 2mm; margin-bottom: 3mm;
}}
.ph h2 {{ font-size: 16pt; margin: 0; letter-spacing: -.3px; }}
.ph-meta {{ font-size: 8pt; color: {SECONDARY}; margin-top: .8mm; }}
.ph-prov {{ font-size: 8pt; color: {SECONDARY}; text-align: right; }}
.ph-prov b {{ color: {INK}; font-size: 10pt; }}

/* ---- a section block ---- */
.seg {{
  border: 1px solid {RULE}; border-left: 3px solid {ACCENT};
  background: {PANEL}; padding: 2.4mm 3mm; margin-bottom: 2.6mm;
  page-break-inside: avoid;
}}
.seg-head {{ display: flex; align-items: baseline; gap: 3mm; }}
.seg-head h3 {{ font-size: 10.5pt; margin: 0; }}
.seg-prov {{ font-size: 7.4pt; color: {MUTED}; flex: 1; }}
.seg-class {{ font-size: 7.6pt; font-weight: 600; letter-spacing: .7px; text-transform: uppercase; }}

.seg-body {{ display: flex; gap: 3mm; align-items: flex-start; margin-top: 1.6mm; }}
.seg-chart svg {{ display: block; }}
.chartkey {{ display: flex; gap: 3mm; font-size: 6.6pt; color: {MUTED}; margin-top: .4mm; }}
.chartkey .d {{ display: inline-block; width: 6px; height: 6px; border-radius: 50%; margin-right: 2px; }}
.chartkey .hist {{ background: {HISTORY}; }}
.chartkey .intl {{ background: {ACCENT}; }}
.chartkey .benchline {{ background: {BENCH}; border-radius: 0; height: 2px; width: 9px; }}

.seg-index {{ text-align: center; width: 20mm; }}
.idx-cap {{ font-size: 6.6pt; text-transform: uppercase; letter-spacing: .6px; color: {MUTED}; }}
.idx-conf {{ font-size: 6.6pt; color: {MUTED}; }}

.seg-stats {{ display: grid; grid-template-columns: 1fr 1fr; gap: .6mm 2.5mm; flex: 1; }}
.stat b {{ font-size: 10.5pt; display: block; line-height: 1.15; }}
.stat span {{ font-size: 6.7pt; color: {MUTED}; text-transform: uppercase; letter-spacing: .35px; }}

.seg-foot {{ display: flex; gap: 4mm; margin-top: 1.6mm;
  border-top: 1px solid {RULE}; padding-top: 1.4mm; }}
.cmps {{ flex: 1.15; display: grid; grid-template-columns: 1fr 1fr; gap: .3mm 3mm; }}
.cmp {{ display: flex; align-items: center; gap: 1.4mm; font-size: 6.8pt; }}
.cmp-l {{ width: 26mm; color: {SECONDARY}; }}
.cmp-bar {{ flex: 1; height: 4px; background: {RULE}; border-radius: 2px; overflow: hidden; }}
.cmp-bar i {{ display: block; height: 100%; }}
.cmp-v {{ width: 6mm; text-align: right; color: {SECONDARY}; }}

.match {{ display: flex; gap: 3mm; }}
.match .m {{ text-align: left; }}
.match b {{ font-size: 11pt; display: block; }}
.match span {{ font-size: 6.6pt; color: {MUTED}; text-transform: uppercase; letter-spacing: .35px; }}
.match em {{ font-style: normal; text-transform: none; letter-spacing: 0; }}

.nodata {{ border: 1px solid {RULE}; background: {GOLD_SOFT}; padding: 8mm; text-align: center; }}
.nodata h3 {{ margin: 0 0 2mm; font-size: 12pt; }}
.nodata-note {{ font-size: 8.4pt; color: {SECONDARY}; max-width: 110mm;
  margin: 3mm auto 0; text-align: left; line-height: 1.6; }}


/* Blocks breathe according to how many share the page, so a one-section
   dossier fills an A4 as deliberately as a three-section one. */
.n1 .seg {{ padding: 5mm 5mm; margin-bottom: 4mm; }}
.n1 .seg-head h3 {{ font-size: 14pt; }}
.n1 .seg-prov {{ font-size: 8.6pt; }}
.n1 .seg-class {{ font-size: 9pt; }}
.n1 .seg-body {{ gap: 5mm; margin-top: 4mm; }}
.n1 .seg-index {{ width: 28mm; }}
.n1 .stat b {{ font-size: 15pt; }}
.n1 .stat span {{ font-size: 8pt; }}
.n1 .seg-stats {{ gap: 3mm 4mm; }}
.n1 .seg-foot {{ margin-top: 4mm; padding-top: 3mm; gap: 6mm; }}
.n1 .cmp {{ font-size: 8pt; }}
.n1 .cmp-l {{ width: 32mm; }}
.n1 .cmp-bar {{ height: 6px; }}
.n1 .cmps {{ gap: 1.4mm 4mm; }}
.n1 .match b {{ font-size: 15pt; }}
.n1 .match span {{ font-size: 7.6pt; }}
.n1 .chartkey {{ font-size: 7.6pt; gap: 4mm; margin-top: 1.4mm; }}

.n2 .seg {{ padding: 3.6mm 4mm; margin-bottom: 3.4mm; }}
.n2 .seg-head h3 {{ font-size: 12pt; }}
.n2 .seg-prov {{ font-size: 8pt; }}
.n2 .seg-body {{ gap: 4mm; margin-top: 2.6mm; }}
.n2 .seg-index {{ width: 24mm; }}
.n2 .stat b {{ font-size: 12.5pt; }}
.n2 .stat span {{ font-size: 7.4pt; }}
.n2 .seg-stats {{ gap: 1.6mm 3mm; }}
.n2 .seg-foot {{ margin-top: 2.6mm; padding-top: 2mm; gap: 5mm; }}
.n2 .cmp {{ font-size: 7.4pt; }}
.n2 .cmp-l {{ width: 29mm; }}
.n2 .cmp-bar {{ height: 5px; }}
.n2 .match b {{ font-size: 13pt; }}
.n2 .match span {{ font-size: 7.2pt; }}
.n2 .chartkey {{ font-size: 7.2pt; }}

.tbl {{ margin-top: 3mm; border-top: 1px solid {RULE}; padding-top: 2mm; }}
.tbl-h {{ font-size: 7pt; text-transform: uppercase; letter-spacing: .7px;
  color: {MUTED}; margin-bottom: 1.4mm; }}
.tbl table {{ width: 100%; border-collapse: collapse; font-size: 7.6pt; }}
.tbl th {{ text-align: left; font-size: 6.6pt; text-transform: uppercase;
  letter-spacing: .5px; color: {MUTED}; font-weight: 600;
  border-bottom: 1px solid {RULE}; padding: 0 2mm .8mm 0; }}
.tbl td {{ padding: .7mm 2mm .7mm 0; border-bottom: 1px solid #f1ece0; }}
.tbl td.d {{ width: 17mm; color: {SECONDARY}; white-space: nowrap; }}
.tbl td.s {{ width: 12mm; font-weight: 600; text-align: right; }}
.tbl td.p {{ width: 14mm; text-align: right; color: {SECONDARY}; }}
.tbl .intl-tag {{ font-style: normal; font-size: 5.6pt; letter-spacing: .5px;
  background: {ACCENT_SOFT}; color: {ACCENT}; padding: .3mm 1mm;
  border-radius: 2px; margin-left: 1.6mm; vertical-align: middle; }}
.tbl-more {{ font-size: 6.8pt; color: {MUTED}; margin-top: 1mm; }}
.n2 .tbl table {{ font-size: 7pt; }}

.pf {{ position: absolute; bottom: -6mm; left: 0; right: 0;
  font-size: 6.8pt; color: {MUTED}; text-align: center;
  border-top: 1px solid {RULE}; padding-top: 1mm; }}
"""

_SHELL = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Vijayi Bharat — Squad Performance Dossiers</title>
<style>{css}</style></head><body>{body}</body></html>"""
