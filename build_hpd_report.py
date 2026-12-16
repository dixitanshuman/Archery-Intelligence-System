"""Build the single combined report that goes to the High Performance Director.

Several documents describe one tournament: a Sports Manager's tour report, a
Performance Manager's observations, the coaches' competition reports, the
support services' reports, and this project's generated squad performance
analysis. This script puts them into one PDF, in the organisation's own
palette, behind one cover and one contents page.

Three decisions are worth stating.

*The stylesheet is read from the generated report, not copied into this file.*
The squad performance analysis is appended here exactly as the generator
produced it, so the only way the narrative parts can be guaranteed to match it
is to use the same stylesheet bytes. Reading them out of the rendered HTML means
a change to ``reporting/render.py`` reaches this document on the next run,
rather than drifting against a second copy of the palette that nobody
remembers to update.

*Page numbers are resolved by rendering twice.* The contents page has to name
the page each part starts on, and that is not known until the parts are
rendered. The parts are rendered first, their pages counted, and the front
matter rendered afterwards with real numbers in it. A contents page with
approximate numbers is worse than none.

*Nothing about a particular tournament is in this file.* Everything that
differs - the competition, the venue, the cover figures, the summary, the parts
themselves - comes from a profile in ``hpd_report/``. Adding a pack is writing
one profile; this builder is not touched, and every earlier pack still rebuilds
exactly as it was sent.

Usage::

    python build_hpd_report.py --tournament junior-nationals-2026
    python build_hpd_report.py --tournament katra-2026 --keep-html
    python build_hpd_report.py --list
"""

from __future__ import annotations

import argparse
import importlib
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Final

try:
    import fitz  # PyMuPDF
except Exception:                      # pragma: no cover - machine-dependent
    # PyMuPDF's native library does not load everywhere; on this machine
    # Windows Application Control blocks it. The fallback does the same five
    # operations on pypdf and is used only when the real thing is unavailable.
    from hpd_report import pdf_fallback as fitz

from hpd_report.profile import PROFILES, Part, Tournament

BROWSER_CANDIDATES: Final[tuple[Path, ...]] = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)


# --------------------------------------------------------------------------- #
# Reading the house style out of the generated report
# --------------------------------------------------------------------------- #

#: What this document adds on top of the report stylesheet. Only what the
#: narrative parts need and the generated report has no use for: a part opener,
#: a provenance block, and a contents table.
#: Applied to every document this script prints, including the data part.
#:
#: A source filename is one unbreakable token long enough to exceed the
#: printable width, and the browser's answer to an over-wide line is to scale
#: the *whole document* down until it fits. The 150-character competition
#: filename in Katra's audit trail was shrinking all eleven of its pages to
#: about two thirds, which is why that part used to look like a photocopy of
#: the others. ``reporting/render.py`` now carries the same rule, so reports
#: generated from here on are already correct; this copy is what lets an HTML
#: file written before that fix still print at full size.
FIX_CSS: Final[str] = """
code { overflow-wrap: anywhere; word-break: break-all; }
"""

#: Added to the narrative parts alone.
#:
#: The report stylesheet drops the margin on a document's first page, because
#: in the generated report that page is always the full-bleed cover. That holds
#: for the front matter here and for the data part, which brings its own cover,
#: but a narrative part opens on ordinary content and would otherwise print
#: hard against the paper edge.
PART_PAGE_CSS: Final[str] = """
@page :first { margin: 15mm 13mm 16mm 13mm; }
"""

