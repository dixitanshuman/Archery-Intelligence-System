"""The figures, drawn as inline SVG.

SVG generated in Python, rather than a plotting library, for three reasons that
all follow from where these charts end up.

*The output is a print PDF.* The report is rendered by headless Chrome, exactly
as ``build_docs_pdf.py`` renders the documentation. Inline SVG is vector all the
way to the page, so a chart stays sharp at any zoom and the whole report remains
one self-contained HTML file with no image assets to lose.

*No new dependency.* matplotlib would be a substantial addition to
``requirements.txt`` for a handful of small figures, and this project is
deliberately built on four runtime packages.

*The charts are small and fixed in form.* Six chart types, each drawn once and
reused per athlete, is exactly the case where hand-drawn SVG is less code than
configuring a plotting library to stop doing things.

Colour follows a validated palette. The three series hues clear colour-vision
separation on an all-pairs check against a white surface, which matters because a
printed report is read by whoever is handed it. Where a hue falls under the 3:1
contrast floor - the aqua benchmark line does - it carries a direct text label
rather than relying on the colour, and every figure is backed by a table
elsewhere in the report, so no value is available only as a colour.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html import escape
from typing import Sequence

from reporting import rules
from reporting.metrics import EntryAnalysis, HistoricalResult

__all__ = [
    "PALETTE",
    "sparkline",
    "timeline_chart",
    "measures_chart",
    "moving_average_chart",
    "benchmark_chart",
    "distribution_chart",
    "squad_scatter_chart",
    "level_summary_chart",
]


class PALETTE:
    """Validated slots, aligned to the organisation's own colours.

    ``CURRENT`` is the coral sampled directly from the VBF logo artwork
    (``#ee5e3b``), which is also the accent colour of the squad's athlete
    management system. Using it for "this competition" ties the data marks to the
    brand without the report inventing a colour of its own.

    The three series clear every colour-vision gate on an all-pairs check against
    a white surface (worst CVD deltaE 8.5, worst normal-vision deltaE 24.0). The
    aqua benchmark sits under the 3:1 contrast floor, so it is *always* drawn with
    a direct text label beside it and never asked to carry meaning by hue alone.
    """

    HISTORY = "#2a78d6"  # blue - previous competitions
    CURRENT = "#ee5e3b"  # VBF coral, sampled from the logo - this competition
    BENCHMARK = "#1baf7a"  # aqua - world benchmark, always directly labelled
    GOOD = "#0ca30c"
    WARNING = "#fab219"
    CRITICAL = "#d03b3b"
    #: Warm neutrals, so chart chrome sits with the gold rather than against it.
    INK = "#2f2c26"
    SECONDARY = "#5b564c"
    MUTED = "#8d8677"
    GRID = "#e8e3d6"
    AXIS = "#c9c1ad"
    SURFACE = "#ffffff"


#: Chart geometry. Widths are the printable column width at A4 with the report's
#: margins, so a figure never overflows the page.
_WIDTH = 720
_HEIGHT = 260
_PAD_LEFT = 52
_PAD_RIGHT = 118
_PAD_TOP = 18
_PAD_BOTTOM = 42


def _svg(body: str, width: int = _WIDTH, height: int = _HEIGHT) -> str:
    return (
        f'<svg class="chart" viewBox="0 0 {width} {height}" width="100%" '
        f'preserveAspectRatio="xMidYMid meet" role="img" '
        f'xmlns="http://www.w3.org/2000/svg">{body}</svg>'
    )


def _text(
    x: float,
    y: float,
    content: str,
    *,
    size: float = 10.0,
    fill: str = PALETTE.SECONDARY,
    anchor: str = "start",
    weight: str = "400",
) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}" '
        f'font-family="Segoe UI, system-ui, sans-serif">{escape(content)}</text>'
    )


def _scale(value: float, low: float, high: float, start: float, end: float) -> float:
    if high == low:
        return (start + end) / 2
    return start + (value - low) * (end - start) / (high - low)


def _bounds(values: Sequence[float], pad_ratio: float = 0.12) -> tuple[float, float]:
    """A y-range with headroom, never starting at zero.

    Qualification scores live in a narrow band near the top of 720. A zero-based
    axis would compress every real difference into a few pixels and make two
    genuinely different performances look identical.
    """
    if not values:
        return 0.0, 720.0
    low, high = min(values), max(values)
    if high == low:
        return low - 20, high + 20
    pad = (high - low) * pad_ratio
    return low - pad, high + pad


def _grid(low: float, high: float, top: float, bottom: float, width: int) -> str:
    """Four hairline gridlines with rounded tick labels."""
    parts = []
    steps = 4
    for index in range(steps + 1):
        value = low + (high - low) * index / steps
        y = _scale(value, low, high, bottom, top)
        parts.append(
            f'<line x1="{_PAD_LEFT}" y1="{y:.1f}" x2="{width - _PAD_RIGHT}" '
            f'y2="{y:.1f}" stroke="{PALETTE.GRID}" stroke-width="1"/>'
        )
        parts.append(
            _text(
                _PAD_LEFT - 8,
                y + 3.5,
                f"{value:.0f}",
                size=9,
                fill=PALETTE.MUTED,
                anchor="end",
            )
        )
    return "".join(parts)


#: Mark shapes a legend key can draw.
_KEY_LINE = "line"
_KEY_DOT = "dot"
_KEY_BAR = "bar"


def _legend(
    keys: Sequence[tuple[str, str, str]],
    x: float,
    y: float,
    *,
    vertical: bool = False,
    gap: float = 132.0,
) -> str:
    """A legend for *keys*, each ``(shape, colour, label)``.

    Every chart in this report carries one whenever it draws more than a single
    kind of mark. Direct labels alone are not enough: they name individual
    points, while a reader still has to be told what the *colours* mean, and a
    printed report gives them nothing to hover over to find out.
    """
    parts: list[str] = []
    for index, (shape, colour, label) in enumerate(keys):
        if vertical:
            key_x, key_y = x, y + index * 14
        else:
            key_x, key_y = x + index * gap, y

        if shape == _KEY_LINE:
            parts.append(
                f'<line x1="{key_x:.1f}" y1="{key_y:.1f}" x2="{key_x + 14:.1f}" '
                f'y2="{key_y:.1f}" stroke="{colour}" stroke-width="2" '
                'stroke-linecap="round"/>'
            )
        elif shape == _KEY_BAR:
            parts.append(
                f'<rect x="{key_x:.1f}" y="{key_y - 4:.1f}" width="12" height="8" '
                f'rx="2" fill="{colour}" opacity="0.55"/>'
            )
        else:
            parts.append(
                f'<circle cx="{key_x + 6:.1f}" cy="{key_y:.1f}" r="4" fill="{colour}" '
                f'stroke="{PALETTE.SURFACE}" stroke-width="1.6"/>'
            )
        parts.append(
            _text(key_x + 19, key_y + 3.2, label, size=8.6, fill=PALETTE.SECONDARY)
        )
    return "".join(parts)


def _no_data(message: str) -> str:
    body = (
        f'<rect x="0" y="0" width="{_WIDTH}" height="120" fill="none"/>'
        + _text(_WIDTH / 2, 64, message, size=11, fill=PALETTE.MUTED, anchor="middle")
    )
    return _svg(body, height=120)


# ---------------------------------------------------------------------------
# 0. Sparkline - the whole record in one line, for the compact athlete card
# ---------------------------------------------------------------------------


def sparkline(entry: EntryAnalysis, width: int = 168, height: int = 26) -> str:
    """The athlete's score history as a single unlabelled trace.

    A sparkline carries shape, not values: whether the record is rising, flat or
    erratic, and where this result sits against it. The numbers themselves are in
    the card beside it and in the squad table, so nothing is available only here.

    The world top-32 line is drawn where it falls inside the range, because "is
    this athlete at international level" is the one comparison worth having
    without reading a number.
    """
    history = list(reversed(entry.history))
    values = [r.score for r in history] + [entry.current_score]
    if len(values) < 2:
        return (
            f'<svg class="spark" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" xmlns="http://www.w3.org/2000/svg">'
            + _text(width / 2, height / 2 + 3, "no prior results", size=8,
                    fill=PALETTE.MUTED, anchor="middle")
            + "</svg>"
        )

    low, high = _bounds(values, 0.18)
    last = len(values) - 1
    xs = [_scale(i, 0, last, 3, width - 3) for i in range(len(values))]
    ys = [_scale(v, low, high, height - 4, 4) for v in values]

    parts: list[str] = []

    benchmark = entry.benchmark
    if benchmark and benchmark.elite_threshold is not None and low <= benchmark.elite_threshold <= high:
        y = _scale(benchmark.elite_threshold, low, high, height - 4, 4)
        parts.append(
            f'<line x1="0" y1="{y:.1f}" x2="{width}" y2="{y:.1f}" '
            f'stroke="{PALETTE.BENCHMARK}" stroke-width="1.4" opacity="0.8"/>'
        )

    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    parts.append(
        f'<polyline points="{path}" fill="none" stroke="{PALETTE.HISTORY}" '
        'stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    parts.append(
        f'<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3.4" '
        f'fill="{PALETTE.CURRENT}" stroke="{PALETTE.SURFACE}" stroke-width="1.6"/>'
    )
    return (
        f'<svg class="spark" viewBox="0 0 {width} {height}" width="{width}" '
        f'height="{height}" xmlns="http://www.w3.org/2000/svg">'
        + "".join(parts)
        + "</svg>"
    )


# ---------------------------------------------------------------------------
# 1. Qualification score timeline
# ---------------------------------------------------------------------------


def timeline_chart(entry: EntryAnalysis) -> str:
    """Every competition over time, with this one highlighted.

    A single series, so no legend box: the caption names what is plotted. The
    current competition is the only labelled point, because labelling every point
    would bury the one the reader is here for.
    """
    history = list(reversed(entry.history))  # oldest first
    if not history:
        return _no_data("No prior competitions at this distance to plot.")

    points: list[tuple[date, float]] = [(r.day, r.score) for r in history]
    points.append((entry.entry.competition.day, entry.current_score))

    days = [(p[0] - points[0][0]).days for p in points]
    values = [p[1] for p in points]
    low, high = _bounds(values)
    span = max(days) or 1

    plot_left, plot_right = _PAD_LEFT, _WIDTH - _PAD_RIGHT
    plot_top, plot_bottom = _PAD_TOP, _HEIGHT - _PAD_BOTTOM

    xs = [_scale(d, 0, span, plot_left, plot_right) for d in days]
    ys = [_scale(v, low, high, plot_bottom, plot_top) for v in values]

    parts = [_grid(low, high, plot_top, plot_bottom, _WIDTH)]

    # Benchmark reference, directly labelled because the hue is under 3:1.
    benchmark = entry.benchmark
    if benchmark and benchmark.elite_threshold is not None and low <= benchmark.elite_threshold <= high:
        y = _scale(benchmark.elite_threshold, low, high, plot_bottom, plot_top)
        parts.append(
            f'<line x1="{plot_left}" y1="{y:.1f}" x2="{plot_right}" y2="{y:.1f}" '
            f'stroke="{PALETTE.BENCHMARK}" stroke-width="2"/>'
        )
        parts.append(
            _text(
                plot_right + 8,
                y + 3.5,
                f"World top-32  {benchmark.elite_threshold:.0f}",
                size=9,
                fill=PALETTE.SECONDARY,
            )
        )

    # History polyline, then the segment into the current competition.
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs[:-1], ys[:-1]))
    if len(xs) > 2:
        parts.append(
            f'<polyline points="{path}" fill="none" stroke="{PALETTE.HISTORY}" '
            'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        )
    parts.append(
        f'<line x1="{xs[-2]:.1f}" y1="{ys[-2]:.1f}" x2="{xs[-1]:.1f}" '
        f'y2="{ys[-1]:.1f}" stroke="{PALETTE.CURRENT}" stroke-width="2" '
        'stroke-linecap="round"/>'
    )

    for x, y in zip(xs[:-1], ys[:-1]):
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{PALETTE.HISTORY}" '
            f'stroke="{PALETTE.SURFACE}" stroke-width="2"/>'
        )
    parts.append(
        f'<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="6" fill="{PALETTE.CURRENT}" '
        f'stroke="{PALETTE.SURFACE}" stroke-width="2"/>'
    )
    parts.append(
        _text(
            min(xs[-1] + 12, _WIDTH - _PAD_RIGHT + 6),
            ys[-1] - 9,
            f"This competition  {entry.current_score:.0f}",
            size=10,
            fill=PALETTE.INK,
            weight="600",
        )
    )

    # Date axis: first and last only. Intermediate ticks collide at this width.
    parts.append(
        f'<line x1="{plot_left}" y1="{plot_bottom}" x2="{plot_right}" '
        f'y2="{plot_bottom}" stroke="{PALETTE.AXIS}" stroke-width="1"/>'
    )
    parts.append(_text(plot_left, plot_bottom + 15, f"{points[0][0]:%b %Y}", size=9, fill=PALETTE.MUTED))
    parts.append(
        _text(plot_right, plot_bottom + 15, f"{points[-1][0]:%b %Y}", size=9, fill=PALETTE.MUTED, anchor="end")
    )
    parts.append(
        _text(
            (plot_left + plot_right) / 2,
            plot_bottom + 15,
            f"{len(history)} prior competition(s) + this one",
            size=9,
            fill=PALETTE.MUTED,
            anchor="middle",
        )
    )

    legend_keys = [
        (_KEY_LINE, PALETTE.HISTORY, "Previous competitions"),
        (_KEY_DOT, PALETTE.CURRENT, "This competition"),
    ]
    if benchmark and benchmark.elite_threshold is not None and low <= benchmark.elite_threshold <= high:
        legend_keys.append((_KEY_LINE, PALETTE.BENCHMARK, "World top-32 standard"))
    parts.append(_legend(legend_keys, plot_left, plot_bottom + 32))

    return _svg("".join(parts), height=_HEIGHT + 14)


# ---------------------------------------------------------------------------
# 2. Current vs Peak vs Form vs Consistency
# ---------------------------------------------------------------------------


def measures_chart(entry: EntryAnalysis) -> str:
    """Column chart of the four headline scores, current highlighted."""
    metrics = entry.metrics
    if metrics is None:
        return _no_data("No metrics available.")

    bars: list[tuple[str, float | None, str]] = [
        ("Current", entry.current_score, PALETTE.CURRENT),
        ("Peak", metrics.peak, PALETTE.HISTORY),
        ("Form", metrics.form, PALETTE.HISTORY),
        ("Consistency", metrics.consistency, PALETTE.HISTORY),
    ]
    present = [(label, value, colour) for label, value, colour in bars if value is not None]
    if not present:
        return _no_data("No metrics available.")

    values = [v for _, v, _ in present]
    low, high = _bounds(values, 0.30)
    low = min(low, min(values) - 8)

    height = 230
    plot_top, plot_bottom = 20, height - 46
    plot_left, plot_right = _PAD_LEFT, _WIDTH - _PAD_RIGHT

    parts = [_grid(low, high, plot_top, plot_bottom, _WIDTH)]

    slot = (plot_right - plot_left) / len(present)
    bar_width = min(24.0, slot * 0.42)

    for index, (label, value, colour) in enumerate(present):
        centre = plot_left + slot * (index + 0.5)
        y = _scale(value, low, high, plot_bottom, plot_top)
        x = centre - bar_width / 2
        parts.append(
            f'<path d="M{x:.1f},{plot_bottom:.1f} L{x:.1f},{y + 4:.1f} '
            f'Q{x:.1f},{y:.1f} {x + 4:.1f},{y:.1f} L{x + bar_width - 4:.1f},{y:.1f} '
            f'Q{x + bar_width:.1f},{y:.1f} {x + bar_width:.1f},{y + 4:.1f} '
            f'L{x + bar_width:.1f},{plot_bottom:.1f} Z" fill="{colour}"/>'
        )
        parts.append(
            _text(centre, y - 7, f"{value:.0f}", size=10.5, fill=PALETTE.INK, anchor="middle", weight="600")
        )
        parts.append(
            _text(centre, plot_bottom + 18, label, size=10, fill=PALETTE.SECONDARY, anchor="middle")
        )

    parts.append(
        f'<line x1="{plot_left}" y1="{plot_bottom}" x2="{plot_right}" '
        f'y2="{plot_bottom}" stroke="{PALETTE.AXIS}" stroke-width="1"/>'
    )
    parts.append(
        _legend(
            [
                (_KEY_BAR, PALETTE.CURRENT, "This competition"),
                (_KEY_BAR, PALETTE.HISTORY, "Measures from previous competitions"),
            ],
            plot_left,
            height - 22,
            gap=180,
        )
    )
    parts.append(
        _text(
            plot_left,
            height - 6,
            f"Peak = best {rules_best(entry.category)} · "
            f"Form = {form_rule(entry.category)} · "
            f"Consistency = {consistency_caption(entry.category, entry.competition_count)}",
            size=8.6,
            fill=PALETTE.MUTED,
        )
    )
    return _svg("".join(parts), height=height + 12)


def rules_best(category: str | None = None) -> int:
    """How many of the best scores Peak averages, for *category* (senior if none)."""
    from analysis.scoring import current_model

    return current_model().peak_for(category)


def rules_latest(category: str | None = None) -> int:
    """How many scores Form averages, for *category* (senior if none)."""
    from analysis.scoring import current_model

    return current_model().form_for(category)


def _form_kind_and_window() -> tuple[str, str]:
    """Form's selection ("best" or "latest") and its window wording, from the model.

    v2 takes the best scores of a rolling window; v1 took the latest with no
    window. Reading both from the model keeps the prose true under either.
    """
    from analysis.scoring import current_model

    model = current_model()
    days = model.form_window_days
    if days is None:
        return model.form_selects, ""
    return model.form_selects, f" in the last {_window_span(days)}"


def _window_span(days: int) -> str:
    """A window length as prose: 365 days is "12 months"."""
    months = round(days / 30.44)
    return f"{months} months" if abs(days - months * 30.44) < 6 else f"{days} days"


def form_absent_note() -> str:
    """Why Form is blank, for its tile: nothing inside the window, or no history."""
    from analysis.scoring import current_model

    days = current_model().form_window_days
    if days is None:
        return "no prior results"
    return f"no result in {_window_span(days)}"


def form_rule(category: str | None = None) -> str:
    """Form's rule for one athlete, e.g. ``best 4 in the last 12 months``."""
    kind, window = _form_kind_and_window()
    return f"{kind} {rules_latest(category)}{window}"


def form_rule_by_category() -> str:
    """Form's rule for a mixed squad, e.g. ``best 4 for a senior ... in the last 12 months``.

    Wording follows the model, like :func:`rule_by_category`, so the page states
    what the arithmetic does.
    """
    kind, window = _form_kind_and_window()
    return f"{kind} {rule_by_category('form')}{window}"


def _by_category(pick) -> str:
    """*pick* (category -> int) as prose, joining categories that share a value.

    ``8 for a senior, 6 for under-21, 4 for under-18``; one bare number when the
    same value applies to everybody.
    """
    from analysis.categories import SENIOR_CATEGORY, U18, U21

    names = ((SENIOR_CATEGORY, "a senior"), (U21, "under-21"), (U18, "under-18"))

    grouped: list[tuple[int, list[str]]] = []
    for category, name in names:
        n = pick(category)
        if grouped and grouped[-1][0] == n:
            grouped[-1][1].append(name)
        else:
            grouped.append((n, [name]))
    if len(grouped) == 1:
        return str(grouped[0][0])
    return ", ".join(f"{n} for {' and '.join(who)}" for n, who in grouped)


def rule_by_category(measure: str) -> str:
    """How many scores *measure* ("peak" or "form") takes, category by category.

    For a page that covers a mixed squad, where no single number is right. Built
    from the selected model so the prose cannot drift from the arithmetic, e.g.
    ``8 for a senior, 6 for under-21, 4 for under-18``. Categories that share a
    count are joined.
    """
    from analysis.scoring import current_model

    model = current_model()
    return _by_category(model.peak_for if measure == "peak" else model.form_for)


def consistency_minimum(category: str | None = None) -> int:
    """The fewest scores at which Consistency is reported, for *category*.

    Found by asking the model rather than assuming the trim removes nothing at
    small counts, so it stays right for any trim fraction.
    """
    from analysis.scoring import current_model

    model = current_model()
    need = model.min_kept_for(category)
    n = max(need, 1)
    while n - 2 * int(n * model.trim_fraction) < need:
        n += 1
    return n


def _consistency_trim_text() -> str:
    """The trim as prose, or empty when Consistency uses every score."""
    from analysis.scoring import current_model

    fraction = current_model().trim_fraction
    if fraction <= 0:
        return ""
    return f"{fraction * 100:g}%"


def consistency_rule(category: str | None = None) -> str:
    """Consistency's rule for one athlete, as a phrase to follow "mean of".

    v2: ``the scores left after the highest and lowest 10% are dropped, and not
    reported below 4 scores``. v1: ``every score``. Read from the model so the
    prose follows the arithmetic under either.
    """
    trim = _consistency_trim_text()
    base = (
        f"the scores left after the highest and lowest {trim} are dropped"
        if trim
        else "every score"
    )
    need = consistency_minimum(category)
    return base if need <= 1 else f"{base}, and not reported below {need} scores"


def consistency_rule_by_category() -> str:
    """Consistency's rule for a mixed squad, as a phrase to follow "mean of"."""
    trim = _consistency_trim_text()
    base = (
        f"the scores left after the highest and lowest {trim} are dropped"
        if trim
        else "every score"
    )
    need = _by_category(consistency_minimum)
    if need == "1":
        return base
    if need.isdigit():
        return f"{base}, and not reported below {need} scores"
    return f"{base}, and not reported without enough scores: {need}"


def consistency_caption(category: str | None, prior_count: int) -> str:
    """The short chart caption for Consistency (short, so the caption line fits)."""
    trim = _consistency_trim_text()
    if not trim:
        return f"all {prior_count} prior result(s)"
    need = consistency_minimum(category)
    return f"mean without the highest and lowest {trim}, blank below {need}"


# ---------------------------------------------------------------------------
# 3. Moving average
# ---------------------------------------------------------------------------


def moving_average_chart(entry: EntryAnalysis, window: int = 3) -> str:
    """Raw scores with a rolling mean over them, showing the underlying level."""
    history = list(reversed(entry.history))
    series = [r.score for r in history] + [entry.current_score]
    if len(series) < window + 1:
        return _no_data(
            f"A {window}-competition moving average needs at least {window + 1} "
            f"results; {len(series)} available."
        )

    rolling: list[float | None] = []
    for index in range(len(series)):
        if index + 1 < window:
            rolling.append(None)
        else:
            chunk = series[index + 1 - window : index + 1]
            rolling.append(sum(chunk) / len(chunk))

    low, high = _bounds(series + [v for v in rolling if v is not None])
    plot_left, plot_right = _PAD_LEFT, _WIDTH - _PAD_RIGHT
    plot_top, plot_bottom = _PAD_TOP, _HEIGHT - _PAD_BOTTOM
    last = len(series) - 1

    xs = [_scale(i, 0, last or 1, plot_left, plot_right) for i in range(len(series))]
    parts = [_grid(low, high, plot_top, plot_bottom, _WIDTH)]

    for x, value in zip(xs, series):
        y = _scale(value, low, high, plot_bottom, plot_top)
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{PALETTE.HISTORY}" '
            f'opacity="0.45"/>'
        )

    path = " ".join(
        f"{x:.1f},{_scale(v, low, high, plot_bottom, plot_top):.1f}"
        for x, v in zip(xs, rolling)
        if v is not None
    )
    parts.append(
        f'<polyline points="{path}" fill="none" stroke="{PALETTE.CURRENT}" '
        'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
    )

    if rolling[-1] is not None:
        y = _scale(rolling[-1], low, high, plot_bottom, plot_top)
        parts.append(
            f'<circle cx="{xs[-1]:.1f}" cy="{y:.1f}" r="5" fill="{PALETTE.CURRENT}" '
            f'stroke="{PALETTE.SURFACE}" stroke-width="2"/>'
        )
        parts.append(
            _text(plot_right + 8, y + 3.5, f"{rolling[-1]:.0f}", size=10, fill=PALETTE.INK, weight="600")
        )

    parts.append(
        f'<line x1="{plot_left}" y1="{plot_bottom}" x2="{plot_right}" '
        f'y2="{plot_bottom}" stroke="{PALETTE.AXIS}" stroke-width="1"/>'
    )
    parts.append(
        _text(plot_left, plot_bottom + 15, "oldest", size=9, fill=PALETTE.MUTED)
    )
    parts.append(
        _text(plot_right, plot_bottom + 15, "this competition", size=9, fill=PALETTE.MUTED, anchor="end")
    )
    parts.append(
        _legend(
            [
                (_KEY_DOT, PALETTE.HISTORY, "Individual competition result"),
                (_KEY_LINE, PALETTE.CURRENT, f"{window}-competition moving average"),
            ],
            plot_left,
            plot_bottom + 32,
            gap=190,
        )
    )
    return _svg("".join(parts), height=_HEIGHT + 14)


