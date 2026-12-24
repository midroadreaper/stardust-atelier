"""Cross-platform AI Studio control plane: start / stop / status / orphan cleanup.

Works identically on native Windows 11 (uv + Python 3.12 + OpenSSH) and Linux
(e.g. ChatGPT Dot / Muse cloud computer), with zero WSL2, Docker, or paid domain.
"""

from __future__ import annotations

import gzip
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from .anima_workflow import build_anima_app_mode_workflow
from .illustrious_workflow import build_illustrious_app_mode_workflow
from .krea2_workflow import build_krea2_app_mode_workflow
from .minimax_h3_workflow import build_minimax_h3_app_mode_workflow
from .moss_workflow import build_moss_app_mode_workflow
from .qwen21_workflow import build_qwen21_app_mode_workflow
from .colab_win import parse_ccu_balance, parse_sessions_text
from .config import (
    BudgetPolicy,
    default_secrets_dir,
    default_state_dir,
    project_root,
    validate_model_family,
)
from .drive_api import DriveClient
from .drive_sync import (
    ensure_drive_layout,
    find_existing_drive_file,
    load_or_init_manifest,
    resolve_drive_owner_email,
    resolve_drive_root_id,
    upsert_json_file,
)
from .guard import AccountLedger, admit_wake
from .prompt_studio import load_merged_catalog, supported_model_cards
from .stage1b import DEFAULT_MAIN_DRIVE_ROOT_ID, load_profile
from .studio_web import STUDIO_HTML_PATH, load_studio_html
from .tailscale_cfg import load_tailscale_authkey, tailscale_status_summary
from .vm_bootstrap import VM_BOOT_SCRIPT, VM_KIT_INIT_SCRIPT


def _colab_bin(root: Path) -> Path:
    if os.name == "nt":
        cand = root / ".venv" / "Scripts" / "colab.exe"
    else:
        cand = root / ".venv" / "bin" / "colab"
    if cand.is_file():
        return cand
    found = shutil.which("colab")
    if not found:
        raise FileNotFoundError("colab executable not found in .venv or PATH")
    return Path(found)


def _ssh_bin() -> str:
    found = shutil.which("ssh")
    if found:
        return found
    if os.name == "nt":
        return r"C:\Windows\System32\OpenSSH\ssh.exe"
    raise FileNotFoundError("ssh executable not found")


