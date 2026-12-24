"""Google Drive manifest, deduplication, and output archival helpers.

Ensures:
- All models and generated works are archived via the user's primary Google Drive account.
- Duplicate weight uploads are prevented via SHA-256 + filename lookup in Drive & manifest.
- Large files use 4 MiB resumable upload chunks (no full-file RAM buffering).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .config import DRIVE_SUBDIRS
from .drive_api import DRIVE_API, UPLOAD_API, DriveAPIError, DriveClient

RESUMABLE_CHUNK = 4 * 1024 * 1024  # 4 MiB (16 * 256 KiB)


def resolve_drive_root_id(
    client: DriveClient,
    explicit_root_id: str = "",
    *,
    folder_name: str = "AI-Studio",
) -> str:
    """Resolve the user's Drive root folder ID from explicit arg, env var, or auto-discovery/creation."""
    candidate = (explicit_root_id or os.environ.get("AI_STUDIO_DRIVE_ROOT_ID") or "").strip()
    if candidate:
        return candidate
    matches = client.find_folder(folder_name)
    owned = [f for f in matches if f.get("ownedByMe")]
    if owned:
        return str(owned[0]["id"])
    # Never implicitly adopt a third-party shared folder with the same name; create an owned folder in My Drive.
    created = client.ensure_folder(folder_name, parent_id="root")
    return str(created["id"])


def resolve_drive_owner_email(client: DriveClient) -> str:
    """Best-effort lookup of the authenticated Drive account's email address."""
    try:
        about = client.get_about()
        return str((about.get("user") or {}).get("emailAddress") or "").strip()
    except Exception:
        return ""


def ensure_drive_layout(client: DriveClient, root_folder_id: str) -> dict[str, str]:
    """Ensure all standard `AI-Studio/` subdirectories exist and return path -> folder_id map."""
    folders: dict[str, str] = {"": root_folder_id}
    for sub in DRIVE_SUBDIRS:
        cur = ""
        parent = root_folder_id
        for part in sub.split("/"):
            cur = f"{cur}/{part}" if cur else part
            if cur not in folders:
                created = client.ensure_folder(part, parent_id=parent)
                folders[cur] = created["id"]
            parent = folders[cur]
    return folders


def find_existing_drive_file(
    client: DriveClient,
    parent_id: str,
    filename: str,
    expected_sha256: str = "",
) -> dict[str, Any] | None:
    """Return existing file metadata in `parent_id` if filename (and optional sha256) matches."""
    children = client.list_children(parent_id)
    for item in children:
        if item.get("name") != filename:
            continue
        remote_sha = str(item.get("sha256Checksum") or "").lower()
        if expected_sha256 and remote_sha and remote_sha != expected_sha256.lower():
            continue
        return item
    return None


def upsert_json_file(
    client: DriveClient,
    parent_id: str,
    filename: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create or replace a JSON metadata/manifest file on main Drive."""
    existing = find_existing_drive_file(client, parent_id, filename)
    raw_bytes = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    if existing:
        # Delete and re-upload cleanly for small JSON manifests to guarantee fresh metadata
        client.delete_file(existing["id"])
    return client.upload_small_file(parent_id, filename, raw_bytes, mime="application/json")


def load_or_init_manifest(client: DriveClient, manifests_folder_id: str) -> dict[str, Any]:
    existing = find_existing_drive_file(client, manifests_folder_id, "models.manifest.json")
    if existing:
        try:
            raw = client.download_file_bytes(existing["id"])
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("models"), dict):
                return data
        except Exception:
            pass
    return {
        "schema_version": 1,
        "updated_at": int(time.time()),
        "models": {},
    }


def resumable_upload_file_with_token(
    access_token: str,
    parent_id: str,
    filename: str,
    file_path: Path,
    mime: str = "application/octet-stream",
) -> dict[str, Any]:
    """Stream-upload a local file to Google Drive using 4 MiB resumable chunks."""
    total_size = file_path.stat().st_size
    init_meta = json.dumps({"name": filename, "parents": [parent_id], "mimeType": mime}).encode("utf-8")
    init_req = urllib.request.Request(
        f"{UPLOAD_API}/files?uploadType=resumable&fields=id,name,size,quotaBytesUsed,owners(emailAddress),sha256Checksum",
        data=init_meta,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": mime,
            "X-Upload-Content-Length": str(total_size),
        },
        method="POST",
    )
    with urllib.request.urlopen(init_req, timeout=60) as resp:
        upload_url = resp.headers.get("Location") or resp.headers.get("location")
    if not upload_url:
        raise DriveAPIError("Drive resumable init did not return Location header")

    offset = 0
    final_meta: dict[str, Any] | None = None
    with open(file_path, "rb") as fh:
        while offset < total_size:
            chunk = fh.read(RESUMABLE_CHUNK)
            if not chunk:
                break
            end = offset + len(chunk) - 1
            req = urllib.request.Request(
                upload_url,
                data=chunk,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {offset}-{end}/{total_size}",
                },
                method="PUT",
            )
            try:
                with urllib.request.urlopen(req, timeout=300) as resp:
                    if resp.status in (200, 201):
                        final_meta = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                if err.code == 308:
                    pass
                else:
                    detail = err.read().decode("utf-8", errors="replace")[:300]
                    raise DriveAPIError(f"Resumable chunk HTTP {err.code}: {detail}") from None
            offset += len(chunk)

    if final_meta is None:
        raise DriveAPIError("Resumable upload ended without final 200/201 metadata")
    return final_meta


def archive_output_bytes(
    client: DriveClient,
    outputs_root_id: str,
    *,
    profile_id: str,
    job_id: str,
    filename: str,
    image_bytes: bytes,
    metadata: dict[str, Any],
    mime: str = "image/png",
) -> dict[str, Any]:
    """Archive a generated output image + job.json to `AI-Studio/outputs/<profile>/<YYYY-MM>/<job_id>/`."""
    ym = time.strftime("%Y-%m")
    p_dir = client.ensure_folder(profile_id, parent_id=outputs_root_id)
    ym_dir = client.ensure_folder(ym, parent_id=p_dir["id"])
    job_dir = client.ensure_folder(job_id, parent_id=ym_dir["id"])

    img_sha = hashlib.sha256(image_bytes).hexdigest()
    img_meta = client.upload_small_file(job_dir["id"], filename, image_bytes, mime=mime)
    job_payload = {
        **metadata,
        "job_id": job_id,
        "profile_id": profile_id,
        "output_filename": filename,
        "output_file_id": img_meta["id"],
        "output_sha256": img_sha,
        "output_size_bytes": len(image_bytes),
        "archived_at": int(time.time()),
    }
    manifest_meta = client.upload_small_file(
        job_dir["id"],
        "job.json",
        json.dumps(job_payload, indent=2, ensure_ascii=False).encode("utf-8"),
        mime="application/json",
    )
    return {
        "job_folder_id": job_dir["id"],
        "image_file_id": img_meta["id"],
        "image_owners": [o.get("emailAddress") for o in (img_meta.get("owners") or [])],
        "image_quota_bytes": int(img_meta.get("quotaBytesUsed") or 0),
        "image_sha256": img_sha,
        "image_sha256_match": str(img_meta.get("sha256Checksum") or "").lower() == img_sha,
        "job_json_file_id": manifest_meta["id"],
    }
