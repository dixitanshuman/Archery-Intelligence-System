"""Render the Markdown documentation to PDF, with its Mermaid diagrams drawn.

    python build_docs_pdf.py                    # README.md -> Results/
    python build_docs_pdf.py --all              # all five documents
    python build_docs_pdf.py USER_GUIDE.md      # one named document

Markdown is parsed by marked.js and the diagrams by mermaid.js, then headless
Chrome prints the page. The browser step is not incidental: Mermaid is a
JavaScript renderer, so no pure-Python Markdown-to-PDF path can draw the
diagrams at all - they would come out as blocks of source text.

The two JavaScript libraries are downloaded once into ``Logs/state/docs-vendor``
and reused, so only the first run needs a network connection.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

from config import Settings

DOCUMENTS = (
    "README.md",
    "SYSTEM_ARCHITECTURE.md",
    "USER_GUIDE.md",
    "DEVELOPER_GUIDE.md",
    "CHANGELOG.md",
)

#: Titles used for the PDF filename, so the deliverable reads as a document
#: rather than as a source file.
PDF_NAMES = {
    "README.md": "Archery Result Analysis - Technical Manual.pdf",
    "SYSTEM_ARCHITECTURE.md": "Archery Result Analysis - System Architecture.pdf",
    "USER_GUIDE.md": "Archery Result Analysis - User Guide.pdf",
    "DEVELOPER_GUIDE.md": "Archery Result Analysis - Developer Guide.pdf",
    "CHANGELOG.md": "Archery Result Analysis - Changelog and Roadmap.pdf",
}

VENDOR = (
    ("marked.min.js", "https://cdn.jsdelivr.net/npm/marked@12.0.2/marked.min.js"),
    ("mermaid.min.js", "https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"),
)

CHROME_CANDIDATES = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)

CSS = """
@page { size: A4; margin: 16mm 14mm 16mm 14mm; }

:root { --ink:#1a1a1a; --muted:#5b6570; --rule:#d7dde3; --accent:#8a1414;
        --code-bg:#f5f7f9; --head-bg:#8a1414; }

* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
       font-size: 9.6pt; line-height: 1.5; color: var(--ink); margin: 0; padding: 0; }

h1, h2, h3, h4 { font-weight: 600; line-height: 1.25; margin: 0 0 .4em; }
h1 { font-size: 23pt; color: var(--accent); letter-spacing: -.4px;
     border-bottom: 2.5px solid var(--accent); padding-bottom: .25em; margin-bottom: .6em; }
h2 { font-size: 15pt; color: var(--accent); margin-top: 1.4em;
     border-bottom: 1px solid var(--rule); padding-bottom: .2em;
     page-break-before: always; page-break-after: avoid; }
body > h2:first-of-type { page-break-before: avoid; }
h3 { font-size: 11.6pt; margin-top: 1.15em; page-break-after: avoid; }
h4 { font-size: 10.2pt; color: var(--muted); margin-top: 1em; page-break-after: avoid; }