#: Applied to the front matter and the narrative parts.
EXTRA_CSS: Final[str] = """
/* ---------- part opener ---------- */
.part-opener { margin-bottom: 5mm; }
.part-opener .part-label {
  font-size: 8pt; letter-spacing: 2.4px; text-transform: uppercase;
  font-weight: 600; color: var(--accent-dark);
}
.part-opener h2 { margin-top: 1.5mm; }
.part-opener .part-author {
  font-size: 8.8pt; color: var(--secondary); margin-top: 1.5mm;
}

/* A provenance block is set apart from the author's own words, so a reader can
   see at a glance where the restyling stops and the report begins. */
.provenance {
  font-size: 8.2pt; color: var(--secondary); line-height: 1.45;
  background: var(--panel); border: 1px solid var(--rule);
  border-left: 3px solid var(--gold); border-radius: 2.5px;
  padding: 2.4mm 3mm; margin: 0 0 4mm;
}
.provenance code { font-size: 7.6pt; color: var(--muted); }

/* ---------- contents ---------- */
.contents td { padding: 2.2mm 2.2mm; vertical-align: top; }
.contents .part-cell { font-weight: 600; white-space: nowrap; }
.contents .title-cell { font-weight: 600; }
.contents .author-cell {
  font-size: 7.8pt; color: var(--secondary); font-weight: 400;
  margin-top: .5mm;
}
.contents .page-cell {
  text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap;
}
"""


def _read_house_style(tour: Tournament) -> tuple[str, str, str]:
    """The report's own ``<style>`` body, cover logo and section-mark logo.

    Raises:
        SystemExit: The generated report has not been produced yet, or its shape
            has changed so far that the stylesheet cannot be found.
    """
    if not tour.squad_html.is_file():
        sys.exit(
            f"The generated squad report is not at {tour.squad_html}.\n"
            "Run build_competition_report.py for this competition first: the "
            "combined report takes its palette and its data part from it."
        )

    html = tour.squad_html.read_text(encoding="utf-8")

    opened = html.find("<style>")
    closed = html.find("</style>")
    if opened < 0 or closed < 0:
        sys.exit(f"No <style> block found in {tour.squad_html.name}.")
    css = html[opened + len("<style>"): closed]

    cover_logo = _first_group(
        html, r'class="cover-logo" src="(data:[^"]+)"', "cover logo"
    )
    mark_logo = _first_group(
        html, r'<div class="section-mark"><img src="(data:[^"]+)"', "section mark"
    )
    return css, cover_logo, mark_logo


def _first_group(text: str, pattern: str, what: str) -> str:
    """The first capture of *pattern*, or an empty string with a warning.

    A missing logo is not worth failing a run over - the same judgement
    ``reporting/branding.py`` makes. The document is still correct unbranded.
    """
    match = re.search(pattern, text)
    if match is None:
        print(f"  ! no {what} found in the source report; continuing unbranded")
        return ""
    return match.group(1)


# --------------------------------------------------------------------------- #
# Document assembly
# --------------------------------------------------------------------------- #

def _document(tour: Tournament, css: str, body: str, *,
              page_css: str = "") -> str:
    """One self-contained HTML file: no external references at all."""
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        f"<title>{tour.competition} &ndash; combined report for the High "
        "Performance Director</title>\n"
        f"<style>{css}{FIX_CSS}{EXTRA_CSS}{page_css}</style></head>\n"
        f"<body>\n{body}\n</body></html>\n"
    )


def _data_part_html(tour: Tournament) -> str:
    """The generated report's own HTML, with the over-wide-token fix appended.

    Printed here rather than taking the stored ``1 Overall Report.pdf``, which
    for Katra was produced before that fix and is scaled to about two thirds.
    Nothing in the document's content, wording or figures is touched: the only
    change is one CSS rule appended after the report's own stylesheet.
    """
    html = tour.squad_html.read_text(encoding="utf-8")
    closed = html.find("</style>")
    if closed < 0:
        return html
    return html[:closed] + FIX_CSS + html[closed:]


def _section_mark(tour: Tournament, mark_logo: str) -> str:
    """The small running mark the generated report puts at the top of a section."""
    img = f'<img src="{mark_logo}" alt=""/>' if mark_logo else ""
    return (
        f'<div class="section-mark">{img}'
        f'<div class="org">Vijayi Bharat<br/>{tour.competition}</div></div>'
    )


def _part_html(tour: Tournament, part: Part, mark_logo: str) -> str:
    """One narrative part: opener, then the author's report."""
    return (
        "<section>\n"
        f"{_section_mark(tour, mark_logo)}\n"
        '<div class="part-opener">\n'
        f'  <div class="part-label">Part {part.letter}</div>\n'
        f"  <h2>{part.title}</h2>\n"
        f'  <div class="part-author">{part.author}</div>\n'
        "</div>\n"
        f"{part.body}\n"
        "</section>\n"
    )


