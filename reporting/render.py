"""Assembling the report as one self-contained HTML document.

The document is written for print, not for a screen: A4 pages, explicit page
breaks between sections, table headers that repeat across a page break, and a
running footer. Every figure is inline SVG and every style is in one ``<style>``
block, so the file has no external references at all - which is what lets
headless Chrome render it offline and print it deterministically.

Two composition rules run through it.

*Level is always visible.* An archer can enter more than one age section of one
tournament and shoot different scores in each, so every score in this document is
labelled with the section it was shot in. A number that does not say which
section it belongs to is ambiguous, and this report is used to compare athletes.

*Nothing is available only as a colour.* Every chart is backed by a table
carrying the same numbers, status is always icon plus word plus value, and
figures carry direct labels. A report that is handed around, printed and
photocopied cannot rely on hue.
"""

from __future__ import annotations

from datetime import date, datetime
from html import escape
from typing import Iterable, Sequence

from reporting import charts, rules
from reporting.branding import Brand
from reporting.competition_extras import (
    CompetitionExtras, EXTRAS_CSS, extras_count, extras_sections,
    single_distance_section,
)
from reporting.extraction import CompetitionDocument
from reporting.insights import Insight, Recommendation, Tone, insights_for
from reporting.metrics import Comparison, EntryAnalysis
from reporting.summary import SquadSummary
from reporting.squad import SquadMatch

__all__ = [
    "render_report",
    "render_athlete_report",
    "REPORT_TITLE",
    "VARIANT_QUALIFICATION",
    "VARIANT_DETAILED",
    "VARIANTS",
]

REPORT_TITLE = "VBF Squad Performance Report"

#: The standalone qualification briefing, complete on its own.
VARIANT_QUALIFICATION = "qualification"
#: Every entry with its own charts and full evidence chain.
VARIANT_DETAILED = "detailed"

#: A short "overview" edition was dropped: it reproduced the qualification
#: report's first three pages exactly, so it gave a reader a second document to
#: reconcile and nothing further to read.
VARIANTS = (VARIANT_QUALIFICATION, VARIANT_DETAILED)

#: Cover subtitle per variant, so editions are told apart without opening them.
_VARIANT_SUBTITLE = {
    # Named "Overall" rather than "Qualification": the report carries the
    # brackets, the final placings and the conditions as well, and calling
    # it by one of its sections undersold the other three.
    VARIANT_QUALIFICATION: "Overall report",
    VARIANT_DETAILED: "Full analytical report",
}

#: Status presentation. Icon and word carry the meaning; colour only reinforces
#: it, so the report survives greyscale printing and colour-vision deficiency.
_TONE = {
    Tone.POSITIVE: ("&#9650;", "positive", charts.PALETTE.GOOD),
    Tone.NEGATIVE: ("&#9660;", "negative", charts.PALETTE.CRITICAL),
    Tone.WATCH: ("&#9679;", "watch", charts.PALETTE.WARNING),
    Tone.NEUTRAL: ("&#9679;", "neutral", charts.PALETTE.MUTED),
}

#: Above this many athletes in a recommendation group, the per-athlete number is
#: dropped and only the names are listed. See ``_closing_page``.
_RECOMMENDATION_DETAIL_LIMIT = 6

#: Longest supporting sentence carried on a compact athlete card. The full
#: evidence chain is in that archer's own report.
_CARD_EVIDENCE_LIMIT = 88

#: Two bands and an unknown. There is no "in line": an entry is above its
#: reference or below it, which is the rule the counts, the cells, the athlete
#: badges and the squad scatter all read from here.
_DIRECTION = {
    "up": ("&#9650;", "up"),
    "down": ("&#9660;", "down"),
    "unknown": ("&ndash;", "none"),
}


def _delta(value: float | None, places: int = 1,
           direction: str | None = None) -> str:
    """A signed difference, arrowed by the same rule that counts it.

    The arrow is the comparison's own ``direction`` wherever the caller has one,
    so a cell can never claim an improvement the tile above it does not count.
    That is not hypothetical: the two once disagreed on five of six entries,
    because the arrow followed the sign and the count followed a threshold.

    Shown to one decimal, because these differences are means and a whole number
    hides which side of zero a small one is on.
    """
    if value is None:
        return '<span class="none">&ndash;</span>'
    if direction is None:
        direction = "up" if value >= 0 else "down"
    icon, css = _DIRECTION.get(direction, _DIRECTION["unknown"])
    return f'<span class="{css}">{icon} {value:+.{places}f}</span>'


def _cell_delta(comparison: "Comparison | None") -> str:
    """One comparison as a table cell: its difference, arrowed by its direction."""
    if comparison is None or not comparison.available:
        return _delta(None)
    return _delta(comparison.difference, direction=comparison.direction)


def _e(value: object) -> str:
    return escape(str(value if value is not None else ""))


def _mark(brand: Brand, competition: str) -> str:
    """The running identity strip that opens every section."""
    logo = (
        f'<img src="{brand.logo_uri}" alt=""/>' if brand.has_logo else "<span></span>"
    )
    return (
        f'<div class="section-mark">{logo}'
        f'<div class="org">{_e(brand.name)}<br/>{_e(competition)}</div></div>'
    )


def _num(value: float | None, places: int = 0, dash: str = "&ndash;") -> str:
    return dash if value is None else f"{value:.{places}f}"


def _shorten(text: str, limit: int) -> str:
    """Trim on a word boundary, so a tile caption never breaks the layout."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,-") + "…"


def _signed(value: float | None, places: int = 0, dash: str = "&ndash;") -> str:
    return dash if value is None else f"{value:+.{places}f}"


# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------

CSS = """
@page { size: A4; margin: 15mm 13mm 16mm 13mm; }
@page :first { margin: 0; }

/* The organisation's own palette, taken from the VBF athlete management system
   and the logo artwork: gold as the dominant chrome, coral as the accent.
   Gold bands always carry dark ink, never white - ink on gold measures 6.2:1
   while white on gold is 2.1:1, which is why their interface does the same. */
:root {
  --ink: #2f2c26; --secondary: #5b564c; --muted: #8d8677;
  --rule: #e8e3d6; --axis: #c9c1ad;
  --gold: #c9b26c; --gold-dark: #b09751; --gold-soft: #f4efe1;
  --accent: #ee5e3b; --accent-dark: #cf4726; --accent-soft: #fdeee9;
  --good: #0ca30c; --warn: #fab219; --bad: #d03b3b;
  --current: #ee5e3b; --history: #2a78d6; --bench: #1baf7a;
  --surface: #ffffff; --panel: #faf7ef;
}

* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body {
  font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
  font-size: 9.4pt; line-height: 1.45; color: var(--ink);
  margin: 0; padding: 0; background: var(--surface);
}

