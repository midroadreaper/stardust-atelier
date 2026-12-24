"""Tailscale L3 private mobile access key storage & validation.

Stores the user's reusable+ephemeral Tailscale Auth Key strictly inside gitignored
`secrets/tailscale_authkey.txt` (or reads from `AISTUDIO_TS_AUTHKEY` env var).
Keys are never committed to Git, never written to logs, and deleted from Colab VM
disk immediately after loading into memory.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .config import default_secrets_dir

DEFAULT_TS_KEY_FILENAME = "tailscale_authkey.txt"


def default_tailscale_key_path(secrets_dir: Path | None = None) -> Path:
    return (secrets_dir or default_secrets_dir()) / DEFAULT_TS_KEY_FILENAME


def validate_tailscale_authkey(key: str) -> str:
    cleaned = (key or "").strip()
    if not cleaned:
        raise ValueError("Tailscale Auth Key cannot be empty.")
    if not cleaned.startswith("tskey-auth-"):
        raise ValueError(
            "Tailscale Auth Key must start with 'tskey-auth-' "
            "(create a Reusable + Ephemeral key in Tailscale Admin -> Settings -> Keys)."
        )
    if len(cleaned) < 24:
        raise ValueError("Tailscale Auth Key appears truncated or invalid.")
    return cleaned


def mask_tailscale_key(key: str) -> str:
    s = (key or "").strip()
    if len(s) <= 16:
        return "[REDACTED_TS_KEY]"
    return f"{s[:14]}...{s[-4:]}"


def save_tailscale_authkey(key: str, *, secrets_dir: Path | None = None) -> dict[str, Any]:
    valid = validate_tailscale_authkey(key)
    path = default_tailscale_key_path(secrets_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(valid + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass
    return {
        "ok": True,
        "path": str(path),
        "masked_key": mask_tailscale_key(valid),
    }


def load_tailscale_authkey(*, secrets_dir: Path | None = None) -> str:
    env_key = (os.environ.get("AISTUDIO_TS_AUTHKEY") or "").strip()
    if env_key:
        return validate_tailscale_authkey(env_key)
    path = default_tailscale_key_path(secrets_dir)
    if not path.is_file():
        return ""
    raw = path.read_text(encoding="utf-8").strip()
    return validate_tailscale_authkey(raw) if raw else ""


def tailscale_status_summary(*, secrets_dir: Path | None = None) -> dict[str, Any]:
    path = default_tailscale_key_path(secrets_dir)
    env_set = bool((os.environ.get("AISTUDIO_TS_AUTHKEY") or "").strip())
    file_set = path.is_file() and bool(path.read_text(encoding="utf-8").strip())
    key = ""
    err = ""
    try:
        key = load_tailscale_authkey(secrets_dir=secrets_dir)
    except ValueError as exc:
        err = str(exc)
    return {
        "configured": bool(key),
        "source": "env" if env_set else ("file" if file_set else "none"),
        "path": str(path),
        "masked_key": mask_tailscale_key(key) if key else "",
        "error": err,
    }