def _front_matter_html(tour: Tournament, cover_logo: str, mark_logo: str,
                       starts: dict[str, int], total: int,
                       summary_page: int) -> str:
    """Cover, contents and summary, with the page each part starts on."""
    logo = (
        f'<img class="cover-logo" src="{cover_logo}" alt="Vijayi Bharat logo"/>'
        if cover_logo else ""
    )
    today = date.today().strftime("%d %B %Y").lstrip("0")

    figures = "\n      ".join(
        f'<div class="cover-figure"><div class="value">{f.value}</div>'
        f'<div class="label">{f.label}</div></div>'
        for f in tour.cover_figures
    )

    rows = "\n".join([
        '    <tr><td class="part-cell">Summary</td>'
        f'<td><div class="title-cell">{tour.summary_heading}</div>'
        '<div class="author-cell">The finding each report reaches '
        'independently, and the recommendation they converge on</div></td>'
        f'<td class="page-cell">{summary_page}</td></tr>',
        *(
            f'    <tr><td class="part-cell">Part {p.letter}</td>'
            f'<td><div class="title-cell">{p.short_title}</div>'
            f'<div class="author-cell">{p.author}</div></td>'
            f'<td class="page-cell">{starts[p.letter]}</td></tr>'
            for p in tour.parts
        ),
    ])

    notes = "\n".join(f'<p class="note">{n}</p>' for n in tour.document_notes)

    insights = "\n".join(
        f'<div class="insight {i.tone}">\n'
        f'  <div class="observation">{i.observation}</div>\n'
        f'  <div class="evidence">{i.evidence}</div>\n'
        f'  <div class="reason">{i.reason}</div>\n'
        "</div>"
        for i in tour.insights
    )

    return f"""
<div class="cover">
  <div>
    <div class="cover-brand">
      {logo}
      <div>
        <div class="eyebrow">Vijayi Bharat, Gujarat</div>
        <div class="eyebrow-sub">Combined report for the High Performance Director</div>
      </div>
    </div>
    <h1>{tour.cover_title}</h1>
    <div class="rule"></div>
    <div class="competition">{tour.competition}</div>
    <div class="meta">
      {tour.dates}<br/>
      {tour.venue}
    </div>
    <div class="cover-figures">
      {figures}
    </div>
  </div>
  <div class="foot">
    <div class="byline">
      <div class="byline-label">Compiled by</div>
      <div class="byline-name">{tour.byline_name}</div>
      <div class="byline-role">{tour.byline_role}</div>
    </div>
    Compiled {today} &middot; {tour.cover_foot.format(total=total)}
  </div>
</div>

<section>
{_section_mark(tour, mark_logo)}
<h2>Contents</h2>

<p class="lead">{tour.contents_lead}</p>

<table class="contents">
  <thead><tr><th>Part</th><th>Report</th><th class="page-cell">Page</th></tr></thead>
  <tbody>
{rows}
  </tbody>
</table>

<h3>A note on this document</h3>
{notes}
</section>

<section>
{_section_mark(tour, mark_logo)}
<h2>{tour.summary_heading}</h2>

<p class="lead">{tour.summary_lead}</p>

{insights}

<div class="callout info">{tour.callout}</div>
</section>
"""


# --------------------------------------------------------------------------- #
# Rendering and merging
# --------------------------------------------------------------------------- #

def _find_browser() -> Path:
    for candidate in BROWSER_CANDIDATES:
        if candidate.is_file():
            return candidate
    sys.exit(
        "No Chrome or Edge installation was found, and one is required to "
        "render the narrative parts. Looked in:\n  "
        + "\n  ".join(str(c) for c in BROWSER_CANDIDATES)
    )


