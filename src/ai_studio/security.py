"""Security helpers: path-traversal guard and secret redaction."""

from __future__ import annotations

import re
from pathlib import Path

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{16,}", re.IGNORECASE),
    re.compile(r"hf_[A-Za-z0-9]{16,}"),
    re.compile(r"tskey-[A-Za-z0-9_\-]{12,}"),
    re.compile(r"ya29\.[A-Za-z0-9_\-\.]+"),
    re.compile(r"1//[A-Za-z0-9_\-\.]+"),
    re.compile(r"GOCSPX-[A-Za-z0-9_\-]+"),
    re.compile(r"ey[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{6,}"),
    re.compile(r"(?:refresh_token|access_token|client_secret|ts_authkey|mobile_access_token|HF_TOKEN)['\":=\s]+([A-Za-z0-9_\-\./]{12,})", re.IGNORECASE),
)


def safe_resolve_under(base_dir: Path, untrusted_relative: str) -> Path:
    """Resolve `untrusted_relative` strictly inside `base_dir`, blocking `..` / drive escapes.

    Fixes the path-traversal flaw identified in comfy-colab-kit v0.6.0 setup.py workflow routes.
    """
    raw = (untrusted_relative or "").strip()
    if not raw or "\x00" in raw:
        raise ValueError("Empty or null-byte path rejected")
    if raw.startswith(("/", "\\")) or (len(raw) >= 2 and raw[1] == ":"):
        raise ValueError(f"Absolute path rejected: {raw!r}")

    base = base_dir.resolve()
    candidate = (base / raw).resolve()
    if not candidate.is_relative_to(base) or candidate == base:
        raise ValueError(f"Path traversal rejected: {raw!r}")
    return candidate


def redact_secrets(text: str) -> str:
    """Scrub OAuth tokens, refresh tokens, JWTs, and API keys before logging."""
    out = text or ""
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED_SECRET]", out)
    return out
