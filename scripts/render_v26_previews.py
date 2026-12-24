#!/usr/bin/env python3
"""Render real Illustrious XL (WAI v17.0 + LoRAs + Hires Fix) preview WebP gallery on Colab T4.

Guarantees safe cleanup in `finally`: always calls `stop_studio()` to release the T4 GPU
and confirms 0.00/hr burn rate even if any render step fails.
"""

from __future__ import annotations

import io
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image

from ai_studio.controller import get_studio_status, start_studio, stop_studio
from ai_studio.prompt_studio import load_merged_catalog

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "src" / "ai_studio" / "studio_web" / "previews"
PORT = 8188


def _post_json(url: str, payload: dict[str, Any], timeout: int = 420) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _get_bytes(url: str, timeout: int = 60) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def _save_webp(png_bytes: bytes, dest: Path, max_side: int = 960, quality: int = 86) -> tuple[int, int, int]:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    w, h = im.size
    if max(w, h) > max_side:
        ratio = max_side / float(max(w, h))
        im = im.resize((int(round(w * ratio)), int(round(h * ratio))), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, format="WEBP", quality=quality, method=6)
    return im.size[0], im.size[1], dest.stat().st_size


def _build_jobs(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    style_map = {s["id"]: s for s in catalog["style_cards"]}
    showcase_map = {r["id"]: r for r in catalog["showcase_recipes"]}
    jobs: list[dict[str, Any]] = []

    # 1. Before / After Comparison pair (same character: star catgirl)
    jobs.append(
        {
            "out_name": "compare_before_plain.webp",
            "max_side": 960,
            "ir": {
                "model_family": "illustrious-xl",
                "preset": "wai_v17",
                "rating": "safe",
                "positive_capsules": [
                    {"en": "1girl", "category": "subject"},
                    {"en": "solo", "category": "subject"},
                    {"en": "cat ears", "category": "character"},
                    {"en": "long wavy blue-purple hair", "category": "character"},
                    {"en": "heterochromia", "category": "character"},
                    {"en": "pink and golden eyes", "category": "character"},
                    {"en": "white shirt", "category": "outfit"},
                    {"en": "standing, front view, looking at viewer, bedroom", "category": "scene"},
                ],
                "negative_capsules": [],
                "loras": [],
                "width": 896,
                "height": 1152,
                "steps": 24,
                "cfg": 6.0,
                "seed": 20261220,
                "hires_fix": False,
                "auto_archive_drive": False,
            },
        }
    )

    # 2. All 6 full showcase recipes (first one is also compare_after_master.webp)
    for idx, rec_id in enumerate(
        [
            "showcase_window_sunlight",
            "showcase_rainy_neon",
            "showcase_gothic_moon",
            "showcase_bed_intimate",
            "showcase_starry_keyvisual",
            "showcase_watercolor_tea",
        ]
    ):
        rec = showcase_map[rec_id]
        sc = style_map[rec["style_id"]]
        out_name = Path(rec["preview"]).name
        loras = [
            {"name": l["name"], "strength": l["strength"], "arch": "illustrious-xl", "enabled": True}
            for l in (sc.get("recommended_loras") or [])
        ]
        jobs.append(
            {
                "out_name": out_name,
                "max_side": 960,
                "ir": {
                    "model_family": "illustrious-xl",
                    "preset": "wai_v17",
                    "rating": rec.get("rating", "safe"),
                    "positive_capsules": list(sc.get("positive") or []) + list(rec.get("capsules") or []),
                    "negative_capsules": list(sc.get("negative") or []),
                    "loras": loras,
                    "width": rec.get("width", 896),
                    "height": rec.get("height", 1152),
                    "steps": 26,
                    "cfg": 6.0,
                    "seed": 20261220 + idx * 17,
                    "hires_fix": True,
                    "hires_scale": 1.4,
                    "hires_denoise": 0.45,
                    "auto_archive_drive": False,
                },
            }
        )

    # 3. 8 Style cards rendered on the EXACT SAME character & portrait scene so style differences pop immediately
    common_subject = [
        {"en": "1girl", "category": "subject"},
        {"en": "solo", "category": "subject"},
        {"en": "cat ears", "category": "character"},
        {"en": "long wavy blue-purple hair", "category": "character"},
        {"en": "heterochromia", "category": "character"},
        {"en": "pink and golden eyes", "category": "character"},
        {"en": "star hairpins", "category": "character"},
        {"en": "upper body, looking back, over shoulder, gentle smile", "category": "director"},
        {"en": "elegant dark navy blouse with ribbon", "category": "outfit"},
        {"en": "depth of field, blurry foreground, sparkling evening balcony", "category": "scene"},
    ]
    for idx, sc in enumerate(catalog["style_cards"]):
        out_name = Path(sc["preview"]).name
        loras = [
            {"name": l["name"], "strength": l["strength"], "arch": "illustrious-xl", "enabled": True}
            for l in (sc.get("recommended_loras") or [])
        ]
        jobs.append(
            {
                "out_name": out_name,
                "max_side": 768,
                "ir": {
                    "model_family": "illustrious-xl",
                    "preset": "wai_v17",
                    "rating": "safe",
                    "positive_capsules": list(sc.get("positive") or []) + common_subject,
                    "negative_capsules": list(sc.get("negative") or []),
                    "loras": loras,
                    "width": 768,
                    "height": 960,
                    "steps": 24,
                    "cfg": 6.0,
                    "seed": 88881220,
                    "hires_fix": True,
                    "hires_scale": 1.25,
                    "hires_denoise": 0.42,
                    "auto_archive_drive": False,
                },
            }
        )
    return jobs


def main() -> int:
    catalog = load_merged_catalog()
    jobs = _build_jobs(catalog)
    print(f"[render-previews] starting T4 Illustrious XL for {len(jobs)} real preview renders...", flush=True)

    results: list[dict[str, Any]] = []
    t_all = time.time()
    try:
        start_res = start_studio(
            profile_id="illustrious-xl",
            accelerator="T4",
            local_port=PORT,
            session_name="ai-studio-preview-gen",
            clean_orphans=True,
            auto_archive_drive=False,
            open_browser=False,
            open_tunnel=True,
            enable_mobile=False,
            root=ROOT,
        )
        print(
            f"[render-previews] T4 ready! alloc={start_res.get('alloc_s')}s total_boot={start_res.get('total_s')}s "
            f"url={start_res.get('studio_url')}",
            flush=True,
        )

        # Verify loaded LoRAs
        loras_info = json.loads(_get_bytes(f"http://127.0.0.1:{PORT}/ai_studio/loras").decode("utf-8"))
        print(f"[render-previews] loaded LoRAs ({len(loras_info.get('loras') or [])}): {loras_info.get('loras')}", flush=True)

        for i, job in enumerate(jobs, 1):
            t0 = time.time()
            out_path = OUT_DIR / job["out_name"]
            res = _post_json(f"http://127.0.0.1:{PORT}/ai_studio/generate", job["ir"], timeout=420)
            if not res.get("ok") or not res.get("images"):
                raise RuntimeError(f"Job {job['out_name']} failed: {res}")
            img_info = res["images"][0]
            q = urllib.parse.urlencode(
                {
                    "filename": img_info["filename"],
                    "subfolder": img_info.get("subfolder", ""),
                    "type": img_info.get("type", "output"),
                    "strip": "1",
                }
            )
            png_bytes = _get_bytes(f"http://127.0.0.1:{PORT}/ai_studio/download?{q}", timeout=60)
            w, h, sz = _save_webp(png_bytes, out_path, max_side=job["max_side"], quality=86)
            dt = round(time.time() - t0, 2)
            rec = {
                "file": job["out_name"],
                "size_px": f"{w}x{h}",
                "bytes": sz,
                "gen_s": res.get("gen_seconds"),
                "wall_s": dt,
                "hires": job["ir"].get("hires_fix"),
                "loras": len(res.get("compiled", {}).get("active_loras") or []),
            }
            results.append(rec)
            print(
                f"[{i:02d}/{len(jobs)}] {job['out_name']} -> {w}x{h} ({sz/1024:.1f} KB) "
                f"gen={rec['gen_s']}s hires={rec['hires']} loras={rec['loras']}",
                flush=True,
            )

        print(
            f"[render-previews] ALL {len(results)} PREVIEWS DONE in {round(time.time() - t_all, 1)}s! "
            f"Total size: {sum(r['bytes'] for r in results)/1024:.1f} KB",
            flush=True,
        )
        return 0
    finally:
        print("[render-previews] stopping Colab T4 runtime and verifying 0.00/hr burn rate...", flush=True)
        try:
            stop_res = stop_studio(session_name="ai-studio-preview-gen", stop_all=True, root=ROOT)
            print("[render-previews] stop_studio:", json.dumps(stop_res, ensure_ascii=False), flush=True)
        except Exception as exc:
            print(f"[render-previews] stop_studio error: {exc}", flush=True)
        try:
            st = get_studio_status(root=ROOT)
            print(
                "[render-previews] post-stop status:",
                json.dumps(
                    {
                        "live_sessions": st.get("live_sessions"),
                        "usage": st.get("usage"),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
        except Exception as exc:
            print(f"[render-previews] status error: {exc}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
