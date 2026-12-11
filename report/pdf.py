"""HTML -> PDF / PNG.

Default backend prints with the Edge or Chrome already installed, via its
headless mode — nothing to install. If Playwright is installed (optional),
`backend: auto` uses it instead for finer control, falling back to the
browser CLI if Playwright's own Chromium isn't downloaded.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from core.config import PdfSettings

log = logging.getLogger(__name__)

_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
_ON_PATH = ["msedge", "google-chrome", "chromium", "chromium-browser", "chrome"]

A4_PX = (794, 1123)  # A4 at 96 dpi


class PdfError(RuntimeError):
    pass


def find_browser(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if Path(explicit).exists() else None
    for p in _CANDIDATES:
        if Path(p).exists():
            return p
    for name in _ON_PATH:
        found = shutil.which(name)
        if found:
            return found
    return None


def _run_headless(browser: str, args: list[str], url: str, timeout: int, output: Path) -> None:
    # A throwaway profile dir stops headless mode attaching to an already-open
    # Edge/Chrome window (which would exit immediately without printing).
    # ignore_cleanup_errors: a still-exiting browser child may hold files in it.
    with tempfile.TemporaryDirectory(prefix="scout-browser-", ignore_cleanup_errors=True) as profile:
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run",
               "--no-default-browser-check", "--disable-extensions",
               f"--user-data-dir={profile}", *args, url]
        log.debug("running %s", " ".join(cmd))
        started = time.monotonic()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise PdfError(f"Browser timed out after {timeout}s") from e
        if proc.returncode != 0:
            raise PdfError(f"Browser exited with {proc.returncode}: {proc.stderr.strip()[:500]}")
        # Some browser builds (Edge 158+) hand the job to a child process and
        # return before the file exists, so wait for it to appear and settle.
        _wait_for_file(output, timeout - (time.monotonic() - started))


def _wait_for_file(path: Path, timeout: float, poll: float = 0.2) -> None:
    """Return once `path` exists with the same non-zero size on two consecutive polls."""
    deadline = time.monotonic() + max(timeout, poll)
    last_size = -1
    while time.monotonic() < deadline:
        size = path.stat().st_size if path.exists() else 0
        if size > 0 and size == last_size:
            return
        last_size = size
        time.sleep(poll)


def _pdf_browser(html_path: Path, pdf_path: Path, settings: PdfSettings) -> None:
    browser = find_browser(settings.browser_path)
    if browser is None:
        raise PdfError("No Edge/Chrome found. Set pdf.browser_path in config/settings.yaml, "
                       "or install Playwright (see requirements.txt).")
    _run_headless(browser, [
        "--no-pdf-header-footer", "--print-to-pdf-no-header",   # new + old flag spellings
        f"--print-to-pdf={pdf_path}",
    ], html_path.resolve().as_uri(), settings.timeout_seconds, pdf_path)


def _pdf_playwright(html_path: Path, pdf_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        page.pdf(path=str(pdf_path), prefer_css_page_size=True, print_background=True)
        browser.close()


def html_to_pdf(html_path: Path, pdf_path: Path, settings: PdfSettings) -> Path:
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.unlink(missing_ok=True)
    backend = settings.backend
    if backend in ("auto", "playwright"):
        try:
            _pdf_playwright(html_path, pdf_path)
            backend = "playwright"
        except ImportError:
            if settings.backend == "playwright":
                raise PdfError("pdf.backend is 'playwright' but Playwright isn't installed") from None
            backend = "browser"
        except Exception as e:  # installed but no browser downloaded, etc.
            if settings.backend == "playwright":
                raise PdfError(f"Playwright failed: {e}") from e
            log.info("Playwright unavailable (%s); using system browser", type(e).__name__)
            backend = "browser"
    if backend == "browser":
        _pdf_browser(html_path, pdf_path, settings)

    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise PdfError(f"PDF was not written to {pdf_path}")
    return pdf_path


def html_to_png(html_path: Path, png_path: Path, settings: PdfSettings, scale: int = 2) -> Path:
    """Screenshot of page 1 — for README images and quick previews."""
    browser = find_browser(settings.browser_path)
    if browser is None:
        raise PdfError("No Edge/Chrome found for PNG rendering.")
    png_path.parent.mkdir(parents=True, exist_ok=True)
    png_path.unlink(missing_ok=True)    # so waiting for the file can't see a stale one
    w, h = A4_PX
    _run_headless(browser, [
        f"--window-size={w},{h}", f"--force-device-scale-factor={scale}",
        "--hide-scrollbars", f"--screenshot={png_path}",
    ], html_path.resolve().as_uri(), settings.timeout_seconds, png_path)
    if not png_path.exists() or png_path.stat().st_size == 0:
        raise PdfError(f"PNG was not written to {png_path}")
    return png_path


def merge_pdfs(paths: list[Path], out_path: Path) -> Path:
    """Concatenate PDFs in order (used by the shortlist batch)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for p in paths:
        writer.append(str(p))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        writer.write(f)
    return out_path
