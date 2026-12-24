"""Zero-GPU local preview server for the `/studio/` v2.5 unified desktop workbench.

Allows verifying the 38k+ bilingual tag search, 406 character library, Anima 4-level rating
compiler, Chinese negation rewrites, conflict alerts, and PNG metadata stripping on localhost
without allocating any Colab GPU.
"""

from __future__ import annotations

import base64
import json
import re
import struct
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from ..config import project_root
from ..prompt_studio import (
    PromptIR,
    TagIndex,
    compile_prompt,
    extract_image_prompt_metadata,
    load_merged_catalog,
    search_online_loras,
    strip_png_metadata,
    supported_model_cards,
)
from . import STUDIO_HTML_PATH, load_studio_html

PREVIEWS_DIR = STUDIO_HTML_PATH.parent / "previews"
ASSETS_DIR = STUDIO_HTML_PATH.parent / "assets"


def _make_sample_png_with_metadata(prompt_text: str) -> bytes:
    """Create a tiny valid 256x256 starry gradient PNG with embedded ComfyUI `tEXt` prompt chunk."""
    w, h = 256, 256
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        for x in range(w):
            r = int(20 + (x * 70) // w)
            g = int(24 + (y * 60) // h)
            b = int(68 + ((x + y) * 110) // (w + h))
            rows.extend((r, g, b))

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(rows), 6)
    text_chunk = b"prompt\x00" + json.dumps({"preview_prompt": prompt_text}, ensure_ascii=False).encode("utf-8")
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"tEXt", text_chunk)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )


