"""The parts of a competition the qualification report does not cover.

The squad briefing in :mod:`reporting.render` is about qualification: ratings,
history, benchmarks, the level-wise table. That is most of a report and it is
deliberately not touched here. What it never had is the rest of the
competition - who the archer met in the bracket, how far they went, where they
finished - and the conditions the whole thing was shot in.

Those three sections live here, in the same visual language, and are appended
to the existing report rather than replacing anything in it.

**Where the numbers come from.** Qualification analysis is built from the
source PDF, because that is what the rating and history machinery needs. These
sections are built from Postgres instead, and on purpose: the elimination
master has been through the correction chain - misprinted ids fixed, missing
ids filled, identity pins applied - so a name in a bracket here is the person
the archive has settled on. :mod:`reporting.elimination` can read brackets
straight from a PDF and was written to do exactly this job, but it matches
squad members by name alone, which is the weaker of the two routes now that a
corrected database exists.

**Nothing here invents a result.** An athlete with no bracket appearance is
shown as not having shot one; a competition with no final placings loses the
section rather than gaining a guess.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape

__all__ = [
    "NearMiss",
    "MatchLine", "AthleteRun", "Placing", "DayConditions", "CompetitionExtras",
    "single_distance_section",
    "EXTRAS_CSS", "extras_sections", "extras_count",
]


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _proper(text: str) -> str:
    """Hold a name out of translation. See `reporting.i18n`."""
    return f'<span translate="no">{_e(text)}</span>'


@dataclass(slots=True)
class MatchLine:
    round: str
    opponent: str
    score_for: int | None
    score_against: int | None
    won: bool | None
    shoot_off: bool = False

    @property
    def line(self) -> str:
        left = "&ndash;" if self.score_for is None else self.score_for
        right = "&ndash;" if self.score_against is None else self.score_against
        return f"{left}&ndash;{right}"

    @property
    def margin(self) -> int | None:
        if self.score_for is None or self.score_against is None:
            return None
        return self.score_for - self.score_against


@dataclass(slots=True)
class AthleteRun:
    """One athlete's bracket in one event."""

    name: str
    aai_id: str
    event: str
    seed: int | None = None
    entries: int | None = None
    matches: list[MatchLine] = field(default_factory=list)
    final_position: int | None = None
    medal: str | None = None
    #: False when the athlete placed in the top four but the deciding rounds
    #: are not in the archive.
    bracket_on_record: bool = True
    #: How many matches this competition's format gives every archer who
    #: reaches the bracket, or None where the format has no fixed number.
    expected_matches: int | None = None

    @property
    def short_by(self) -> int:
        """Matches the format implies but the archive does not hold."""
        if self.expected_matches is None or not self.matches:
            return 0
        return max(0, self.expected_matches - len(self.matches))

    @property
    def wins(self) -> int:
        return sum(1 for m in self.matches if m.won)

    @property
    def losses(self) -> int:
        return sum(1 for m in self.matches if m.won is False)

    @property
    def furthest(self) -> str:
        return self.matches[-1].round if self.matches else "&ndash;"

    @property
    def movement(self) -> int | None:
        if self.seed is None or self.final_position is None:
            return None
        return self.seed - self.final_position


@dataclass(slots=True)
class Placing:
    name: str
    event: str
    seed: int | None
    final_position: int | None
    medal: str | None

    @property
    def movement(self) -> int | None:
        if self.seed is None or self.final_position is None:
            return None
        return self.seed - self.final_position


@dataclass(slots=True)
class DayConditions:
    day: str
    temperature_c: float | None
    humidity_pct: float | None
    wind_kmh: float | None
    wind_gust_kmh: float | None
    wind_direction: str
    rain_mm: float | None


