"""Render one page of a PDF to a PNG, for reading a chart by hand.

The extractor writes a picture only for pages it raises a question about, so a
page that read badly *without* asking has none. This makes one on demand, at
the same scale the extractor uses.

    python render_page.py "<file name fragment>" 52 [63 ...]
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import pypdfium2

SCALE = 2.0
OUT = Path("Logs/state/elimination_pages")


def main() -> int:
    fragment, pages = sys.argv[1], [int(p) for p in sys.argv[2:]]
    matches = [p for p in glob.glob("Results/Complete/*.pdf") if fragment in p]
    if len(matches) != 1:
        print(f"{len(matches)} file(s) match {fragment!r}")
        return 2
    path = Path(matches[0])
    OUT.mkdir(parents=True, exist_ok=True)
    pdf = pypdfium2.PdfDocument(str(path))
    try:
        for number in pages:
            image = pdf[number - 1].render(scale=SCALE).to_pil()
            out = OUT / f"{path.stem[:50]}_p{number}.png"
            image.save(out)
            print(f"  page {number} -> {out}")
    finally:
        pdf.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