def _colab_cfg_path(root: Path) -> Path:
    p = root / "data" / "colab-cli" / "sessions.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _active_session_path(root: Path) -> Path:
    p = root / "data" / "state" / "active_session.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _ledger_path(root: Path, account_tag: str = "main") -> Path:
    p = root / "data" / "state" / f"ledger_{account_tag}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def run_colab_cmd(
    root: Path,
    *args: str,
    stdin_text: str | None = None,
    timeout: int = 120,
) -> subprocess.CompletedProcess[str]:
    colab = _colab_bin(root)
    cfg = _colab_cfg_path(root)
    env = {
        **os.environ,
        "PYTHONUNBUFFERED": "1",
        "COLAB_CLI_REQUEST_TIMEOUT": "45",
        "COLAB_CLI_ASSIGN_RETRIES": "2",
        "COLAB_CLI_RETRY_BACKOFF": "5",
    }
    # Headless Linux cloud computers (e.g. ChatGPT Dot / Muse) lack D-Bus SecretService.
    # Auto-select file-backed keyring when available so OAuth tokens persist cleanly across runs.
    if os.name != "nt" and not env.get("PYTHON_KEYRING_BACKEND") and not env.get("DBUS_SESSION_BUS_ADDRESS"):
        try:
            import importlib.util

            if importlib.util.find_spec("keyrings.alt") is not None:
                env["PYTHON_KEYRING_BACKEND"] = "keyrings.alt.file.PlaintextKeyring"
        except Exception:
            pass
    return subprocess.run(
        [str(colab), "--config", str(cfg), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def list_live_sessions_checked(root: Path) -> tuple[bool, list[dict[str, str]]]:
    """Query `colab sessions` and return `(query_ok, parsed_rows)` so callers never mistake errors for 0 sessions."""
    p = run_colab_cmd(root, "sessions", timeout=45)
    if p.returncode != 0:
        return False, []
    return True, parse_sessions_text(p.stdout)


def list_live_sessions(root: Path) -> list[dict[str, str]]:
    """Query `colab sessions` and return parsed rows (including `[?]` orphans)."""
    ok, rows = list_live_sessions_checked(root)
    return rows if ok else []


def find_orphan_endpoints(rows: list[dict[str, str]], keep_names: set[str] | None = None) -> list[dict[str, str]]:
    """Identify unregistered `[?]` runtimes (and optionally unmanaged sessions) to prevent HTTP 412."""
    keep = keep_names or set()
    orphans: list[dict[str, str]] = []
    for r in rows:
        name = (r.get("name") or "").strip()
        ep = (r.get("endpoint") or "").strip()
        if not ep:
            continue
        if name == "?" or (keep and name not in keep):
            orphans.append(r)
    return orphans


def cleanup_orphan_runtimes(
    root: Path,
    *,
    include_all_unlisted: bool = False,
    keep_names: set[str] | None = None,
) -> dict[str, Any]:
    """Detect and precisely release `[?]` unregistered orphan runtimes via `colab stop -s <endpoint>`."""
    rows = list_live_sessions(root)
    targets = find_orphan_endpoints(rows, keep_names=keep_names if include_all_unlisted else None)
    released: list[dict[str, Any]] = []
    errors: list[str] = []
    for row in targets:
        ep = row["endpoint"]
        st = run_colab_cmd(root, "stop", "-s", ep, timeout=60)
        if st.returncode == 0:
            released.append({"endpoint": ep, "hardware": row.get("hardware", ""), "name": row.get("name", "?")})
        else:
            errors.append(f"{ep}: {(st.stdout + st.stderr).strip()[-200:]}")
    return {
        "scanned": len(rows),
        "orphans_found": len(targets),
        "released": released,
        "errors": errors,
    }


def _kill_pid_safe(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        if os.name == "nt":
            res = subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            return res.returncode == 0
        os.kill(pid, signal.SIGTERM)
        return True
    except Exception:
        return False


def _http_get_json(url: str, timeout: int = 4) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            if r.status == 200:
                return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    return None


def _ensure_ssh_key(root: Path) -> Path:
    key_path = default_secrets_dir() / "ai_studio_ed25519"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if not key_path.is_file():
        keygen = shutil.which("ssh-keygen") or (
            r"C:\Windows\System32\OpenSSH\ssh-keygen.exe" if os.name == "nt" else "ssh-keygen"
        )
        subprocess.run(
            [str(keygen), "-t", "ed25519", "-N", "", "-f", str(key_path)],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    return key_path


def _launch_ssh_tunnel(root: Path, session_name: str, local_port: int) -> subprocess.Popen[Any]:
    colab = _colab_bin(root)
    cfg = _colab_cfg_path(root)
    key_path = _ensure_ssh_key(root)
    ssh_bin = _ssh_bin()
    proxy_cmd = (
        f'"{colab.as_posix()}" --config "{cfg.as_posix()}" '
        f'ssh --proxy-mode -i "{key_path.as_posix()}" -s {session_name}'
    )
    ssh_cmd = [
        str(ssh_bin),
        "-N",
        "-L",
        f"127.0.0.1:{local_port}:127.0.0.1:8188",
        "-i",
        str(key_path),
        "-o",
        f"ProxyCommand={proxy_cmd}",
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=NUL" if os.name == "nt" else "UserKnownHostsFile=/dev/null",
        "-o",
        "ExitOnForwardFailure=yes",
        "-o",
        "ServerAliveInterval=30",
        "-o",
        "ServerAliveCountMax=3",
        "-o",
        "ConnectTimeout=30",
        "root@colab-runtime",
    ]
    log_dir = root / "data" / "state"
    log_dir.mkdir(parents=True, exist_ok=True)
    err_fh = open(log_dir / "ssh_tunnel.log", "w", encoding="utf-8")

    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": err_fh,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True
    return subprocess.Popen(ssh_cmd, **popen_kwargs)


def _sync_drive_prompt_packs(drive: DriveClient, folder_id: str, cache_dir: Path) -> list[Path]:
    """Download any user `.json` prompt packs from `AI-Studio/prompt_packs/` for catalog merge."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        children = drive.list_children(folder_id)
    except Exception:
        return [cache_dir]
    for item in children:
        name = item.get("name") or ""
        if not name.lower().endswith(".json"):
            continue
        try:
            raw = drive.download_file_bytes(item["id"])
            (cache_dir / Path(name).name).write_bytes(raw)
        except Exception:
            continue
    return [cache_dir]


def load_active_session(root: Path | None = None) -> dict[str, Any] | None:
    p = _active_session_path(root or project_root())
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def start_studio(
    *,
    profile_id: str = "anima",
    accelerator: str = "L4",
    high_mem: bool = False,
    local_port: int = 8188,
    session_name: str = "ai-studio-anima",
    clean_orphans: bool = True,
    auto_archive_drive: bool = True,
    open_browser: bool = False,
    open_tunnel: bool = True,
    enable_mobile: bool = False,
    mobile_mode: str = "quick_tunnel",
    ts_hostname: str = "ai-studio-gpu",
    drive_root_id: str = DEFAULT_MAIN_DRIVE_ROOT_ID,
    root: Path | None = None,
) -> dict[str, Any]:
    """Start an AI Studio session on Google Colab, mount `/studio/`, and optionally enable mobile HTTPS access."""
    base = root or project_root()
    fam = validate_model_family(profile_id)
    policy = BudgetPolicy()
    profile = load_profile(fam, root=base)

    effective_mobile_mode = "none"
    ts_authkey = ""
    mobile_access_token = ""
    if enable_mobile:
        norm_m = (mobile_mode or "quick_tunnel").strip().lower()
        if norm_m in ("quick", "quick_tunnel", "cf", "b"):
            effective_mobile_mode = "quick_tunnel"
            mobile_access_token = secrets.token_urlsafe(24)  # 192-bit per-session secret token
        elif norm_m in ("tailscale", "ts", "a"):
            effective_mobile_mode = "tailscale"
            ts_authkey = load_tailscale_authkey()
            if not ts_authkey:
                raise RuntimeError(
                    "Tailscale mobile mode requested but no Tailscale Auth Key is configured. "
                    "Run `ai-studio ts-setup --key tskey-auth-...` or use default `--mobile-mode quick`."
                )
        else:
            raise ValueError(f"Unsupported mobile_mode: {mobile_mode!r}")

    # 1. Check CU balance & per-account budget gate
    u_before = run_colab_cmd(base, "usage", timeout=45)
    cu_before = parse_ccu_balance(u_before.stdout + "\n" + u_before.stderr)
    ledger = AccountLedger.load("main", _ledger_path(base, "main"))
    if cu_before is not None:
        ledger.balance = cu_before
    ok_admit, reason = admit_wake(policy, cu_today=ledger.today(), cu_month=ledger.month(), cu_balance=cu_before)
    if not ok_admit:
        raise RuntimeError(f"Budget guard refused startup: {reason} (balance={cu_before}, today={ledger.today()})")

    # 2. Detect & clean `[?]` orphan runtimes before allocating (prevents HTTP 412)
    orphan_report: dict[str, Any] = {"scanned": 0, "orphans_found": 0, "released": [], "errors": []}
    if clean_orphans:
        orphan_report = cleanup_orphan_runtimes(base)

    # 3. Check if requested session is already running & healthy
    live_rows = list_live_sessions(base)
    existing_row = next((r for r in live_rows if r.get("name") == session_name), None)
    active_saved = load_active_session(base)
    if existing_row and active_saved and active_saved.get("session_name") == session_name:
        info_live = _http_get_json(f"http://127.0.0.1:{local_port}/ai_studio/info", timeout=3)
        if info_live is not None:
            return {
                "ok": True,
                "reused_existing": True,
                "session_name": session_name,
                "endpoint": existing_row.get("endpoint", ""),
                "accelerator": existing_row.get("hardware", accelerator),
                "studio_url": f"http://127.0.0.1:{local_port}/studio/",
                "comfy_url": f"http://127.0.0.1:{local_port}/",
                "colab_connect_url": active_saved.get("colab_connect_url", ""),
                "cu_balance": cu_before,
                "orphan_cleanup": orphan_report,
            }

    # 4. Prepare Drive layout (graceful zero-Drive trial mode if OAuth token is not yet configured)
    token_path = default_secrets_dir() / "gdrive_main_oauth.json"
    drive: DriveClient | None = None
    drive_connected = False
    owner_email = ""
    folders: dict[str, str] = {}
    manifest: dict[str, Any] = {"schema_version": 1, "updated_at": int(time.time()), "models": {}}

    if token_path.is_file():
        drive = DriveClient(token_path)
        resolved_drive_root_id = resolve_drive_root_id(drive, drive_root_id)
        owner_email = resolve_drive_owner_email(drive)
        folders = ensure_drive_layout(drive, resolved_drive_root_id)
        manifest = load_or_init_manifest(drive, folders["manifests"])
        drive_connected = True
    else:
        print(
            "[AI Studio] 未检测到 secrets/gdrive_main_oauth.json，将以「纯 Colab 零配置试玩模式」启动："
            "模型权重将从 Hugging Face 机房直下，作品请直接从网页下载（配置 `ai-studio drive-auth --client secrets/gdrive_client.json` 后可解锁 Google Drive 永久归档与跨会话 LoRA 记忆）。",
            file=sys.stderr,
            flush=True,
        )

    effective_auto_archive = bool(auto_archive_drive and drive_connected)
    plan_models = []
    for m in profile["models"]:
        sub_id = folders.get(m["drive_subdir"], "") if drive_connected else ""
        existing = (
            find_existing_drive_file(drive, sub_id, m["filename"], expected_sha256=m["sha256"])
            if (drive and sub_id)
            else None
        )
        plan_models.append(
            {
                **m,
                "drive_folder_id": sub_id,
                "drive_file_id": existing["id"] if existing else "",
            }
        )

    pack_dirs = [base / "data" / "prompt_packs"]
    if drive and "prompt_packs" in folders:
        pack_dirs.extend(_sync_drive_prompt_packs(drive, folders["prompt_packs"], base / "data" / "state" / "drive_prompt_packs"))
    catalog_bundle = {
        "catalog": load_merged_catalog(pack_dirs),
        "models": supported_model_cards(),
    }

    if fam == "illustrious-xl":
        app_wf = build_illustrious_app_mode_workflow(default_preset="wai_v17", include_optional_lora=True)
        wf_id = "illustrious_app_mode_v1"
    elif fam == "moss-image":
        app_wf = build_moss_app_mode_workflow(default_preset="deband_quality", include_optional_lora=True)
        wf_id = "moss_app_mode_v1"
    elif fam == "krea-2":
        app_wf = build_krea2_app_mode_workflow(default_preset="turbo_int8", include_optional_lora=True)
        wf_id = "krea2_app_mode_v1"
    elif fam == "qwen-image-2.1":
        app_wf = build_qwen21_app_mode_workflow(default_preset="omni_turbo_8step", include_optional_lora=True)
        wf_id = "qwen21_app_mode_v1"
    elif fam == "minimax-h3-video":
        app_wf = build_minimax_h3_app_mode_workflow(default_preset="triprism_8step", include_optional_lora=True)
        wf_id = "minimax_h3_app_mode_v1"
    else:
        app_wf = build_anima_app_mode_workflow(default_preset="aesthetic", include_optional_lora=True)
        wf_id = "anima_app_mode_v1"

    local_wf_path = base / "workflows" / fam / f"{wf_id}.json"
    local_wf_path.parent.mkdir(parents=True, exist_ok=True)
    local_wf_path.write_text(json.dumps(app_wf, indent=2, ensure_ascii=False), encoding="utf-8")
    if effective_auto_archive and drive and "workflows" in folders:
        upsert_json_file(drive, folders["workflows"], f"{wf_id}.json", app_wf)

    lora_arch = profile.get("lora_arch_dir", "anima")
    plan = {
        "profile_id": profile["id"],
        "comfyui": profile["comfyui"],
        "lora_arch_dir": lora_arch,
        "drive_lora_folder_id": folders.get(f"models/loras/{lora_arch}", ""),
        "drive_outputs_folder_id": folders.get("outputs", ""),
        "drive_prompt_packs_folder_id": folders.get("prompt_packs", ""),
        "models": plan_models,
        "workflows": [{"id": wf_id, "default": True, "graph": app_wf}],
        "prefer_hf_direct": True,
        "persist_models_to_drive": effective_auto_archive,
        "auto_archive_drive": effective_auto_archive,
        "mobile_mode": effective_mobile_mode,
        "mobile_tailscale": effective_mobile_mode == "tailscale",
        "ts_hostname": ts_hostname,
        "idle_timeout_min": policy.idle_timeout_min,
        "max_session_min": int(policy.max_session_hours * 60),
    }

    tmp_dir = base / "data" / "tmp_boot"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    boot_file = tmp_dir / "ai_studio_boot.py"
    plan_file = tmp_dir / "ai_studio_plan.json"
    kit_file = tmp_dir / "ai_studio_kit_init.py"
    html_file = tmp_dir / "ai_studio_studio.html"
    cat_file = tmp_dir / "ai_studio_catalog.json"
    tags_gz_file = tmp_dir / "ai_studio_tags.json.gz"
    lease_file = default_secrets_dir() / ".tmp_start_lease.json"

    boot_file.write_text(VM_BOOT_SCRIPT, encoding="utf-8")
    plan_file.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    kit_file.write_text(VM_KIT_INIT_SCRIPT, encoding="utf-8")
    html_file.write_text(load_studio_html(), encoding="utf-8")
    cat_file.write_text(json.dumps(catalog_bundle, ensure_ascii=False), encoding="utf-8")

    merged_tags_src = base / "data" / "prompt_packs" / "merged_tags_v2.json"
    has_tags_gz = False
    if merged_tags_src.is_file():
        with gzip.open(tags_gz_file, "wb", compresslevel=6) as gz_fh:
            gz_fh.write(merged_tags_src.read_bytes())
        has_tags_gz = True

    previews_tar_file = tmp_dir / "ai_studio_previews.tar.gz"
    previews_src_dir = STUDIO_HTML_PATH.parent / "previews"
    has_previews_tar = False
    if previews_src_dir.is_dir():
        preview_imgs = sorted(
            p for p in previews_src_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".webp", ".png", ".jpg", ".jpeg")
        )
        if preview_imgs:
            with tarfile.open(previews_tar_file, "w:gz") as tf:
                for p in preview_imgs:
                    tf.add(p, arcname=p.name)
            has_previews_tar = True

    assets_tar_file = tmp_dir / "ai_studio_assets.tar.gz"
    assets_src_dir = STUDIO_HTML_PATH.parent / "assets"
    has_assets_tar = False
    if assets_src_dir.is_dir():
        asset_files = sorted(
            p for p in assets_src_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".js", ".css")
        )
        if asset_files:
            with tarfile.open(assets_tar_file, "w:gz") as tf:
                for p in asset_files:
                    tf.add(p, arcname=p.name)
            has_assets_tar = True

    lease_payload: dict[str, Any] = {"access_token": ""}
    if drive is not None:
        lease = drive.mint_short_lived_token(force_refresh=True)
        lease_payload["access_token"] = lease.access_token
    if effective_mobile_mode == "tailscale" and ts_authkey:
        lease_payload["ts_authkey"] = ts_authkey
    if effective_mobile_mode == "quick_tunnel" and mobile_access_token:
        lease_payload["mobile_access_token"] = mobile_access_token
    lease_file.parent.mkdir(parents=True, exist_ok=True)
    lease_file.write_text(json.dumps(lease_payload), encoding="utf-8")

    created_new = False
    ssh_proc: subprocess.Popen[Any] | None = None
    t_start = time.time()

    try:
        # 5. Allocate GPU runtime if not already present
        if not existing_row:
            t_alloc = time.time()
            new_args = ["--logtostderr", "new", "-s", session_name, "--gpu", accelerator]
            if high_mem:
                new_args.append("--high-mem")
            try:
                p_new = run_colab_cmd(base, *new_args, timeout=150)
            except subprocess.TimeoutExpired as exc:
                err_raw = exc.stderr or b""
                if isinstance(err_raw, bytes):
                    err_raw = err_raw.decode("utf-8", errors="replace")
                raise RuntimeError(
                    f"colab new --gpu {accelerator} timed out after 150s. Stderr tail:\n{err_raw[-800:]}"
                ) from exc
            if p_new.returncode != 0:
                raise RuntimeError(f"colab new --gpu {accelerator} failed: {(p_new.stdout + p_new.stderr)[-800:]}")
            created_new = True
            alloc_s = round(time.time() - t_alloc, 2)
        else:
            alloc_s = 0.0

        # 6. Upload bootstrap bundle & short-lived token lease
        uploads = [
            (boot_file, "/content/ai_studio_boot.py"),
            (plan_file, "/content/ai_studio_plan.json"),
            (kit_file, "/content/ai_studio_kit_init.py"),
            (html_file, "/content/ai_studio_studio.html"),
            (cat_file, "/content/ai_studio_catalog.json"),
            (lease_file, "/content/ai_studio_lease.json"),
        ]
        if has_tags_gz:
            uploads.append((tags_gz_file, "/content/ai_studio_tags.json.gz"))
        if has_previews_tar:
            uploads.append((previews_tar_file, "/content/ai_studio_previews.tar.gz"))
        if has_assets_tar:
            uploads.append((assets_tar_file, "/content/ai_studio_assets.tar.gz"))
        for src, dst in uploads:
            up = None
            for attempt in range(1, 5):
                up = run_colab_cmd(base, "upload", "-s", session_name, str(src), dst, timeout=120)
                if up.returncode == 0:
                    break
                if attempt < 4:
                    time.sleep(2 * attempt)
            if up is None or up.returncode != 0:
                tail = ((up.stdout + up.stderr) if up else "")[-400:]
                raise RuntimeError(f"colab upload {src.name} failed after retries: {tail}")
        if lease_file.exists():
            lease_file.unlink()

        # 7. Execute VM bootstrap (allow up to 40 min for first-time 40GB+ MiniMax H3 Drive archiving)
        boot_cmd = "import runpy; runpy.run_path('/content/ai_studio_boot.py', run_name='__main__')\n"
        boot_timeout = 2400 if fam == "minimax-h3-video" else 1500
        ex = run_colab_cmd(
            base,
            "exec",
            "-s",
            session_name,
            "--timeout",
            str(boot_timeout),
            stdin_text=boot_cmd,
            timeout=boot_timeout + 60,
        )
        if ex.returncode != 0:
            raise RuntimeError(f"VM bootstrap failed (rc={ex.returncode}):\n{(ex.stdout + ex.stderr)[-1200:]}")

        ready_line = next((ln for ln in reversed(ex.stdout.splitlines()) if ln.startswith("AISTUDIO_READY ")), "")
        if not ready_line:
            raise RuntimeError(f"VM bootstrap did not emit AISTUDIO_READY:\n{ex.stdout[-1000:]}")
        ready_data = json.loads(ready_line[len("AISTUDIO_READY ") :])

        # Update manifest if any new weights were uploaded
        changed_manifest = False
        for m in ready_data.get("models") or []:
            if m.get("drive_file_id"):
                manifest["models"][m["id"]] = {
                    "family": fam,
                    "filename": m["filename"],
                    "dest": m["dest"],
                    "size_bytes": m["size_bytes"],
                    "sha256": m["sha256"],
                    "drive_file_id": m["drive_file_id"],
                    "drive_owners": m.get("drive_owners") or ([owner_email] if owner_email else []),
                    "tested_gpu": ready_data["hardware"].get("gpu_name", accelerator),
                    "verified_at": int(time.time()),
                }
                changed_manifest = True
        if changed_manifest and effective_auto_archive and drive is not None and "manifests" in folders:
            manifest["updated_at"] = int(time.time())
            upsert_json_file(drive, folders["manifests"], "models.manifest.json", manifest)

        # Fetch session endpoint & Colab browser connect URL
        sessions_now = list_live_sessions(base)
        my_row = next((r for r in sessions_now if r.get("name") == session_name), {})
        endpoint = my_row.get("endpoint", "")
        url_proc = run_colab_cmd(base, "url", "-s", session_name, timeout=30)
        colab_connect_url = url_proc.stdout.strip().splitlines()[-1] if url_proc.returncode == 0 and url_proc.stdout.strip() else ""

        # 8. Open local OpenSSH tunnel (if enabled)
        ssh_pid: int | None = None
        tunnel_ok = False
        if open_tunnel:
            # Close any stale previous tunnel PID first
            if active_saved and active_saved.get("ssh_pid"):
                _kill_pid_safe(active_saved.get("ssh_pid"))
            ssh_proc = _launch_ssh_tunnel(base, session_name, local_port)
            ssh_pid = ssh_proc.pid
            for _ in range(35):
                if ssh_proc.poll() is not None:
                    log_tail = (base / "data" / "state" / "ssh_tunnel.log").read_text(encoding="utf-8", errors="replace")[-400:]
                    raise RuntimeError(f"OpenSSH tunnel exited early ({ssh_proc.returncode}): {log_tail}")
                if _http_get_json(f"http://127.0.0.1:{local_port}/ai_studio/info", timeout=3) is not None:
                    tunnel_ok = True
                    break
                time.sleep(1)
            if not tunnel_ok:
                raise RuntimeError(f"Timed out waiting for OpenSSH tunnel on 127.0.0.1:{local_port}")

        mob_info = ready_data.get("mobile") or ready_data.get("tailscale") or {}
        state_record = {
            "session_name": session_name,
            "profile_id": fam,
            "accelerator": accelerator,
            "endpoint": endpoint,
            "local_port": local_port,
            "ssh_pid": ssh_pid,
            "started_at": t_start,
            "max_session_min": int(policy.max_session_hours * 60),
            "idle_timeout_min": policy.idle_timeout_min,
            "cu_before": cu_before,
            "drive_connected": drive_connected,
            "auto_archive_drive": effective_auto_archive,
            "hardware": ready_data.get("hardware") or {},
            "timings": ready_data.get("timings") or {},
            "studio_url": f"http://127.0.0.1:{local_port}/studio/" if open_tunnel else "",
            "comfy_url": f"http://127.0.0.1:{local_port}/" if open_tunnel else "",
            "mobile_mode": mob_info.get("mode", effective_mobile_mode),
            "mobile_entry_url": mob_info.get("entry_url") or mob_info.get("studio_url", ""),
            "mobile_studio_url": mob_info.get("studio_url", ""),
            "mobile_comfy_url": mob_info.get("comfy_url", ""),
            "mobile_https": bool(mob_info.get("https", False)),
            "mobile_auth_gated": effective_mobile_mode == "quick_tunnel",
            "colab_connect_url": colab_connect_url,
        }
        _active_session_path(base).write_text(json.dumps(state_record, indent=2, ensure_ascii=False), encoding="utf-8")

        if open_browser and open_tunnel:
            webbrowser.open(state_record["studio_url"])

        return {
            "ok": True,
            "reused_existing": False,
            "alloc_s": alloc_s,
            "boot_total_s": round(time.time() - t_start, 2),
            "orphan_cleanup": orphan_report,
            "synced_loras": ready_data.get("synced_loras") or [],
            "models": ready_data.get("models") or [],
            **state_record,
        }
    except Exception:
        if ssh_proc is not None and ssh_proc.poll() is None:
            _kill_pid_safe(ssh_proc.pid)
        if created_new:
            run_colab_cmd(base, "stop", "-s", session_name, timeout=60)
        if clean_orphans:
            try:
                cleanup_orphan_runtimes(base)
            except Exception:
                pass
        raise
    finally:
        if lease_file.exists():
            lease_file.unlink()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def get_studio_status(*, root: Path | None = None) -> dict[str, Any]:
    """Return live AI Studio status, CU balance, tunnel health, and any orphan runtimes."""
    base = root or project_root()
    saved = load_active_session(base)
    u = run_colab_cmd(base, "usage", timeout=45)
    cu_balance = parse_ccu_balance(u.stdout + "\n" + u.stderr)
    sessions_ok, live_rows = list_live_sessions_checked(base)
    orphans = find_orphan_endpoints(live_rows)

    local_reachable = False
    kit_info: dict[str, Any] = {}
    if saved and saved.get("local_port"):
        info = _http_get_json(f"http://127.0.0.1:{saved['local_port']}/ai_studio/info", timeout=3)
        if info is not None:
            local_reachable = True
            kit_info = info

    elapsed_min = round((time.time() - float(saved["started_at"])) / 60.0, 1) if saved and saved.get("started_at") else 0.0
    ledger = AccountLedger.load("main", _ledger_path(base, "main"))

    return {
        "active": bool(live_rows),
        "sessions_query_ok": sessions_ok,
        "cu_balance": cu_balance,
        "cu_today_logged": ledger.today(),
        "cu_month_logged": ledger.month(),
        "estimated_burn_zero": bool(sessions_ok and len(live_rows) == 0),
        "live_sessions": live_rows,
        "orphans": orphans,
        "saved_session": saved,
        "local_tunnel_reachable": local_reachable,
        "tailscale_config": tailscale_status_summary(),
        "kit_info": kit_info,
        "elapsed_min": elapsed_min,
    }


def stop_studio(
    *,
    session_name: str | None = None,
    stop_all: bool = False,
    clean_orphans: bool = True,
    root: Path | None = None,
) -> dict[str, Any]:
    """Safely stop AI Studio: wait for pending Drive archive, close SSH tunnel, release GPU & orphans."""
    base = root or project_root()
    saved = load_active_session(base)
    target_name = session_name or (saved.get("session_name") if saved else None)

    # 1. Wait up to 30s if an in-flight Drive archive is still uploading
    waited_archive_s = 0
    if saved and saved.get("local_port"):
        for _ in range(30):
            info = _http_get_json(f"http://127.0.0.1:{saved['local_port']}/ai_studio/info", timeout=2)
            if not info or int(info.get("archiving_inflight") or 0) <= 0:
                break
            time.sleep(1)
            waited_archive_s += 1

    # 2. Close local OpenSSH tunnel
    tunnel_killed = False
    if saved and saved.get("ssh_pid"):
        tunnel_killed = _kill_pid_safe(int(saved["ssh_pid"]))

    # 3. Stop managed session(s) and/or `[?]` orphan runtimes
    stopped: list[str] = []
    if stop_all:
        rows = list_live_sessions(base)
        for r in rows:
            ep = r.get("endpoint") or r.get("name")
            if ep:
                st = run_colab_cmd(base, "stop", "-s", ep, timeout=60)
                if st.returncode == 0:
                    stopped.append(ep)
    else:
        if target_name:
            st = run_colab_cmd(base, "stop", "-s", target_name, timeout=60)
            if st.returncode == 0:
                stopped.append(target_name)
        if clean_orphans:
            orp = cleanup_orphan_runtimes(base)
            stopped.extend(x["endpoint"] for x in orp.get("released") or [])

    # 4. Verify sessions are truly gone first, then record CU ledger once to avoid double-counting on retries
    u_after = run_colab_cmd(base, "usage", timeout=45)
    cu_after = parse_ccu_balance(u_after.stdout + "\n" + u_after.stderr)
    sessions_ok, remaining_rows = list_live_sessions_checked(base)
    burn_zero = bool(sessions_ok and len(remaining_rows) == 0)
    cu_spent = 0.0
    if saved and saved.get("cu_before") is not None and cu_after is not None:
        cu_spent = round(max(0.0, float(saved["cu_before"]) - cu_after), 4)
        if burn_zero:
            ledger = AccountLedger.load("main", _ledger_path(base, "main"))
            ledger.balance = cu_after
            if cu_spent > 0:
                ledger.add(cu_spent)
            ledger.save()

    state_file = _active_session_path(base)
    if burn_zero and state_file.exists():
        state_file.unlink()

    return {
        "ok": burn_zero,
        "sessions_query_ok": sessions_ok,
        "waited_archive_s": waited_archive_s,
        "tunnel_killed": tunnel_killed,
        "stopped": stopped,
        "remaining_sessions": remaining_rows,
        "cu_after": cu_after,
        "cu_spent_measured": cu_spent,
        "burn_rate_zero_confirmed": burn_zero,
    }


def _build_ssh_tunnel_cmd(root: Path, session_name: str, local_port: int) -> list[str]:
    colab = _colab_bin(root)
    cfg = _colab_cfg_path(root)
    key_path = _ensure_ssh_key(root)
    ssh_bin = _ssh_bin()
    proxy_cmd = (
        f'"{colab.as_posix()}" --config "{cfg.as_posix()}" '
        f'ssh --proxy-mode -i "{key_path.as_posix()}" -s {session_name}'
    )
    return [
        str(ssh_bin),
        "-N",
        "-L",
        f"127.0.0.1:{local_port}:127.0.0.1:8188",
        "-i",
        str(key_path),
        "-o",
        f"ProxyCommand={proxy_cmd}",
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=NUL" if os.name == "nt" else "UserKnownHostsFile=/dev/null",
        "-o",
        "ExitOnForwardFailure=yes",
        "-o",
        "ServerAliveInterval=30",
        "-o",
        "ServerAliveCountMax=3",
        "-o",
        "ConnectTimeout=30",
        "root@colab-runtime",
    ]


def run_desktop_session(
    *,
    profile_id: str = "anima",
    accelerator: str = "L4",
    high_mem: bool = False,
    local_port: int = 8188,
    session_name: str = "ai-studio-anima",
    auto_archive_drive: bool = True,
    enable_mobile: bool = False,
    mobile_mode: str = "quick_tunnel",
    root: Path | None = None,
) -> dict[str, Any]:
    """Start AI Studio and keep the encrypted OpenSSH tunnel alive in foreground with auto-reconnect.

    Opens the browser ONLY AFTER HTTP 200 on `/ai_studio/info`, auto-reconnects on brief SSH
    blips, exits cleanly if the user stops the GPU from the webpage, and stops/releases the GPU
    immediately on Ctrl+C.
    """
    base = root or project_root()
    print(f"[AI Studio] 正在启动 {profile_id} ({accelerator}) 云端画室（含 38K+ 双语词库与防烧钱护栏）...", flush=True)
    res = start_studio(
        profile_id=profile_id,
        accelerator=accelerator,
        high_mem=high_mem,
        local_port=local_port,
        session_name=session_name,
        clean_orphans=True,
        auto_archive_drive=auto_archive_drive,
        open_browser=False,
        open_tunnel=False,
        enable_mobile=enable_mobile,
        mobile_mode=mobile_mode,
        root=base,
    )
    studio_url = f"http://127.0.0.1:{local_port}/studio/"
    comfy_url = f"http://127.0.0.1:{local_port}/"
    mobile_url = res.get("mobile_entry_url") or res.get("mobile_studio_url") or ""
    ssh_cmd = _build_ssh_tunnel_cmd(base, session_name, local_port)

    ssh_proc: subprocess.Popen[Any] | None = None
    browser_opened = False
    try:
        while True:
            print(f"[AI Studio] 正在建立加密 OpenSSH 隧道 -> 127.0.0.1:{local_port} ...", flush=True)
            ssh_proc = subprocess.Popen(ssh_cmd)
            ready = False
            for _ in range(30):
                if ssh_proc.poll() is not None:
                    break
                if _http_get_json(f"http://127.0.0.1:{local_port}/ai_studio/info", timeout=3) is not None:
                    ready = True
                    break
                time.sleep(1)

            if ready and not browser_opened:
                browser_opened = True
                print("", flush=True)
                print("=================================================================", flush=True)
                print(f"  AI Studio Desktop v2.5 已就绪！GPU: {res.get('hardware', {}).get('gpu_name', accelerator)}", flush=True)
                print(f"  电脑工作台: {studio_url}", flush=True)
                if mobile_url:
                    print(f"  手机一键直达链接 (带强口令保护，直接发给 iPhone Safari 打开): {mobile_url}", flush=True)
                print(f"  ComfyUI 原生端: {comfy_url}", flush=True)
                print("  请保持本窗口开启以维持加密隧道；画完直接按 Ctrl+C 或在网页点「安全停机」", flush=True)
                print("=================================================================", flush=True)
                webbrowser.open(studio_url)

            # Wait while SSH stays alive
            while ssh_proc.poll() is None:
                time.sleep(2)

            # Check whether the Colab runtime was already stopped (e.g. from webpage button or watchdog)
            live = list_live_sessions(base)
            if not any(r.get("name") == session_name for r in live):
                print("[AI Studio] 检测到云端 GPU 已停机释放，正在退出本地隧道...", flush=True)
                break

            print("[AI Studio] 隧道意外中断但云端仍在运行，3 秒后自动重连...", flush=True)
            time.sleep(3)
    except KeyboardInterrupt:
        print("\n[AI Studio] 收到退出指令，正在安全停机并释放 Colab GPU...", flush=True)
    finally:
        if ssh_proc is not None and ssh_proc.poll() is None:
            ssh_proc.terminate()
            try:
                ssh_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                ssh_proc.kill()
        stop_res = stop_studio(session_name=session_name, clean_orphans=True, root=base)
        print(
            f"[AI Studio] 已安全收尾：燃速归零={stop_res.get('burn_rate_zero_confirmed')} | "
            f"剩余算力={stop_res.get('cu_after')} CU | 本次实测消耗={stop_res.get('cu_spent_measured')} CU",
            flush=True,
        )
        return stop_res


def run_mobile_tailscale_cpu_probe(
    *,
    hold_seconds: int = 0,
    hostname: str = "ai-studio-probe",
    root: Path | None = None,
) -> dict[str, Any]:
    """Verify Tailscale L3 userspace-networking + `tailscale serve` on a cheap CPU Colab runtime.

    Mounts a tiny `/studio/` test page on :8188 inside a CPU VM (<0.01 CU), exposes it privately
    over the user's Tailnet, optionally holds for `hold_seconds` so the user can open it on their
    phone, then cleanly logs out Tailscale and stops the CPU runtime inside `finally`.
    """
    base = root or project_root()
    ts_authkey = load_tailscale_authkey()
    if not ts_authkey:
        raise RuntimeError("No Tailscale Auth Key configured. Run `ai-studio ts-setup --key tskey-auth-...` first.")

    sname = "ai-studio-ts-probe"
    tmp_dir = base / "data" / "tmp_ts_probe"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    boot_file = tmp_dir / "ai_studio_boot.py"
    lease_file = default_secrets_dir() / ".tmp_ts_probe_lease.json"
    boot_file.write_text(VM_BOOT_SCRIPT, encoding="utf-8")
    lease_file.write_text(json.dumps({"ts_authkey": ts_authkey}), encoding="utf-8")

    created = False
    report: dict[str, Any] = {}
    try:
        t0 = time.time()
        p_new = run_colab_cmd(base, "new", "-s", sname, timeout=90)
        if p_new.returncode != 0:
            raise RuntimeError(f"colab new CPU failed: {(p_new.stdout + p_new.stderr)[-400:]}")
        created = True
        report["alloc_s"] = round(time.time() - t0, 2)

        for src, dst in [(boot_file, "/content/ai_studio_boot.py"), (lease_file, "/content/ts_probe_lease.json")]:
            up = run_colab_cmd(base, "upload", "-s", sname, str(src), dst, timeout=60)
            if up.returncode != 0:
                raise RuntimeError(f"upload failed: {(up.stdout + up.stderr)[-300:]}")
        if lease_file.exists():
            lease_file.unlink()

        probe_code = "\n".join(
            [
                "import importlib.util, json, os, subprocess, sys, time",
                "os.makedirs('/tmp/ts_www/studio', exist_ok=True)",
                "open('/tmp/ts_www/studio/index.html', 'w', encoding='utf-8').write('<!doctype html><meta charset=utf-8><meta name=viewport content=\"width=device-width,initial-scale=1\"><body style=\"background:#0a0c14;color:#eef1ff;font-family:sans-serif;padding:24px\"><h2>AI Studio 手机私有通道测试成功！</h2><p>你正在通过零公网暴露的 Tailscale 私有加密网访问 Google Colab 运行时。</p></body>')",
                "subprocess.Popen([sys.executable, '-m', 'http.server', '8188', '--bind', '127.0.0.1', '--directory', '/tmp/ts_www'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)",
                "time.sleep(1)",
                "lease = json.load(open('/content/ts_probe_lease.json'))",
                "os.remove('/content/ts_probe_lease.json')",
                "spec = importlib.util.spec_from_file_location('aiboot', '/content/ai_studio_boot.py')",
                "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)",
                "os.makedirs('/content/ai_studio_logs', exist_ok=True)",
                f"res = mod.setup_tailscale_mobile(lease['ts_authkey'], hostname={hostname!r})",
                "print('TS_PROBE_READY ' + json.dumps(res, ensure_ascii=False), flush=True)",
            ]
        )
        ex = run_colab_cmd(base, "exec", "-s", sname, "--timeout", "180", stdin_text=probe_code, timeout=240)
        if ex.returncode != 0:
            raise RuntimeError(f"Tailscale probe failed (rc={ex.returncode}): {(ex.stdout + ex.stderr)[-800:]}")
        line = next((ln for ln in reversed(ex.stdout.splitlines()) if ln.startswith("TS_PROBE_READY ")), "")
        if not line:
            raise RuntimeError(f"TS_PROBE_READY missing: {ex.stdout[-600:]}")
        ts_res = json.loads(line[len("TS_PROBE_READY ") :])
        report["tailscale"] = ts_res
        if hold_seconds > 0:
            print(f"[AI Studio] 手机测试链接已就绪，请用已开 Tailscale 的手机打开：{ts_res.get('studio_url')}", flush=True)
            print(f"[AI Studio] 将保持 {hold_seconds} 秒供你测试（按 Ctrl+C 提前结束并停机）...", flush=True)
            try:
                time.sleep(hold_seconds)
            except KeyboardInterrupt:
                pass
        # Logout ephemeral node cleanly before unassign
        run_colab_cmd(
            base,
            "exec",
            "-s",
            sname,
            "--timeout",
            "30",
            stdin_text="import subprocess; subprocess.run(['tailscale','--socket=/tmp/tailscaled.sock','logout'])",
            timeout=45,
        )
    finally:
        if lease_file.exists():
            lease_file.unlink()
        shutil.rmtree(tmp_dir, ignore_errors=True)
        if created:
            st = run_colab_cmd(base, "stop", "-s", sname, timeout=60)
            report["stop_rc"] = st.returncode
        report["remaining_sessions"] = list_live_sessions(base)
        report["burn_rate_zero_confirmed"] = len(report["remaining_sessions"]) == 0
    return report


def run_mobile_quick_tunnel_cpu_probe(
    *,
    hold_seconds: int = 0,
    root: Path | None = None,
) -> dict[str, Any]:
    """Empirically verify Plan B (zero-account Quick Tunnel + 192-bit auth gate) on a cheap CPU runtime (<0.01 CU).

    Starts an auth-gated HTTP server with the real `/studio/` UI inside a CPU VM, exposes it via
    official `cloudflared` Quick Tunnel, automatically verifies:
      1. Unauthenticated GET to `/studio/` returns HTTP 401 (never exposed naked).
      2. Authenticated GET to `/ai_studio/auth?token=...` sets HttpOnly Secure cookie & returns 200 `/studio/`.
    Optionally holds for `hold_seconds` so the user can open it on iPhone Safari (with Shadowrocket ON),
    then destroys the tunnel and stops the CPU runtime inside `finally`.
    """
    import http.cookiejar
    import urllib.error

    base = root or project_root()
    sname = "ai-studio-mobile-probe"
    token = secrets.token_urlsafe(24)

    tmp_dir = base / "data" / "tmp_cf_probe"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    boot_file = tmp_dir / "ai_studio_boot.py"
    html_file = tmp_dir / "studio.html"
    lease_file = default_secrets_dir() / ".tmp_cf_probe_lease.json"
    boot_file.write_text(VM_BOOT_SCRIPT, encoding="utf-8")
    html_file.write_text(load_studio_html(), encoding="utf-8")
    lease_file.write_text(json.dumps({"mobile_access_token": token}), encoding="utf-8")

    created = False
    report: dict[str, Any] = {}
    try:
        t0 = time.time()
        p_new = run_colab_cmd(base, "new", "-s", sname, timeout=90)
        if p_new.returncode != 0:
            raise RuntimeError(f"colab new CPU failed: {(p_new.stdout + p_new.stderr)[-400:]}")
        created = True
        report["alloc_s"] = round(time.time() - t0, 2)

        for src, dst in [
            (boot_file, "/content/ai_studio_boot.py"),
            (html_file, "/content/probe_studio.html"),
            (lease_file, "/content/cf_probe_lease.json"),
        ]:
            up = run_colab_cmd(base, "upload", "-s", sname, str(src), dst, timeout=60)
            if up.returncode != 0:
                raise RuntimeError(f"upload failed: {(up.stdout + up.stderr)[-300:]}")
        if lease_file.exists():
            lease_file.unlink()

        srv_script = r'''
import hashlib, hmac, http.server, importlib.util, json, os, subprocess, sys, threading, time
from urllib.parse import parse_qs, urlparse

lease = json.load(open("/content/cf_probe_lease.json"))
os.remove("/content/cf_probe_lease.json")
TOKEN = lease["mobile_access_token"]
COOKIE_VAL = hmac.new(TOKEN.encode(), b"ai_studio_auth_v1", hashlib.sha256).hexdigest()
HTML = open("/content/probe_studio.html", "rb").read()
LOCK_HTML = b"<!doctype html><meta charset=utf-8><body style='background:#0a0c14;color:#eef1ff;padding:24px;font-family:sans-serif'><h2>401 Unauthorized</h2><p>AI Studio requires valid session token.</p></body>"

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _authed(self):
        ck = self.headers.get("Cookie", "")
        for part in ck.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "ai_studio_session" and hmac.compare_digest(v, COOKIE_VAL):
                return True
        return False
    def do_GET(self):
        p = urlparse(self.path)
        if p.path == "/ai_studio/auth":
            tok = (parse_qs(p.query).get("token") or [""])[0]
            if tok and hmac.compare_digest(tok, TOKEN):
                self.send_response(302)
                self.send_header("Set-Cookie", f"ai_studio_session={COOKIE_VAL}; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=43200")
                self.send_header("Location", "/studio/")
                self.end_headers()
                return
            self.send_response(401); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(LOCK_HTML); return
        if not self._authed():
            self.send_response(401); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(LOCK_HTML); return
        if p.path in ("/", "/studio", "/studio/"):
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(HTML); return
        if p.path == "/ai_studio/info":
            body = json.dumps({"preview_mode": True, "hardware": {"gpu_name": "Mobile Probe (CPU <0.01 CU)"}, "auto_archive_drive": False}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body); return
        if p.path == "/ai_studio/catalog":
            body = json.dumps({"catalog": {"aspect_presets": [], "style_cards": [], "character_cards": []}, "models": []}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body); return
        if p.path == "/ai_studio/loras":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"loras":[]}'); return
        if p.path == "/ai_studio/tags/categories":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"categories":[],"stats":{"total_tags":38199,"characters":406}}'); return
        if p.path == "/ai_studio/tags/search":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"items":[],"total":0}'); return
        self.send_response(404); self.end_headers()
    def do_POST(self):
        if not self._authed():
            self.send_response(401); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"ok":true,"positive":"probe","negative":""}')

srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8188), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
# Keep alive via background daemon script
open("/tmp/probe_srv.py", "w").write(open("/content/probe_runner.py").read() if os.path.exists("/content/probe_runner.py") else "")
'''
        # Launch persistent background python server + quick tunnel inside VM
        runner_code = "\n".join(
            [
                "import importlib.util, json, os, subprocess, sys, time",
                "srv_code = " + repr(srv_script),
                "srv_bg = srv_code + '\\nwhile True: time.sleep(60)\\n'",
                "open('/tmp/ai_probe_srv.py', 'w', encoding='utf-8').write(srv_bg)",
                "subprocess.Popen([sys.executable, '/tmp/ai_probe_srv.py'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)",
                "time.sleep(1.5)",
                "spec = importlib.util.spec_from_file_location('aiboot', '/content/ai_studio_boot.py')",
                "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)",
                f"res = mod.setup_quick_tunnel_mobile({token!r})",
                "print('CF_PROBE_READY ' + json.dumps(res, ensure_ascii=False), flush=True)",
            ]
        )
        ex = run_colab_cmd(base, "exec", "-s", sname, "--timeout", "180", stdin_text=runner_code, timeout=240)
        if ex.returncode != 0:
            raise RuntimeError(f"Quick Tunnel probe failed (rc={ex.returncode}): {(ex.stdout + ex.stderr)[-800:]}")
        line = next((ln for ln in reversed(ex.stdout.splitlines()) if ln.startswith("CF_PROBE_READY ")), "")
        if not line:
            raise RuntimeError(f"CF_PROBE_READY missing: {ex.stdout[-600:]}")
        mob = json.loads(line[len("CF_PROBE_READY ") :])
        report["mobile"] = mob

        # Empirically verify from Windows host over HTTPS:
        # 1. Unauthenticated GET to studio_url MUST return HTTP 401
        unauth_status = None
        for _ in range(15):
            try:
                urllib.request.urlopen(mob["studio_url"], timeout=10)
                unauth_status = 200
                break
            except urllib.error.HTTPError as he:
                unauth_status = he.code
                if he.code == 401:
                    break
                time.sleep(2)
            except Exception:
                time.sleep(2)
        report["unauth_http_status"] = unauth_status

        # 2. Authenticated GET via entry_url MUST set cookie and reach HTTP 200 /studio/
        cj = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        auth_status = None
        auth_html_ok = False
        final_url = ""
        try:
            with opener.open(mob["entry_url"], timeout=15) as r:
                auth_status = r.status
                final_url = r.geturl()
                body = r.read().decode("utf-8", errors="replace")
                auth_html_ok = ("AI Studio" in body and "mobileDock" in body)
        except Exception as exc:
            report["auth_error"] = str(exc)
        report["auth_http_status"] = auth_status
        report["auth_html_ok"] = auth_html_ok
        report["token_stripped_from_final_url"] = ("token=" not in final_url) and final_url.endswith("/studio/")

        if hold_seconds > 0:
            print(f"[AI Studio] 手机一键直达链接 (挂着小火箭直接在 iPhone Safari 打开): {mob['entry_url']}", flush=True)
            print(f"[AI Studio] 将保持 {hold_seconds} 秒供你实测（按 Ctrl+C 立刻销毁链接并停机）...", flush=True)
            try:
                time.sleep(hold_seconds)
            except KeyboardInterrupt:
                pass
    finally:
        if lease_file.exists():
            lease_file.unlink()
        shutil.rmtree(tmp_dir, ignore_errors=True)
        if created:
            st = run_colab_cmd(base, "stop", "-s", sname, timeout=60)
            report["stop_rc"] = st.returncode
        report["remaining_sessions"] = list_live_sessions(base)
        report["burn_rate_zero_confirmed"] = len(report["remaining_sessions"]) == 0
    return report