@dataclass(slots=True)
class NearMiss:
    """A squad entry that qualified but did not make the bracket.

    Worth a section of its own. "No squad member reached the knockout" is a
    fact a coach can do nothing with; "two of them tied the cut score and lost
    the shoot-off" is a fact about a single arrow under pressure, which they
    can.
    """

    name: str
    aai_id: str
    event: str
    total: int
    listed: int          # position by score, ties sharing a number
    cut_score: int       # the lowest score that did reach the bracket
    field: int
    bracket_size: int
    #: The arrow that settled a tie, where the page recorded one. Its presence
    #: is the evidence a shoot-off happened; equal scores alone cannot show it.
    shoot_off_arrow: int | None = None

    @property
    def margin(self) -> int:
        """Points behind the cut. Zero means a shoot-off decided it."""
        return max(0, self.cut_score - self.total)

    @property
    def lost_shoot_off(self) -> bool:
        """Tied the cut and lost the extra arrow.

        The marker settles it where the page printed one. Falling back to the
        scores alone is right for the rest: two archers on the same total, one
        in the bracket and one out, were separated by something, and a
        shoot-off is what separates them.
        """
        if self.shoot_off_arrow is not None:
            return True
        return self.total >= self.cut_score

    @property
    def verdict(self) -> str:
        if self.lost_shoot_off:
            return "tied the cut, lost in shoot-off"
        if self.margin <= 3:
            return f"{self.margin} point{'' if self.margin == 1 else 's'} short"
        return f"{self.margin} points short"


@dataclass(slots=True)
class CompetitionExtras:
    """Everything these sections need, or clear reasons they are absent."""

    runs: list[AthleteRun] = field(default_factory=list)
    near_misses: list[NearMiss] = field(default_factory=list)
    #: (name, aai_id, event, score) for entrants whose round has no total.
    #: name, AAI id, event, the single-distance score, qualification rank.
    single_distance: list[tuple[str, str, str, int | None, int | None]] = field(
        default_factory=list)
    placings: list[Placing] = field(default_factory=list)
    days: list[DayConditions] = field(default_factory=list)
    place: str = ""
    #: The competition's format, and how many matches it gives each archer.
    competition_type: str = ""
    expected_matches: int | None = None
    weather_note: str = ""
    window: str = "08:00-17:00"

    @property
    def has_brackets(self) -> bool:
        return any(run.matches for run in self.runs)

    @property
    def has_near_misses(self) -> bool:
        return bool(self.near_misses)

    @property
    def has_single_distance(self) -> bool:
        return bool(self.single_distance)

    @property
    def has_placings(self) -> bool:
        return bool(self.placings)

    @property
    def has_weather(self) -> bool:
        return bool(self.days)

    @property
    def incomplete_runs(self) -> list[AthleteRun]:
        """Entries holding fewer matches than the format plays."""
        return [run for run in self.runs if run.short_by]

    @property
    def medals(self) -> dict[str, int]:
        tally = {"Gold": 0, "Silver": 0, "Bronze": 0}
        for placing in self.placings:
            if placing.medal in tally:
                tally[placing.medal] += 1
        return tally


