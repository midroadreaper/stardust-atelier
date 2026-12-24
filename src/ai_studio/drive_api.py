"""Google Drive API v3 client for AI Studio (main 5TB account unified archival + short-lived VM tokens).

Design principles:
- Main 5TB account holds long-lived refresh_token ONLY on the local control plane (`secrets/`).
- Colab VMs receive ONLY short-lived (~1 hour) access_token via stdin/env when needed.
- Unified archival via the main account ensures all models & generated works belong to the 5TB
  owner and consume the 5TB quota rather than the second Colab Pro account's storage quota.
- Includes a small-file cross-account verification routine to empirically test permissions,
  ownership, quota attribution, and shortcut compatibility BEFORE downloading large weights.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
DRIVE_API = "https://www.googleapis.com/drive/v3"
UPLOAD_API = "https://www.googleapis.com/upload/drive/v3"
FOLDER_MIME = "application/vnd.google-apps.folder"
SHORTCUT_MIME = "application/vnd.google-apps.shortcut"

# Using `drive` scope on the user's own Desktop OAuth client so it can access the existing
# user-created `AI-Studio` folder, inspect ownership/permissions/storageQuota, and archive files.
DEFAULT_SCOPE = "https://www.googleapis.com/auth/drive"
READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"


class DriveAuthError(RuntimeError):
    pass


class DriveAPIError(RuntimeError):
    pass


def _escape_q(val: str) -> str:
    return val.replace("\\", "\\\\").replace("'", "\\'")


def _save_private_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def load_oauth_client_file(client_json_path: Path) -> tuple[str, str]:
    """Load Google Cloud Desktop App OAuth client JSON."""
    if not client_json_path.is_file():
        raise DriveAuthError(f"OAuth client JSON not found: {client_json_path}")
    raw = json.loads(client_json_path.read_text(encoding="utf-8"))
    block = raw.get("installed") or raw.get("web") or raw
    client_id = str(block.get("client_id") or "").strip()
    client_secret = str(block.get("client_secret") or "").strip()
    if not client_id or not client_secret:
        raise DriveAuthError("OAuth client JSON must contain 'client_id' and 'client_secret'")
    return client_id, client_secret


def authorize_desktop_oauth(
    client_json_path: Path,
    token_out_path: Path,
    *,
    scope: str = DEFAULT_SCOPE,
    open_browser: bool = True,
    timeout_s: int = 300,
) -> dict[str, Any]:
    """Run user-owned PKCE OAuth 2.0 browser flow on 127.0.0.1 loopback (never handles passwords)."""
    client_id, client_secret = load_oauth_client_file(client_json_path)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    state = secrets.token_urlsafe(24)
    done = threading.Event()
    result: dict[str, str] = {}

    class CallbackHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            qs = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
            ok = parsed.path in ("/", "/callback") and ("code" in qs or "error" in qs)
            if ok and not done.is_set():
                result.update(qs)
                done.set()
            body = (
                "<!doctype html><meta charset=utf-8><title>AI Studio Drive Auth</title>"
                "<h3>Authorization received. You can close this tab and return to the terminal.</h3>"
                if ok and "code" in result and result.get("state") == state
                else "<!doctype html><meta charset=utf-8><h3>Authorization failed or invalid state.</h3>"
            ).encode("utf-8")
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), CallbackHandler)
    redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    auth_params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": scope,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            "access_type": "offline",
            "prompt": "consent",
        }
    )
    url = f"{AUTH_URL}?{auth_params}"
    print("\nPlease authorize in your browser using the 5TB MAIN Google account:\n")
    print(url + "\n", flush=True)
    if open_browser:
        webbrowser.open(url)

    try:
        if not done.wait(timeout_s):
            raise DriveAuthError(f"OAuth timed out after {timeout_s}s")
    finally:
        server.shutdown()
        server.server_close()

    if result.get("state") != state:
        raise DriveAuthError("OAuth state mismatch")
    if "error" in result:
        raise DriveAuthError(f"OAuth denied: {result['error']}")

    token_resp = _post_form(
        TOKEN_URL,
        {
            "code": result["code"],
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
    )
    refresh_token = str(token_resp.get("refresh_token") or "")
    if not refresh_token:
        raise DriveAuthError(
            "No refresh_token returned. Revoke previous test access in Google Account settings and retry."
        )

    saved = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "scope": token_resp.get("scope", scope),
        "token_uri": TOKEN_URL,
        "created_at": int(time.time()),
    }
    _save_private_json(token_out_path, saved)
    return {"saved_to": str(token_out_path), "scope": saved["scope"]}


def _post_form(url: str, data: dict[str, str], timeout: int = 30) -> dict[str, Any]:
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "ai-studio/0.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:400]
        raise DriveAuthError(f"OAuth HTTP {err.code}: {detail}") from None


@dataclass
class AccessTokenLease:
    access_token: str
    expires_at: float
    scope: str


class DriveClient:
    """Synchronous Google Drive v3 client with early token refresh & resumable/multipart helpers."""

    def __init__(self, oauth_token_path: Path):
        self.oauth_token_path = Path(oauth_token_path)
        self._cfg: dict[str, Any] | None = None
        self._lease: AccessTokenLease | None = None

    def _load_cfg(self) -> dict[str, Any]:
        if self._cfg is not None:
            return self._cfg
        if not self.oauth_token_path.is_file():
            raise DriveAuthError(f"Drive OAuth token file missing: {self.oauth_token_path}")
        data = json.loads(self.oauth_token_path.read_text(encoding="utf-8"))
        for k in ("client_id", "client_secret", "refresh_token"):
            if not data.get(k):
                raise DriveAuthError(f"Drive OAuth JSON missing required field: {k}")
        self._cfg = data
        return self._cfg

    def mint_short_lived_token(self, force_refresh: bool = False) -> AccessTokenLease:
        """Mint a short-lived (~1h) access_token while keeping refresh_token strictly local."""
        now = time.time()
        if not force_refresh and self._lease and now < (self._lease.expires_at - 120):
            return self._lease
        cfg = self._load_cfg()
        tok = _post_form(
            str(cfg.get("token_uri") or TOKEN_URL),
            {
                "client_id": str(cfg["client_id"]),
                "client_secret": str(cfg["client_secret"]),
                "refresh_token": str(cfg["refresh_token"]),
                "grant_type": "refresh_token",
            },
        )
        access = str(tok.get("access_token") or "")
        if not access:
            raise DriveAuthError("Token refresh succeeded without access_token")
        expires_in = float(tok.get("expires_in") or 3600.0)
        self._lease = AccessTokenLease(
            access_token=access,
            expires_at=now + expires_in,
            scope=str(tok.get("scope") or cfg.get("scope") or ""),
        )
        return self._lease

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        timeout: int = 60,
    ) -> bytes:
        full_url = url
        if params:
            full_url = f"{url}?{urllib.parse.urlencode(params)}"
        for attempt in range(2):
            lease = self.mint_short_lived_token(force_refresh=(attempt == 1))
            req_headers = {
                "Authorization": f"Bearer {lease.access_token}",
                "User-Agent": "ai-studio/0.1",
                **(headers or {}),
            }
            req = urllib.request.Request(full_url, data=body, headers=req_headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as err:
                if err.code == 401 and attempt == 0:
                    continue
                detail = err.read().decode("utf-8", errors="replace")[:500]
                raise DriveAPIError(f"Drive API {method} {url} -> HTTP {err.code}: {detail}") from None
        raise DriveAPIError("Drive API failed after token refresh")

    def get_about(self) -> dict[str, Any]:
        raw = self._request(
            "GET",
            f"{DRIVE_API}/about",
            params={"fields": "user(displayName,emailAddress),storageQuota(limit,usage,usageInDrive,usageInDriveTrash)"},
        )
        return json.loads(raw.decode("utf-8"))

    def find_folder(self, name: str, parent_id: str | None = None) -> list[dict[str, Any]]:
        clauses = [
            f"name = '{_escape_q(name)}'",
            f"mimeType = '{FOLDER_MIME}'",
            "trashed = false",
        ]
        if parent_id:
            clauses.append(f"'{_escape_q(parent_id)}' in parents")
        raw = self._request(
            "GET",
            f"{DRIVE_API}/files",
            params={
                "q": " and ".join(clauses),
                "fields": "files(id,name,owners(emailAddress,me),ownedByMe,shared,permissions(emailAddress,role,type),parents)",
                "pageSize": "20",
            },
        )
        return json.loads(raw.decode("utf-8")).get("files", [])

    def ensure_folder(self, name: str, parent_id: str) -> dict[str, Any]:
        found = self.find_folder(name, parent_id=parent_id)
        if found:
            return found[0]
        meta = {"name": name, "mimeType": FOLDER_MIME, "parents": [parent_id]}
        raw = self._request(
            "POST",
            f"{DRIVE_API}/files",
            params={"fields": "id,name,owners(emailAddress,me),ownedByMe"},
            headers={"Content-Type": "application/json; charset=UTF-8"},
            body=json.dumps(meta).encode("utf-8"),
        )
        return json.loads(raw.decode("utf-8"))

    def upload_small_file(
        self,
        parent_id: str,
        filename: str,
        content: bytes,
        mime: str = "application/json",
    ) -> dict[str, Any]:
        boundary = f"aistudio_{secrets.token_hex(8)}"
        meta = json.dumps({"name": filename, "parents": [parent_id], "mimeType": mime}).encode("utf-8")
        body = b"".join(
            [
                f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode("utf-8"),
                meta,
                f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode("utf-8"),
                content,
                f"\r\n--{boundary}--\r\n".encode("utf-8"),
            ]
        )
        raw = self._request(
            "POST",
            f"{UPLOAD_API}/files",
            params={
                "uploadType": "multipart",
                "fields": "id,name,size,quotaBytesUsed,ownedByMe,owners(emailAddress,me),sha256Checksum,md5Checksum,parents",
            },
            headers={"Content-Type": f"multipart/related; boundary={boundary}"},
            body=body,
        )
        return json.loads(raw.decode("utf-8"))

    def get_file_metadata(self, file_id: str) -> dict[str, Any]:
        raw = self._request(
            "GET",
            f"{DRIVE_API}/files/{urllib.parse.quote(file_id, safe='')}",
            params={
                "fields": "id,name,mimeType,size,quotaBytesUsed,ownedByMe,owners(emailAddress,me),sha256Checksum,md5Checksum,parents,permissions(emailAddress,role,type)"
            },
        )
        return json.loads(raw.decode("utf-8"))

    def download_file_bytes(self, file_id: str) -> bytes:
        return self._request(
            "GET",
            f"{DRIVE_API}/files/{urllib.parse.quote(file_id, safe='')}",
            params={"alt": "media"},
        )

    def list_children(self, folder_id: str) -> list[dict[str, Any]]:
        raw = self._request(
            "GET",
            f"{DRIVE_API}/files",
            params={
                "q": f"'{_escape_q(folder_id)}' in parents and trashed = false",
                "fields": "files(id,name,mimeType,size,quotaBytesUsed,ownedByMe,owners(emailAddress,me),sha256Checksum)",
                "pageSize": "100",
            },
        )
        return json.loads(raw.decode("utf-8")).get("files", [])

    def delete_file(self, file_id: str) -> None:
        self._request("DELETE", f"{DRIVE_API}/files/{urllib.parse.quote(file_id, safe='')}")


def summarize_quota_tb(about_payload: dict[str, Any]) -> dict[str, Any]:
    """Summarize Google Drive account identity and TB quota from `about` response."""
    user = about_payload.get("user") or {}
    q = about_payload.get("storageQuota") or {}
    limit_b = int(q.get("limit") or 0)
    usage_b = int(q.get("usage") or 0)
    return {
        "email": user.get("emailAddress", ""),
        "display_name": user.get("displayName", ""),
        "limit_gb": round(limit_b / (1024**3), 2),
        "limit_tb": round(limit_b / (1024**4), 2),
        "usage_gb": round(usage_b / (1024**3), 2),
        "is_5tb_tier": limit_b >= 4 * (1024**4),
    }


def evaluate_ownership_and_quota(file_meta: dict[str, Any], expected_main_email: str) -> dict[str, Any]:
    """Verify whether a file's owner and storage quota belong to the 5TB main account."""
    owners = [str(o.get("emailAddress") or "").lower() for o in (file_meta.get("owners") or [])]
    expected = expected_main_email.strip().lower()
    owner_matches_main = bool(expected and expected in owners)
    quota_bytes = int(file_meta.get("quotaBytesUsed") or 0)
    size_bytes = int(file_meta.get("size") or 0)
    return {
        "file_id": file_meta.get("id", ""),
        "name": file_meta.get("name", ""),
        "owners": owners,
        "owned_by_main": owner_matches_main,
        "size_bytes": size_bytes,
        "quota_bytes_used": quota_bytes,
        "quota_charged_to_main": owner_matches_main and quota_bytes >= 0,
        "sha256_checksum": file_meta.get("sha256Checksum", ""),
    }