# ---------------------------------------------------------------------------
# 4. Benchmark comparison
# ---------------------------------------------------------------------------


def benchmark_chart(entry: EntryAnalysis) -> str:
    """The current score placed on its category's benchmark scale."""
    benchmark = entry.benchmark
    if benchmark is None or not benchmark.available or not benchmark.anchors:
        return _no_data("No benchmark row for this athlete's category.")

    anchor_scores = [score for _, score in benchmark.anchors]
    low = min(anchor_scores + [entry.current_score]) - 12
    high = max(anchor_scores + [entry.current_score]) + 12

    height = 200
    plot_left, plot_right = _PAD_LEFT, _WIDTH - _PAD_RIGHT
    track_y = 86

    parts: list[str] = []
    parts.append(
        f'<rect x="{plot_left}" y="{track_y - 9}" width="{plot_right - plot_left}" '
        f'height="18" rx="9" fill="#eef3fb"/>'
    )

    # The top three anchors sit within a few points of each other in most
    # categories, so their labels collide at this width. Each label that would
    # overlap its predecessor is lifted to a second row and given a leader line,
    # which keeps it attached to its own tick.
    _MIN_LABEL_GAP = 34.0
    last_label_x = float("-inf")
    raised = False

    for points, score in benchmark.anchors:
        x = _scale(score, low, high, plot_left, plot_right)
        parts.append(
            f'<line x1="{x:.1f}" y1="{track_y - 15}" x2="{x:.1f}" y2="{track_y + 15}" '
            f'stroke="{PALETTE.BENCHMARK}" stroke-width="2"/>'
        )

        raised = (x - last_label_x) < _MIN_LABEL_GAP and not raised
        label_y = track_y - 34 if raised else track_y - 22
        if raised:
            parts.append(
                f'<line x1="{x:.1f}" y1="{track_y - 17}" x2="{x:.1f}" '
                f'y2="{label_y + 3:.1f}" stroke="{PALETTE.AXIS}" stroke-width="0.8"/>'
            )
        parts.append(
            _text(x, label_y, f"{points:.0f} pts", size=9, fill=PALETTE.SECONDARY, anchor="middle")
        )
        parts.append(
            _text(
                x,
                track_y + (44 if raised else 32),
                f"{score:.0f}",
                size=9.5,
                fill=PALETTE.MUTED,
                anchor="middle",
            )
        )
        last_label_x = x

    x = _scale(entry.current_score, low, high, plot_left, plot_right)
    parts.append(
        f'<circle cx="{x:.1f}" cy="{track_y}" r="9" fill="{PALETTE.CURRENT}" '
        f'stroke="{PALETTE.SURFACE}" stroke-width="2"/>'
    )
    parts.append(
        _text(
            x,
            track_y - 40,
            f"{entry.current_score:.0f}  ({benchmark.current_points:.1f} pts)",
            size=11,
            fill=PALETTE.INK,
            anchor="middle",
            weight="600",
        )
    )
    parts.append(
        _legend(
            [
                (_KEY_DOT, PALETTE.CURRENT, "This competition's score"),
                (_KEY_LINE, PALETTE.BENCHMARK, "World benchmark anchor"),
            ],
            plot_left,
            height - 44,
            gap=190,
        )
    )
    parts.append(
        _text(
            plot_left,
            height - 26,
            f"Benchmark row: {benchmark.label}",
            size=9.2,
            fill=PALETTE.SECONDARY,
        )
    )
    parts.append(
        _text(
            plot_left,
            height - 12,
            "Anchors are the mean score of each finishing position across the elite "
            "competitions; 50 points is the world top-32 standard.",
            size=8.6,
            fill=PALETTE.MUTED,
        )
    )
    return _svg("".join(parts), height=height + 16)