#: Styles for these sections only. Kept beside the markup that uses them so the
#: main stylesheet stays the qualification report's, and appended after it so
#: the shared variables are already defined.
EXTRAS_CSS = """
.nearmiss { width: 100%; border-collapse: collapse; margin-top: 3mm;
  font-size: 9pt; }
.nearmiss th { text-align: left; font-size: 7.4pt; text-transform: uppercase;
  letter-spacing: .6px; color: #8d8677; font-weight: 600;
  border-bottom: 1px solid #e8e3d6; padding: 0 3mm 1.4mm 0; }
.nearmiss td { padding: 1.8mm 3mm 1.8mm 0; border-bottom: 1px solid #f1ece0; }
.nearmiss td.who { font-weight: 600; }
.nearmiss td.num { text-align: right; font-variant-numeric: tabular-nums; }
.nearmiss td.verdict { color: #5b564c; }
.nearmiss td.verdict.tie { color: #b8322a; font-weight: 600; }

.runs { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; margin-top: 3mm; }
.run { border: 0.3mm solid var(--rule); border-radius: 1.4mm; padding: 3mm 3.4mm;
       break-inside: avoid; }
.run .rn { font-weight: 700; font-size: 10.4pt; }
.run .re { color: var(--muted); font-size: 8.2pt; text-transform: uppercase;
           letter-spacing: 0.6px; margin-top: 0.6mm; }
.run .rmeta { color: var(--secondary); font-size: 8.4pt; margin-top: 1.4mm; }
.path { margin-top: 2.4mm; }
.step { display: flex; align-items: baseline; gap: 2mm; padding: 1.2mm 0;
        border-top: 0.2mm dotted var(--rule); font-size: 8.8pt; }
.step:first-child { border-top: none; }
.step .rd { width: 17mm; color: var(--muted); font-size: 8pt;
            text-transform: uppercase; letter-spacing: 0.4px; }
.step .op { flex: 1; }
.step .sc { font-variant-numeric: tabular-nums; font-weight: 700; width: 13mm;
            text-align: right; }
.step .oc { width: 15mm; text-align: right; font-weight: 700; font-size: 8pt; }
.step.w .oc { color: var(--good); }
.step.l .oc { color: var(--bad); }
.medal-pill { display: inline-block; padding: 0.4mm 2mm; border-radius: 2mm;
              font-size: 8pt; font-weight: 700; }
.medal-pill.gold { background: var(--gold-soft); color: var(--gold-dark); }
.medal-pill.silver { background: #eeeeee; color: #6f6f6f; }
.medal-pill.bronze { background: #f6e9dd; color: #9a6337; }
.wx { display: flex; gap: 3mm; flex-wrap: wrap; margin: 2mm 0 3mm; }
.wx .w { flex: 1 1 26mm; background: var(--panel); border: 0.3mm solid var(--rule);
         border-radius: 1.4mm; padding: 2.6mm 3mm; }
.wx .w .v { font-size: 14pt; font-weight: 700; color: var(--accent);
            font-variant-numeric: tabular-nums; }
.wx .w .l { font-size: 7.6pt; text-transform: uppercase; letter-spacing: 0.6px;
            color: var(--muted); margin-top: 0.6mm; }
"""


def _medal_pill(medal: str | None) -> str:
    if not medal:
        return "&ndash;"
    return (f'<span class="medal-pill {medal.lower()}">{_e(medal)}</span>')


def _movement(value: int | None) -> str:
    if value is None:
        return "&ndash;"
    if value > 0:
        return f'<span class="up">&#9650; {value}</span>'
    if value < 0:
        return f'<span class="down">&#9660; {abs(value)}</span>'
    return "0"


def _run_card(run: AthleteRun) -> str:
    steps = []
    for match in run.matches:
        css = "w" if match.won else ("l" if match.won is False else "")
        outcome = ("Match won" if match.won
                   else ("Match lost" if match.won is False else "&ndash;"))
        shoot = ' <span class="badge neutral">shoot-off</span>' if match.shoot_off else ""
        steps.append(
            f'<div class="step {css}"><div class="rd">{_e(match.round)}</div>'
            f'<div class="op">{_proper(match.opponent)}{shoot}</div>'
            f'<div class="sc">{match.line}</div>'
            f'<div class="oc">{outcome}</div></div>')

    if not steps:
        steps.append('<div class="step"><div class="op">'
                     "Did not shoot an elimination match.</div></div>")

    seed = (f"Seed {run.seed}" + (f" of {run.entries}" if run.entries else "")
            if run.seed else "Seed not recorded")
    counted = ""
    if run.short_by:
        counted = (f'<div class="note">{len(run.matches)} of the '
                   f"{run.expected_matches} matches this format plays are on "
                   f"record for this archer. The others were either byes, "
                   f"which are never written down, or are missing from the "
                   f"archive - the sheet does not say which.</div>")
    finish = (f"Finished {run.final_position}" if run.final_position
              else "No final placing recorded")
    note = ""
    if not run.bracket_on_record and run.final_position is not None:
        note = ('<div class="note">The source document does not print the '
                "rounds that decided the top four, so the matches above do "
                "not by themselves account for this placing. The placing is "
                "as published.</div>")

    return (
        f'<div class="run"><div class="rn">{_proper(run.name)}</div>'
        f'<div class="re">{_e(run.event)}</div>'
        f'<div class="rmeta">{_e(seed)} &middot; {_e(finish)} &middot; '
        f"{run.wins}W&ndash;{run.losses}L {_medal_pill(run.medal)}</div>"
        f'<div class="path">{"".join(steps)}</div>{counted}{note}</div>')