def build_preview_handler():
    html_bytes = load_studio_html().encode("utf-8")
    pack_dir = project_root() / "data" / "prompt_packs"
    catalog = load_merged_catalog([pack_dir])
    tag_index = TagIndex.load_default([pack_dir])
    models = supported_model_cards()
    mem_images: dict[str, bytes] = {}
    mem_refs: dict[str, bytes] = {}
    mem_loras: list[str] = [
        "sdxl_illustrious/USNR_STYLE_ILL_V1_lokr3-000024.safetensors",
        "sdxl_illustrious/ATRex_style-12V2Rev.safetensors",
        "sdxl_illustrious/MoriiMee_Gothic_Realistic.safetensors",
        "sdxl_illustrious/Smooth_Booster_v5.safetensors",
        "sdxl_illustrious/AddMicroDetails_Illustrious_v6.safetensors",
        "sdxl_illustrious/illustriousXLv01_stabilizer_v1.198.safetensors",
        "sdxl_illustrious/StS-Illustrious-Detail-Slider-v1.0.safetensors",
        "sdxl_illustrious/Breast_Size_Slider_Illustrious_V2.safetensors",
    ]
    mem_custom_previews: dict[str, bytes] = {}
    settings: dict[str, Any] = {"auto_archive_drive": True}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _send(self, status: int, content_type: str, body: bytes, extra_headers: dict[str, str] | None = None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj: Any, status: int = 200):
            return self._send(status, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _read_json(self) -> dict[str, Any]:
            n = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(n) if n > 0 else b"{}"
            return json.loads(raw.decode("utf-8") or "{}")

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            if path in ("/", "/studio", "/studio/"):
                return self._send(200, "text/html; charset=utf-8", html_bytes)
            if path == "/ai_studio/info":
                return self._json(
                    {
                        "preview_mode": True,
                        "hardware": {"gpu_name": "Preview (Zero-GPU)", "vram_total_mb": 0},
                        "auto_archive_drive": settings["auto_archive_drive"],
                    }
                )
            if path == "/ai_studio/catalog":
                return self._json({"catalog": catalog, "models": models})
            if path == "/ai_studio/loras":
                return self._json({"loras": list(mem_loras)})
            if path == "/ai_studio/search_loras":
                q = (qs.get("q") or [""])[0]
                fam = (qs.get("model_family") or ["illustrious-xl"])[0]
                src = (qs.get("source") or ["all"])[0]
                inc_nsfw = (qs.get("nsfw") or ["1"])[0] != "0"
                nsfw_only = (qs.get("nsfw_only") or ["0"])[0] == "1"
                sort = (qs.get("sort") or ["downloads"])[0]
                limit = max(4, min(30, int((qs.get("limit") or ["18"])[0])))
                res = search_online_loras(
                    q,
                    fam,
                    source=src,
                    include_nsfw=inc_nsfw,
                    nsfw_only=nsfw_only,
                    sort=sort,
                    limit=limit,
                    tag_index=tag_index,
                )
                return self._json(res)
            if path.startswith("/ai_studio/previews/"):
                name = path[len("/ai_studio/previews/") :].strip("/")
                if name in mem_custom_previews:
                    return self._send(200, "image/png", mem_custom_previews[name], extra_headers={"Cache-Control": "no-cache"})
                if not name or "/" in name or "\\" in name or ".." in name:
                    return self._send(404, "text/plain", b"not found")
                cand = (PREVIEWS_DIR / name).resolve()
                if not PREVIEWS_DIR.is_dir() or not cand.is_relative_to(PREVIEWS_DIR.resolve()) or not cand.is_file():
                    return self._send(404, "text/plain", b"not found")
                ct_map = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
                ct = ct_map.get(cand.suffix.lower())
                if not ct:
                    return self._send(404, "text/plain", b"not found")
                return self._send(200, ct, cand.read_bytes(), extra_headers={"Cache-Control": "public, max-age=3600"})
            if path.startswith("/ai_studio/assets/"):
                name = path[len("/ai_studio/assets/") :].strip("/")
                if not name or "/" in name or "\\" in name or ".." in name:
                    return self._send(404, "text/plain", b"not found")
                cand = (ASSETS_DIR / name).resolve()
                if not ASSETS_DIR.is_dir() or not cand.is_relative_to(ASSETS_DIR.resolve()) or not cand.is_file():
                    return self._send(404, "text/plain", b"not found")
                ct_map = {".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
                ct = ct_map.get(cand.suffix.lower())
                if not ct:
                    return self._send(404, "text/plain", b"not found")
                return self._send(200, ct, cand.read_bytes(), extra_headers={"Cache-Control": "no-cache"})
            if path == "/ai_studio/tags/categories":
                inc_nsfw = (qs.get("nsfw") or ["1"])[0] != "0"
                return self._json({"categories": tag_index.categories(include_nsfw=inc_nsfw), "stats": tag_index.stats})
            if path == "/ai_studio/tags/search":
                q = (qs.get("q") or [""])[0]
                cat = (qs.get("cat") or [""])[0]
                inc_nsfw = (qs.get("nsfw") or ["1"])[0] != "0"
                nsfw_only = (qs.get("nsfw_only") or ["0"])[0] == "1"
                zh_only = (qs.get("zh_only") or ["0"])[0] == "1"
                limit = max(1, min(150, int((qs.get("limit") or ["80"])[0])))
                items = tag_index.search(
                    q,
                    cat=cat,
                    include_nsfw=inc_nsfw,
                    nsfw_only=nsfw_only,
                    bilingual_only=zh_only,
                    limit=limit,
                )
                return self._json({"items": items, "total": len(items)})
            if path == "/ai_studio/characters/search":
                q = (qs.get("q") or [""])[0]
                limit = max(1, min(100, int((qs.get("limit") or ["36"])[0])))
                items = tag_index.search_characters(q, limit=limit)
                return self._json({"items": items, "total": len(items)})
            if path == "/ai_studio/download":
                fn = (qs.get("filename") or [""])[0]
                strip = (qs.get("strip") or ["0"])[0] == "1"
                raw = mem_images.get(fn)
                if not raw:
                    return self._send(404, "text/plain", b"not found")
                out = strip_png_metadata(raw) if strip else raw
                return self._send(
                    200,
                    "image/png",
                    out,
                    extra_headers={"Content-Disposition": f'attachment; filename="{fn}"'},
                )
            return self._send(404, "text/plain", b"not found")

        def do_POST(self):
            path = urlparse(self.path).path
            body = self._read_json()
            if path == "/ai_studio/compile":
                ir = PromptIR.from_dict(body)
                comp = compile_prompt(ir, conflict_rules=catalog.get("conflict_rules"))
                return self._json(comp.to_dict())
            if path == "/ai_studio/parse_prompt":
                raw = str(body.get("text") or "").strip()
                m = re.search(r"(?im)^\s*(?:negative\s*prompt|negative|负面提示词|负面)\s*[:：]\s*", raw)
                if m:
                    pos_txt, neg_txt = raw[: m.start()].strip(), raw[m.end() :].strip()
                else:
                    pos_txt, neg_txt = raw, ""
                pos_txt = re.sub(r"(?im)^\s*(?:positive\s*prompt|positive|正向提示词|正向)\s*[:：]\s*", "", pos_txt).strip()
                neg_txt = re.split(r"(?im)^\s*steps\s*:", neg_txt, maxsplit=1)[0].strip()
                pos_caps = tag_index.parse_prompt_to_capsules(pos_txt)
                neg_caps = tag_index.parse_prompt_to_capsules(neg_txt) if neg_txt else []
                return self._json({"capsules": pos_caps, "positive_capsules": pos_caps, "negative_capsules": neg_caps})
            if path == "/ai_studio/inspect_image":
                try:
                    s = str(body.get("image_b64") or "").strip()
                    if "," in s and s.lower().startswith("data:"):
                        s = s.split(",", 1)[1]
                    raw_img = base64.b64decode(s)
                    meta = extract_image_prompt_metadata(raw_img)
                    pos_caps = tag_index.parse_prompt_to_capsules(meta.get("positive") or "") if meta.get("found") else []
                    neg_caps = tag_index.parse_prompt_to_capsules(meta.get("negative") or "") if meta.get("found") else []
                    return self._json({"ok": True, "metadata": meta, "positive_capsules": pos_caps, "negative_capsules": neg_caps})
                except Exception as exc:
                    return self._json({"ok": False, "error": str(exc)}, status=400)
            if path == "/ai_studio/wd14_tag":
                return self._json(
                    {
                        "ok": False,
                        "error": "当前为零 GPU 本地预览模式；启动云端画室后即可使用按需 WD14 v3 智能反推（纯 CPU ONNX，0 显存占用，用完自动卸载）。",
                    },
                    status=503,
                )
            if path == "/ai_studio/upload_ref":
                try:
                    s = str(body.get("image_b64") or "").strip()
                    data_url = s if s.lower().startswith("data:") else f"data:image/png;base64,{s}"
                    raw_b64 = s.split(",", 1)[1] if ("," in s and s.lower().startswith("data:")) else s
                    raw_img = base64.b64decode(raw_b64)
                    fn = f"ai_studio_refs/preview_ref_{int(time.time() * 1000)}.png"
                    mem_refs[fn] = raw_img
                    return self._json(
                        {
                            "ok": True,
                            "filename": fn,
                            "width": 1024,
                            "height": 1024,
                            "size_bytes": len(raw_img),
                            "preview_url": data_url,
                        }
                    )
                except Exception as exc:
                    return self._json({"ok": False, "error": str(exc)}, status=400)
            if path == "/ai_studio/promote_output_to_ref":
                fn = str(body.get("filename") or "")
                raw_img = mem_images.get(fn)
                if not raw_img:
                    return self._json({"ok": False, "error": "preview image not found"}, status=404)
                ref_fn = f"ai_studio_refs/promoted_{int(time.time() * 1000)}.png"
                mem_refs[ref_fn] = raw_img
                b64 = "data:image/png;base64," + base64.b64encode(raw_img).decode("ascii")
                return self._json(
                    {
                        "ok": True,
                        "filename": ref_fn,
                        "width": 256,
                        "height": 256,
                        "size_bytes": len(raw_img),
                        "preview_url": b64,
                    }
                )
            if path == "/ai_studio/install_lora":
                u = str(body.get("download_url") or body.get("url") or "").strip()
                if not u.startswith("https://"):
                    return self._json({"ok": False, "error": "仅支持 https:// 直链"}, status=400)
                arch_dir = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("arch_dir") or "sdxl_illustrious")) or "sdxl_illustrious"
                raw_name = str(body.get("filename") or u.rsplit("/", 1)[-1]).split("?")[0]
                safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", raw_name)
                if not safe_name.lower().endswith(".safetensors"):
                    return self._json({"ok": False, "error": "仅支持 .safetensors 文件"}, status=400)
                rel = f"{arch_dir}/{safe_name}"
                if rel not in mem_loras:
                    mem_loras.append(rel)
                card_meta = body.get("card_meta")
                if isinstance(card_meta, dict) and card_meta.get("id"):
                    cards = catalog.setdefault("lora_cards", [])
                    hit_i = next((i for i, c in enumerate(cards) if c.get("id") == card_meta["id"] or c.get("file") == rel), None)
                    merged_card = {**card_meta, "file": rel}
                    if hit_i is not None:
                        cards[hit_i] = {**cards[hit_i], **merged_card}
                    else:
                        cards.insert(0, merged_card)
                return self._json(
                    {
                        "ok": True,
                        "preview_simulated": True,
                        "file": rel,
                        "filename": safe_name,
                        "download_s": 0.1,
                        "drive_archive": {"ok": False, "reason": "local_preview_mode"},
                        "card_persisted": True,
                        "loras": list(mem_loras),
                    }
                )
            if path == "/ai_studio/set_lora_preview":
                lid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(body.get("lora_id") or "")).strip("_")[:64]
                fn = str(body.get("filename") or "")
                raw_img = mem_images.get(fn)
                if not lid or not raw_img:
                    return self._json({"ok": False, "error": "preview image or lora_id not found"}, status=404)
                pname = f"custom_lora_{lid}.png"
                mem_custom_previews[pname] = raw_img
                purl = f"/ai_studio/previews/{pname}?t={int(time.time())}"
                for c in catalog.get("lora_cards") or []:
                    if c.get("id") == lid:
                        c["preview"] = purl
                        c["preview_type"] = "custom_user"
                        break
                return self._json({"ok": True, "lora_id": lid, "preview_url": purl})
            if path == "/ai_studio/settings":
                if "auto_archive_drive" in body:
                    settings["auto_archive_drive"] = bool(body["auto_archive_drive"])
                return self._json({"ok": True, **settings})
            if path == "/ai_studio/interrupt":
                return self._json({"ok": True})
            if path == "/ai_studio/generate":
                ir = PromptIR.from_dict(body)
                comp = compile_prompt(ir, conflict_rules=catalog.get("conflict_rules"))
                fname = f"preview_{int(time.time())}.png"
                png = _make_sample_png_with_metadata(comp.positive)
                mem_images[fname] = png
                b64 = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
                return self._json(
                    {
                        "ok": True,
                        "gen_seconds": 0.05,
                        "auto_archived": False,
                        "compiled": comp.to_dict(),
                        "images": [
                            {
                                "filename": fname,
                                "subfolder": "",
                                "type": "output",
                                "preview_url": b64,
                                "drive_archive": {"ok": False, "reason": "local_preview_mode"},
                            }
                        ],
                    }
                )
            if path == "/ai_studio/privacy/clear":
                n = len(mem_images) + len(mem_refs)
                mem_images.clear()
                mem_refs.clear()
                return self._json({"ok": True, "removed_files": n})
            if path == "/ai_studio/stop_runtime":
                return self._json({"ok": True, "message": "本地预览模式无云端 GPU 消耗"})
            return self._send(404, "text/plain", b"not found")

    return Handler


def run_preview_server(host: str = "127.0.0.1", port: int = 8199) -> None:
    srv = ThreadingHTTPServer((host, port), build_preview_handler())
    print(f"[ai-studio] Zero-GPU Studio v2.5 preview listening at http://{host}:{port}/studio/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