# ---------------------------------------------------------------------------
# 5. Score distribution
# ---------------------------------------------------------------------------


def distribution_chart(entry: EntryAnalysis) -> str:
    """Where the scores cluster, and where this one falls in that cluster."""
    scores = [r.score for r in entry.history]
    if len(scores) < rules.CONSISTENCY_MIN_COMPETITIONS:
        return _no_data(
            f"A distribution needs at least {rules.CONSISTENCY_MIN_COMPETITIONS} "
            f"prior results; {len(scores)} available."
        )

    low = min(scores + [entry.current_score]) - 8
    high = max(scores + [entry.current_score]) + 8
    height = 176
    plot_left, plot_right = _PAD_LEFT, _WIDTH - _PAD_RIGHT
    axis_y = 108

    bins = 12
    width_per_bin = (high - low) / bins
    counts = [0] * bins
    for score in scores:
        index = min(int((score - low) / width_per_bin), bins - 1)
        counts[index] += 1
    tallest = max(counts) or 1

    parts: list[str] = []
    slot = (plot_right - plot_left) / bins
    for index, count in enumerate(counts):
        if not count:
            continue
        bar_height = (count / tallest) * 62
        # 2px surface gap between adjacent bars does the separating.
        x = plot_left + slot * index + 1
        parts.append(
            f'<rect x="{x:.1f}" y="{axis_y - bar_height:.1f}" '
            f'width="{slot - 2:.1f}" height="{bar_height:.1f}" rx="3" '
            f'fill="{PALETTE.HISTORY}" opacity="0.55"/>'
        )

    parts.append(
        f'<line x1="{plot_left}" y1="{axis_y}" x2="{plot_right}" y2="{axis_y}" '
        f'stroke="{PALETTE.AXIS}" stroke-width="1"/>'
    )

    consistency = entry.consistency
    metrics = entry.metrics
    if metrics and metrics.consistency is not None:
        x = _scale(metrics.consistency, low, high, plot_left, plot_right)
        parts.append(
            f'<line x1="{x:.1f}" y1="{axis_y - 74}" x2="{x:.1f}" y2="{axis_y + 6}" '
            f'stroke="{PALETTE.BENCHMARK}" stroke-width="2"/>'
        )
        parts.append(
            _text(x, axis_y - 80, f"mean {metrics.consistency:.0f}", size=9, fill=PALETTE.SECONDARY, anchor="middle")
        )

    x = _scale(entry.current_score, low, high, plot_left, plot_right)
    parts.append(
        f'<line x1="{x:.1f}" y1="{axis_y - 74}" x2="{x:.1f}" y2="{axis_y + 12}" '
        f'stroke="{PALETTE.CURRENT}" stroke-width="2.5"/>'
    )
    parts.append(
        f'<circle cx="{x:.1f}" cy="{axis_y + 12}" r="5" fill="{PALETTE.CURRENT}" '
        f'stroke="{PALETTE.SURFACE}" stroke-width="2"/>'
    )
    parts.append(
        _text(x, axis_y + 32, f"this result {entry.current_score:.0f}", size=9.5, fill=PALETTE.INK, anchor="middle", weight="600")
    )

    parts.append(_text(plot_left, axis_y + 20, f"{low:.0f}", size=9, fill=PALETTE.MUTED))
    parts.append(_text(plot_right, axis_y + 20, f"{high:.0f}", size=9, fill=PALETTE.MUTED, anchor="end"))

    parts.append(
        _legend(
            [
                (_KEY_BAR, PALETTE.HISTORY, "Previous results in that score band"),
                (_KEY_LINE, PALETTE.BENCHMARK, "Consistency score"),
                (_KEY_LINE, PALETTE.CURRENT, "This competition"),
            ],
            plot_left,
            axis_y + 48,
            gap=200,
        )
    )
    if consistency and consistency.available:
        parts.append(
            _text(
                plot_left,
                height + 4,
                f"Standard deviation {consistency.deviation:.1f} points over "
                f"{consistency.sample} competitions - {consistency.band.lower()} consistency.",
                size=8.6,
                fill=PALETTE.MUTED,
            )
        )
    return _svg("".join(parts), height=height + 12)