def _single_distance_section(extras: CompetitionExtras, mark: str,
                             number: int) -> str:
    """Entrants whose qualification cannot be compared, and why.

    These archers are absent from every table built on the qualification
    analysis, because that analysis needs a total and theirs does not exist.
    Absent without explanation reads as "did not enter", which is the opposite
    of true - one of them finished fifth. So they are listed here with the
    score they actually shot and a plain statement of what it is not.
    """
    rows = extras.single_distance
    if not rows:
        return ""

    # Placings key on the printed name; there is no id on them.
    placings = {p.name: p for p in extras.placings} if extras.placings else {}
    body = []
    for name, aai_id, event, score, rank in sorted(rows,
                                                   key=lambda r: -(r[3] or 0)):
        placed = placings.get(name)
        finish = (f"{placed.final_position}"
                  if placed and placed.final_position else "&mdash;")
        # The score cannot be compared; the rank can. The document ranked
        # these archers against the field that shot the same single distance,
        # so it says exactly where they came - Paras Hooda 27th - where the
        # score alone says nothing that any other round can be read against.
        body.append(
            f'<tr><td class="who">{_e(name)}</td><td>{_e(event)}</td>'
            f'<td class="num">{"&mdash;" if score is None else score}</td>'
            f'<td class="num">{"&mdash;" if rank is None else rank}</td>'
            f'<td class="num">{finish}</td></tr>')

    return f"""
    <section class="extras">
      <h2>{number}. Entrants whose round cannot be compared</h2>
      <p class="note">This event's qualification was shot over a single
        distance rather than the standard two, so there is no 720 total. The
        scores below are a true record of what was shot and are held in the
        archive; they are excluded from every ranking, benchmark and average
        in this report and elsewhere, because a single-distance score and a
        720 are not the same measurement. Their bracket results, which are
        comparable, appear in the sections above.</p>
      <table class="nearmiss">
        <thead><tr><th>Athlete</th><th>Event</th><th>Single distance</th>
          <th>Qualification rank</th><th>Finished</th></tr></thead>
        <tbody>{"".join(body)}</tbody>
      </table>
      {mark}
    </section>"""


def _near_miss_section(extras: CompetitionExtras, mark: str,
                       number: int) -> str:
    """How close the squad came, when none of it reached a bracket."""
    misses = sorted(extras.near_misses, key=lambda m: (m.margin, -m.total))
    if not misses:
        return ""

    shoot_offs = [m for m in misses if m.lost_shoot_off]
    within_three = [m for m in misses if not m.lost_shoot_off and m.margin <= 3]
    closest = misses[0]

    tiles = [
        # Not "none reached the bracket": since this section became one in its
        # own right, others in the squad may have. It counts the ones that
        # missed, and says only that.
        ("Missed the cut", str(len(misses)), "of the squad's entries"),
        ("Closest to the cut", closest.verdict, _shorten_name(closest.name)),
        ("Lost in shoot-off", str(len(shoot_offs)),
         "tied the cut score" if shoot_offs else "none"),
        ("Within three points", str(len(within_three)), "of the last slot"),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="label">{_e(label)}</div>'
        f'<div class="value">{_e(value)}</div><div class="sub">{_e(sub)}</div></div>'
        for label, value, sub in tiles)

    rows = "".join(
        f"<tr><td class=\"who\">{_e(m.name)}</td>"
        f"<td>{_e(m.event)}</td>"
        f"<td class=\"num\">{m.total}</td>"
        f"<td class=\"num\">{m.listed} of {m.field}</td>"
        f"<td class=\"num\">{m.cut_score}</td>"
        f"<td class=\"verdict{' tie' if m.lost_shoot_off else ''}\">"
        f"{_e(m.verdict)}</td></tr>"
        for m in misses)

    note = (
        "A shoot-off decides a tie at the cut: two archers on the same score "
        "shoot again, and the last place in the bracket turns on a single "
        "arrow. The score column cannot show that, and it is a different "
        "thing to work on from the round itself."
        if shoot_offs else
        "The cut is the lowest qualification score that reached the bracket "
        "in that event."
    )

    return f"""
    <section class="extras">
      <h2>{number}. Knockout stage &mdash; how close the squad came</h2>
      <div class="tiles">{tile_html}</div>
      <table class="nearmiss">
        <thead><tr><th>Athlete</th><th>Event</th><th>Score</th>
          <th>Placed</th><th>Cut</th><th>Outcome</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
      <p class="note">{_e(note)}</p>
      {mark}
    </section>"""