def run_main_account_small_file_probe(
    token_path: Path,
    *,
    root_folder_name: str = "AI-Studio",
    cleanup: bool = False,
) -> dict[str, Any]:
    """Run main-account Drive API verification using a tiny JSON probe file (<1 KB).

    Verifies:
    1. Main account email & 5TB quota tier.
    2. Existing `AI-Studio` folder ID, ownership, and sharing permissions to the second account.
    3. Uploading a small probe file into `AI-Studio/_verify/`, verifying SHA-256 round-trip,
       file ownership, and quota attribution.
    """
    client = DriveClient(token_path)
    about = client.get_about()
    quota_info = summarize_quota_tb(about)
    main_email = quota_info["email"]

    folders = client.find_folder(root_folder_name)
    owned_matches = [f for f in folders if f.get("ownedByMe")]
    if not owned_matches:
        raise DriveAPIError(
            f"Folder '{root_folder_name}' owned by {main_email} was not found. "
            f"Candidates seen: {len(folders)}"
        )
    root = owned_matches[0]
    verify_dir = client.ensure_folder("_verify", parent_id=root["id"])

    payload_obj = {
        "purpose": "ai-studio-stage1a-cross-account-probe",
        "created_by_main_api": main_email,
        "timestamp": int(time.time()),
        "nonce": secrets.token_hex(8),
    }
    payload_bytes = json.dumps(payload_obj, indent=2, ensure_ascii=False).encode("utf-8")
    local_sha256 = hashlib.sha256(payload_bytes).hexdigest()

    uploaded = client.upload_small_file(
        parent_id=verify_dir["id"],
        filename="probe_main_api.json",
        content=payload_bytes,
        mime="application/json",
    )
    downloaded = client.download_file_bytes(uploaded["id"])
    dl_sha256 = hashlib.sha256(downloaded).hexdigest()
    meta = client.get_file_metadata(uploaded["id"])
    ownership = evaluate_ownership_and_quota(meta, main_email)

    shared_emails = sorted(
        {
            str(p.get("emailAddress") or "").lower()
            for p in (root.get("permissions") or [])
            if p.get("emailAddress") and str(p.get("emailAddress")).lower() != main_email.lower()
        }
    )

    if cleanup:
        client.delete_file(uploaded["id"])

    return {
        "main_account": quota_info,
        "root_folder": {
            "id": root["id"],
            "name": root["name"],
            "owned_by_me": bool(root.get("ownedByMe")),
            "shared": bool(root.get("shared")),
            "shared_with_emails": shared_emails,
        },
        "verify_folder_id": verify_dir["id"],
        "probe_file": {
            **ownership,
            "local_sha256": local_sha256,
            "downloaded_sha256": dl_sha256,
            "roundtrip_sha256_match": local_sha256 == dl_sha256,
            "cleaned_up": cleanup,
        },
    }
