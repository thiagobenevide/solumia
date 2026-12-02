"""Company logos as PNG for the app: the source (brapi) only has SVG, which Flutter cannot draw
without a package that clashes with the app's dependencies. Converted once and kept on disk; a
ticker without a logo is remembered for a week so it is not fetched on every map."""

import re
import time
from pathlib import Path

import resvg_py

SIZE = 128  # px wide: sharp in a 44 px circle on a high density screen
RETRY_MISSING_SECONDS = 7 * 24 * 3600


def folder(base: Path) -> Path:
    path = base / "logos"
    path.mkdir(parents=True, exist_ok=True)
    return path


def clean(ticker: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", ticker.upper())


def stored(base: Path, ticker: str) -> bytes | None:
    """The PNG already converted, b"" when the ticker is known to have no logo, None to fetch."""
    t = clean(ticker)
    png = folder(base) / f"{t}.png"
    if png.exists():
        return png.read_bytes()
    missing = folder(base) / f"{t}.none"
    if missing.exists() and time.time() - missing.stat().st_mtime < RETRY_MISSING_SECONDS:
        return b""
    return None


def to_png(svg: str) -> bytes:
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=SIZE))


def save(base: Path, ticker: str, svg: str | None) -> bytes:
    """Converts and keeps the logo; without one (or an SVG that fails to render) marks it as
    missing."""
    t = clean(ticker)
    png = b""
    if svg:
        try:
            png = to_png(svg)
        except ValueError:
            png = b""
    if png:
        (folder(base) / f"{t}.png").write_bytes(png)
    else:
        (folder(base) / f"{t}.none").touch()
    return png
