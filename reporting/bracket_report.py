"""A report for an archer who reached the bracket and has no comparable score.

Every other athlete report in this project is built on the qualification
analysis: a score, its history, the benchmark it is measured against. That
machinery needs a total, and the archers this module exists for do not have
one - Bokaro 2026's senior men shot a single 70 m distance because the weather
took the second, so their round is real, recorded, and not comparable with
anything.

Giving them a total to make the normal report work would put a 340 where a 720
belongs and corrupt every average that touched them. Leaving them out gave a
fifth-place finisher no page at all. So they get a page of their own, built on
what *is* comparable about their competition - the bracket, where every archer
faced the same opponents over the same distance on the same day.

**It says what it is not.** The page states plainly that the qualification
round cannot be compared, and why, rather than showing a score with no context
or an em dash with no explanation.
"""

from __future__ import annotations

from datetime import datetime
from html import escape

from reporting.branding import Brand
from reporting.competition_extras import AthleteRun

__all__ = ["render_bracket_report", "BRACKET_REPORT_CSS"]

INK, SECONDARY, MUTED = "#2f2c26", "#5b564c", "#8d8677"
RULE, PANEL, GOLD = "#e8e3d6", "#faf7ef", "#c9b26c"
ACCENT, ACCENT_SOFT = "#ee5e3b", "#fdeee9"
GOOD, BAD = "#0a7a12", "#b8322a"


def _outcome(won: bool | None) -> tuple[str, str]:
    if won is True:
        return "won", GOOD
    if won is False:
        return "lost", BAD
    return "—", MUTED


