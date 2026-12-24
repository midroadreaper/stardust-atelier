"""Same-origin `/studio/` workbench HTML asset loader and local zero-GPU preview server."""

from __future__ import annotations

from pathlib import Path

STUDIO_HTML_PATH: Path = Path(__file__).with_name("index.html")


def load_studio_html() -> str:
    return STUDIO_HTML_PATH.read_text(encoding="utf-8")
