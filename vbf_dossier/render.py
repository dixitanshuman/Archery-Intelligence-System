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

from analysis.scoring import current_model
from reporting.branding import Brand
from reporting.charts import consistency_rule_by_category, form_rule_by_category, rule_by_category
from vbf_dossier.data import Dossier, Segment

__all__ = ["build_document"]

# Rita's palette, unchanged. Coral is sampled from the Vijayi Bharat logo.
INK, SECONDARY, MUTED = "#2f2c26", "#5b564c", "#8d8677"
RULE, AXIS, PANEL = "#e8e3d6", "#c9c1ad", "#faf7ef"
GOLD, GOLD_SOFT = "#c9b26c", "#f4efe1"
ACCENT, ACCENT_SOFT = "#ee5e3b", "#fdeee9"
HISTORY, BENCH = "#2a78d6", "#1baf7a"
GOOD, WARN, BAD = "#0ca30c", "#fab219", "#d03b3b"

# Darker than the chart palette above, because these are set as *text* on a
# pale panel. #fab219 is legible as a 5px bar and not as an 11pt numeral.
BAND_GOOD, BAND_FAIR, BAND_POOR = "#0a7a12", "#9a6c07", "#b8322a"

#: The pale fill behind a boxed Final, one per band.
BAND_TINT = {BAND_GOOD: "#e9f5ea", BAND_FAIR: "#faf0da", BAND_POOR: "#fbeae8"}


def band(points: float | None) -> str:
    """Colour for a score out of 100: above 75, 50 to 75, below 50.

    Banded on the *rounded* value, because that is the number printed. A 49.5
    shows as "50" and must be coloured as the 50 the reader sees, not as the
    49.5 behind it - otherwise the page contradicts its own stated rule.
    """
    if points is None:
        return MUTED
    points = round(points)
    if points > 75:
        return BAND_GOOD
    if points >= 50:
        return BAND_FAIR
    return BAND_POOR


def band_tint(points: float | None) -> str:
    return BAND_TINT.get(band(points), PANEL)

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


