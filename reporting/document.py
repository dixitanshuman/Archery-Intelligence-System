"""Turning the HTML report into a PDF.

Headless Chrome does the printing, which is the same mechanism
``build_docs_pdf.py`` already uses to render the project documentation. Reusing
it rather than adding a PDF library is a deliberate choice:

*It adds no dependency.* This project runs on four runtime packages and a
reportlab or weasyprint layer would be a fifth, purchased for one feature.

*It is the only engine already proven on this machine.* The documentation PDF is
produced this way today, so the browser is installed and the approach is known to
work here.

*It gives real typesetting.* Repeating table headers across page breaks, widow
and orphan control, and page-break avoidance inside a figure are one CSS
declaration each in a browser and substantial work in a drawing library.

The one cost is that a browser must be installed. That is checked up front and
reported as a clear, actionable failure rather than as a missing file at the end
of a two-minute run.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.errors import OutputWriteError
from utils.logger import get_logger
from utils.paths import ensure_dir, long_path, path_exists

logger = get_logger(__name__)

__all__ = ["find_browser", "write_pdf", "BROWSER_CANDIDATES"]

#: Chromium-family browsers, in preference order. Matches ``build_docs_pdf.py``.
BROWSER_CANDIDATES: tuple[Path, ...] = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)

#: The report is static HTML with inline SVG - nothing to wait for beyond layout.
#: A short budget still guards against a pathological document hanging the run.
_VIRTUAL_TIME_MS = 20_000
_TIMEOUT_SECONDS = 300


def find_browser() -> Path:
    """The first installed Chromium-family browser.

    Raises:
        OutputWriteError: None is installed, with the paths that were tried.
    """
    for candidate in BROWSER_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise OutputWriteError(
        "No Chrome or Edge installation was found, and one is required to render "
        "the report to PDF. Looked in:\n  "
        + "\n  ".join(str(c) for c in BROWSER_CANDIDATES)
        + "\nInstall either browser, or run with --html to keep the HTML report, "
        "which any browser can open and print."
    )


def write_pdf(html: str, target: Path, *, keep_html: bool = False) -> Path:
    """Render *html* to *target*.

    The HTML is written beside the PDF so a failed render can be inspected, and
    removed afterwards unless *keep_html* is set.

    Raises:
        OutputWriteError: The browser is missing, the target is locked, or the
            render produced no file.
    """
    browser = find_browser()
    ensure_dir(target.parent)

    html_path = target.with_suffix(".html")
    html_path.write_text(html, encoding="utf-8")

    if path_exists(target):
        try:
            long_path(target).unlink()
        except PermissionError as exc:
            raise OutputWriteError(
                f"{target.name} is open in another program and cannot be replaced. "
                "Close it and run again."
            ) from exc

    command = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--run-all-compositor-stages-before-draw",
        "--no-pdf-header-footer",
        f"--virtual-time-budget={_VIRTUAL_TIME_MS}",
        f"--print-to-pdf={target}",
        html_path.as_uri(),
    ]

    logger.info("Rendering %s with %s", target.name, browser.name)
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, timeout=_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired as exc:
        raise OutputWriteError(
            f"The browser did not finish rendering {target.name} within "
            f"{_TIMEOUT_SECONDS} seconds. The HTML was kept at {html_path}."
        ) from exc

    if not path_exists(target):
        detail = (completed.stderr or completed.stdout or "").strip()[:400]
        raise OutputWriteError(
            f"The browser produced no PDF for {target.name}. The HTML was kept at "
            f"{html_path} and can be opened directly."
            + (f"\nBrowser output: {detail}" if detail else "")
        )

    if not keep_html:
        try:
            long_path(html_path).unlink()
        except OSError:  # Best effort; the PDF is what matters.
            logger.debug("Could not remove the intermediate %s", html_path.name)

    size = long_path(target).stat().st_size
    logger.info(
        "Wrote %s (%s bytes)", target.name, f"{size:,}",
        extra={"event": "report.pdf_written", "bytes": size},
    )
    return target
