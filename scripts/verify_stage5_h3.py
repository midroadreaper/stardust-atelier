"""Stage 5 End-to-End Real GPU Verification for MiniMax H3 Video (Workflow E).

Run during off-peak hours (e.g. daytime Beijing time) when A100 / G4 / L4 capacity is available:
    python scripts/verify_stage5_h3.py

Features:
- Tries A100 (High-RAM) -> A100 (Standard) -> G4 (Standard, never --high-mem) -> L4 (Standard).
- Hardware-adaptive 4-weight HF 8-thread download + SHA-256 verify + 5TB Drive archive.
- Test 1: T2V + 32kHz stereo audio (832x480, 3.0s / 73 frames, 8 steps) -> auto-archive MP4 to Drive.
- Test 2: I2V anime keyframe (640x832, 3.0s / 73 frames) -> privacy mode + cloud cleanup.
- Guaranteed `finally` stop_studio() confirming burn_rate_zero_confirmed == True.
"""

from __future__ import annotations

import base64
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ai_studio.controller import start_studio, stop_studio

OUT_DIR = ROOT / "data" / "state" / "stage5_verify"
OUT_DIR.mkdir(parents=True, exist_ok=True)
SESSION_NAME = "ai-studio-minimax-h3"
PORT = 8188
BASE = f"http://127.0.0.1:{PORT}"


def http_json(path: str, payload: dict | None = None, timeout: int = 1300) -> dict:
    url = f"{BASE}{path}"
    if payload is None:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def http_bytes(path: str, timeout: int = 300) -> bytes:
    with urllib.request.urlopen(f"{BASE}{path}", timeout=timeout) as r:
        return r.read()