def _render(html: str, target: Path, browser: Path, *, keep_html: bool) -> Path:
    """Print *html* to *target* with headless Chrome, as the project does."""
    target.parent.mkdir(parents=True, exist_ok=True)
    html_path = target.with_suffix(".html")
    html_path.write_text(html, encoding="utf-8")

    if target.exists():
        target.unlink()

    completed = subprocess.run(
        [
            str(browser), "--headless=new", "--disable-gpu", "--no-sandbox",
            "--run-all-compositor-stages-before-draw", "--no-pdf-header-footer",
            "--virtual-time-budget=20000", f"--print-to-pdf={target}",
            html_path.as_uri(),
        ],
        capture_output=True, text=True, timeout=300,
    )
    if not target.exists():
        detail = (completed.stderr or completed.stdout or "").strip()[:400]
        sys.exit(
            f"The browser produced no PDF for {target.name}. The HTML was kept "
            f"at {html_path}." + (f"\nBrowser output: {detail}" if detail else "")
        )
    if not keep_html:
        html_path.unlink(missing_ok=True)
    return target


def _page_count(pdf: Path) -> int:
    with fitz.open(pdf) as doc:
        return doc.page_count


def _page_plan(rendered: list[tuple[Part, Path]],
               front_pages: int) -> tuple[dict[str, int], int]:
    """Where each part starts, and how long the whole document is."""
    starts: dict[str, int] = {}
    cursor = front_pages + 1
    for part, pdf in rendered:
        starts[part.letter] = cursor
        cursor += _page_count(pdf)
    return starts, cursor - 1


def _summary_probe(tour: Tournament) -> str:
    """Text that appears in the summary section and nowhere else in the front
    matter.

    The obvious probe - the summary's own heading - is the wrong one: the
    contents table names that heading too, one page earlier, so searching for
    it finds the contents page and the bookmark lands on the wrong page. The
    summary's opening sentence appears once.
    """
    lead = _plain(re.sub(r"<[^>]+>", "", tour.summary_lead))
    return "".join(lead.split())[:80]


def _find_page(pdf: Path, needle: str) -> int:
    """The 1-based page of *pdf* on which *needle* first appears, else 0.

    With seven parts the contents table can run over a page and push the
    summary down, so rather than assume the summary lands on page three the
    rendered front matter is asked where it actually went.
    """
    probe = "".join(needle.split())
    with fitz.open(pdf) as doc:
        for index, page in enumerate(doc):
            if probe in "".join(page.get_text().split()):
                return index + 1
    return 0


def _pdf_text(pdf: Path) -> str:
    """A PDF's text in reading order, with every space and line break removed.

    Whitespace has to go. The re-print sets the same words into a wider column,
    so a line now breaks in a different place and a word such as ``8-point``
    that used to sit on one line is extracted as two tokens. That is reflow,
    not an edit. Dropping whitespace entirely compares what the document says
    and ignores where it happens to wrap.
    """
    with fitz.open(pdf) as doc:
        return "".join("".join(page.get_text().split()) for page in doc)


def _check_data_part_unchanged(tour: Tournament, data_pdf: Path) -> int:
    """The data part must say everything the generated report says, and no less.

    Two things make a plain equality check the wrong test here.

    *The re-print can take more pages.* Katra's stored PDF was scaled to about
    two thirds, so it fitted more on each page. Page count proves nothing.

    *The re-print can say slightly more.* The over-wide filename that caused
    that scaling was also running off the end of its line, and the stored PDF
    simply lost the characters that overflowed - the audit trail named the
    source document as far as ``..._Shri_Mata_Vaishn`` and stopped. Now that
    the line breaks, the whole filename is there.

    So the invariant asserted is that the stored text is a *subsequence* of the
    re-printed text: every character the stored report had is still present, in
    order. Characters may be restored; none may be altered or dropped.

    Returns:
        How many characters the re-print restored.

    Raises:
        SystemExit: Something in the stored report is missing from the
            re-print, with the point of divergence in context.
    """
    stored = _pdf_text(tour.squad_pdf)
    fresh = _pdf_text(data_pdf)

    at = 0
    for index, char in enumerate(stored):
        found = fresh.find(char, at)
        if found < 0:
            sys.exit(
                f"Part {tour.data_part.letter} re-printed without text the "
                f"stored report carries, at character {index:,} of "
                f"{len(stored):,}:\n"
                f"  before:  ...{stored[max(0, index - 70):index]}\n"
                f"  missing: {stored[index:index + 70]}...\n"
                "The only change made to that HTML is a line-breaking rule, so "
                "this should not happen. Check before sending."
            )
        at = found + 1
    return len(fresh) - len(stored)