p { margin: 0 0 .65em; }
ul, ol { margin: 0 0 .7em; padding-left: 1.4em; }
li { margin-bottom: .18em; }
a { color: #0b4fa8; text-decoration: none; }
strong { font-weight: 600; }
hr { border: 0; border-top: 1px solid var(--rule); margin: 1.4em 0; }

table { border-collapse: collapse; width: 100%; margin: .5em 0 1em;
        font-size: 8.6pt; page-break-inside: auto; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
th { background: var(--head-bg); color: #fff; font-weight: 600; text-align: left;
     padding: 5px 8px; border: 1px solid #6d0f0f; vertical-align: bottom; }
td { padding: 4.5px 8px; border: 1px solid var(--rule); vertical-align: top; }
tbody tr:nth-child(even) td { background: #fafbfc; }

code { font-family: "Cascadia Mono", Consolas, "Courier New", monospace;
       font-size: 8.4pt; background: var(--code-bg); padding: 1px 4px;
       border-radius: 3px; border: 1px solid #e3e8ec; }
pre { background: var(--code-bg); border: 1px solid #e3e8ec;
      border-left: 3px solid var(--accent); border-radius: 3px; padding: 8px 11px;
      white-space: pre-wrap; word-wrap: break-word; page-break-inside: avoid;
      margin: .5em 0 1em; font-size: 8.2pt; line-height: 1.42; }
pre code { background: none; border: 0; padding: 0; font-size: inherit; }

blockquote { margin: .6em 0 1em; padding: .5em .9em; border-left: 3px solid #c9a227;
             background: #fdfaf0; color: #4a4335; page-break-inside: avoid; }
blockquote p:last-child { margin-bottom: 0; }

.mermaid { text-align: center; margin: .8em 0 1.3em;
           page-break-inside: avoid; break-inside: avoid; }
/* A diagram taller than the space left on a page is atomic, so it jumps to the
   next page and strands its heading on a near-empty one. Capping the height
   scales tall diagrams down instead, keeping heading and diagram together. */
.mermaid svg { max-width: 100% !important; max-height: 142mm !important;
               width: auto !important; height: auto !important; }
"""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>__TITLE__</title>
<style>__CSS__</style>
<script>__MARKED__</script>
<script>__MERMAID__</script>
</head>
<body>
<div id="content"></div>
<script>
const SOURCE = __MD__;
marked.setOptions({ gfm: true, breaks: false, headerIds: true, mangle: false });
document.getElementById('content').innerHTML = marked.parse(SOURCE);

// marked emits fenced mermaid as <pre><code class="language-mermaid">.
// mermaid needs <div class="mermaid">, so rewrite before rendering.
document.querySelectorAll('pre > code.language-mermaid').forEach(code => {
  const holder = document.createElement('div');
  holder.className = 'mermaid';
  holder.textContent = code.textContent;
  code.parentElement.replaceWith(holder);
});

mermaid.initialize({
  startOnLoad: false, theme: 'base', securityLevel: 'loose',
  fontFamily: 'Segoe UI, Helvetica Neue, Arial, sans-serif',
  themeVariables: { fontSize: '13px', primaryColor: '#f2f5f8',
    primaryTextColor: '#1a1a1a', primaryBorderColor: '#8695a4',
    lineColor: '#5b6570', secondaryColor: '#eef2fb', tertiaryColor: '#fdf3e7' },
  flowchart: { htmlLabels: true, curve: 'basis', useMaxWidth: true },
  sequence: { useMaxWidth: true, wrap: true },
  er: { useMaxWidth: true }, pie: { useMaxWidth: true }
});
mermaid.run({ querySelector: '.mermaid' })
  .then(() => { document.title += ' [ready]'; })
  .catch(err => console.error(err));
</script>
</body></html>
"""


def find_chrome() -> Path:
    """The first installed Chromium-family browser, or a clear failure."""
    for candidate in CHROME_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise SystemExit(
        "No Chrome or Edge found. One of them is required to draw the Mermaid diagrams.\n"
        "Looked in:\n  " + "\n  ".join(str(c) for c in CHROME_CANDIDATES)
    )


def vendor_scripts(directory: Path) -> dict[str, str]:
    """Download marked and mermaid once, then reuse them."""
    directory.mkdir(parents=True, exist_ok=True)
    scripts: dict[str, str] = {}
    for name, url in VENDOR:
        path = directory / name
        if not path.is_file():
            print(f"  downloading {name} ...")
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            path.write_bytes(urllib.request.urlopen(request, timeout=120).read())
        scripts[name] = path.read_text(encoding="utf-8")
    return scripts


def render(markdown_path: Path, pdf_path: Path, scripts: dict[str, str], work: Path) -> bool:
    """Render one Markdown file to *pdf_path*. Returns True on success."""
    html = (
        PAGE.replace("__CSS__", CSS)
        .replace("__MARKED__", scripts["marked.min.js"])
        .replace("__MERMAID__", scripts["mermaid.min.js"])
        .replace("__MD__", json.dumps(markdown_path.read_text(encoding="utf-8")))
        .replace("__TITLE__", markdown_path.stem)
    )
    html_path = work / f"{markdown_path.stem}.html"
    html_path.write_text(html, encoding="utf-8")

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if pdf_path.exists():
        try:
            pdf_path.unlink()
        except PermissionError:
            print(f"  LOCKED  {pdf_path.name} - close it and re-run")
            return False

    command = [
        str(find_chrome()),
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--run-all-compositor-stages-before-draw",
        "--no-pdf-header-footer",
        # Mermaid renders after load, so the page needs virtual time to settle.
        "--virtual-time-budget=90000",
        f"--print-to-pdf={pdf_path}",
        html_path.as_uri(),
    ]
    subprocess.run(command, capture_output=True, text=True, timeout=900)

    if not pdf_path.exists():
        print(f"  FAILED  {markdown_path.name} - Chrome produced no PDF")
        return False
    print(f"  {markdown_path.name:26} -> {pdf_path.name}  ({pdf_path.stat().st_size:,} bytes)")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("documents", nargs="*", help="Markdown files (default: README.md)")
    parser.add_argument("--all", action="store_true", help="render all five documents")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    root = settings.paths.project_root
    out_dir = settings.paths.master_excel_path.parent
    work = settings.paths.state_dir / "docs-vendor"

    if args.all:
        names = list(DOCUMENTS)
    elif args.documents:
        names = args.documents
    else:
        names = ["README.md"]

    print(f"\nRendering {len(names)} document(s) to {out_dir}\n")
    scripts = vendor_scripts(work)

    failures = 0
    for name in names:
        source = (root / name).resolve()
        if not source.is_file():
            print(f"  MISSING {name}")
            failures += 1
            continue
        target = out_dir / PDF_NAMES.get(source.name, f"{source.stem}.pdf")
        if not render(source, target, scripts, work):
            failures += 1

    print()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