# ---------------------------------------------------------------------------
# Squad-level figures
# ---------------------------------------------------------------------------


def level_summary_chart(groups: Sequence[tuple[str, int, float, float, float]]) -> str:
    """Mean score per category group, with the range each covers.

    *groups* is ``(label, athletes, lowest, mean, highest)``.
    """
    if not groups:
        return _no_data("No category groups to summarise.")

    values = [v for _, _, low, mean, high in groups for v in (low, mean, high)]
    low, high = _bounds(values, 0.08)

    row_height = 34
    height = 46 + row_height * len(groups)
    plot_left, plot_right = 150, _WIDTH - 96

    parts: list[str] = []
    for index, (label, athletes, lowest, mean, highest) in enumerate(groups):
        y = 34 + row_height * index
        x_low = _scale(lowest, low, high, plot_left, plot_right)
        x_high = _scale(highest, low, high, plot_left, plot_right)
        x_mean = _scale(mean, low, high, plot_left, plot_right)

        parts.append(
            _text(plot_left - 12, y + 4, f"{label}", size=10, fill=PALETTE.SECONDARY, anchor="end")
        )
        parts.append(
            f'<line x1="{x_low:.1f}" y1="{y:.1f}" x2="{x_high:.1f}" y2="{y:.1f}" '
            f'stroke="{PALETTE.HISTORY}" stroke-width="6" stroke-linecap="round" opacity="0.30"/>'
        )
        parts.append(
            f'<circle cx="{x_mean:.1f}" cy="{y:.1f}" r="5.5" fill="{PALETTE.HISTORY}" '
            f'stroke="{PALETTE.SURFACE}" stroke-width="2"/>'
        )
        parts.append(
            _text(plot_right + 10, y + 4, f"{mean:.0f}", size=10, fill=PALETTE.INK, weight="600")
        )
        parts.append(
            _text(plot_left - 12, y + 15, f"{athletes} entry/entries", size=8, fill=PALETTE.MUTED, anchor="end")
        )

    parts.append(
        _legend(
            [
                (_KEY_LINE, PALETTE.HISTORY, "Lowest to highest score in the category"),
                (_KEY_DOT, PALETTE.HISTORY, "Category mean"),
            ],
            plot_left - 138,
            14,
            gap=250,
        )
    )
    return _svg("".join(parts), height=height + 6)