def _merge(tour: Tournament, front: Path, parts: list[tuple[Part, Path]],
           summary_page: int, target: Path) -> None:
    """Concatenate, stamp a running footer, and write the outline.

    Pages carrying a full-bleed gold cover are left unstamped: a footer across
    one would sit on the gradient and read as damage.
    """
    merged = fitz.open()
    cover_pages: set[int] = {0}          # the combined cover
    bookmarks: list[list] = []

    with fitz.open(front) as opening:
        merged.insert_pdf(opening)
    bookmarks.append([1, "Cover", 1])
    bookmarks.append([1, "Contents", 2])
    if summary_page:
        bookmarks.append([1, _plain(tour.summary_heading), summary_page])

    data_letter = tour.data_part.letter
    for part, pdf in parts:
        start = merged.page_count + 1
        with fitz.open(pdf) as source:
            if part.letter == data_letter:
                # The generated report brings its own cover page.
                cover_pages.add(merged.page_count)
            merged.insert_pdf(source)
        bookmarks.append(
            [1, f"Part {part.letter} \u2014 {_plain(part.short_title)}", start]
        )

    _stamp_footers(merged, cover_pages, tour)
    merged.set_toc(bookmarks)
    merged.set_metadata({
        "title": f"{_plain(tour.competition)} \u2014 Combined Report for the "
                 "High Performance Director",
        "author": f"{tour.byline_name}, {_plain(tour.byline_role)}, "
                  "Vijayi Bharat Foundation",
        "subject": tour.pdf_subject,
        "keywords": tour.pdf_keywords,
    })

    target.parent.mkdir(parents=True, exist_ok=True)
    merged.save(target, deflate=True, garbage=3)
    merged.close()


def _stamp_footers(doc: fitz.Document, skip: set[int],
                   tour: Tournament) -> None:
    """``competition  ·  page N of M`` along the foot of every content page.

    Stamped at merge time rather than written into each source document,
    because the numbers only exist once the parts are in one file - and the
    data part is appended as produced, so nothing can be written into it
    beforehand.
    """
    total = doc.page_count
    left = f"{_plain(tour.competition)} \u00b7 Combined report for the HPD"
    for index, page in enumerate(doc):
        if index in skip:
            continue
        rect = page.rect
        y = rect.height - 22
        page.insert_text(
            (37, y), left, fontname="helv", fontsize=6.6,
            color=(0.553, 0.525, 0.467),   # --muted, #8d8677
        )
        label = f"{index + 1} of {total}"
        width = fitz.get_text_length(label, fontname="helv", fontsize=6.6)
        page.insert_text(
            (rect.width - 37 - width, y), label, fontname="helv", fontsize=6.6,
            color=(0.553, 0.525, 0.467),
        )


def _plain(markup: str) -> str:
    """HTML entities back to characters, for PDF metadata and bookmarks."""
    for entity, char in (
        ("&mdash;", "\u2014"), ("&ndash;", "\u2013"), ("&amp;", "&"),
        ("&ensp;", " "), ("&rarr;", "\u2192"), ("&minus;", "\u2212"),
        ("&le;", "\u2264"), ("&ge;", "\u2265"), ("&hellip;", "\u2026"),
        ("&lsquo;", "\u2018"), ("&rsquo;", "\u2019"), ("&lt;", "<"),
        ("&gt;", ">"),
    ):
        markup = markup.replace(entity, char)
    return markup


# --------------------------------------------------------------------------- #
# Supporting files that travel with the report
# --------------------------------------------------------------------------- #