def _shorten_name(name: str) -> str:
    parts = name.split()
    return f"{parts[0]} {parts[-1]}" if len(parts) > 2 else name


def _elimination_section(extras: CompetitionExtras, mark: str,
                         number: int) -> str:
    shooters = [run for run in extras.runs if run.matches]
    if not shooters:
        return ""

    total_matches = sum(len(run.matches) for run in shooters)
    wins = sum(run.wins for run in shooters)
    shoot_offs = sum(1 for run in shooters for m in run.matches if m.shoot_off)
    close = sum(1 for run in shooters for m in run.matches
                if m.margin is not None and abs(m.margin) <= 2)

    tiles = [
        ("Entries in the bracket", str(len(shooters)), "of the squad's entries"),
        ("Matches shot", str(total_matches), "across all rounds"),
        ("Matches won", f"{wins} / {total_matches}",
         f"{wins / total_matches:.0%} win rate" if total_matches else ""),
        ("Decided by two points or less", str(close), "the swing matches"),
        ("Shoot-offs", str(shoot_offs), "single deciding arrow"),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="label">{_e(label)}</div>'
        f'<div class="value">{value}</div><div class="sub">{_e(sub)}</div></div>'
        for label, value, sub in tiles)

    # An incomplete bracket must be visible as incomplete. Half a draw shown
    # without comment reads as a short competition rather than a gap in the
    # archive, and a coach would draw the wrong conclusion from it.
    shortfall = ""
    # Deliberately not called "incomplete in the archive". A bracket short of
    # its format is far more often a small field padded with byes - which are
    # never written - than data that was lost, and the rows do not say which.
    # Two calibrations of the validator's equivalent check flagged eighteen
    # brackets between them and every one was complete.
    incomplete = extras.incomplete_runs
    if incomplete:
        missing = sum(run.short_by for run in incomplete)
        expected = extras.expected_matches
        # "1 of the squad's entries holds fewer" - the noun stays plural in
        # this construction; only the verb agrees with the count.
        entries_word = "entries holds" if len(incomplete) == 1 else "entries hold"
        missing_word = ("match is" if missing == 1 else "matches are")
        shortfall = (
            f'<div class="callout info"><p><strong>Not every match this '
            f"format plays is on record.</strong> "
            f"{extras.competition_type or 'This format'} plays {expected} "
            f"matches for every archer who reaches the eliminations, and "
            f"{len(incomplete)} of the squad&#8217;s {entries_word} fewer - "
            f"{missing} {missing_word} unaccounted for.</p>"
            f"<p>A missing match is usually a bye: an archer drawn against an "
            f"empty slot does not shoot, and nothing is written down for it. "
            f"It can also mean the bracket was not fully read. The sheet does "
            f"not distinguish the two, so the matches shown are correct as far "
            f"as they go and the counts below describe what is on record.</p>"
            f"</div>")

    cards = "".join(_run_card(run) for run in shooters)
    quiet = [run for run in extras.runs if not run.matches]
    tail = ""
    if quiet:
        names = ", ".join(f"{run.name} ({run.event})" for run in quiet)
        tail = (f'<p class="note">Did not reach the eliminations: '
                f"{_proper(names)}.</p>")

    return f"""
<section>
  {mark}
  <h2>{number}. Elimination brackets</h2>
  <p class="lead">Every match the squad shot, round by round, with the opponent
  and the scoreline as published.</p>
  {shortfall}
  <div class="tiles">{tile_html}</div>
  <div class="runs">{cards}</div>
  {tail}
</section>"""