def _plural(n: int, word: str) -> str:
    """``1 round``, ``2 rounds``. The pages are read closely; "1 rounds" is
    the kind of slip that makes a reader doubt the numbers beside it."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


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

    # A labelled gridline every ten points, thinned to whatever the chart's
    # height can carry legibly. Reading a score off the curve is the whole
    # point of the chart, and two guides made that guesswork.
    step = 10
    while (span / step) > max(3, height / 22):
        step += 10
    value = (int(lo) // step + 1) * step
    while value < hi:
        y = py(value)
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
            f'stroke="{RULE}" stroke-width="0.8"/>')
        parts.append(
            f'<text x="{left - 4}" y="{y + 2.6:.1f}" text-anchor="end" '
            f'font-size="6.6" fill="{MUTED}">{value:.0f}</text>')
        value += step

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
    ticks = max(2, min(5, int((right - left) // 62)))
    for i in range(ticks):
        frac = i / (ticks - 1)
        ordinal = day_lo + frac * day_span
        x = left + frac * (right - left)
        label = date.fromordinal(int(round(ordinal)))
        anchor = "start" if i == 0 else ("end" if i == ticks - 1 else "middle")
        parts.append(
            f'<line x1="{x:.1f}" y1="{bottom + 1}" x2="{x:.1f}" '
            f'y2="{bottom + 4}" stroke="{AXIS}" stroke-width="0.8"/>')
        parts.append(
            f'<text x="{x:.1f}" y="{height - 3}" text-anchor="{anchor}" '
            f'font-size="6.4" fill="{MUTED}">{label:%b %y}</text>')

    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" xmlns="http://www.w3.org/2000/svg">'
            + "".join(parts) + "</svg>")


def _empty_chart(message: str, width: int, height: int) -> str:
    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'xmlns="http://www.w3.org/2000/svg">'
            f'<text x="{width/2}" y="{height/2}" text-anchor="middle" '
            f'font-size="8" fill="{MUTED}">{escape(message)}</text></svg>')


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------


#: Chart, dial and block scale by how many sections share the page. A squad
#: member with one section would otherwise leave two thirds of an A4 blank,
#: and one with three would crowd it. The tiers are chosen so that every page
#: is filled to roughly the same depth whatever the archer's history.
def _shorten(name: str, width: int) -> str:
    """Trim a competition name to fit a half-width column.

    Cut on a word boundary where one is near the limit, because a name broken
    mid-word reads as corrupted data rather than as an abbreviation.
    """
    name = name.strip()
    if len(name) <= width:
        return name
    cut = name[:width]
    space = cut.rfind(" ")
    if space > width - 12:
        cut = cut[:space]
    return cut.rstrip(" ,-") + "…"


def rounds_table(segment: Segment, limit: int = 12,
                 archive: str | None = None, heading: str | None = None) -> str:
    """The rounds themselves, most recent first, optionally one archive only.

    A coach checking a level estimate wants to know which competitions produced
    it. "18 competitions" and "18 competitions, of which the best four were all
    last spring" are different facts, and only the table tells them apart.
    """
    rounds = [r for r in segment.profile.rounds
              if archive is None or r.archive.casefold() == archive.casefold()]
    rounds.sort(key=lambda r: r.day, reverse=True)
    label = heading or "Every round, most recent first"
    if not rounds:
        return (f'<div class="tbl"><div class="tbl-h">{escape(label)}</div>'
                f'<div class="tbl-none">No round on record.</div></div>')

    shown = rounds[:limit]
    body = []
    for r in shown:
        placing = (f"{r.rank}/{r.entries}" if r.rank and r.entries
                   else (str(r.rank) if r.rank else "—"))
        body.append(
            f'<tr><td class="d">{r.day:%d %b %y}</td>'
            f'<td class="c">{escape(_shorten(r.competition, 38))}</td>'
            f'<td class="s">{r.total}</td>'
            f'<td class="p">{placing}</td></tr>')
    more = ""
    if len(rounds) > limit:
        more = (f'<div class="tbl-more">and '
                f'{_plural(len(rounds) - limit, "earlier round")} '
                f'not listed</div>')
    return (f'<div class="tbl"><div class="tbl-h">{escape(label)} '
            f'<span>{_plural(len(rounds), "round")}</span></div><table>'
            f'<thead><tr><th>Date</th><th>Competition</th><th>Score</th>'
            f'<th>Place</th></tr></thead><tbody>{"".join(body)}</tbody></table>'
            f'{more}</div>')


def points_table(segment: Segment) -> str:
    """Peak, Consistency, Form and Final, national beside international.

    Transposed deliberately. The question these pages exist to answer is how
    an archer's domestic standard compares with their international one, and
    read down a column that comparison is one eye movement. Laid out the other
    way it was two rows apart with three columns of unrelated figures between.

    The measures are the federation's own, read off the benchmark table for
    this exact category - which is what fixes the distance: 60 m for U-18
    recurve, 70 m for U-21 and senior recurve, 50 m for every compound
    section. Each is scored against *its own* anchors, because the score worth
    100 as a Peak (the mean of an archer's best few) is not the score worth 100
    as a Consistency (a trimmed mean across the whole record).

    The two archives are never pooled. Three world-cup rounds averaged with
    twenty domestic ones would hide exactly the gap a selector is looking for.
    """
    national, international = segment.national, segment.international

    def measure_row(label: str, attr: str) -> str:
        cells = []
        for block in (national, international):
            m = getattr(block, attr)
            if not block.has_data or m.points is None:
                cells.append('<td class="pt-n"><b>&mdash;</b><i></i></td>')
            else:
                cells.append(f'<td class="pt-n"><b>{m.points:.0f}</b>'
                             f'<i>{m.score:.1f}</i></td>')
        return f'<tr><th>{label}</th>{"".join(cells)}</tr>'

    def final_row() -> str:
        cells = []
        for block in (national, international):
            if not block.has_data or block.final_points is None:
                cells.append('<td class="pt-f"><span class="fbox fbox-none">'
                             '&mdash;</span></td>')
            else:
                cells.append(
                    f'<td class="pt-f"><span class="fbox" '
                    f'style="color:{band(block.final_points)};'
                    f'border-color:{band(block.final_points)};'
                    f'background:{band_tint(block.final_points)}">'
                    f'{block.final_points:.0f}</span></td>')
        return f'<tr class="pt-final"><th>Final</th>{"".join(cells)}</tr>'

    def count_row() -> str:
        cells = []
        for block in (national, international):
            if not block.has_data:
                cells.append('<td class="pt-r"><b>&mdash;</b><i>no round</i></td>')
            else:
                cells.append(
                    f'<td class="pt-r"><b>{block.competitions}</b>'
                    f'<i>{_plural(block.rounds, "round")}</i></td>')
        return f'<tr><th>Competitions</th>{"".join(cells)}</tr>'

    code = segment.category_code or "—"
    distance = f"{segment.distance_m} m" if segment.distance_m else "—"
    return f"""
      <div class="pts">
        <div class="pts-h">Points out of 100 &middot; {distance} table
          <span>({escape(code)})</span></div>
        <table>
          <thead><tr><th></th>
            <th class="pt-nat">National</th>
            <th class="pt-int">International</th></tr></thead>
          <tbody>
            {count_row()}
            {measure_row("Peak", "peak")}
            {measure_row("Consistency", "consistency")}
            {measure_row("Form", "form")}
            {final_row()}
          </tbody>
        </table>
      </div>"""


#: Chart and block scale by how many sections share the page, so that one
#: section fills an A4 as deliberately as three.
_TIERS = {
    1: {"chart": (470, 470)},
    2: {"chart": (452, 288)},
    3: {"chart": (452, 182)},
}


def segment_block(segment: Segment, sections: int = 3) -> str:
    tier = _TIERS.get(sections, _TIERS[3])
    p, t, s = segment.profile, segment.talent, segment.stats
    tone = _TONE.get(t.classification, INK)

    dev = p.development
    trend = ("—" if dev.slope_per_year is None
             else f"{dev.slope_per_year:+.0f}")
    aa = "—" if s.arrow_average is None else f"{s.arrow_average:.2f}"
    aa_note = s.arrow_source
    win = "—" if s.win_rate is None else f"{s.win_rate:.0f}%"
    win_note = (f"{s.wins}W–{s.losses}L of {s.matches}"
                if s.matches else "no bracket match")

    # Why this classification, in the classifier's own words. A label without
    # its reason is an assertion; with it, a coach can disagree on the facts.
    why = escape(t.reasons[0]) if t.reasons else ""

    return f"""
    <section class="seg">
      <div class="seg-head">
        <h3>{escape(segment.title)}</h3>
        <div class="seg-prov">{_plural(segment.rounds, "round")} ·
          {_plural(segment.competitions, "competition")} ·
          {escape(segment.span)}</div>
        <div class="seg-class" style="color:{tone}">{escape(t.classification)}</div>
      </div>
      <div class="seg-why">{why}</div>

      <div class="seg-body">
        <div class="seg-chart">
          {progression_chart(segment, *tier["chart"])}
          <div class="chartkey">
            <span><i class="d hist"></i>national</span>
            <span><i class="d intl"></i>international</span>
            <span><i class="d benchline"></i>world top 10%</span>
            <span><i class="d lvl"></i>level estimate</span>
          </div>
        </div>
        {points_table(segment)}
      </div>

      <div class="seg-foot">
        <div class="m"><b>{win}</b><span>Bracket wins<em>{escape(win_note)}</em></span></div>
        <div class="m"><b>{aa}</b><span>Arrow average<em>{escape(aa_note)}</em></span></div>
        <div class="m"><b>{escape(s.shoot_off_line)}</b><span>Shoot-offs<em>&nbsp;</em></span></div>
        <div class="m"><b>{trend}</b><span>Trend pts/yr<em>{f"over {dev.months:.0f} months" if dev.months else "too little history"}</em></span></div>
        <div class="m"><b>{_n(p.consistency.sd, 1)}</b><span>Round SD<em>lower is steadier</em></span></div>
        <div class="m"><b>{segment.competitions}</b><span>Competitions<em>{escape(segment.span)}</em></span></div>
      </div>
    </section>"""


def _page_header(dossier: Dossier, part: str) -> str:
    bows = " · ".join(dossier.bow_styles) or "—"
    intl = (f"{dossier.international_rounds} international"
            if dossier.international_rounds else "no international round")
    return f"""
    <header class="ph">
      <div class="ph-id">
        <h2>{escape(dossier.name)}</h2>
        <div class="ph-meta">{escape(dossier.aai_id)} · {escape(dossier.state)}
          · {escape(dossier.gender)}{f' · age {dossier.age}' if dossier.age else ''}
          · {escape(bows)}</div>
      </div>
      <div class="ph-prov">
        <span class="ph-part">{escape(part)}</span>
        <b>{dossier.total_competitions}</b>
        competition{"" if dossier.total_competitions == 1 else "s"} ·
        <b>{dossier.total_rounds}</b>
        round{"" if dossier.total_rounds == 1 else "s"} · {escape(intl)}
      </div>
    </header>"""


_METHOD_TEMPLATE = """
  <div class="method">
    <div class="method-h">How these numbers are made</div>
    <div class="method-cols">
      <div>
        <b>Peak, Consistency, Form</b> are the federation's three measures.
        Peak is the mean of the archer's best rounds ({PEAK_RULE}),
        Consistency the mean of {CONSISTENCY_RULE}, and Form the mean of the
        {FORM_RULE}. A measure the record is too short to support is left
        blank, not estimated.
      </div>
      <div>
        <b>Out of 100</b> comes from the benchmark table for this exact
        category, which is what fixes the distance &mdash; 60 m for U-18
        recurve, 70 m for U-21 and senior recurve, 50 m for compound. Each
        measure is scored against its own anchors, and <b>Final</b> is {FINAL_RULE}
        Final is coloured by band:
        <b style="color:{BAND_GOOD}">above 75</b>,
        <b style="color:{BAND_FAIR}">50 to 75</b>,
        <b style="color:{BAND_POOR}">below 50</b>.
      </div>
      <div>
        <b>The classification</b> is a rule, applied in order, not a judgement.
        Standard at or above the world <b>top 10%</b> reads INTERNATIONAL
        READY; above the 75th percentile, INTERNATIONAL PROSPECT; 80th
        percentile for age while improving, HIGH POTENTIAL. Too few rounds
        stops at WATCHLIST. The threshold is the top 10% and not the world
        median deliberately: against the median, 555 archers in this archive
        qualified as &ldquo;international ready&rdquo;, which is a broken
        test rather than a finding.
      </div>
      <div>
        <b>Standard</b> is not a best score. It is the level estimate: an
        archer's own mean pulled toward their category mean in proportion to
        how little evidence there is, so one good day cannot promote anyone.
        <b>Arrow average</b> is taken from every source that can supply one,
        and the page names them. Round robin always counts, because it records
        the arrows themselves. A <b>compound</b> bracket counts too: its match
        is a total out of 150 over fifteen arrows, so the average falls
        straight out. A <b>recurve</b> bracket cannot &mdash; it is scored in
        set points, and a 6&ndash;4 says nothing about arrow quality. Walkovers
        and byes are excluded from both the average and the win rate.
      </div>
    </div>
  </div>""".replace("{BAND_GOOD}", BAND_GOOD).replace(
    "{BAND_FAIR}", BAND_FAIR).replace("{BAND_POOR}", BAND_POOR)


def _final_rule() -> str:
    """How Final is blended, worded from the selected model's own weights."""
    weights = current_model().weights
    if len({round(w, 9) for w in weights.values()}) == 1:
        return "their equal-weight mean."
    ranked = sorted(weights.items(), key=lambda kv: -kv[1])
    parts = ", ".join(f"{name.capitalize()} {weight * 100:.0f}%" for name, weight in ranked)
    return (f"their weighted blend ({parts}). A blank measure is left out and "
            "the others reweighted to fill its share; it is never scored as zero.")


def _method() -> str:
    """The method box, its measure definitions read from the model in force."""
    return (_METHOD_TEMPLATE
            .replace("{PEAK_RULE}", rule_by_category("peak"))
            .replace("{CONSISTENCY_RULE}", consistency_rule_by_category())
            .replace("{FORM_RULE}", form_rule_by_category())
            .replace("{FINAL_RULE}", _final_rule()))


def dossier_pages(dossier: Dossier, brand: Brand) -> str:
    """Two pages: where the archer stands, then the record behind it."""
    if not dossier.has_data:                      # kept for completeness
        return f"""
  <article class="page">
    {_page_header(dossier, "No results")}
    <div class="nodata"><h3>No results on file</h3>
      <p>{escape(dossier.absent_reason)}</p></div>
    <footer class="pf">Vijayi Bharat · {escape(brand.byline)}</footer>
  </article>"""

    n = len(dossier.segments)
    standing = "".join(segment_block(s, n) for s in dossier.segments)

    # Page two: every round, national and international kept apart, per
    # section. The split is the point - pooling three world-cup rounds with
    # twenty domestic ones hides the gap a selector is looking for.
    record = []
    per_table = {1: 26, 2: 14}.get(n, 9)
    for s in dossier.segments:
        record.append(f"""
      <section class="rec">
        <div class="rec-h">{escape(s.title)}
          <span>{_plural(s.rounds, "round")} ·
          {_plural(s.competitions, "competition")}</span></div>
        <div class="rec-cols">
          {rounds_table(s, per_table, "national", "National")}
          {rounds_table(s, per_table, "international", "International")}
        </div>
      </section>""")

    return f"""
  <article class="page {'n' + str(n)}">
    {_page_header(dossier, "1 of 2 · Standing")}
    {standing}
    <footer class="pf">Vijayi Bharat · {escape(brand.byline)}</footer>
  </article>
  <article class="page rec-page">
    {_page_header(dossier, "2 of 2 · Record")}
    {"".join(record)}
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


def method_page(brand: Brand) -> str:
    """One explainer for the whole document, not one per athlete.

    It sits behind the cover because a reader meets a classification on the
    very first athlete page and should already know what produced it.
    """
    return f"""
  <article class="page">
    <header class="ph">
      <div class="ph-id"><h2>How to read these pages</h2>
        <div class="ph-meta">What each number is, where it comes from, and what
          it does not claim</div></div>
      <div class="ph-prov"><span class="ph-part">Method</span></div>
    </header>
    {_method()}
    <div class="method-tail">
      <p><b>Each athlete has two pages.</b> The first is where they stand: the
      qualification curve over time, the benchmark points, and the
      classification with the sentence that produced it. The second is the
      record behind it &mdash; every round, national and international listed
      separately, so any figure on the first page can be checked against the
      competitions that made it.</p>
      <p><b>Age sections are never merged.</b> An athlete who has shot Sub
      Junior, Junior and Senior appears three times on their first page. A Sub
      Junior recurve round is shot at 60 m and a Junior at 70 m; averaging them
      would describe neither, and each is scored against its own benchmark
      table.</p>
      <p><b>A missing number prints as an em dash, never a zero.</b> No
      evidence and no ability are different claims. Where an athlete has too
      few rounds to support an index, the page says so rather than offering a
      figure that would not survive one bad day.</p>
      <p><b>What this does not do is predict.</b> No archer in this archive has
      been followed from junior to Olympian, so there is no validated model of
      who becomes elite. Every figure here is a structured description of what
      has already happened: how good, how good for their age, how fast they are
      moving, and how far away the standard is.</p>
    </div>
    <footer class="pf">Vijayi Bharat · {escape(brand.byline)}</footer>
  </article>"""


def build_document(dossiers: list[Dossier], brand: Brand,
                   today: date | None = None,
                   skipped: list[Dossier] | None = None) -> str:
    today = today or date.today()
    pages = [cover_page(dossiers, brand, today, skipped),
             method_page(brand)]
    pages += [dossier_pages(d, brand) for d in dossiers]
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
  background: {PANEL}; padding: 2.6mm 3mm; margin-bottom: 2.4mm;
  page-break-inside: avoid;
}}
.seg-head {{ display: flex; align-items: baseline; gap: 3mm; }}
.seg-head h3 {{ font-size: 11pt; margin: 0; }}
.seg-prov {{ font-size: 7.6pt; color: {MUTED}; flex: 1; }}
.seg-class {{ font-size: 8pt; font-weight: 600; letter-spacing: .7px;
  text-transform: uppercase; }}
.seg-why {{ font-size: 7.4pt; color: {SECONDARY}; margin: .8mm 0 0;
  line-height: 1.4; }}

.seg-body {{ display: flex; gap: 5mm; align-items: stretch; margin-top: 2mm; }}
/* Proportional, not content-sized. Three sections each sizing their own
   table left three different column edges down one page. */
.seg-chart {{ flex: 1.5; min-width: 0; }}
.seg-chart svg {{ display: block; width: 100%; height: auto; }}
.chartkey {{ display: flex; gap: 2.8mm; font-size: 6.6pt; color: {MUTED};
  margin-top: .6mm; flex-wrap: wrap; }}
.chartkey .d {{ display: inline-block; width: 6px; height: 6px;
  border-radius: 50%; margin-right: 2px; }}
.chartkey .hist {{ background: {HISTORY}; }}
.chartkey .intl {{ background: {ACCENT}; }}
.chartkey .benchline {{ background: {BENCH}; border-radius: 0; height: 2px; width: 9px; }}
.chartkey .lvl {{ background: {ACCENT}; opacity: .45; border-radius: 0;
  height: 2px; width: 9px; }}

/* ---- benchmark points ---- */
.pts {{ flex: 1; min-width: 0; display: flex;
  flex-direction: column; justify-content: center; }}
.pts-h {{ font-size: 6.8pt; text-transform: uppercase; letter-spacing: .5px;
  color: {MUTED}; margin-bottom: 1.2mm; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }}
.pts-h span {{ text-transform: none; letter-spacing: 0; }}
.pts table {{ width: 100%; border-collapse: collapse; }}
.pts thead th {{ font-size: 6.6pt; text-transform: uppercase;
  letter-spacing: .4px; font-weight: 600; text-align: center;
  padding: 0 1.8mm 1mm; border-bottom: 1px solid {RULE}; white-space: nowrap; }}
.pts th.pt-nat {{ color: {HISTORY}; border-top: 2px solid {HISTORY}; }}
.pts th.pt-int {{ color: {ACCENT}; border-top: 2px solid {ACCENT}; }}
.pts tbody th {{ text-align: left; font-size: 7.6pt; color: {SECONDARY};
  font-weight: 400; padding: 1.1mm 2.5mm 1.1mm 0;
  border-bottom: 1px solid #f1ece0; white-space: nowrap; }}
.pts td {{ text-align: center; padding: 1.1mm 1.8mm;
  border-bottom: 1px solid #f1ece0; }}
.pts td.pt-n b, .pts td.pt-r b {{
  display: block; font-size: 11.5pt; line-height: 1.05; }}
.pts td.pt-n i, .pts td.pt-r i {{
  display: block; font-style: normal; font-size: 6.4pt; color: {MUTED};
  line-height: 1.3; }}
.pts td.pt-r b {{ font-size: 10pt; color: {SECONDARY}; }}

/* Final is boxed: it is the one figure a reader should find without reading
   the row, and a bare number kept reading as a stray. Colour is the whole
   signal - above 75, 50 to 75, below 50. */
.pts tr.pt-final th {{ font-weight: 600; color: {INK}; font-size: 8.2pt; }}
.pts tr.pt-final td {{ border-bottom: none; padding-top: 1.8mm; }}
.fbox {{ display: inline-block; min-width: 10mm; padding: 1.1mm 1.6mm;
  border: 1.3px solid; border-radius: 2.5px; font-size: 13pt;
  font-weight: 700; line-height: 1; text-align: center;
  letter-spacing: -.3px; }}
.fbox-none {{ color: {MUTED}; border-color: {RULE}; background: transparent;
  font-weight: 400; }}

/* Three sections to a page cannot afford a two-line cell. The raw score
   moves alongside its points rather than beneath, which halves the row
   height and costs nothing - both numbers are still there. */
.n3 .pts td.pt-n i, .n3 .pts td.pt-r i {{
  display: inline; margin-left: 1.2mm; }}
.n3 .pts td.pt-n b, .n3 .pts td.pt-r b {{
  display: inline; font-size: 10.5pt; }}
.n3 .pts td {{ padding: .7mm 1.4mm; }}
.n3 .pts tbody th {{ padding: .7mm 2mm .7mm 0; font-size: 7.2pt; }}
.n3 .fbox {{ font-size: 11pt; padding: .8mm 1.3mm; min-width: 8.5mm; }}
.n3 .pts tr.pt-final td {{ padding-top: 1.1mm; }}

.seg-foot {{ display: flex; gap: 4mm; margin-top: 2mm;
  border-top: 1px solid {RULE}; padding-top: 1.6mm; }}
.seg-foot .m {{ flex: 1; min-width: 0; }}
.seg-foot b {{ font-size: 11pt; display: block; line-height: 1.1; }}
.seg-foot span {{ font-size: 6.4pt; color: {MUTED}; text-transform: uppercase;
  letter-spacing: .35px; display: block; }}
.seg-foot em {{ display: block; font-style: normal; text-transform: none;
  letter-spacing: 0; font-size: 6.4pt; }}

/* One section gets room to breathe; three stay compact. */
.n1 .seg {{ padding: 5mm; margin-bottom: 4mm; }}
.n1 .seg-head h3 {{ font-size: 15pt; }}
.n1 .seg-prov, .n1 .seg-why {{ font-size: 9pt; }}
.n1 .seg-class {{ font-size: 10pt; }}
.n1 .seg-body {{ gap: 6mm; margin-top: 4mm; }}
.n1 .pts td.pt-n b {{ font-size: 15pt; }}
.n1 .pts tbody th {{ font-size: 9.5pt; padding: 2.2mm 3mm 2.2mm 0; }}
.n1 .fbox {{ font-size: 19pt; min-width: 14mm; padding: 2mm 2.4mm; }}
.n1 .seg-foot {{ margin-top: 5mm; padding-top: 3mm; }}
.n1 .seg-foot b {{ font-size: 15pt; }}
.n1 .seg-foot span, .n1 .seg-foot em {{ font-size: 7.8pt; }}
.n1 .chartkey {{ font-size: 7.8pt; gap: 4mm; }}

.n2 .seg {{ padding: 3.6mm 4mm; margin-bottom: 3.2mm; }}
.n2 .seg-head h3 {{ font-size: 12.5pt; }}
.n2 .seg-prov, .n2 .seg-why {{ font-size: 8.2pt; }}
.n2 .seg-body {{ gap: 4.4mm; margin-top: 3mm; }}
.n2 .pts td.pt-n b {{ font-size: 13pt; }}
.n2 .pts tbody th {{ font-size: 8.4pt; }}
.n2 .fbox {{ font-size: 15.5pt; min-width: 12mm; padding: 1.5mm 2mm; }}
.n2 .seg-foot {{ margin-top: 3mm; padding-top: 2.2mm; }}
.n2 .seg-foot b {{ font-size: 12.5pt; }}
.n2 .seg-foot span, .n2 .seg-foot em {{ font-size: 7pt; }}
.n2 .chartkey {{ font-size: 7.2pt; }}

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
.n1 .cmp-l {{ width: 32mm; }}
.n1 .cmp-bar {{ height: 6px; }}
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

/* ---- page two: the record ---- */
.ph-part {{ display: block; font-size: 6.6pt; text-transform: uppercase;
  letter-spacing: 1px; color: {MUTED}; margin-bottom: .6mm; }}
.rec {{ margin-bottom: 3mm; page-break-inside: avoid; }}
.rec-h {{ font-size: 10pt; font-weight: 600; border-bottom: 2px solid {GOLD};
  padding-bottom: 1mm; margin-bottom: 1.8mm; }}
.rec-h span {{ font-weight: 400; font-size: 7.4pt; color: {MUTED};
  margin-left: 2mm; }}
.rec-cols {{ display: flex; gap: 4mm; align-items: flex-start; }}
.rec-cols > div {{ flex: 1; min-width: 0; }}
.tbl-none {{ font-size: 7.4pt; color: {MUTED}; padding: 1.5mm 0; }}
.tbl-h span {{ text-transform: none; letter-spacing: 0; color: {MUTED};
  font-weight: 400; }}

.method {{ border: 1px solid {RULE}; background: {GOLD_SOFT};
  padding: 3mm; margin-top: 3mm; page-break-inside: avoid; }}
.method-h {{ font-size: 7.4pt; text-transform: uppercase; letter-spacing: .9px;
  color: {SECONDARY}; font-weight: 600; margin-bottom: 1.8mm; }}
.method-cols {{ display: grid; grid-template-columns: 1fr 1fr;
  gap: 2mm 5mm; font-size: 7.2pt; line-height: 1.5; color: {SECONDARY}; }}
.method-cols b {{ color: {INK}; }}

.method-tail {{ margin-top: 4mm; font-size: 8.6pt; line-height: 1.65;
  color: {SECONDARY}; }}
.method-tail p {{ margin: 0 0 3mm; }}
.method-tail b {{ color: {INK}; }}

.pf {{ position: absolute; bottom: -6mm; left: 0; right: 0;
  font-size: 6.8pt; color: {MUTED}; text-align: center;
  border-top: 1px solid {RULE}; padding-top: 1mm; }}
"""

_SHELL = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Vijayi Bharat — Squad Performance Dossiers</title>
<style>{css}</style></head><body>{body}</body></html>"""