def _write_readme(tour: Tournament, starts: dict[str, int],
                  total: int) -> None:
    """What is in the folder and where each piece came from.

    Written for the person who sends the folder on, not for this project: it
    says which single file is the deliverable, and what everything beside it is
    for, so nothing has to be explained in the covering mail.
    """
    today = date.today().strftime("%d %B %Y").lstrip("0")
    sources = "\n".join(
        f"- Part {s.letter} - `{s.filename}`\n  {s.url}"
        for s in tour.drive_sources
    )
    rows = "\n".join(
        f"| {p.letter} | {_plain(p.short_title)} | {_plain(p.author)} "
        f"| {starts[p.letter]} |"
        for p in tour.parts
    )
    athletes = tour.out_dir / "Athlete Reports"
    athlete_count = len(list(athletes.glob("*.pdf"))) if athletes.is_dir() else 0

    (tour.out_dir / "README.md").write_text(f"""# {tour.readme_heading}

Compiled {today}.

## Send this

**`{tour.out_pdf_name}`** - {total} pages, {len(tour.parts)} parts. The
post-tournament reports in one document, in the VBF report style, with one
cover and one contents page.

| Part | Report | Author | Page |
| --- | --- | --- | --- |
{rows}

{tour.readme_body_note}

## Also in this folder

- **`Athlete Reports/`** ({athlete_count} file(s)) - {tour.athlete_reports_note}
- **`Source reports/`** - the originals this was built from.

## The originals in Drive

{sources}

Shared folder: {tour.drive_folder}

## Rebuilding

    python build_hpd_report.py --tournament {tour.slug}

Reads the palette and Part {tour.data_part.letter} from
`Results/Squad Reports/{tour.squad_dir.name}/`,
and the narrative parts from the profile in `hpd_report/`.
""", encoding="utf-8")
    print("  wrote README.md")


def _copy_supporting(tour: Tournament) -> None:
    """The athlete reports and the source documents, beside the combined PDF.

    The individual athlete reports are deliberately not bound into the main
    document - they would take it past 250 pages - but they are the evidence
    behind the data part and the HPD should not have to ask for them
    separately.
    """
    athletes_src = tour.squad_dir / "Athlete Reports"
    if athletes_src.is_dir():
        athletes_out = tour.out_dir / "Athlete Reports"
        if athletes_out.exists():
            shutil.rmtree(athletes_out)
        athletes_out.mkdir(parents=True)
        copied = 0
        for pdf in sorted(athletes_src.glob("*.pdf")):
            shutil.copy2(pdf, athletes_out / pdf.name)
            copied += 1
        print(f"  copied {copied} athlete report(s)")

    sources = tour.out_dir / "Source reports"
    sources.mkdir(parents=True, exist_ok=True)
    if tour.squad_pdf.is_file():
        shutil.copy2(
            tour.squad_pdf,
            sources / f"{tour.data_part.letter} - Squad Performance Report "
                      "(as generated).pdf",
        )
        print("  copied the generated squad report as a source")


# --------------------------------------------------------------------------- #