def _placings_section(extras: CompetitionExtras, mark: str,
                      number: int) -> str:
    if not extras.has_placings:
        return ""

    tally = extras.medals
    podium = sum(1 for p in extras.placings
                 if p.final_position and p.final_position <= 3)
    climbed = [p for p in extras.placings
               if p.movement is not None and p.movement > 0]

    tiles = [
        ("Gold", str(tally["Gold"]), "first place"),
        ("Silver", str(tally["Silver"]), "second place"),
        ("Bronze", str(tally["Bronze"]), "third place"),
        ("Podium finishes", str(podium), "top three"),
        ("Finished above seeding", str(len(climbed)), "of those placed"),
    ]
    tile_html = "".join(
        f'<div class="tile"><div class="label">{_e(label)}</div>'
        f'<div class="value">{value}</div><div class="sub">{_e(sub)}</div></div>'
        for label, value, sub in tiles)

    ordered = sorted(extras.placings,
                     key=lambda p: (p.final_position is None,
                                    p.final_position or 999))
    # Qualification rank, then where they finished, then the movement
    # between the two - the columns read left to right in the order the
    # sentence does, instead of ending on the number they started from.
    rows = "".join(
        f"<tr><td class='strong'>{_proper(p.name)}</td>"
        f"<td>{_e(p.event)}</td>"
        f"<td class='num'>{p.seed or '&ndash;'}</td>"
        f"<td class='num strong'>{p.final_position or '&ndash;'}</td>"
        f"<td class='num'>{_movement(p.movement)}</td>"
        f"<td>{_medal_pill(p.medal)}</td></tr>"
        for p in ordered)

    return f"""
<section>
  {mark}
  <h2>{number}. Final placings</h2>
  <p class="lead">Where each entry finished, against where qualification
  qualification ranked them. Movement reflects the draw as well as the
  shooting, so it is
  reported as movement and not as improvement.</p>
  <div class="tiles">{tile_html}</div>
  <table>
    <thead><tr><th>Athlete</th><th>Event</th>
      <th class="num">Qualification rank</th><th class="num">Final</th>
      <th class="num">Movement</th><th>Medal</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</section>"""