/* ---------- cover ---------- */
.cover {
  height: 297mm; padding: 26mm 22mm 18mm; page-break-after: always;
  display: flex; flex-direction: column; justify-content: space-between;
  background: linear-gradient(158deg, #d8c584 0%, var(--gold) 46%, #b7a05c 100%);
  color: var(--ink);
  border-top: 6mm solid var(--accent);
}
.cover-brand { display: flex; align-items: center; gap: 6mm; }
.cover-logo {
  width: 30mm; height: 30mm; border-radius: 50%; background: #fff;
  padding: 1.6mm; object-fit: contain; flex: none;
  box-shadow: 0 2px 10px rgba(47,44,38,.22);
}
.cover .eyebrow {
  font-size: 13pt; letter-spacing: 2.6px; text-transform: uppercase;
  font-weight: 600; line-height: 1.3; color: var(--ink);
}
.cover .eyebrow-sub {
  font-size: 9.5pt; letter-spacing: 2.2px; text-transform: uppercase;
  font-weight: 600; margin-top: 1mm; color: var(--accent-dark);
}
.cover h1 {
  font-size: 34pt; line-height: 1.1; margin: 12mm 0 4mm; font-weight: 600;
  letter-spacing: -.6px;
}
.cover .rule { width: 42mm; height: 1.6mm; background: var(--accent); margin-bottom: 5mm; }
.cover .competition { font-size: 15pt; font-weight: 600; margin-bottom: 3mm; }
.cover .meta { font-size: 10.5pt; line-height: 1.7; color: #4a4438; }
/* A five-column grid rather than flex-wrap: wrapping stranded a single figure
   on its own row, which read as an afterthought instead of as part of the set. */
.cover-figures {
  display: grid; grid-template-columns: repeat(5, 1fr); gap: 3.5mm;
  margin-top: 12mm;
}
.cover-figure {
  background: rgba(255,255,255,.62); border: 1px solid rgba(255,255,255,.85);
  border-top: 2.5px solid var(--accent);
  border-radius: 4px; padding: 4mm 3.5mm; min-width: 0;
}
.cover-figure .value {
  font-size: 21pt; font-weight: 600; line-height: 1.1; color: var(--ink);
  letter-spacing: -.5px;
}
.cover-figure .label {
  font-size: 8pt; color: #5b5342; text-transform: uppercase; letter-spacing: .7px;
  margin-top: .6mm;
}
.cover .foot {
  font-size: 8.6pt; color: #4a4438;
  border-top: 1px solid rgba(47,44,38,.28); padding-top: 4mm;
}
.cover .byline { margin-bottom: 4mm; }
.cover .byline-label {
  font-size: 7.6pt; letter-spacing: 1.6px; text-transform: uppercase;
  color: var(--accent-dark); font-weight: 600;
}
.cover .byline-name {
  font-size: 13pt; font-weight: 600; letter-spacing: .2px; margin-top: .8mm;
  color: var(--ink);
}
.cover .byline-role { font-size: 9pt; color: #5b5342; }

/* ---------- structure ---------- */
section { page-break-before: always; }
section.continues { page-break-before: auto; }
/* Section bands in the organisation's gold with dark ink, exactly as their
   "Athlete Details" / "Performance Targets" headers do it. */
h2 {
  font-size: 13.5pt; color: var(--ink); font-weight: 600; margin: 0 0 3.5mm;
  padding: 2mm 3mm; background: var(--gold); border-radius: 3px;
  border-left: 3.5px solid var(--accent);
  letter-spacing: -.1px; page-break-after: avoid;
}
h3 {
  font-size: 10.6pt; font-weight: 600; margin: 5mm 0 1.8mm; color: var(--ink);
  padding-bottom: 1.2mm; border-bottom: 1.4px solid var(--gold);
  letter-spacing: -.1px; page-break-after: avoid;
}
h4 {
  font-size: 8.8pt; font-weight: 600; margin: 3.5mm 0 1.2mm; color: var(--secondary);
  text-transform: uppercase; letter-spacing: .7px; page-break-after: avoid;
}
p { margin: 0 0 2.4mm; }
.lead { font-size: 10.2pt; line-height: 1.55; }
.note { font-size: 8.5pt; color: var(--muted); line-height: 1.45; }

/* A source filename is one unbreakable token and these run past 150
   characters. Left alone, the longest one in the audit trail is wider than the
   printable area, and the browser's answer to that is to scale the *whole
   document* down until it fits - a 150-character filename on the last page was
   shrinking every page of the report to about two thirds, cover included.
   Breaking mid-token costs nothing on a path nobody reads aloud. */
code { overflow-wrap: anywhere; word-break: break-all; }

/* ---------- tables ---------- */
table { border-collapse: collapse; width: 100%; margin: 2mm 0 3mm; font-size: 8.5pt; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
/* Gold header row with dark ink, matching their tables. Ink on gold measures
   6.2:1; white on gold would be 2.1:1 and fail outright. */
th {
  background: var(--gold); color: var(--ink); font-weight: 600; text-align: left;
  padding: 1.8mm 2.2mm; border: 0; vertical-align: bottom; font-size: 8pt;
  letter-spacing: .2px;
}
th:first-child { border-top-left-radius: 2.5px; }
th:last-child { border-top-right-radius: 2.5px; }
/* Horizontal rules only: vertical lines box every figure in and make a wide
   table read as a grid of cells rather than as rows of related numbers. */
td {
  padding: 1.5mm 2.2mm; border: 0; border-bottom: 1px solid var(--rule);
  vertical-align: top;
}
tbody tr:nth-child(even) td { background: var(--gold-soft); }
tbody tr:last-child td { border-bottom: 1px solid var(--gold-dark); }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
td.strong { font-weight: 600; }

/* ---------- figures & tiles ---------- */
/* A grid, not flex-wrap: six equal tiles on one band. Wrapping left a single
   orphan tile on a second row, which read as an afterthought rather than as part
   of the set. */
.tiles {
  display: grid; grid-template-columns: repeat(6, 1fr); gap: 2.2mm;
  margin: 3mm 0 3.5mm;
}
.tiles.six-plus { grid-template-columns: repeat(3, 1fr); }
.tile {
  background: var(--panel); min-width: 0;
  border: 1px solid var(--rule); border-top: 2.5px solid var(--accent);
  border-radius: 2.5px; padding: 2.2mm 2.6mm;
}
.tile .value { color: var(--ink); }
.tile .label {
  font-size: 7.1pt; color: var(--muted); text-transform: uppercase;
  letter-spacing: .6px; margin-bottom: .4mm;
}
.tile .value { font-size: 16pt; font-weight: 600; line-height: 1.1; letter-spacing: -.4px; }
.tile .sub { font-size: 7.4pt; color: var(--secondary); line-height: 1.25; margin-top: .5mm; }

/* ---------- chart key ---------- */
.chartkey {
  display: flex; flex-wrap: wrap; gap: 1.5mm 5mm; align-items: center;
  font-size: 7.4pt; color: var(--secondary); margin: 0 0 2mm;
  padding: 1.6mm 2.4mm; background: var(--panel);
  border: 1px solid var(--rule); border-radius: 2.5px;
}
.chartkey .k { display: inline-flex; align-items: center; gap: 1.4mm; }
.chartkey svg { display: block; }
.chartkey .sw {
  width: 3mm; height: 3mm; border-radius: 1px; display: inline-block;
  border: 1px solid var(--rule);
}
.chartkey .sw.pb { background: #f7fdf7; border-left: 2px solid var(--good); }
.chartkey .sw.dn { background: #fff; border-left: 2px solid var(--bad); }

figure { margin: 2mm 0 4mm; page-break-inside: avoid; }
figcaption { font-size: 8.4pt; color: var(--muted); margin-top: 1mm; }
svg.chart { display: block; width: 100%; height: auto; }

/* ---------- athlete ---------- */
.athlete { page-break-before: always; }
.athlete-head {
  display: flex; justify-content: space-between; align-items: flex-start;
  border-bottom: 2px solid var(--gold); padding-bottom: 2mm; margin-bottom: 3mm;
}
.athlete-head .name { font-size: 16pt; font-weight: 600; color: var(--ink); line-height: 1.15; }
.athlete-head .sub { font-size: 8.8pt; color: var(--secondary); }
.athlete-head .score { text-align: right; }
.athlete-head .score .value { font-size: 25pt; font-weight: 600; line-height: 1; }
.athlete-head .score .label { font-size: 8pt; color: var(--muted); text-transform: uppercase; letter-spacing: .6px; }

.entry-block { page-break-inside: auto; }
.entry-title {
  background: var(--gold-soft); border-left: 3px solid var(--accent);
  padding: 1.8mm 3mm; font-weight: 600; font-size: 9.6pt; margin: 4mm 0 2mm;
  page-break-after: avoid;
}

/* ---------- status ---------- */
.badge {
  display: inline-block; padding: .7mm 2.2mm; border-radius: 3px;
  font-size: 8pt; font-weight: 600; border: 1px solid;
}
.badge.positive { color: #06600a; border-color: #9dd79d; background: #eefaee; }
.badge.negative { color: #8c1f1f; border-color: #e8adad; background: #fdf0f0; }
.badge.watch    { color: #77520a; border-color: #f0d59a; background: #fdf7e8; }
.badge.neutral  { color: #4a4a48; border-color: #d9d8d2; background: #f5f5f3; }

.insight {
  border-left: 3px solid var(--rule); padding: 1.6mm 0 1.6mm 3mm;
  margin-bottom: 2.4mm; page-break-inside: avoid;
}
.insight.positive { border-left-color: var(--good); }
.insight.negative { border-left-color: var(--bad); }
.insight.watch    { border-left-color: var(--warn); }
.insight.neutral  { border-left-color: var(--muted); }
.insight .observation { font-weight: 600; font-size: 9.2pt; }
.insight .evidence { font-size: 8.5pt; color: var(--secondary); }
.insight .reason { font-size: 8.2pt; color: var(--muted); font-style: italic; }

.rec { page-break-inside: avoid; margin-bottom: 4mm; }
.rec h4 { margin-top: 0; }
.rec .rationale { font-size: 8.4pt; color: var(--muted); margin-bottom: 1.4mm; }

.callout {
  background: #fdf7e8; border: 1px solid #f0d59a; border-left: 3px solid var(--warn);
  padding: 2.4mm 3mm; margin: 3mm 0; font-size: 8.6pt;
}
.callout.info { background: var(--gold-soft); border-color: var(--gold); border-left-color: var(--accent); }

/* Running identity: a small mark beside every section heading, so a page
   photocopied out of the report still says where it came from. */
.section-mark {
  display: flex; align-items: center; justify-content: space-between;
  gap: 3mm; margin-bottom: 2mm;
}
.section-mark img { width: 9mm; height: 9mm; border-radius: 50%; flex: none; }
.section-mark .org {
  font-size: 7.6pt; color: var(--muted); text-transform: uppercase;
  letter-spacing: 1.1px; text-align: right; line-height: 1.35;
}

/* ---------- compact athlete cards (the 5-page report) ---------- */
.cards { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1.8mm; }
.card {
  border: 1px solid var(--rule); border-left: 2.5px solid var(--gold-dark);
  border-radius: 3px; padding: 1.4mm 1.7mm; page-break-inside: avoid;
  background: #fff;
}
.card.pb { border-left-color: var(--good); background: #f4fbf4; }
.card.down { border-left-color: var(--bad); }
.card .who { display: flex; justify-content: space-between; align-items: baseline; gap: 1.5mm; }
.card .nm { font-weight: 600; font-size: 7.6pt; line-height: 1.12; }
.card .sc { font-size: 13pt; font-weight: 600; line-height: 1; font-variant-numeric: tabular-nums; }
.card .rating-box { text-align: right; flex: none; }
.card .rating-box .rt {
  font-size: 12.5pt; font-weight: 600; line-height: 1; color: var(--accent-dark);
}
.card .rating-box .rl {
  font-size: 5.7pt; color: var(--muted); text-transform: uppercase; letter-spacing: .3px;
}
.card .ev { font-size: 6.1pt; color: var(--muted); text-transform: uppercase; letter-spacing: .3px; }
.card .spark { display: block; width: 100%; height: auto; margin: .6mm 0; }
.card .kv {
  display: grid; grid-template-columns: repeat(2, 1fr); gap: 0 1.2mm;
  font-size: 6.3pt; color: var(--secondary);
}
.card .kv b { font-weight: 600; color: var(--ink); font-variant-numeric: tabular-nums; }
.card .say { font-size: 6.2pt; line-height: 1.25; margin-top: .7mm; color: var(--secondary); }
.card .say strong { color: var(--ink); }

/* ---------- single-archer report masthead ---------- */
.banner {
  display: flex; align-items: center; gap: 4mm; color: var(--ink);
  background: linear-gradient(135deg, #d5c07e 0%, var(--gold) 100%);
  padding: 4mm 5mm; border-radius: 4px; margin-bottom: 4mm;
  border-left: 3.5mm solid var(--accent);
}
.banner-logo {
  width: 18mm; height: 18mm; border-radius: 50%; background: #fff;
  padding: 1mm; object-fit: contain; flex: none;
  box-shadow: 0 1px 5px rgba(47,44,38,.2);
}
.banner-id { flex: 1 1 auto; }
.banner-id .org {
  font-size: 7.4pt; letter-spacing: 1.4px; text-transform: uppercase;
  color: var(--accent-dark); font-weight: 600;
}
.banner-id .nm {
  font-size: 19pt; font-weight: 600; line-height: 1.1; margin: .6mm 0;
  letter-spacing: -.3px;
}
.banner-id .sub { font-size: 8.2pt; color: #4a4438; }
.banner-id .comp { font-size: 8pt; color: #5b5342; margin-top: 1mm; }
.banner-id .byline {
  font-size: 7.4pt; color: #5b5342; margin-top: 1.4mm; letter-spacing: .3px;
  padding-top: 1.2mm; border-top: 1px solid rgba(47,44,38,.24);
  display: inline-block;
}
.banner-rating { text-align: right; flex: none; }
.banner-rating .rt {
  font-size: 30pt; font-weight: 600; line-height: 1; color: var(--accent-dark);
  letter-spacing: -1px;
}
.banner-rating .rl {
  font-size: 8pt; text-transform: uppercase; letter-spacing: 1.1px;
  font-weight: 600; color: var(--ink);
}
.banner-rating .rs { font-size: 7pt; color: #5b5342; }

/* ---------- compact method block ---------- */
.method { columns: 3; column-gap: 4.5mm; font-size: 6.7pt; color: var(--secondary); }
.method p { margin: 0 0 1.4mm; break-inside: avoid; line-height: 1.4; }
.method strong { color: var(--ink); }

.rec-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 2mm 4mm; }
.reclist { font-size: 6.7pt; line-height: 1.35; color: var(--muted); }
.reclist strong { color: var(--ink); font-weight: 600; }
.rec h4 { margin-bottom: .5mm; font-size: 8.4pt; }
.rec .rationale { font-size: 6.7pt; margin-bottom: .8mm; line-height: 1.3; }

/* Denser variants used by the executive reports, where a section must not spill
   onto a second page for the sake of two rows. */
table.compact { font-size: 6.9pt; }
table.compact th { padding: 1.2mm 1.4mm; font-size: 6.7pt; }
table.compact td { padding: .85mm 1.4mm; }
ul.tight { margin: 0 0 2mm; padding-left: 4.5mm; }
ul.tight li { margin-bottom: .7mm; }
.factline { font-size: 9.6pt; color: var(--secondary); margin-bottom: 2mm; }
.factline strong { color: var(--ink); }

.toc { font-size: 9.4pt; }
.toc li { margin-bottom: 1.2mm; }
.up { color: var(--good); font-weight: 600; }
.down { color: var(--bad); font-weight: 600; }
.level { color: var(--muted); font-weight: 600; }
.none { color: var(--muted); }
"""


# ---------------------------------------------------------------------------
# Cover and front matter
# ---------------------------------------------------------------------------


def _cover(
    summary: SquadSummary,
    brand: Brand,
    generated: datetime,
    variant: str = VARIANT_QUALIFICATION,
) -> str:
    day = (
        f"{summary.competition_date:%d %B %Y}" if summary.competition_date else "date not read"
    )
    # Every figure here is comparable across bow styles, genders and age levels.
    # A squad-wide highest or average *score* is not - compound rounds score
    # structurally higher than recurve - so neither appears; the per-category
    # table inside the report carries those.
    figures = [
        (str(summary.athletes), "athletes"),
        (str(summary.entries), "entries shot"),
        (_num(summary.mean_rating, 1), "mean rating"),
        (f"{summary.at_elite_standard}/{summary.rated_entries}", "at world top-32"),
        (str(summary.personal_bests), "2-yr bests beaten"),
    ]
    tiles = "".join(
        f'<div class="cover-figure"><div class="value">{_e(value)}</div>'
        f'<div class="label">{_e(label)}</div></div>'
        for value, label in figures
    )
    logo = (
        f'<img class="cover-logo" src="{brand.logo_uri}" alt="{_e(brand.name)} logo"/>'
        if brand.has_logo
        else ""
    )
    return f"""
<div class="cover">
  <div>
    <div class="cover-brand">
      {logo}
      <div>
        <div class="eyebrow">{_e(brand.long_name)}</div>
        <div class="eyebrow-sub">{_e(_VARIANT_SUBTITLE.get(variant, "Squad performance analysis"))}</div>
      </div>
    </div>
    <h1>{_e(REPORT_TITLE)}</h1>
    <div class="rule"></div>
    <div class="competition">{_e(summary.competition_name)}</div>
    <div class="meta">
      {_e(day)}<br/>
      {_e(summary.venue or "venue not recorded")}
    </div>
    <div class="cover-figures">{tiles}</div>
  </div>
  <div class="foot">
    <div class="byline">
      <div class="byline-label">Analysed and prepared by</div>
      <div class="byline-name">{_e(brand.analyst_name)}</div>
      <div class="byline-role">{_e(brand.analyst_role)}</div>
    </div>
    Generated {generated:%d %B %Y at %H:%M} &middot; Archery Result Analysis,
    competition report generator v1.0<br/>
    Prepared for coaching staff, the High Performance Director and management.
    Every figure is derived from the project's national and international
    qualification datasets and the Phase 1 world benchmarks.
  </div>
</div>
"""


def _executive_summary(
    summary: SquadSummary,
    entries: Sequence[EntryAnalysis],
    recommendations: Sequence[Recommendation],
    brand: Brand,
) -> str:
    day = f"{summary.competition_date:%d %B %Y}" if summary.competition_date else "an unread date"

    if summary.entries == 0:
        headline = "No VBF athletes were identified in this competition."
    else:
        # The first clause present names the baseline; the second says "it".
        # The improved clause is not always there - a squad where nobody gained
        # opened on "1 fell below it", with nothing for "it" to refer to.
        movement = []
        for count, verb in ((summary.improved, "improved on"),
                            (summary.declined, "fell below")):
            if not count:
                continue
            baseline = "it" if movement else "their one-year average"
            movement.append(f"{count} {verb} {baseline}")
        # Named separately when they differ. Saying "10 athletes" and then
        # rating six of them, with no word about the other four, reads as an
        # arithmetic error rather than as two different measurements.
        uncomparable_note = ""
        if summary.uncomparable:
            n = len(summary.uncomparable)
            uncomparable_note = (
                f"{n} of them shot a round with no comparable total - a single "
                f"distance rather than the standard two - so the ratings below "
                f"are computed from the other {summary.rated_entries}; their "
                f"scores and results are reported in full further down. "
            )
        headline = (
            f"{summary.athletes} VBF athletes shot {summary.entries} qualification "
            f"round(s) at {summary.competition_name} on {day}. "
            + uncomparable_note
            + ("; ".join(movement) + ". " if movement else "")
            + (
                f"{summary.personal_bests} archer(s) beat their best score of the last two years. "
                if summary.personal_bests
                else ""
            )
            # No squad-wide highest or average score here: a compound 720 round
            # scores structurally higher than a recurve one, so both figures would
            # only ever report which compound archer shot best. The mean rating is
            # comparable across categories because each of its components is
            # normalised against the archer's own; per-category scores are in the
            # table below.
            + (
                f"The squad's mean performance rating was {summary.mean_rating:.1f} "
                f"out of 100, the best being {summary.best_rating:.1f} from "
                f"{summary.best_rating_athlete}."
                if summary.mean_rating is not None and summary.best_rating is not None
                else ""
            )
        )

    attention = next(
        (r for r in recommendations if r.heading == "Requires attention"), None
    )
    improving = next(
        (r for r in recommendations if r.heading == "Sustained improvement"), None
    )

    points: list[str] = []
    if summary.multi_entry_athletes > 0:
        points.append(
            f"{summary.multi_entry_athletes} entry/entries came from athletes who "
            "shot more than one age section. Each section is reported separately, "
            "because they are different rounds with different fields."
        )
    if summary.at_elite_standard:
        points.append(
            f"<strong>{summary.at_elite_standard} of {summary.rated_entries}</strong> rated entries met or "
            "exceeded the world top-32 qualification standard for their category."
        )
    if summary.best_rank:
        points.append(
            f"Best finishing position <strong>{summary.best_rank}</strong> "
            f"({_e(summary.best_rank_athlete)})."
        )
    if improving:
        points.append(
            f"<strong>{len(improving.athletes)}</strong> entries show a sustained upward "
            "trajectory across their whole record, not one good day."
        )
    if attention:
        points.append(
            f"<strong>{len(attention.athletes)}</strong> entries require attention: "
            "materially below the athlete's own standard, or a fitted decline."
        )
    if summary.multi_entry_athletes > 0:
        points.append(
            f"<strong>{summary.multi_entry_athletes}</strong> entries came from archers who "
            "shot more than one age section; each section is reported separately."
        )
    if summary.absent or summary.ambiguous:
        points.append(
            f"<strong>{summary.absent}</strong> squad member(s) did not appear"
            + (
                f"; <strong>{summary.ambiguous}</strong> could not be identified "
                "unambiguously and were excluded rather than guessed at"
                if summary.ambiguous
                else ""
            )
            + "."
        )

    # First, and named. Four of Bokaro's ten shot a single distance, and a
    # reader who does not know that reads six ratings under a heading that
    # says ten athletes and concludes the report has lost four of them.
    if summary.uncomparable:
        who = ", ".join(_e(name) for name in summary.uncomparable)
        points.insert(0,
            f"<strong>{len(summary.uncomparable)}</strong> athlete(s) shot only "
            f"one scoring distance, so they have no comparable total and no "
            f"rating: {who}. Their scores and results are reported in full, "
            f"and they are excluded from every rating and average.")

    bullets = "".join(f"<li>{point}</li>" for point in points)

    return f"""
<section>
  {_mark(brand, summary.competition_name)}
  <h2>1. Executive summary</h2>
  <p class="lead">{headline}</p>
  {f'<ul class="tight">{bullets}</ul>' if bullets else ""}
</section>
{_overview_body(summary, brand)}
"""


def _overview_body(summary: SquadSummary, brand: Brand) -> str:
    """The competition's headline figures and its category breakdown.

    Six tiles, not eight: the two that were dropped (lowest score, best rating's
    owner) are both already visible in the squad table two pages later, and a
    tile row that wraps onto a second line stops reading as a single glanceable
    band.
    """
    # Every tile here is comparable across bow styles, genders and age levels.
    # A squad-wide "highest score" or "average score" is not - a compound 720
    # round scores structurally higher than a recurve one, so those figures would
    # only ever report which compound archer shot best. They belong in the
    # per-category table below, where like sits beside like.
    tiles = [
        ("Mean rating", _num(summary.mean_rating, 1), "out of 100, all entries"),
        ("Best rating", _num(summary.best_rating, 1), _shorten(summary.best_rating_athlete, 24)),
        ("Entries", f"{summary.entries}", f"from {summary.athletes} archers"),
        ("2-year bests", str(summary.personal_bests), "beaten here"),
        ("Improved / decl.", f"{summary.improved} / {summary.declined}",
         "vs one-year avg"),
        ("World top-32", f"{summary.at_elite_standard}/{summary.rated_entries}",
         "of the rated entries"),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="label">{_e(label)}</div>'
        f'<div class="value">{value}</div><div class="sub">{_e(sub)}</div></div>'
        for label, value, sub in tiles
    )

    rows = "".join(
        f"<tr><td class='strong'>{_e(level.event)}</td>"
        f"<td>{_e(level.gender)}</td>"
        f"<td>{_e(level.level)}</td>"
        f"<td class='num'>{_e(level.distance)}</td>"
        f"<td class='num'>{level.entries}</td>"
        f"<td class='num strong'>{level.highest:.0f}</td>"
        f"<td class='num'>{level.mean:.1f}</td>"
        f"<td class='num'>{level.lowest:.0f}</td>"
        f"<td>{_e(_shorten(level.best_athlete, 24))}</td>"
        f"<td class='num'>{level.improved}</td>"
        f"<td class='num'>{level.declined}</td></tr>"
        for level in summary.levels
    )

    day = (
        f"{summary.competition_date:%d %B %Y}"
        if summary.competition_date
        else "date not read"
    )

    return f"""
<section>
  {_mark(brand, summary.competition_name)}
  <h2>2. Competition overview</h2>
  <p class="factline">
    <strong>{_e(summary.competition_name)}</strong> &middot; {_e(day)} &middot;
    {_e(summary.venue or "venue not recorded")}
  </p>
  <div class="tiles">{tile_html}</div>

  <h3>Category-wise summary</h3>
  <table class="compact">
    <thead>
      <tr>
        <th>Bow</th><th>Gender</th><th>Section</th><th class="num">Dist</th>
        <th class="num">Entries</th><th class="num">Highest</th>
        <th class="num">Mean</th><th class="num">Lowest</th><th>Best VBF archer</th>
        <th class="num">Impr.</th><th class="num">Decl.</th>
      </tr>
    </thead>
    <tbody>{rows}</tbody>
  </table>
  <p class="note">
    Split by bow style, gender, age section and distance, because all four are
    needed before two scores may be compared. A compound 720 round scores
    structurally higher than a recurve one &mdash; the world benchmark for
    compound men is 712 against 689 for recurve &mdash; so a squad-wide highest or
    average score would only ever report which compound archer shot best. Highest,
    mean and lowest are therefore given per row, where every score is directly
    comparable. Archers who entered more than one section appear in each.
  </p>
</section>
"""


# ---------------------------------------------------------------------------
# Competition overview
# ---------------------------------------------------------------------------


def _overview(summary: SquadSummary, entries: Sequence[EntryAnalysis], brand: Brand) -> str:
    tiles = [
        ("VBF athletes", str(summary.athletes), f"{summary.entries} entries shot"),
        ("Highest score", _num(summary.highest), summary.highest_athlete),
        ("Lowest score", _num(summary.lowest), summary.lowest_athlete),
        ("Squad average", _num(summary.mean, 1), "across all entries"),
        ("2-year bests beaten", str(summary.personal_bests), "at this competition"),
        (
            "Improved / declined",
            f"{summary.improved} / {summary.declined}",
            "vs one-year average",
        ),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="label">{_e(label)}</div>'
        f'<div class="value">{value}</div><div class="sub">{_e(sub)}</div></div>'
        for label, value, sub in tiles
    )

    rows = "".join(
        f"<tr><td class='strong'>{_e(level.label)}</td>"
        f"<td class='num'>{level.entries}</td>"
        f"<td class='num'>{level.highest:.0f}</td>"
        f"<td class='num'>{level.mean:.1f}</td>"
        f"<td class='num'>{level.lowest:.0f}</td>"
        f"<td>{_e(level.best_athlete)}</td>"
        f"<td class='num'>{level.improved}</td>"
        f"<td class='num'>{level.declined}</td></tr>"
        for level in summary.levels
    )

    chart = charts.level_summary_chart(
        [(l.label, l.entries, l.lowest, l.mean, l.highest) for l in summary.levels]
    )

    return f"""
<section>
  {_mark(brand, summary.competition_name)}
  <h2>2. Competition overview</h2>
  <table>
    <tbody>
      <tr><th style="width:32mm">Competition</th><td>{_e(summary.competition_name)}</td></tr>
      <tr><th>Date</th><td>{_e(f"{summary.competition_date:%d %B %Y}" if summary.competition_date else "not read from the document")}</td></tr>
      <tr><th>Venue</th><td>{_e(summary.venue or "not recorded in the document")}</td></tr>
    </tbody>
  </table>

  <div class="tiles">{tile_html}</div>

  <h3>Category-wise summary</h3>
  <p class="note">
    Grouped by bow style, age section and distance, because those three together
    define one qualification round. Athletes who entered more than one section
    appear in each.
  </p>
  <table>
    <thead>
      <tr>
        <th>Category</th><th class="num">Entries</th><th class="num">Highest</th>
        <th class="num">Mean</th><th class="num">Lowest</th><th>Best VBF athlete</th>
        <th class="num">Improved</th><th class="num">Declined</th>
      </tr>
    </thead>
    <tbody>{rows}</tbody>
  </table>
  <figure>{chart}<figcaption>
    Score range and mean for each category the squad entered.
  </figcaption></figure>
</section>
"""


# ---------------------------------------------------------------------------
# Team analysis
# ---------------------------------------------------------------------------


def _squad_table(entries: Sequence[EntryAnalysis]) -> str:
    """Every entry, best-rated first. The rating is the lead column."""
    rows = []
    ordered = sorted(
        entries,
        key=lambda e: (
            e.rating is None or e.rating.value is None,
            -((e.rating.value if e.rating and e.rating.value is not None else 0)),
        ),
    )
    for entry in ordered:
        comparison = entry.one_year_comparison
        season = entry.last_season_comparison
        peak = entry.peak_comparison
        form = entry.form_comparison
        ranking = entry.ranking.current if entry.ranking else None
        benchmark = entry.benchmark
        rating = entry.rating
        rows.append(
            f"<tr>"
            f"<td class='num strong'>{_num(rating.value if rating else None, 1)}</td>"
            f"<td class='strong'>{_e(entry.member.name)}</td>"
            f"<td>{_e(entry.entry_title)}</td>"
            f"<td class='num strong'>{entry.current_score:.0f}</td>"
            f"<td class='num'>{_e(ranking.describe()) if ranking else '&ndash;'}</td>"
            f"<td class='num'>{_cell_delta(comparison)}</td>"
            f"<td class='num'>{_cell_delta(season)}</td>"
            f"<td class='num'>{_cell_delta(peak)}</td>"
            f"<td class='num'>{_cell_delta(form)}</td>"
            f"<td class='num'>{_num(entry.personal_best)}</td>"
            f"<td class='num'>{_num(benchmark.current_points if benchmark else None, 1)}</td>"
            f"<td class='num'>{entry.competition_count}</td>"
            f"</tr>"
        )
    return "".join(rows)


def _team_analysis(
    summary: SquadSummary, entries: Sequence[EntryAnalysis], brand: Brand,
    number: int = 3,
) -> str:
    scatter = charts.squad_scatter_chart(entries)
    return f"""
<section>
  {_mark(brand, summary.competition_name)}
  <h2>{number}. Squad results &mdash; every entry, level by level</h2>
  <table class="compact">
    <thead>
      <tr>
        <th class="num">Rating</th><th>Athlete</th><th>Entry (level-wise)</th>
        <th class="num">Score</th><th class="num">Rank</th>
        <th class="num">vs 1yr</th><th class="num">vs season</th>
        <th class="num">vs pot.</th><th class="num">vs form</th>
        <th class="num">2yr best</th><th class="num">Bench</th><th class="num">Comps</th>
      </tr>
    </thead>
    <tbody>{_squad_table(entries)}</tbody>
  </table>
  <p class="note">
    One row per entry, best-rated first; an archer who shot more than one age
    section appears once per section. <strong>Rating</strong> /100 blends the score
    against the world benchmark (35%), the finishing position (25%), and the result
    against the archer's own peak (15%), form (15%) and last season (10%).
    <strong>Rank</strong> is the qualification placing within that event, section
    and gender across the entire field, not just the squad &mdash; the rank the
    result sheet printed, or, where it printed none, the position on total score;
    &ldquo;=&rdquo; marks a position genuinely shared.
    The <strong>vs</strong> columns are green above the reference and red below
    it, the same split the improved / declined counts use.
    <strong>Bench</strong> places the score on the 0&ndash;100 world scale, where 50
    is the top-32 qualification standard for that category.
  </p>

  <figure>{scatter}<figcaption>
    Each entry against its own twelve-month standard. Distance from the line is
    the gain or the shortfall against it; the colours follow the same
    {rules.MATERIAL_SCORE_DIFFERENCE:.0f}-point threshold as the counts above.
  </figcaption></figure>
</section>
"""


# ---------------------------------------------------------------------------
# Individual athlete sections
# ---------------------------------------------------------------------------


def _absent_note(comparison: Comparison | None, reason: str) -> str:
    """The note for a measure that is absent while the athlete has prior results.

    A measure can now be blank for a reason other than "no history" (too few
    scores for Consistency, nothing in the window for Form), and the default note
    would say the wrong thing. An available comparison keeps its own note.
    """
    if comparison is None or comparison.available or comparison.sample <= 0:
        return ""
    return reason


def _comparison_row(label: str, comparison: Comparison | None, note: str = "") -> str:
    if comparison is None or not comparison.available:
        return (
            f"<tr><td class='strong'>{_e(label)}</td><td class='num'>&ndash;</td>"
            f"<td class='num'>&ndash;</td><td class='num'>&ndash;</td>"
            f"<td class='note'>{_e(note or 'no prior results in this window')}</td></tr>"
        )
    icon, css = _DIRECTION[comparison.direction]
    return (
        f"<tr><td class='strong'>{_e(label)}</td>"
        f"<td class='num'>{_num(comparison.reference, 1)}</td>"
        f"<td class='num {css}'>{icon} {_signed(comparison.difference, 1)}</td>"
        f"<td class='num {css}'>{_signed(comparison.percent, 2)}%</td>"
        f"<td class='note'>{_e(note or f'{comparison.sample} competition(s)')}</td></tr>"
    )


def _entry_section(entry: EntryAnalysis) -> str:
    metrics = entry.metrics
    benchmark = entry.benchmark
    ranking = entry.ranking
    trend = entry.trend
    consistency = entry.consistency

    trend_icon, trend_css, _ = _TONE[
        Tone.POSITIVE
        if trend and trend.verdict == rules.TREND_IMPROVING
        else Tone.WATCH
        if trend and trend.verdict == rules.TREND_DECLINING
        else Tone.NEUTRAL
    ]

    tiles = [
        ("Current score", f"{entry.current_score:.0f}", f"{entry.rounds} round(s) averaged"),
        ("Peak", _num(metrics.peak if metrics else None), f"best {charts.rules_best(entry.category)}"),
        (
            "Form",
            _num(metrics.form if metrics else None),
            charts.form_rule(entry.category)
            if metrics is None or metrics.form is not None
            else charts.form_absent_note(),
        ),
        (
            "Consistency",
            _num(metrics.consistency if metrics else None),
            f"{entry.competition_count} comps"
            if metrics is None or metrics.consistency is not None
            else f"needs {charts.consistency_minimum(entry.category)} scores",
        ),
        (
            "Best in last 2 years",
            _num(entry.personal_best),
            # Competition names in this corpus run to 90 characters and would
            # stretch the tile row out of shape; the full name is in the history
            # table below.
            _e(_shorten(entry.personal_best_competition, 44)) or "&ndash;",
        ),
        (
            "Benchmark points",
            _num(benchmark.current_points if benchmark else None, 1),
            _e(benchmark.label) if benchmark and benchmark.label else "no benchmark row",
        ),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="label">{_e(label)}</div>'
        f'<div class="value">{value}</div><div class="sub">{sub}</div></div>'
        for label, value, sub in tiles
    )

    comparisons = "".join(
        [
            _comparison_row("One-year average", entry.one_year_comparison),
            _comparison_row("Two-year average", entry.two_year_comparison),
            _comparison_row(
                f"Season {entry.last_season.season.label} average"
                if entry.last_season
                else "Last season average",
                entry.last_season_comparison,
            ),
            _comparison_row("Peak score", entry.peak_comparison),
            _comparison_row("Form score", entry.form_comparison, note=_absent_note(entry.form_comparison, "no result inside the form window")),
            _comparison_row("Consistency score", entry.consistency_comparison, note=_absent_note(entry.consistency_comparison, "too few results to report")),
            _comparison_row("Best in last 2 years", entry.personal_best_comparison),
        ]
    )

    # Ranking
    if ranking and ranking.current:
        rank_rows = (
            f"<tr><td class='strong'>This competition</td>"
            f"<td class='num'>{_e(ranking.current.describe())}</td>"
            f"<td>{_e(entry.entry.competition.name.title())}</td></tr>"
        )
        if ranking.previous:
            rank_rows += (
                f"<tr><td class='strong'>Previous competition</td>"
                f"<td class='num'>{_e(ranking.previous.describe())}</td>"
                f"<td>{_e(ranking.previous_competition)}</td></tr>"
            )
        if ranking.best:
            rank_rows += (
                f"<tr><td class='strong'>Best on record</td>"
                f"<td class='num'>{_e(ranking.best.describe())}</td>"
                f"<td>{_e(ranking.best_competition)}</td></tr>"
            )
        ranking_block = f"""
    <h4>Ranking comparison</h4>
    <table><thead><tr><th>Position</th><th class="num">Rank</th><th>Competition</th></tr></thead>
    <tbody>{rank_rows}</tbody></table>
    <p class="note">Positions are derived from total score out of 720 within this
    event, age section and gender, across the whole field. A leading
    &ldquo;=&rdquo; marks a position shared on equal score; the source documents do
    not publish the 10 and X counts that break such ties.</p>"""
    else:
        ranking_block = ""

    # History table
    history_rows = "".join(
        f"<tr><td>{_e(row.name)}</td><td>{row.day:%d %b %Y}</td>"
        f"<td>{_e(row.level)}</td>"
        f"<td class='num'>{row.score:.0f}</td>"
        f"<td class='num'>{_e(row.placing.describe()) if row.placing else '&ndash;'}</td>"
        f"<td class='num'>{_signed(row.change)}</td>"
        f"<td class='num'>{row.rounds}</td></tr>"
        for row in entry.history
    )
    history_block = (
        f"""
    <h4>Competition history</h4>
    <table><thead><tr><th>Competition</th><th>Date</th><th>Section</th>
    <th class="num">Score</th><th class="num">Rank</th>
    <th class="num">Change</th><th class="num">Rounds</th></tr></thead>
    <tbody>{history_rows}</tbody></table>
    <p class="note">Every prior result at {_e(entry.distance)}, newest first, at any
    age section. &ldquo;Change&rdquo; is against the competition immediately before it.
    &ldquo;Rounds&rdquo; is how many qualification rounds were averaged into the score.</p>"""
        if history_rows
        else '<p class="note">No prior results at this distance are on record.</p>'
    )

    # Insights
    insight_html = "".join(_insight_html(i) for i in insights_for(entry))

    # Indicator
    comparison = entry.one_year_comparison
    if comparison and comparison.available:
        direction = comparison.direction
        word = {"up": "Improved", "down": "Declined"}[direction]
        icon, css = _DIRECTION[direction]
        indicator = (
            f'<span class="badge {"positive" if direction == "up" else "negative"}">'
            f"{icon} {word} &middot; {_signed(comparison.difference)} vs one-year average</span>"
        )
    else:
        indicator = '<span class="badge neutral">&#9679; No baseline &middot; first recorded result at this distance</span>'

    trend_badge = (
        f'<span class="badge {trend_css}">{trend_icon} {_e(trend.describe())}</span>'
        if trend
        else ""
    )
    consistency_badge = (
        f'<span class="badge {"positive" if consistency.band == "Excellent" else "watch" if consistency.band == "Variable" else "neutral"}">'
        f"&#9679; Consistency: {_e(consistency.band)}"
        + (f" &middot; SD {consistency.deviation:.1f}" if consistency.deviation is not None else "")
        + (f" &middot; {_e(consistency.change)}" if consistency.change not in {"steady", "not assessed"} else "")
        + "</span>"
        if consistency and consistency.available
        else ""
    )

    notes = (
        f'<p class="note"><strong>Notes.</strong> {_e("; ".join(entry.notes))}</p>'
        if entry.notes
        else ""
    )

    return f"""
<div class="entry-block">
  <div class="entry-title">{_e(entry.entry_title)} &mdash; score {entry.current_score:.0f}</div>
  <p>{indicator} {trend_badge} {consistency_badge}</p>
  <div class="tiles">{tile_html}</div>

  <h4>Performance comparisons</h4>
  <table>
    <thead><tr><th>Reference</th><th class="num">Reference score</th>
    <th class="num">Difference</th><th class="num">Change</th><th>Basis</th></tr></thead>
    <tbody>{comparisons}</tbody>
  </table>

  <figure>{charts.timeline_chart(entry)}<figcaption>
    Qualification score timeline at {_e(entry.distance)}. The highlighted end point
    is this competition; see the key beneath the chart.
  </figcaption></figure>

  <figure>{charts.measures_chart(entry)}<figcaption>
    This score against the athlete's Peak, Form and Consistency.
  </figcaption></figure>

  <figure>{charts.benchmark_chart(entry)}<figcaption>
    Where this score sits on the world benchmark scale for the athlete's category.
  </figcaption></figure>

  <figure>{charts.moving_average_chart(entry)}<figcaption>
    Rolling performance level, which smooths single-competition variation.
  </figcaption></figure>

  <figure>{charts.distribution_chart(entry)}<figcaption>
    Distribution of the athlete's scores, showing consistency and where this
    result falls within it.
  </figcaption></figure>

  {ranking_block}
  {history_block}

  <h4>Performance insights</h4>
  {insight_html}
  {notes}
</div>
"""


def _insight_html(insight: Insight) -> str:
    icon, css, _ = _TONE[insight.tone]
    return (
        f'<div class="insight {css}">'
        f'<div class="observation">{icon} {_e(insight.observation)}</div>'
        f'<div class="evidence">{_e(insight.evidence)}</div>'
        f'<div class="reason">Why: {_e(insight.reason)}</div>'
        f"</div>"
    )


def _athlete_sections(
    entries: Sequence[EntryAnalysis], brand: Brand, competition: str
) -> str:
    by_athlete: dict[str, list[EntryAnalysis]] = {}
    for entry in entries:
        by_athlete.setdefault(entry.member.aai_id, []).append(entry)

    # Strongest single score first, so the section opens with the best result.
    order = sorted(
        by_athlete.values(), key=lambda group: -max(e.current_score for e in group)
    )

    blocks: list[str] = []
    for index, group in enumerate(order):
        member = group[0].member
        profile = member.profile
        best = max(group, key=lambda e: e.current_score)
        age = group[0].age
        multi = (
            f'<div class="callout info">This athlete entered '
            f"{len(group)} age sections of this competition. Each is a separate "
            "qualification round against a separate field, so each is analysed "
            "on its own below.</div>"
            if len(group) > 1
            else ""
        )
        heading = "4. Individual athlete reports" if index == 0 else ""
        blocks.append(
            f"""
<section class="athlete">
  {_mark(brand, competition)}
  {f'<h2>{heading}</h2>' if heading else ''}
  <div class="athlete-head">
    <div>
      <div class="name">{_e(profile.name or member.name)}</div>
      <div class="sub">
        {_e(member.aai_id)} &middot;
        {_e(profile.gender or 'gender not recorded')} &middot;
        {_e(f'{age} years' if age is not None else 'age unknown')} &middot;
        {_e(group[0].category or 'category unknown')} &middot;
        {_e(profile.state or 'state not recorded')}
        {f' &middot; {_e(profile.playing_category)}' if profile.playing_category else ''}
      </div>
    </div>
    <div class="score">
      <div class="value">{best.current_score:.0f}</div>
      <div class="label">best of {len(group)} entry/entries</div>
    </div>
  </div>
  {multi}
  {"".join(_entry_section(entry) for entry in group)}
</section>
"""
        )
    return "".join(blocks)


# ---------------------------------------------------------------------------
# Compact athlete cards - the default report's athlete detail
# ---------------------------------------------------------------------------


def _card(entry: EntryAnalysis) -> str:
    """One entry in a card: identity, score, shape of the record, top finding.

    Deliberately dense. A squad of this size cannot have a page each and still be
    a document anybody reads, so each entry gets the four numbers a coach acts on
    plus the single strongest observation, with the full evidence chain available
    in the detailed report.
    """
    metrics = entry.metrics
    benchmark = entry.benchmark
    ranking = entry.ranking.current if entry.ranking else None
    comparison = entry.one_year_comparison
    season = entry.last_season_comparison
    peak = entry.peak_comparison
    form = entry.form_comparison
    rating = entry.rating

    css = "card"
    if entry.is_personal_best and entry.has_history:
        css += " pb"
    elif comparison and comparison.direction == "down":
        css += " down"

    icon, direction_css = _DIRECTION[comparison.direction if comparison else "unknown"]
    headline = insights_for(entry, limit=1)
    say = (
        f'<div class="say"><strong>{_e(headline[0].observation)}</strong> '
        f"{_e(_shorten(headline[0].evidence, _CARD_EVIDENCE_LIMIT))}</div>"
        if headline
        else ""
    )

    return f"""
<div class="{css}">
  <div class="who">
    <div>
      <div class="nm">{_e(entry.member.name)}</div>
      <div class="ev">{_e(entry.entry_title)}</div>
    </div>
    <div class="rating-box">
      <div class="rt">{_num(rating.value if rating else None, 1)}</div>
      <div class="rl">{_e(rating.band if rating else 'not rated')}</div>
    </div>
  </div>
  {charts.sparkline(entry)}
  <div class="kv">
    <span>Score <b>{entry.current_score:.0f}</b></span>
    <span>Rank <b>{_e(ranking.describe()) if ranking else '&ndash;'}</b></span>
    <span>vs 1yr {_cell_delta(comparison)}</span>
    <span>vs season {_cell_delta(season)}</span>
    <span>vs peak {_cell_delta(peak)}</span>
    <span>vs form {_cell_delta(form)}</span>
    <span>2yr best <b>{_num(entry.personal_best)}</b></span>
    <span>Bench <b>{_num(benchmark.current_points if benchmark else None, 1)}</b></span>
  </div>
  {say}
</div>
"""


def _athlete_cards(
    entries: Sequence[EntryAnalysis], brand: Brand, competition: str,
    number: int = 4,
) -> str:
    """Every entry as a compact card, strongest score first."""
    ordered = sorted(entries, key=lambda e: -e.current_score)
    cards = "".join(_card(entry) for entry in ordered)
    return f"""
<section>
  {_mark(brand, competition)}
  <h2>{number}. Athlete detail</h2>
  <div class="chartkey">
    <span class="k">
      <svg width="26" height="10" viewBox="0 0 26 10" xmlns="http://www.w3.org/2000/svg">
        <polyline points="1,7 7,4 13,6 19,2 25,3" fill="none"
          stroke="{charts.PALETTE.HISTORY}" stroke-width="1.8" stroke-linecap="round"/>
      </svg> Score at each prior competition, oldest to newest</span>
    <span class="k">
      <svg width="14" height="10" viewBox="0 0 14 10" xmlns="http://www.w3.org/2000/svg">
        <circle cx="7" cy="5" r="3.4" fill="{charts.PALETTE.CURRENT}"/>
      </svg> This competition</span>
    <span class="k">
      <svg width="26" height="10" viewBox="0 0 26 10" xmlns="http://www.w3.org/2000/svg">
        <line x1="1" y1="5" x2="25" y2="5" stroke="{charts.PALETTE.BENCHMARK}"
          stroke-width="1.8"/>
      </svg> World top-32 standard for that category</span>
    <span class="k"><span class="sw pb"></span> Beat their two-year best</span>
    <span class="k"><span class="sw dn"></span> Below their one-year average</span>
  </div>
  <p class="note">
    One card per entry, strongest score first. An archer who entered more than one
    age section has one card per section, because each was a separate round against
    a separate field. Where the green line is absent, the world standard for that
    category falls outside the range of the archer's own scores.
  </p>
  <div class="cards">{cards}</div>
</section>
"""


# ---------------------------------------------------------------------------
# Recommendations and appendix
# ---------------------------------------------------------------------------


def _recommendations(
    recommendations: Sequence[Recommendation], brand: Brand, competition: str
) -> str:
    if not recommendations:
        body = "<p>No recommendation group had any athlete in it for this competition.</p>"
    else:
        blocks = []
        for rec in recommendations:
            icon, css, _ = _TONE[rec.tone]
            rows = "".join(
                f"<tr><td class='strong'>{_e(name)}</td><td>{_e(detail)}</td></tr>"
                for name, detail in rec.athletes
            )
            blocks.append(
                f"""
<div class="rec">
  <h4>{icon} {_e(rec.heading)} <span class="badge {css}">{len(rec.athletes)}</span></h4>
  <div class="rationale">{_e(rec.rationale)}</div>
  <table><thead><tr><th style="width:62mm">Athlete &amp; entry</th><th>Supporting measurement</th></tr></thead>
  <tbody>{rows}</tbody></table>
</div>"""
            )
        body = "".join(blocks)

    return f"""
<section>
  {_mark(brand, competition)}
  <h2>5. Coach recommendations</h2>
  <p class="note">
    Each group is defined by a numeric condition, and every athlete listed shows
    the measurement that placed them there. An athlete can appear in more than one
    group. The thresholds behind these groups are in
    <code>reporting/rules.py</code> and can be changed without touching any other
    code.
  </p>
  {body}
</section>
"""


def _appendix(
    summary: SquadSummary,
    document: CompetitionDocument,
    matches: Sequence[SquadMatch],
    entries: Sequence[EntryAnalysis],
    brand: Brand,
    generated: datetime,
) -> str:
    from reporting.squad import MatchOutcome

    match_rows = "".join(
        f"<tr><td class='strong'>{_e(m.member.name)}</td><td>{_e(m.member.aai_id)}</td>"
        f"<td>{_e(m.outcome)}</td><td>{_e(m.detail or '')}</td></tr>"
        for m in sorted(matches, key=lambda m: (not m.competed, m.member.name))
    )

    absent = (
        "<p>"
        + _e(", ".join(summary.absentees))
        + "</p>"
        if summary.absentees
        else "<p>Every squad member appeared in this competition.</p>"
    )

    unresolved = (
        "".join(
            f"<li><strong>{_e(name)}</strong> &mdash; {_e(detail)}</li>"
            for name, detail in summary.unresolved
        )
        if summary.unresolved
        else ""
    )

    warnings = (
        "".join(f"<li>{_e(w)}</li>" for w in document.warnings[:25])
        if document.warnings
        else "<li>No extraction warnings were raised.</li>"
    )

    return f"""
<section>
  {_mark(brand, summary.competition_name)}
  <h2>6. Appendix &mdash; method, sources and audit trail</h2>

  <h3>Squad identification</h3>
  <p class="note">
    The squad is taken entirely from <code>Player_Profile_VBF.xlsx</code>; no
    athlete name appears in the report generator's code. Matching is by AAI id
    first. Where an id does not appear in the competition, the athlete's name is
    searched against the entry list using the project's own name-matching rules,
    which handle reordering, dropped middle names and small misspellings. Where
    that produced anything other than exactly one candidate, the operator was
    asked and the athlete was excluded until answered &mdash; never guessed.
  </p>
  <table>
    <thead><tr><th>Squad athlete</th><th>AAI ID</th><th>Outcome</th><th>Detail</th></tr></thead>
    <tbody>{match_rows}</tbody>
  </table>

  <h3>Squad members not in this competition</h3>
  {absent}
  {f'<h3>Unresolved identities</h3><ul>{unresolved}</ul>' if unresolved else ''}

  <h3>How each figure is calculated</h3>
  <table>
    <thead><tr><th style="width:40mm">Figure</th><th>Definition</th></tr></thead>
    <tbody>
      <tr><td class="strong">Current score</td><td>The athlete's qualification total out of 720 at this competition. Where the competition published more than one qualification round, the rounds are averaged &mdash; the &ldquo;Rounds&rdquo; column states how many.</td></tr>
      <tr><td class="strong">One-year average</td><td>Mean of every score shot over the same distance in the {rules.ONE_YEAR_DAYS} days before this competition, excluding it.</td></tr>
      <tr><td class="strong">Two-year average</td><td>The same over {rules.TWO_YEAR_DAYS} days.</td></tr>
      <tr><td class="strong">Season average</td><td>Mean within an archery season, which runs 1 April to 31 March.</td></tr>
      <tr><td class="strong">Peak score</td><td>Mean of the athlete's best prior scores at this distance: {charts.rule_by_category('peak')}.</td></tr>
      <tr><td class="strong">Form score</td><td>Mean of the athlete's prior scores by competition date: {charts.form_rule_by_category()}.</td></tr>
      <tr><td class="strong">Consistency score</td><td>Mean of {charts.consistency_rule_by_category()}, at this distance. Left blank, not shown as zero, where too few scores exist.</td></tr>
      <tr><td class="strong">Personal best</td><td>Highest prior score at this distance.</td></tr>
      <tr><td class="strong">Rank</td><td>Position on total score out of 720 within the same event, age section and gender, over the entire field. Equal scores share a position, marked &ldquo;=&rdquo;.</td></tr>
      <tr><td class="strong">Trend</td><td>Ordinary least squares fit of score against date. Reported as improving or declining only when the slope exceeds {rules.TREND_SLOPE_POINTS_PER_YEAR:.0f} points per year <em>and</em> the correlation reaches {rules.TREND_MIN_CORRELATION:.2f}, over at least {rules.TREND_MIN_COMPETITIONS} competitions.</td></tr>
      <tr><td class="strong">Consistency</td><td>Standard deviation of the athlete's scores. Bands: excellent under {rules.CONSISTENCY_BANDS[0][0]:.0f}, good under {rules.CONSISTENCY_BANDS[1][0]:.0f}, moderate under {rules.CONSISTENCY_BANDS[2][0]:.0f}, variable above. Change compares the recent half of the record with the earlier half.</td></tr>
      <tr><td class="strong">Benchmark points</td><td>The score converted onto the 0&ndash;100 benchmark scale for the athlete's category by piecewise-linear interpolation through the anchors, where 100 is the world number one's typical qualification score and 50 is the world top-32 cut.</td></tr>
      <tr><td class="strong">Improved / declined</td><td>Against the one-year average. Every rated entry is one or the other: above its own average or below it, with no middle band.</td></tr>
    </tbody>
  </table>

  <h3>Data sources</h3>
  <ul>
    <li><strong>This competition</strong> &mdash; extracted from <code>{_e(document.display_name)}</code> ({document.page_count} pages, {document.row_count} result rows) by the project's own extraction engine.</li>
    <li><strong>History</strong> &mdash; the national and international qualification masters, merged with the project's standard corrections applied: marker rows removed, non-person names excluded, repeated rows collapsed, multi-round entries averaged and implausibly low scores dropped as retirements.</li>
    <li><strong>Benchmarks</strong> &mdash; the Phase 1 table built from the last Olympic Games, World Championships, World Cup stages and World Youth Championships.</li>
    <li><strong>Athlete details</strong> &mdash; <code>Player_Profile_VBF.xlsx</code>.</li>
  </ul>

  <h3>Exclusions applied to the historical baseline</h3>
  <p class="note">
    This competition is removed from every athlete's history before any
    comparison is made, so no result is measured against a baseline containing
    itself. History is restricted to the same distance, because a 70m score and a
    60m score are different rounds; it is <em>not</em> restricted by age section,
    because a 70m round is the same round whether it was shot in the Senior or the
    Junior section.
  </p>

  <h3>Extraction warnings</h3>
  <ul>{warnings}</ul>

  <p class="note">
    Report generated {generated:%d %B %Y at %H:%M} from
    <code>{_e(document.display_name)}</code><br/>
    Source document SHA-256: <code>{_e(document.sha256)}</code>
  </p>
</section>
"""


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------


def _closing_page(
    summary: SquadSummary,
    document: CompetitionDocument,
    recommendations: Sequence[Recommendation],
    brand: Brand,
    generated: datetime,
    number: int = 5,
) -> str:
    """Recommendations and the method note, on one page.

    The full audit trail lives in the detailed report; what survives here is what
    a reader needs to trust the numbers: how the rating is built, what each
    measure means, and what was excluded.
    """
    if recommendations:
        blocks = []
        for rec in recommendations:
            icon, css, _ = _TONE[rec.tone]
            # Names inline with their supporting number in brackets. A row per
            # athlete reads better but runs a group of twenty onto its own page,
            # and this section has to stay on one.
            #
            # Past a handful, the per-athlete number is dropped and only the
            # names remain: every one of those numbers is already in the squad
            # table, and a group of twenty repeating them crowds out the seven
            # other groups entirely. No athlete is ever omitted.
            if len(rec.athletes) > _RECOMMENDATION_DETAIL_LIMIT:
                # Collapse an archer who qualifies through several entries into
                # one name with a count. "atharva sharma (3)" says what three
                # separate rows saying "atharva sharma - Recurve Junior 70m" say,
                # in a fifth of the space.
                counts: dict[str, int] = {}
                for label, _ in rec.athletes:
                    who = label.split(" - ")[0]
                    counts[who] = counts.get(who, 0) + 1
                names = ", ".join(
                    f"<strong>{_e(who)}</strong>" + (f" ({n})" if n > 1 else "")
                    for who, n in counts.items()
                )
            else:
                names = "; ".join(
                    f"<strong>{_e(name)}</strong> ({_e(detail)})"
                    for name, detail in rec.athletes
                )
            blocks.append(
                f'<div class="rec"><h4>{icon} {_e(rec.heading)} '
                f'<span class="badge {css}">{len(rec.athletes)}</span></h4>'
                f'<div class="rationale">{_e(rec.rationale)}</div>'
                f'<div class="reclist">{names}</div></div>'
            )
        recommendation_html = "".join(blocks)
    else:
        recommendation_html = (
            "<p>No recommendation group had any athlete in it for this competition.</p>"
        )

    absent = (
        f"<strong>Squad members not in this competition ({summary.absent}).</strong> "
        + _e(", ".join(summary.absentees))
        if summary.absentees
        else "<strong>Every squad member appeared in this competition.</strong>"
    )
    unresolved = (
        "<p><strong>Unresolved identities.</strong> "
        + _e(
            "; ".join(f"{name}: {detail}" for name, detail in summary.unresolved)
        )
        + "</p>"
        if summary.unresolved
        else ""
    )

    return f"""
<section>
  {_mark(brand, summary.competition_name)}
  <h2>{number}. Coach recommendations</h2>
  <p class="note">
    Each group is defined by a numeric condition and every athlete listed carries
    the measurement that placed them there. An athlete can appear in more than one
    group. The thresholds are in <code>reporting/rules.py</code>.
  </p>
  <div class="rec-grid">{recommendation_html}</div>

  <h3>Method and sources</h3>
  <div class="method">
    <p><strong>Rating (out of 100).</strong> A weighted blend of five components:
    the score on the world benchmark scale (35%), the finishing position as a
    percentile of the field (25%), and the result against the athlete's own
    peak (15%), form (15%) and last season's average (10%). Where a
    component cannot be computed &mdash; a first-time competitor has no form or
    peak &mdash; the remaining weights are rescaled rather than filled with a
    neutral value, and the entry is noted as partially rated.</p>

    <p><strong>Scores.</strong> Qualification totals out of 720. Where a
    competition published more than one qualification round, the rounds are
    averaged into one score, exactly as the project's performance workbooks do.</p>

    <p><strong>Level-wise.</strong> An archer can enter more than one age section
    of one tournament and shoot different scores in each, so every figure here
    belongs to one section. History is matched on <em>distance</em>, not section:
    a 70m round is the same round whether shot as a Senior or a Junior.</p>

    <p><strong>Rank.</strong> The qualification placing within the same event, age
    section and gender, across the whole field &mdash; not just the squad. The rank
    the result sheet printed is used wherever it printed one. Where it did not,
    the position is derived from total score, and because the 10 and X counts that
    break a tie are not published, equal scores then share a position, marked
    &ldquo;=&rdquo;.</p>

    <p><strong>Peak / Form / Consistency.</strong> Mean of the best prior scores
    ({charts.rule_by_category('peak')}), the scores Form takes
    ({charts.form_rule_by_category()}), and the scores Consistency keeps
    ({charts.consistency_rule_by_category()}). Identical to the definitions in the project's
    performance workbooks, so the two reconcile.</p>

    <p><strong>Season.</strong> 1 April to 31 March. One-year and two-year
    averages are rolling windows of {rules.ONE_YEAR_DAYS} and
    {rules.TWO_YEAR_DAYS} days before this competition.</p>

    <p><strong>Benchmark points.</strong> The score placed on a 0&ndash;100 scale
    built from the last Olympic Games, World Championships, World Cup stages and
    World Youth Championships, where 50 is the world top-32 qualification standard
    and 100 a world number one's score.</p>

    <p><strong>Improved / declined.</strong> Against the one-year average. Every
    rated entry is one or the other: above its own average or below it. There is
    no middle band, so the two counts always add up to the rated entries.</p>

    <p><strong>&ldquo;Best in last 2 years&rdquo; is not a career best.</strong> The
    project's datasets begin on {_e(f"{summary.record_from:%d %B %Y}" if summary.record_from else "the earliest competition held")}
    and run to {_e(f"{summary.record_to:%d %B %Y}" if summary.record_to else "the present")},
    so every historical figure here &mdash; best on record, peak,
    Consistency score, trend &mdash; describes that window only. An archer competing before
    it has results this report cannot see.</p>

    <p><strong>Exclusions.</strong> This competition is removed from every
    athlete's history before any comparison, so no result is measured against
    itself. Marker rows, non-person names, exactly repeated rows and scores below
    the plausibility threshold are dropped as the project's datasets normally
    do.</p>

    <p><strong>Squad identification.</strong> Taken entirely from
    <code>Player_Profile_VBF.xlsx</code>; no athlete name is written into the
    generator's code. Matched on AAI id first, then on name using the project's
    own name-matching rules. Anything ambiguous was put to the operator and
    excluded until answered &mdash; never guessed.</p>

    <p>{absent}</p>
    {unresolved}

    <p><strong>Source.</strong> <code>{_e(document.display_name)}</code>,
    {document.page_count} pages, {document.row_count} result rows extracted.
    SHA-256 <code>{_e(document.sha256[:32])}&hellip;</code><br/>
    Generated {generated:%d %B %Y at %H:%M}. Run
    <code>build_competition_report.py --detailed</code> for the full per-athlete
    report with charts and the complete audit trail.</p>
  </div>
</section>
"""


def _athlete_banner(
    entries: Sequence[EntryAnalysis], summary: SquadSummary, brand: Brand
) -> str:
    """The masthead of a single-archer report.

    A full cover page would be a wasted sheet on a three-page document, so the
    identity, the competition and the headline rating share one band at the top.
    """
    member = entries[0].member
    profile = member.profile
    best = max(entries, key=lambda e: e.current_score)
    rating = best.rating
    day = f"{summary.competition_date:%d %B %Y}" if summary.competition_date else ""
    logo = (
        f'<img class="banner-logo" src="{brand.logo_uri}" alt=""/>'
        if brand.has_logo
        else ""
    )

    return f"""
<div class="banner">
  {logo}
  <div class="banner-id">
    <div class="org">{_e(brand.long_name)} &middot; Athlete performance report</div>
    <div class="nm">{_e(profile.name or member.name)}</div>
    <div class="sub">
      {_e(member.aai_id)} &middot; {_e(profile.gender or 'gender not recorded')} &middot;
      {_e(f'{entries[0].age} years' if entries[0].age is not None else 'age unknown')} &middot;
      {_e(entries[0].category or 'category unknown')} &middot;
      {_e(profile.state or 'state not recorded')}
      {f' &middot; {_e(profile.playing_category)}' if profile.playing_category else ''}
    </div>
    <div class="comp">{_e(summary.competition_name)} &middot; {_e(day)} &middot;
      {_e(summary.venue or 'venue not recorded')}</div>
    <div class="byline">Analysed by {_e(brand.analyst_name)}
      &middot; {_e(brand.analyst_role)}</div>
  </div>
  <div class="banner-rating">
    <div class="rt">{_num(rating.value if rating else None, 1)}</div>
    <div class="rl">{_e(rating.band if rating else 'not rated')}</div>
    <div class="rs">rating /100</div>
  </div>
</div>
"""


def render_athlete_report(
    *,
    athlete_entries: Sequence[EntryAnalysis],
    summary: SquadSummary,
    document: CompetitionDocument,
    brand: Brand | None = None,
    generated: datetime | None = None,
) -> str:
    """One archer's complete report, as its own document.

    Carries every entry that archer shot at this competition, each with its own
    charts, comparisons, ranking and history, plus the method note - so the file
    stands alone when it is forwarded to that athlete's coach without the rest of
    the squad's results attached.
    """
    generated = generated or datetime.now()
    brand = brand or Brand()
    member = athlete_entries[0].member
    title = f"{member.name} - {summary.competition_name}"

    multi = (
        f'<div class="callout info">This athlete entered {len(athlete_entries)} age '
        "sections of this competition. Each was a separate qualification round "
        "against a separate field, so each is analysed on its own below.</div>"
        if len(athlete_entries) > 1
        else ""
    )

    body = (
        _athlete_banner(athlete_entries, summary, brand)
        + multi
        + "".join(_entry_section(entry) for entry in athlete_entries)
        + _athlete_method(document, generated)
    )

    return (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>{_e(title)}</title>'
        f"<style>{CSS}</style>"
        f"</head><body>{body}</body></html>"
    )


def _athlete_method(document: CompetitionDocument, generated: datetime) -> str:
    """The condensed method note that closes a single-archer report."""
    return f"""
<div class="method" style="margin-top:5mm; border-top:1px solid var(--rule); padding-top:3mm">
  <p><strong>Rating (out of 100).</strong> A weighted blend of the score against the
  world benchmark (35%), the finishing position as a percentile of the field (25%),
  and the result against the athlete's own peak (15%), form (15%) and last
  season's average (10%). Missing components rescale the remaining weights rather
  than being filled with a neutral value.</p>

  <p><strong>Level-wise.</strong> Every figure belongs to one age section, because an
  archer can enter more than one and shoot different scores in each. History is
  matched on <em>distance</em>, not section &mdash; a 70m round is the same round
  whether shot as a Senior or a Junior.</p>

  <p><strong>Rank.</strong> Derived from total score out of 720 within the same
  event, age section and gender, across the whole field. Equal scores share a
  position, marked &ldquo;=&rdquo;; the source documents do not publish the 10 and X
  counts that break ties.</p>

  <p><strong>Peak / Form / Consistency.</strong> Mean of the best prior scores
  ({charts.rule_by_category('peak')}), the scores Form takes
  ({charts.form_rule_by_category()}), and the scores Consistency keeps
  ({charts.consistency_rule_by_category()}) &mdash; the same definitions the project's performance workbooks
  use. Seasons run 1 April to 31 March.</p>

  <p><strong>Exclusions.</strong> This competition is excluded from the athlete's own
  history, so no result is compared against itself.</p>

  <p><strong>Source.</strong> <code>{_e(document.display_name)}</code>,
  {document.page_count} pages. Generated {generated:%d %B %Y at %H:%M}.</p>
</div>
"""


def render_report(
    *,
    document: CompetitionDocument,
    summary: SquadSummary,
    entries: Sequence[EntryAnalysis],
    matches: Sequence[SquadMatch],
    recommendations: Sequence[Recommendation],
    brand: Brand | None = None,
    generated: datetime | None = None,
    variant: str = VARIANT_QUALIFICATION,
    extras: CompetitionExtras | None = None,
) -> str:
    """Build the complete HTML document in one of three shapes.

    ``qualification``
        The standalone briefing: cover, summary and overview, the full level-wise
        results table, one compact card per entry, and the recommendations with
        the method note. Five to six pages, and complete on its own.
    ``detailed``
        Every entry given its own pages of charts and its full evidence chain.
        Runs to a hundred pages on a full squad, so it is for analysis rather than
        for circulation.
    """
    generated = generated or datetime.now()
    brand = brand or Brand()
    title = f"{REPORT_TITLE} - {summary.competition_name}"
    competition = summary.competition_name

    if variant == VARIANT_DETAILED:
        sections = [
            _executive_summary(summary, entries, recommendations, brand),
            _team_analysis(summary, entries, brand),
            _athlete_sections(entries, brand, competition),
            _recommendations(recommendations, brand, competition),
            _appendix(summary, document, matches, entries, brand, generated),
        ]
    else:
        # Elimination, placings and conditions sit between the athlete cards
        # and the recommendations, so the report still ends on what the coach
        # should do about it. Their headings are numbered on from 5, and the
        # recommendations move down by however many were added.
        # The uncomparable rounds are lifted out of the extras and placed
        # third, straight after the overview. They say which archers the
        # rating tables cannot describe, and a reader who meets those tables
        # first has already read a field with four archers missing from it.
        mark = _mark(brand, competition)
        has_single = extras is not None and extras.has_single_distance
        single = (single_distance_section(extras, mark, 3) if has_single
                  else "")
        after_single = 4 if has_single else 3
        added = extras_count(extras) - (1 if has_single else 0)
        sections = [
            _executive_summary(summary, entries, recommendations, brand),
            single,
            _team_analysis(summary, entries, brand, number=after_single),
            _athlete_cards(entries, brand, competition,
                           number=after_single + 1),
            (extras_sections(extras, mark, after_single + 2,
                             include_single_distance=False)
             if extras is not None else ""),
            _closing_page(summary, document, recommendations, brand, generated,
                          number=after_single + 2 + added),
        ]

    body = _cover(summary, brand, generated, variant) + "".join(sections)

    return (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>{_e(title)}</title>'
        f"<style>{CSS}"
        f"{EXTRAS_CSS if extras is not None else ''}</style>"
        f"</head><body>{body}</body></html>"
    )