def main() -> None:
    report: dict = {"started_at": time.time(), "attempts": []}
    started = None
    t_all = time.time()

    # Note: G4 on Colab already includes high RAM and returns HTTP 400 if --high-mem is passed.
    candidates = [
        ("A100", True),
        ("A100", False),
        ("G4", False),
        ("L4", False),
    ]

    try:
        for gpu, hm in candidates:
            print(f"[stage5] Trying start_studio(profile='minimax-h3-video', gpu={gpu}, high_mem={hm})...", flush=True)
            try:
                started = start_studio(
                    profile_id="minimax-h3-video",
                    accelerator=gpu,
                    high_mem=hm,
                    local_port=PORT,
                    session_name=SESSION_NAME,
                    clean_orphans=True,
                    auto_archive_drive=True,
                    open_browser=False,
                    open_tunnel=True,
                    enable_mobile=False,
                    root=ROOT,
                )
                report["selected_gpu"] = {"gpu": gpu, "high_mem": hm}
                report["start_result"] = started
                print(
                    f"[stage5] READY on {gpu} (high_mem={hm}): hw={started.get('hardware')} timings={started.get('timings')}",
                    flush=True,
                )
                break
            except Exception as exc:
                msg = str(exc)
                report["attempts"].append({"gpu": gpu, "high_mem": hm, "error": msg[:600]})
                print(f"[stage5] Attempt ({gpu}, high_mem={hm}) failed: {msg[:350]}", flush=True)
                alloc_fail = any(
                    k in msg.lower()
                    for k in ("colab new", "503", "unavailable", "capacity", "cannot assign", "timed out after 150s")
                )
                if not alloc_fail:
                    raise

        if not started:
            raise RuntimeError("All candidate GPU tiers failed to allocate (Colab capacity 503).")

        info = http_json("/ai_studio/info", timeout=30)
        report["kit_info"] = info

        # Test 1: T2V + 32kHz Stereo Audio (auto-archive to 5TB Drive)
        print("[stage5] Running Test 1: T2V + 32kHz stereo audio (832x480, 3.0s / 73 frames, auto-archive)...", flush=True)
        t2v_payload = {
            "model_family": "minimax-h3-video",
            "preset": "triprism_fast_preview",
            "positive_freeform": (
                "Cinematic 35mm live-action shot, slow smooth push-in. Raindrops streaming down a warm Tokyo cafe "
                "window at night, glowing amber interior bokeh, a young woman gently lifting a steaming ceramic coffee "
                "cup and smiling toward the neon street reflections outside."
            ),
            "width": 832,
            "height": 480,
            "seed": 2026122301,
            "steps": 8,
            "cfg": 1.0,
            "auto_archive_drive": True,
            "video": {
                "mode": "t2v",
                "duration_s": 3.0,
                "enable_audio": True,
                "camera_motion": "slow smooth dolly push-in, shallow depth of field",
                "audio_prompt": "soft rain tapping on glass, cozy muffled jazz piano indoors, gentle cup clink",
            },
        }
        t2v_res = http_json("/ai_studio/generate", t2v_payload, timeout=1300)
        report["t2v"] = t2v_res
        print(
            f"[stage5] Test 1 done in {t2v_res.get('gen_seconds')}s, auto_archived={t2v_res.get('auto_archived')}",
            flush=True,
        )
        t2v_out = (t2v_res.get("images") or [{}])[0]
        if t2v_out.get("filename"):
            qs = urllib.parse.urlencode({
                "filename": t2v_out["filename"],
                "subfolder": t2v_out.get("subfolder", ""),
                "type": t2v_out.get("type", "output"),
            })
            raw_mp4 = http_bytes(f"/ai_studio/download?{qs}", timeout=300)
            p1 = OUT_DIR / "stage5_t2v_demo.mp4"
            p1.write_bytes(raw_mp4)
            report["t2v_local"] = {
                "path": str(p1),
                "size_bytes": len(raw_mp4),
                "has_ftyp": b"ftyp" in raw_mp4[:64],
            }
            print(f"[stage5] Saved T2V MP4: {p1} ({len(raw_mp4)} bytes)", flush=True)

        # Test 2: I2V Anime Keyframe + 32kHz Stereo Audio (privacy mode)
        print("[stage5] Running Test 2: I2V anime keyframe (640x832, 3.0s / 73 frames, privacy mode)...", flush=True)
        ref_src = ROOT / "src" / "ai_studio" / "studio_web" / "previews" / "compare_after_master.webp"
        ref_b64 = "data:image/webp;base64," + base64.b64encode(ref_src.read_bytes()).decode("ascii")
        up_res = http_json("/ai_studio/upload_ref", {"image_b64": ref_b64, "filename": "anime_keyframe.webp"}, timeout=60)

        i2v_payload = {
            "model_family": "minimax-h3-video",
            "preset": "triprism_fast_preview",
            "positive_freeform": (
                "Preserve the exact 2D anime illustration style, crisp lineart, lavender-blue wavy hair, "
                "heterochromia pink and gold eyes, cat ears, and sunlit window blinds from the first frame. "
                "A gentle afternoon breeze softly sways her long hair and white shirt collar as she blinks naturally "
                "and smiles warmly toward the camera, dappled sunlight shimmering gently."
            ),
            "width": 640,
            "height": 832,
            "seed": 2026122302,
            "steps": 8,
            "cfg": 1.0,
            "auto_archive_drive": False,
            "references": [{"filename": up_res["filename"], "label": "<Picture 1>"}],
            "video": {
                "mode": "i2v",
                "duration_s": 3.0,
                "enable_audio": True,
                "first_frame": up_res["filename"],
                "camera_motion": "very subtle gentle push-in, steady framing",
                "audio_prompt": "soft warm afternoon breeze rustling sheer curtains, peaceful gentle music box ambiance",
            },
        }
        i2v_res = http_json("/ai_studio/generate", i2v_payload, timeout=1300)
        report["i2v"] = i2v_res
        print(
            f"[stage5] Test 2 done in {i2v_res.get('gen_seconds')}s, auto_archived={i2v_res.get('auto_archived')}",
            flush=True,
        )
        i2v_out = (i2v_res.get("images") or [{}])[0]
        if i2v_out.get("filename"):
            qs = urllib.parse.urlencode({
                "filename": i2v_out["filename"],
                "subfolder": i2v_out.get("subfolder", ""),
                "type": i2v_out.get("type", "output"),
            })
            raw_mp4_2 = http_bytes(f"/ai_studio/download?{qs}", timeout=300)
            p2 = OUT_DIR / "stage5_i2v_anime_demo.mp4"
            p2.write_bytes(raw_mp4_2)
            report["i2v_local"] = {
                "path": str(p2),
                "size_bytes": len(raw_mp4_2),
                "has_ftyp": b"ftyp" in raw_mp4_2[:64],
            }
            print(f"[stage5] Saved I2V MP4: {p2} ({len(raw_mp4_2)} bytes)", flush=True)

        clr = http_json("/ai_studio/privacy/clear", {}, timeout=60)
        report["privacy_clear"] = clr
        print(f"[stage5] Privacy clear result: {clr}", flush=True)
        report["ok"] = True
    except Exception as exc:
        report["ok"] = False
        report["error"] = repr(exc)
        print(f"[stage5] FAILED: {exc!r}", flush=True)
        raise
    finally:
        print("[stage5] Executing mandatory safe stop_studio()...", flush=True)
        stop_res = stop_studio(session_name=SESSION_NAME, clean_orphans=True, root=ROOT)
        report["stop_result"] = stop_res
        report["total_wall_s"] = round(time.time() - t_all, 2)
        (OUT_DIR / "stage5_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"[stage5] STOPPED: burn_zero={stop_res.get('burn_rate_zero_confirmed')}, "
            f"cu_spent={stop_res.get('cu_spent_measured')}, cu_after={stop_res.get('cu_after')}, "
            f"wall={report['total_wall_s']}s",
            flush=True,
        )


if __name__ == "__main__":
    main()