def _weather_section(extras: CompetitionExtras, mark: str,
                     number: int) -> str:
    if not extras.has_weather:
        note = extras.weather_note or "Conditions were not available."
        return f"""
<section>
  {mark}
  <h2>{number}. Conditions</h2>
  <p class="none">{_e(note)}</p>
  <p class="note">No environmental observation is made anywhere in this report,
  rather than an estimate being substituted.</p>
</section>"""

    temps = [d.temperature_c for d in extras.days if d.temperature_c is not None]
    hums = [d.humidity_pct for d in extras.days if d.humidity_pct is not None]
    winds = [d.wind_kmh for d in extras.days if d.wind_kmh is not None]
    gusts = [d.wind_gust_kmh for d in extras.days if d.wind_gust_kmh is not None]
    rain = [d.rain_mm for d in extras.days if d.rain_mm is not None]

    def mean(values):
        return sum(values) / len(values) if values else None

    band = "unknown"
    peak = max(winds) if winds else None
    if peak is not None:
        band = ("light" if peak < 8 else "moderate" if peak < 16
                else "strong" if peak < 25 else "severe")

    cards = [
        ("Temperature", f"{mean(temps):.0f}&deg;C" if temps else "&ndash;"),
        ("Humidity", f"{mean(hums):.0f}%" if hums else "&ndash;"),
        ("Wind", f"{mean(winds):.0f} km/h" if winds else "&ndash;"),
        ("Peak gust", f"{max(gusts):.0f} km/h" if gusts else "&ndash;"),
        ("Rain", f"{sum(rain):.1f} mm" if rain else "0 mm"),
    ]
    card_html = "".join(
        f'<div class="w"><div class="v">{value}</div>'
        f'<div class="l">{_e(label)}</div></div>' for label, value in cards)

    rows = "".join(
        f"<tr><td class='strong'>{_e(d.day)}</td>"
        f"<td class='num'>{d.temperature_c if d.temperature_c is not None else '&ndash;'}</td>"
        f"<td class='num'>{d.humidity_pct if d.humidity_pct is not None else '&ndash;'}</td>"
        f"<td class='num'>{d.wind_kmh if d.wind_kmh is not None else '&ndash;'}</td>"
        f"<td class='num'>{d.wind_gust_kmh if d.wind_gust_kmh is not None else '&ndash;'}</td>"
        f"<td>{_e(d.wind_direction)}</td>"
        f"<td class='num'>{d.rain_mm if d.rain_mm is not None else '&ndash;'}</td></tr>"
        for d in extras.days)

    reading = {
        "light": "Conditions were calm, so scores can be read with little "
                 "environmental allowance.",
        "moderate": "Wind was noticeable but within the range archers at this "
                    "level shoot in regularly.",
        "strong": "Wind at this strength moves arrows at distance and is the "
                  "condition most likely to widen scoring across the whole "
                  "field. It applied equally to every archer on the line.",
        "severe": "Wind at this strength moves arrows at distance and is the "
                  "condition most likely to widen scoring across the whole "
                  "field. It applied equally to every archer on the line.",
    }.get(band, "")

    return f"""
<section>
  {mark}
  <h2>{number}. Conditions</h2>
  <p class="lead">Observed weather at {_proper(extras.place)}, averaged over
  shooting hours ({_e(extras.window)}) rather than the whole day.</p>
  <div class="wx">{card_html}</div>
  <table>
    <thead><tr><th>Day</th><th class="num">Temperature &deg;C</th>
      <th class="num">Humidity %</th><th class="num">Wind km/h</th>
      <th class="num">Gust km/h</th><th>Wind from</th>
      <th class="num">Rain mm</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <div class="callout info"><p>{_e(reading)}</p>
  <p>Conditions are given as context for the whole field. This report does not
  attribute any individual score to the weather.</p></div>
</section>"""


def extras_count(extras: CompetitionExtras | None) -> int:
    """How many sections these extras will produce.

    The report numbers its headings, so whatever follows has to know how many
    were inserted. A competition with no bracket contributes fewer.
    """
    if extras is None:
        return 0
    # The conditions section is always written - when weather is unavailable it
    # says so, which is the point.
    return (int(extras.has_brackets) + int(extras.has_near_misses)
            + int(extras.has_single_distance) + int(extras.has_placings) + 1)


def single_distance_section(extras: CompetitionExtras | None, mark: str,
                            number: int) -> str:
    """The uncomparable rounds, rendered wherever the report wants them.

    It sits high in the report rather than among the elimination sections,
    because it says which archers the rating tables cannot describe - and a
    reader who meets those tables first has already drawn conclusions from a
    field with four archers silently missing from it.
    """
    if extras is None:
        return ""
    return _single_distance_section(extras, mark, number)


def extras_sections(extras: CompetitionExtras, mark: str,
                    first_number: int = 6, *,
                    include_single_distance: bool = True) -> str:
    """The three sections, numbered on from the report's existing headings."""
    if extras is None:
        return ""
    out: list[str] = []
    number = first_number
    # Near misses are their own section, not a fallback. Three archers
    # reaching the bracket does not make the other six missing it by a
    # shoot-off less worth reporting - at Bokaro both were true at once.
    builders = (_elimination_section, _near_miss_section,
                _placings_section, _weather_section)
    if include_single_distance:
        builders = (_elimination_section, _single_distance_section,
                    *builders[1:])
    for builder in builders:
        html = builder(extras, mark, number)
        if html:
            out.append(html)
            number += 1
    return "".join(out)