def render_bracket_report(
    *,
    run: AthleteRun,
    competition: str,
    competition_date: str,
    brand: Brand,
    generated: datetime,
    qualification_score: int | None = None,
    qualification_note: str = "",
) -> str:
    """One page: who they beat, who beat them, and where they finished."""
    decided = run.wins + run.losses
    win_rate = f"{100 * run.wins / decided:.0f}%" if decided else "—"
    close = sum(1 for m in run.matches
                if m.margin is not None and abs(m.margin) <= 2)
    shoot_offs = sum(1 for m in run.matches if m.shoot_off)

    tiles = [
        ("Finished", str(run.final_position) if run.final_position else "—",
         run.medal.title() if run.medal else "final position"),
        ("Matches", str(len(run.matches)), "in the bracket"),
        ("Won", f"{run.wins}–{run.losses}", f"{win_rate} of those decided"),
        ("Decided by two or less", str(close), "the swing matches"),
        ("Shoot-offs", str(shoot_offs), "single deciding arrow"),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="label">{escape(label)}</div>'
        f'<div class="value">{escape(value)}</div>'
        f'<div class="sub">{escape(sub)}</div></div>'
        for label, value, sub in tiles)

    rows = []
    for match in run.matches:
        word, colour = _outcome(match.won)
        margin = ("" if match.margin is None
                  else f"{match.margin:+d}")
        rows.append(
            f'<tr><td class="rnd">{escape(match.round)}</td>'
            f'<td class="opp">{escape(match.opponent or "—")}</td>'
            # `line` is already HTML - it carries &ndash; for a missing score.
            f'<td class="sc">{match.line}</td>'
            f'<td class="mg">{escape(margin)}</td>'
            f'<td class="out" style="color:{colour}">{escape(word)}'
            f'{" · shoot-off" if match.shoot_off else ""}</td></tr>')

    score_line = (
        f"{qualification_score}" if qualification_score is not None else "—")
    note = qualification_note or (
        "This event's qualification was shot over a single distance, so there "
        "is no 720 total. The score is recorded and is a true account of what "
        "was shot; it is not comparable with any other round in the archive, "
        "and is deliberately excluded from every ranking, benchmark and "
        "average. The bracket below is comparable: every archer in it faced "
        "the same field over the same distance on the same day."
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>{escape(run.name)} — {escape(competition)}</title>
<style>{BRACKET_REPORT_CSS}</style></head><body>
  <article class="page">
    <header class="ph">
      <div>
        <h1>{escape(run.name)}</h1>
        <div class="meta">{escape(run.aai_id)} · {escape(run.event)}</div>
      </div>
      <div class="ph-right">
        <div class="kind">Bracket report</div>
        <div class="comp">{escape(competition)}</div>
        <div class="comp">{escape(competition_date)}</div>
      </div>
    </header>

    <section class="band">
      <div class="band-h">Why this page is not the usual one</div>
      <p>{escape(note)}</p>
      <div class="qual">Qualification, single distance:
        <b>{escape(score_line)}</b></div>
    </section>

    <div class="tiles">{tile_html}</div>

    <section>
      <h2>Every match, in order</h2>
      <table class="matches">
        <thead><tr><th>Round</th><th>Opponent</th><th>Score</th>
          <th>Margin</th><th>Result</th></tr></thead>
        <tbody>{"".join(rows) or
                '<tr><td colspan="5" class="none">No match on record.</td></tr>'}
        </tbody>
      </table>
    </section>

    <footer class="pf">{escape(brand.long_name)} · {escape(brand.byline)}
      · generated {generated:%d %B %Y}</footer>
  </article>
</body></html>"""


BRACKET_REPORT_CSS = f"""
@page {{ size: A4; margin: 14mm 13mm 12mm 13mm; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; color: {INK}; background: #fff;
  font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
  font-size: 10pt; line-height: 1.45;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.ph {{ display: flex; justify-content: space-between; align-items: flex-end;
  border-bottom: 2px solid {GOLD}; padding-bottom: 3mm; }}
.ph h1 {{ font-size: 20pt; margin: 0; letter-spacing: -.4px; }}
.meta {{ font-size: 9pt; color: {SECONDARY}; margin-top: 1mm; }}
.ph-right {{ text-align: right; }}
.kind {{ font-size: 7.6pt; text-transform: uppercase; letter-spacing: 1.4px;
  color: {ACCENT}; font-weight: 600; }}
.comp {{ font-size: 8.6pt; color: {SECONDARY}; }}

.band {{ background: {ACCENT_SOFT}; border-left: 3px solid {ACCENT};
  padding: 4mm 5mm; margin: 5mm 0; }}
.band-h {{ font-size: 7.6pt; text-transform: uppercase; letter-spacing: .9px;
  color: {ACCENT}; font-weight: 600; margin-bottom: 2mm; }}
.band p {{ margin: 0; font-size: 9.2pt; line-height: 1.6; color: {SECONDARY}; }}
.qual {{ margin-top: 3mm; font-size: 9.2pt; color: {SECONDARY}; }}
.qual b {{ font-size: 13pt; color: {INK}; }}

.tiles {{ display: flex; gap: 4mm; margin: 6mm 0; }}
.tile {{ flex: 1; background: {PANEL}; border: 1px solid {RULE};
  padding: 3mm; text-align: center; }}
.tile .label {{ font-size: 6.8pt; text-transform: uppercase;
  letter-spacing: .6px; color: {MUTED}; }}
.tile .value {{ font-size: 17pt; font-weight: 600; line-height: 1.2; }}
.tile .sub {{ font-size: 7pt; color: {MUTED}; }}

h2 {{ font-size: 11pt; margin: 6mm 0 2mm; }}
.matches {{ width: 100%; border-collapse: collapse; font-size: 9.4pt; }}
.matches th {{ text-align: left; font-size: 7.2pt; text-transform: uppercase;
  letter-spacing: .6px; color: {MUTED}; font-weight: 600;
  border-bottom: 1px solid {RULE}; padding: 0 3mm 1.6mm 0; }}
.matches td {{ padding: 2.2mm 3mm 2.2mm 0; border-bottom: 1px solid #f1ece0; }}
.matches td.rnd {{ width: 26mm; color: {SECONDARY}; }}
.matches td.opp {{ font-weight: 600; }}
.matches td.sc, .matches td.mg {{ width: 18mm; text-align: right;
  font-variant-numeric: tabular-nums; }}
.matches td.out {{ width: 32mm; font-weight: 600; }}
.matches td.none {{ color: {MUTED}; font-style: italic; }}

.pf {{ position: fixed; bottom: 6mm; left: 0; right: 0; text-align: center;
  font-size: 7.4pt; color: {MUTED}; }}
"""
