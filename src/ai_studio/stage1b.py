"""Stage 1B end-to-end Anima MVP runner on Google Colab L4.

Orchestrates:
1. Main-account Drive layout & manifest lookup (dedup via SHA-256).
2. Provision L4 runtime via native Windows `google-colab-cli` (budget-gated, 60-min hard cap).
3. Upload boot script, plan JSON, and short-lived (~1h) Drive token lease (never refresh_token).
4. Execute cloud-direct Anima download -> SHA-256 check -> 5TB Drive persistence -> ComfyUI boot.
5. Open native Windows OpenSSH tunnel to 127.0.0.1:8188.
6. Generate Anima Turbo (10-step) and Anima Aesthetic (30-step) 1024x1024 test images.
7. Archive outputs + job.json to main 5TB Drive `AI-Studio/outputs/anima/` and verify ownership/SHA-256.
8. Save updated `models.manifest.json` + App Mode workflow to Drive.
9. Stop L4 runtime inside `finally` and report exact timings, hardware specs, and CU spent.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import yaml

from .anima_workflow import build_anima_api_prompt, build_anima_app_mode_workflow
from .colab_win import parse_ccu_balance
from .config import BudgetPolicy, default_secrets_dir, project_root, validate_model_family
from .drive_api import DriveClient
from .drive_sync import (
    archive_output_bytes,
    ensure_drive_layout,
    find_existing_drive_file,
    load_or_init_manifest,
    resolve_drive_owner_email,
    resolve_drive_root_id,
    upsert_json_file,
)
from .guard import admit_wake
from .vm_bootstrap import VM_BOOT_SCRIPT

DEFAULT_MAIN_DRIVE_ROOT_ID = ""


def load_profile(profile_id: str, root: Path | None = None) -> dict[str, Any]:
    fam = validate_model_family(profile_id)
    base = root or project_root()
    pfile = base / "profiles" / fam / "profile.yaml"
    if not pfile.is_file():
        raise FileNotFoundError(f"Profile YAML missing: {pfile}")
    return yaml.safe_load(pfile.read_text(encoding="utf-8"))


def _comfy_get_json(base_url: str, path: str, timeout: int = 20) -> dict[str, Any]:
    with urllib.request.urlopen(f"{base_url}{path}", timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _comfy_post_json(base_url: str, path: str, payload: dict[str, Any], timeout: int = 30) -> dict[str, Any]:
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _submit_and_fetch_image(
    base_url: str,
    prompt_graph: dict[str, Any],
    timeout_s: int = 240,
) -> tuple[str, bytes, float]:
    t0 = time.time()
    resp = _comfy_post_json(base_url, "/prompt", {"prompt": prompt_graph})
    pid = resp["prompt_id"]
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        time.sleep(2)
        hist = _comfy_get_json(base_url, f"/history/{pid}")
        if pid in hist:
            item = hist[pid]
            status = item.get("status") or {}
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI execution error: {json.dumps(status.get('messages'))[:600]}")
            for node_out in (item.get("outputs") or {}).values():
                for img in node_out.get("images") or []:
                    fn = img["filename"]
                    sub = img.get("subfolder", "")
                    typ = img.get("type", "output")
                    qs = urllib.parse.urlencode({"filename": fn, "subfolder": sub, "type": typ})
                    raw = urllib.request.urlopen(f"{base_url}/view?{qs}", timeout=60).read()
                    return fn, raw, round(time.time() - t0, 2)
    raise TimeoutError(f"Timed out waiting for ComfyUI prompt {pid}")


def run_stage1b_anima_mvp(
    *,
    accelerator: str = "L4",
    local_port: int = 8188,
    session_name: str = "ai-studio-anima",
    save_local_dir: Path | None = None,
    drive_root_id: str = DEFAULT_MAIN_DRIVE_ROOT_ID,
) -> dict[str, Any]:
    """Execute the full Stage 1B Anima closed-loop benchmark and release the GPU in `finally`."""
    root = project_root()
    policy = BudgetPolicy()
    profile = load_profile("anima", root=root)

    colab_bin = root / ".venv" / "Scripts" / ("colab.exe" if os.name == "nt" else "colab")
    cfg_path = root / "data" / "colab-cli" / "sessions.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    key_path = default_secrets_dir() / "ai_studio_ed25519"
    token_path = default_secrets_dir() / "gdrive_main_oauth.json"
    ssh_bin = shutil.which("ssh") or r"C:\Windows\System32\OpenSSH\ssh.exe"

    def _colab(*args: str, stdin_text: str | None = None, timeout: int = 600) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "PYTHONUNBUFFERED": "1",
            "COLAB_CLI_REQUEST_TIMEOUT": "45",
        }
        return subprocess.run(
            [str(colab_bin), "--config", str(cfg_path), *args],
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )

    # 1. Pre-flight CU balance & budget gate
    u_before = _colab("usage", timeout=45)
    cu_before = parse_ccu_balance(u_before.stdout + "\n" + u_before.stderr)
    ok_admit, reason = admit_wake(policy, cu_today=0.0, cu_month=0.0, cu_balance=cu_before)
    if not ok_admit:
        raise RuntimeError(f"Wake refused by budget guard: {reason} (balance={cu_before})")

    # 2. Prepare Drive layout & deduplicated model plan
    drive = DriveClient(token_path)
    resolved_drive_root_id = resolve_drive_root_id(drive, drive_root_id)
    owner_email = resolve_drive_owner_email(drive)
    folders = ensure_drive_layout(drive, resolved_drive_root_id)
    manifest = load_or_init_manifest(drive, folders["manifests"])

    plan_models = []
    for m in profile["models"]:
        sub_id = folders[m["drive_subdir"]]
        existing = find_existing_drive_file(drive, sub_id, m["filename"], expected_sha256=m["sha256"])
        plan_models.append(
            {
                **m,
                "drive_folder_id": sub_id,
                "drive_file_id": existing["id"] if existing else "",
            }
        )

    app_wf = build_anima_app_mode_workflow(default_preset="aesthetic")
    # Save App Mode workflow to local repo and Drive workflows/
    local_wf_path = root / "workflows" / "anima" / "anima_app_mode_v1.json"
    local_wf_path.parent.mkdir(parents=True, exist_ok=True)
    local_wf_path.write_text(json.dumps(app_wf, indent=2, ensure_ascii=False), encoding="utf-8")
    upsert_json_file(drive, folders["workflows"], "anima_app_mode_v1.json", app_wf)

    plan = {
        "profile_id": profile["id"],
        "comfyui": profile["comfyui"],
        "lora_arch_dir": profile["lora_arch_dir"],
        "models": plan_models,
        "workflows": [{"id": "anima_app_mode_v1", "default": True, "graph": app_wf}],
        "persist_models_to_drive": True,
        "idle_timeout_min": policy.idle_timeout_min,
        "max_session_min": policy.first_gpu_test_limit_min,
    }

    tmp_dir = root / "data" / "tmp_stage1b"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    boot_file = tmp_dir / "ai_studio_boot.py"
    plan_file = tmp_dir / "ai_studio_plan.json"
    lease_file = default_secrets_dir() / ".tmp_stage1b_lease.json"
    boot_file.write_text(VM_BOOT_SCRIPT, encoding="utf-8")
    plan_file.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    lease = drive.mint_short_lived_token(force_refresh=True)
    lease_file.write_text(json.dumps({"access_token": lease.access_token}), encoding="utf-8")

    report: dict[str, Any] = {
        "accelerator_requested": accelerator,
        "cu_before": cu_before,
        "generations": [],
    }
    created = False
    ssh_proc: subprocess.Popen[str] | None = None
    t_session = time.time()

    try:
        # 3. Provision GPU (fail fast if Colab returns 503 / unavailable)
        print(f"[stage1b] Provisioning {accelerator} runtime ({session_name})...", flush=True)
        t_alloc = time.time()
        try:
            p_new = _colab("--logtostderr", "new", "-s", session_name, "--gpu", accelerator, timeout=60)
        except subprocess.TimeoutExpired as exc:
            err_tail = ((exc.stderr or b"") if isinstance(exc.stderr, bytes) else (exc.stderr or ""))
            if isinstance(err_tail, bytes):
                err_tail = err_tail.decode("utf-8", errors="replace")
            raise RuntimeError(
                f"colab new --gpu {accelerator} timed out after 60s (likely 503 / capacity unavailable). "
                f"Stderr tail:\n{err_tail[-800:]}"
            ) from exc
        if p_new.returncode != 0:
            raise RuntimeError(f"colab new --gpu {accelerator} failed: {(p_new.stdout + p_new.stderr)[-800:]}")
        created = True
        report["alloc_s"] = round(time.time() - t_alloc, 2)
        print(f"[stage1b] {accelerator} allocated in {report['alloc_s']}s. Uploading bootstrap...", flush=True)

        # 4. Upload bootstrap script, plan, and short-lived lease
        for src, dst in [
            (boot_file, "/content/ai_studio_boot.py"),
            (plan_file, "/content/ai_studio_plan.json"),
            (lease_file, "/content/ai_studio_lease.json"),
        ]:
            up = _colab("upload", "-s", session_name, str(src), dst, timeout=120)
            if up.returncode != 0:
                raise RuntimeError(f"colab upload {src.name} failed: {(up.stdout + up.stderr)[-400:]}")
        if lease_file.exists():
            lease_file.unlink()

        # 5. Run bootstrap inside Colab VM (streaming/waiting up to 15 min)
        print("[stage1b] Running VM bootstrap (ComfyUI + Anima weights -> SHA-256 -> 5TB Drive)...", flush=True)
        boot_cmd = "import runpy; runpy.run_path('/content/ai_studio_boot.py', run_name='__main__')\n"
        ex = _colab("exec", "-s", session_name, "--timeout", "900", stdin_text=boot_cmd, timeout=960)
        if ex.returncode != 0:
            raise RuntimeError(f"VM bootstrap failed (rc={ex.returncode}):\n{(ex.stdout + ex.stderr)[-1200:]}")

        ready_line = next((ln for ln in reversed(ex.stdout.splitlines()) if ln.startswith("AISTUDIO_READY ")), "")
        if not ready_line:
            raise RuntimeError(f"VM bootstrap did not emit AISTUDIO_READY:\n{ex.stdout[-1000:]}")
        ready_data = json.loads(ready_line[len("AISTUDIO_READY "):])
        report["vm_ready"] = ready_data
        print(
            f"[stage1b] VM ready: GPU={ready_data.get('hardware', {}).get('gpu_name')} "
            f"boot_s={ready_data.get('timings', {}).get('total_s')}s. Updating Drive manifest & opening SSH tunnel...",
            flush=True,
        )

        # 6. Update models.manifest.json in Drive
        for m in ready_data.get("models") or []:
            manifest["models"][m["id"]] = {
                "family": "anima",
                "filename": m["filename"],
                "dest": m["dest"],
                "size_bytes": m["size_bytes"],
                "sha256": m["sha256"],
                "drive_file_id": m["drive_file_id"],
                "drive_owners": m.get("drive_owners") or ([owner_email] if owner_email else []),
                "tested_gpu": ready_data["hardware"].get("gpu_name", accelerator),
                "verified_at": int(time.time()),
            }
        manifest["updated_at"] = int(time.time())
        mf_meta = upsert_json_file(drive, folders["manifests"], "models.manifest.json", manifest)
        report["manifest_file_id"] = mf_meta["id"]

        # 7. Open native Windows OpenSSH tunnel to 127.0.0.1:8188
        proxy_cmd = (
            f'"{colab_bin.as_posix()}" --config "{cfg_path.as_posix()}" '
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
            "ConnectTimeout=30",
            "root@colab-runtime",
        ]
        ssh_proc = subprocess.Popen(ssh_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        base_url = f"http://127.0.0.1:{local_port}"

        tunnel_ok = False
        for _ in range(30):
            if ssh_proc.poll() is not None:
                err_txt = ssh_proc.stderr.read() if ssh_proc.stderr else ""
                raise RuntimeError(f"OpenSSH tunnel exited early ({ssh_proc.returncode}): {err_txt[-400:]}")
            try:
                stats = _comfy_get_json(base_url, "/system_stats", timeout=3)
                report["comfy_system_stats"] = stats.get("system", {})
                tunnel_ok = True
                break
            except Exception:
                time.sleep(1)
        if not tunnel_ok:
            raise RuntimeError("Timed out waiting for OpenSSH tunnel to ComfyUI :8188")

        # 8. Run 2 real Anima generations (Turbo 10-step + Aesthetic 30-step) and archive to main 5TB Drive
        test_jobs = [
            (
                "turbo",
                "masterpiece, best quality, score_7, 1girl, silver hair, starry night rooftop, glowing lantern, wind blowing hair, anime key visual, clean linework",
                2026121801,
            ),
            (
                "aesthetic",
                "masterpiece, best quality, score_7, 1girl, blue-purple wavy hair, star hairpins, sunset seaside train station, soft golden rim light, detailed anime illustration",
                2026121802,
            ),
        ]
        for preset, prompt_text, seed in test_jobs:
            print(f"[stage1b] Generating Anima {preset} 1024x1024 (seed={seed})...", flush=True)
            graph = build_anima_api_prompt(
                prompt=prompt_text,
                preset=preset,
                width=1024,
                height=1024,
                seed=seed,
                filename_prefix=f"AIStudio_Anima_{preset}",
            )
            fname, img_bytes, gen_s = _submit_and_fetch_image(base_url, graph, timeout_s=240)
            print(f"[stage1b] Generated {fname} ({len(img_bytes)} bytes) in {gen_s}s. Archiving to Drive...", flush=True)
            job_id = f"stage1b_{preset}_{int(time.time())}"
            if save_local_dir is not None:
                save_local_dir.mkdir(parents=True, exist_ok=True)
                (save_local_dir / f"{job_id}_{fname}").write_bytes(img_bytes)

            arch = archive_output_bytes(
                drive,
                folders["outputs"],
                profile_id="anima",
                job_id=job_id,
                filename=fname,
                image_bytes=img_bytes,
                metadata={
                    "preset": preset,
                    "prompt": prompt_text,
                    "seed": seed,
                    "width": 1024,
                    "height": 1024,
                    "gen_seconds": gen_s,
                    "gpu": ready_data["hardware"].get("gpu_name", accelerator),
                },
            )
            report["generations"].append(
                {
                    "preset": preset,
                    "seed": seed,
                    "filename": fname,
                    "size_bytes": len(img_bytes),
                    "gen_seconds": gen_s,
                    "local_saved": str(save_local_dir / f"{job_id}_{fname}") if save_local_dir else "",
                    "drive_archive": arch,
                }
            )
    finally:
        if lease_file.exists():
            lease_file.unlink()
        shutil.rmtree(tmp_dir, ignore_errors=True)
        if ssh_proc is not None and ssh_proc.poll() is None:
            ssh_proc.terminate()
            try:
                ssh_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                ssh_proc.kill()
        if created:
            print(f"[stage1b] Stopping {accelerator} runtime ({session_name})...", flush=True)
            st = _colab("stop", "-s", session_name, timeout=90)
            report["stop_rc"] = st.returncode
            report["stop_output"] = (st.stdout + "\n" + st.stderr).strip()[-200:]
        report["total_wall_s"] = round(time.time() - t_session, 2)
        u_after = _colab("usage", timeout=45)
        cu_after = parse_ccu_balance(u_after.stdout + "\n" + u_after.stderr)
        report["cu_after"] = cu_after
        if cu_before is not None and cu_after is not None:
            report["cu_spent_measured"] = round(max(0.0, cu_before - cu_after), 4)

    return report