def squad_scatter_chart(entries: Sequence[EntryAnalysis]) -> str:
    """Each entry's score against its one-year average.

    The diagonal is "matched the year's standard". Above it is a score better
    than the year, below it a shortfall - which makes the squad's overall
    direction readable at a glance without ranking anyone.

    The colours are the comparison's own direction, so the legend's counts are
    the same improved / declined figures the overview tiles report and the two
    cannot drift apart.
    """
    plotted = [
        e
        for e in entries
        if e.one_year_comparison and e.one_year_comparison.available
    ]
    if len(plotted) < 2:
        return _no_data(
            "A squad comparison needs at least two athletes with a one-year average."
        )

    references = [e.one_year_comparison.reference or 0 for e in plotted]
    currents = [e.current_score for e in plotted]
    low = min(references + currents) - 12
    high = max(references + currents) + 12

    width, height = 720, 196
    plot_left, plot_right = 48, 250
    plot_top, plot_bottom = 12, height - 30

    parts: list[str] = []
    for index in range(5):
        value = low + (high - low) * index / 4
        y = _scale(value, low, high, plot_bottom, plot_top)
        x = _scale(value, low, high, plot_left, plot_right)
        parts.append(
            f'<line x1="{plot_left}" y1="{y:.1f}" x2="{plot_right}" y2="{y:.1f}" '
            f'stroke="{PALETTE.GRID}" stroke-width="1"/>'
        )
        parts.append(
            _text(plot_left - 6, y + 3.5, f"{value:.0f}", size=8, fill=PALETTE.MUTED, anchor="end")
        )
        parts.append(
            _text(x, plot_bottom + 14, f"{value:.0f}", size=8, fill=PALETTE.MUTED, anchor="middle")
        )

    parts.append(
        f'<line x1="{plot_left}" y1="{plot_bottom}" x2="{plot_right}" y2="{plot_top}" '
        f'stroke="{PALETTE.BENCHMARK}" stroke-width="2"/>'
    )

    # Coloured by the same direction the report counts everywhere else, so the
    # legend below cannot disagree with the tile above.
    counts = {"up": 0, "down": 0}
    colours = {"up": PALETTE.GOOD, "down": PALETTE.CRITICAL}
    for entry in plotted:
        reference = entry.one_year_comparison.reference or 0
        x = _scale(reference, low, high, plot_left, plot_right)
        y = _scale(entry.current_score, low, high, plot_bottom, plot_top)
        direction = entry.one_year_comparison.direction
        counts[direction] = counts.get(direction, 0) + 1
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" '
            f'fill="{colours.get(direction, PALETTE.MUTED)}" '
            f'stroke="{PALETTE.SURFACE}" stroke-width="1.8"/>'
        )

    parts.append(
        _text(plot_left, height - 8, "one-year average score", size=8.5, fill=PALETTE.SECONDARY)
    )
    parts.append(
        f'<text x="14" y="{(plot_top + plot_bottom) / 2:.1f}" font-size="8.5" '
        f'fill="{PALETTE.SECONDARY}" text-anchor="middle" '
        f'font-family="Segoe UI, system-ui, sans-serif" '
        f'transform="rotate(-90 14 {(plot_top + plot_bottom) / 2:.1f})">'
        "score here</text>"
    )

    # Legend to the right of the plot, where the wide format leaves room.
    # Colour alone never carries the split - each key is spelled out.
    legend_x = plot_right + 30
    keys = (
        # Each key names the baseline in full rather than saying "it". The
        # Korean edition translates whole phrases, and a bare "Below it" is both
        # too common a string to substitute safely and too short to be read on
        # its own beside a chart.
        (PALETTE.GOOD, f"Improved on the one-year average  ({counts['up']})"),
        (PALETTE.CRITICAL, f"Below the one-year average  ({counts['down']})"),
        (PALETTE.BENCHMARK, "Equal to the one-year average"),
    )
    for index, (colour, label) in enumerate(keys):
        y = plot_top + 22 + index * 18
        if colour == PALETTE.BENCHMARK:
            parts.append(
                f'<line x1="{legend_x}" y1="{y:.1f}" x2="{legend_x + 14}" '
                f'y2="{y:.1f}" stroke="{colour}" stroke-width="2"/>'
            )
        else:
            parts.append(
                f'<circle cx="{legend_x + 7}" cy="{y:.1f}" r="4.5" fill="{colour}" '
                f'stroke="{PALETTE.SURFACE}" stroke-width="1.8"/>'
            )
        parts.append(_text(legend_x + 22, y + 3.5, label, size=9, fill=PALETTE.SECONDARY))

    parts.append(
        _text(
            legend_x,
            plot_top + 22 + len(keys) * 18 + 12,
            "Each point is one entry, plotted against its own",
            size=8.5,
            fill=PALETTE.MUTED,
        )
    )
    parts.append(
        _text(
            legend_x,
            plot_top + 22 + len(keys) * 18 + 23,
            "twelve-month standard.",
            size=8.5,
            fill=PALETTE.MUTED,
        )
    )

    return _svg("".join(parts), width=width, height=height)
