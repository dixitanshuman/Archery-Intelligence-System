"""Build the squad dossier PDF.

    python -m vbf_dossier              # write the PDF
    python -m vbf_dossier --html       # leave the HTML beside it, for inspection
    python -m vbf_dossier --status     # what would be in it, and what would not

Headless Chrome does the printing, the same mechanism `build_docs_pdf.py` uses:
the pages are CSS grid and inline SVG, and no Python PDF writer in the project
renders either faithfully.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from build_docs_pdf import find_chrome
from config import Settings
from reporting.branding import load_brand
from utils.logger import get_logger
from vbf_dossier.data import load_squad_dossiers
from vbf_dossier.render import build_document

logger = get_logger(__name__)

OUTPUT_NAME = "VBF Squad Performance Dossiers.pdf"


def _excluded(dossiers) -> list:
    """Squad members with no result anywhere. They get no page.

    Reported rather than silently dropped: a roster of 25 producing 24 pages is
    a fact the reader should be told once, on the cover, instead of noticing by
    counting.
    """
    return [d for d in dossiers if not d.has_data]


def build(*, keep_html: bool = False) -> Path:
    settings = Settings.from_env()
    paths = settings.paths
    out_dir = paths.project_root / "Results" / "Reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / OUTPUT_NAME

    dossiers = load_squad_dossiers()
    skipped = _excluded(dossiers)
    included = [d for d in dossiers if d.has_data]

    brand = load_brand(paths.project_root / "vbf_logo.jpg")
    html = build_document(included, brand, date.today(), skipped=skipped)

    if keep_html:
        html_path = out_dir / (pdf_path.stem + ".html")
        html_path.write_text(html, encoding="utf-8")
        logger.info("HTML written to %s", html_path)

    with tempfile.TemporaryDirectory(prefix="vbf-dossier-") as tmp:
        source = Path(tmp) / "dossiers.html"
        source.write_text(html, encoding="utf-8")
        argv = [
            str(find_chrome()), "--headless=new", "--disable-gpu",
            "--no-pdf-header-footer",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=10000",
            f"--print-to-pdf={pdf_path}",
            source.as_uri(),
        ]
        completed = subprocess.run(argv, capture_output=True, text=True)

    if not pdf_path.exists():
        raise RuntimeError(
            "Chrome produced no PDF.\n" + (completed.stderr or "")[:1500])

    print(f"\n{pdf_path}")
    print(f"  {2 + 2 * len(included)} pages - cover, method, and 2 per athlete "
          f"for {len(included)} athletes")
    if skipped:
        print(f"  {len(skipped)} squad member(s) omitted for want of any result: "
              + ", ".join(f"{d.name} ({d.aai_id})" for d in skipped))
    print(f"  {pdf_path.stat().st_size / 1024:.0f} KB")
    return pdf_path


def status() -> int:
    dossiers = load_squad_dossiers()
    print(f"{'archer':<26} {'id':<12} sections")
    for d in dossiers:
        if not d.has_data:
            print(f"{d.name:<26} {d.aai_id:<12} NO RESULTS - omitted")
            continue
        segs = "; ".join(
            f"{s.age_level}/{s.bow_style[:4]} {s.rounds}r"
            f"{'' if s.talent.index is None else f' idx {s.talent.index:.0f}'}"
            for s in d.segments)
        print(f"{d.name:<26} {d.aai_id:<12} {segs}")
    have = [d for d in dossiers if d.has_data]
    print(f"\n{len(have)} of {len(dossiers)} have results "
          f"-> {1 + len(have)} pages")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Squad dossier PDF.")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--html", action="store_true",
                        help="keep the HTML beside the PDF")
    args = parser.parse_args(argv)
    if args.status:
        return status()
    try:
        build(keep_html=args.html)
    except Exception as exc:                       # noqa: BLE001 - reported, not swallowed
        print(f"\nFAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