def _load(slug: str) -> Tournament:
    """The profile for *slug*.

    Raises:
        SystemExit: The module is registered but will not import, or does not
            export a ``TOURNAMENT``.
    """
    module_name = PROFILES[slug]
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:                    # noqa: BLE001 - reported, not handled
        sys.exit(f"{slug}: {module_name} would not import.\n  {exc!r}")
    tournament = getattr(module, "TOURNAMENT", None)
    if not isinstance(tournament, Tournament):
        sys.exit(f"{slug}: {module_name} exports no TOURNAMENT profile.")
    return tournament


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tournament", choices=sorted(PROFILES),
                        help="which pack to build")
    parser.add_argument("--list", action="store_true",
                        help="list the tournaments that have a profile")
    parser.add_argument("--keep-html", action="store_true",
                        help="keep the intermediate HTML beside each part")
    args = parser.parse_args()

    if args.list:
        for slug in sorted(PROFILES):
            tour = _load(slug)
            print(f"{slug:<24} {_plain(tour.competition)}")
        return 0

    if not args.tournament:
        parser.error(
            "--tournament is required; one of " + ", ".join(sorted(PROFILES))
            + ". It is not defaulted, so that rebuilding an earlier pack is "
              "always a deliberate choice."
        )

    tour = _load(args.tournament)
    print(f"Building the {_plain(tour.short_name)} pack")

    if not tour.squad_pdf.is_file():
        sys.exit(f"The data part is missing: no {tour.squad_pdf}")

    print("Reading the house style from the generated report")
    css, cover_logo, mark_logo = _read_house_style(tour)
    print(f"  {len(css):,} characters of stylesheet, "
          f"{'logo embedded' if cover_logo else 'no logo'}")

    browser = _find_browser()
    print(f"Rendering with {browser.name}")

    work = Path(tempfile.mkdtemp(prefix="hpd-report-"))
    try:
        # Parts first: the contents page cannot be written until their lengths
        # are known.
        rendered: list[tuple[Part, Path]] = []
        for part in tour.narrative_parts:
            pdf = _render(
                _document(tour, css, _part_html(tour, part, mark_logo),
                          page_css=PART_PAGE_CSS),
                work / f"part-{part.letter.lower()}.pdf", browser,
                keep_html=args.keep_html,
            )
            print(f"  Part {part.letter}: {_page_count(pdf)} pages")
            rendered.append((part, pdf))

        data_part = tour.data_part
        data_pdf = _render(_data_part_html(tour),
                           work / f"part-{data_part.letter.lower()}.pdf",
                           browser, keep_html=args.keep_html)
        restored = _check_data_part_unchanged(tour, data_pdf)
        print(f"  Part {data_part.letter}: {_page_count(data_pdf)} pages, "
              f"re-printed from the generated HTML "
              f"({_page_count(tour.squad_pdf)} pages as stored)")
        print("      text verified character for character"
              + (f"; {restored} clipped character(s) restored"
                 if restored else ""))
        rendered.append((data_part, data_pdf))

        # The contents page has to name the page each part starts on, and those
        # numbers depend on how long the front matter itself turns out to be -
        # which depends on the contents page. So it is rendered, measured, and
        # rendered again with the numbers its own length implies, until both
        # the length and the summary's own page stop moving. In practice that
        # settles on the first or second pass; the cap is there so a document
        # that oscillates fails loudly rather than looping.
        front_pages = 2
        summary_page = 3
        front: Path | None = None
        starts: dict[str, int] = {}
        total = 0

        for _attempt in range(1, 6):
            starts, total = _page_plan(rendered, front_pages)
            front = _render(
                _document(tour, css,
                          _front_matter_html(tour, cover_logo, mark_logo,
                                             starts, total, summary_page)),
                work / "front-matter.pdf", browser, keep_html=args.keep_html,
            )
            settled = _page_count(front)
            found = _find_page(front, _summary_probe(tour)) or summary_page
            if settled == front_pages and found == summary_page:
                break
            if settled != front_pages:
                print(f"  front matter came to {settled} pages, not "
                      f"{front_pages}; renumbering")
            if found != summary_page:
                print(f"  the summary starts on page {found}, not "
                      f"{summary_page}; renumbering")
            front_pages = settled
            summary_page = found
        else:
            sys.exit(
                "The front matter's length would not settle after five "
                "passes. Its own page count keeps changing the page numbers it "
                "carries. Shorten the contents page."
            )
        starts, total = _page_plan(rendered, front_pages)

        print(f"Merging into {total} pages")
        _merge(tour, front, rendered, summary_page, tour.out_pdf)

        if args.keep_html:
            kept = tour.out_dir / "intermediate html"
            kept.mkdir(parents=True, exist_ok=True)
            for html in work.glob("*.html"):
                shutil.copy2(html, kept / html.name)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print("Copying the supporting files")
    _copy_supporting(tour)
    _write_readme(tour, starts, total)

    size = tour.out_pdf.stat().st_size
    print(f"\nWrote {tour.out_pdf}")
    print(f"  {_page_count(tour.out_pdf)} pages, {size:,} bytes")
    for part in tour.parts:
        print(f"  Part {part.letter} starts on page {starts[part.letter]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
