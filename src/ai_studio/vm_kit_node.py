"""AI Studio ComfyUI Custom Node & Same-Origin `/studio/` v2.5 Workbench Backend.

Installed to `/content/ComfyUI/custom_nodes/ai_studio_kit/__init__.py` inside the Colab VM.
Self-contained (uses Python stdlib + aiohttp + ComfyUI core only; zero third-party deps).
"""

import asyncio
import base64
import csv
import gc
import gzip
import hashlib
import hmac
import io
import json
import math
import os
import random
import re
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from aiohttp import web

try:
    import folder_paths
    import comfy.sd
    import comfy.utils
    from server import PromptServer
except Exception:  # Allows importing/unit-testing helpers outside a ComfyUI runtime
    folder_paths = None
    comfy = None
    PromptServer = None

HB_FILE = "/content/ai_studio_heartbeat"
COMFY_ROOT = Path("/content/ComfyUI").resolve()
WF_ROOT = (COMFY_ROOT / "user" / "default" / "workflows").resolve()
OUTPUT_ROOT = (COMFY_ROOT / "output").resolve()
TEMP_ROOT = (COMFY_ROOT / "temp").resolve()
INPUT_ROOT = (COMFY_ROOT / "input").resolve()
REF_UPLOAD_DIR = (INPUT_ROOT / "ai_studio_refs").resolve()
KIT_INFO_PATH = COMFY_ROOT / "user" / "default" / "ai_studio_kit.json"
KIT_WEB_DIR = Path(__file__).resolve().parent / "web"
STUDIO_HTML_FILE = KIT_WEB_DIR / "studio.html"
CATALOG_JSON_FILE = KIT_WEB_DIR / "catalog.json"
TAGS_GZ_FILE = KIT_WEB_DIR / "tags.json.gz"
PREVIEWS_DIR = KIT_WEB_DIR / "previews"
ASSETS_DIR = KIT_WEB_DIR / "assets"

NONE_LORA_LABEL = "(不使用 LoRA / None)"
DEFAULT_NEGATIVE = (
    "worst quality, low quality, score_1, score_2, score_3, blurry, jpeg artifacts, watermark"
)
ILLUSTRIOUS_DEFAULT_NEGATIVE = (
    "bad quality, worst quality, worst detail, sketch, censor, mosaic censoring, bar censor, "
    "bad anatomy, extra digits, blurry, watermark, signature"
)
MOSS_DEFAULT_NEGATIVE = "worst quality, bad anatomy, watermark, jpeg artifact"
KREA2_DEFAULT_NEGATIVE = (
    "plastic skin, overly smooth airbrushed skin, 3d render, cgi, blurry, out of focus, "
    "bad anatomy, extra fingers, watermark, text, logo, jpeg artifacts"
)
QWEN21_DEFAULT_NEGATIVE = (
    "worst quality, low quality, blurry, deformed anatomy, extra fingers, distorted face, "
    "plastic 3d figurine look, mismatched lighting, floating shadows, watermark, text artifacts, jpeg artifacts"
)
QWEN21_MAX_SHIFT = 0.6935483870967742
QWEN21_BASE_SHIFT = 0.5
QWEN21_MAX_REFS = 10
QWEN21_TURBO_8STEP_LORA = "qwen21/chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors"
QWEN21_TURBO_4STEP_LORA = "qwen21/chatrlabs-omni-turbo-v0.2-4step-fp32.safetensors"
MINIMAX_H3_DEFAULT_NEGATIVE = ""
MINIMAX_H3_UNET_INT8 = "Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_int8_convrot.safetensors"
MINIMAX_H3_UNET_W6A8 = "Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_pruned_w6a8_g32.safetensors"
MINIMAX_H3_CLIP_NAME = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
MINIMAX_H3_VIDEO_VAE_FP16 = "minimax_h3_video_vae_fp16.safetensors"
MINIMAX_H3_VIDEO_VAE_INT8 = "minimax_h3_video_vae_int8_convrot.safetensors"
MINIMAX_H3_AUDIO_VAE_NAME = "minimax_h3_audio_vae_fp32.safetensors"
MINIMAX_H3_FPS = 24
MINIMAX_H3_MAX_REFS = 9
MINIMAX_H3_MAX_PIXELS = 768 * 1344
ANIMA_PRESETS = {
    "turbo": {
        "unet_name": "anima-turbo-v1.2b.safetensors",
        "steps": 10,
        "cfg": 1.0,
        "sampler_name": "euler",
        "scheduler": "simple",
    },
    "aesthetic": {
        "unet_name": "anima-aesthetic-v1.1.safetensors",
        "steps": 30,
        "cfg": 4.0,
        "sampler_name": "euler",
        "scheduler": "simple",
    },
}
ILLUSTRIOUS_PRESETS = {
    "wai_v17": {
        "ckpt_name": "waiIllustriousSDXL_v170.safetensors",
        "steps": 28,
        "cfg": 6.0,
        "sampler_name": "euler_ancestral",
        "scheduler": "normal",
        "clip_skip": -2,
    },
    "wai_v17_fast": {
        "ckpt_name": "waiIllustriousSDXL_v170.safetensors",
        "steps": 18,
        "cfg": 5.5,
        "sampler_name": "euler_ancestral",
        "scheduler": "normal",
        "clip_skip": -2,
    },
}
MOSS_PRESETS = {
    "deband_quality": {
        "unet_name": "moss_image_sft_deband_int8_convrot.safetensors",
        "steps": 25,
        "cfg": 2.5,
        "sampler_name": "er_sde",
        "scheduler": "simple",
        "slg_layers": "22",
        "slg_start": 0.0,
        "slg_end": 0.5,
    },
    "deband_fast": {
        "unet_name": "moss_image_sft_deband_fast_dmd035_int8_convrot.safetensors",
        "steps": 10,
        "cfg": 2.5,
        "sampler_name": "er_sde",
        "scheduler": "simple",
        "slg_layers": "22",
        "slg_start": 0.0,
        "slg_end": 0.5,
    },
}
KREA2_PRESETS = {
    "turbo_int8": {
        "unet_name": "krea2_turbo_int8_convrot.safetensors",
        "steps": 8,
        "cfg": 1.0,
        "sampler_name": "euler",
        "scheduler": "simple",
        "use_zero_out_neg": True,
    },
    "raw_int8": {
        "unet_name": "krea2_raw_int8_convrot.safetensors",
        "steps": 28,
        "cfg": 3.5,
        "sampler_name": "dpmpp_2m",
        "scheduler": "beta",
        "use_zero_out_neg": False,
    },
}
QWEN21_PRESETS = {
    "omni_turbo_8step": {
        "unet_name": "qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors",
        "turbo_lora": QWEN21_TURBO_8STEP_LORA,
        "turbo_lora_strength": 1.0,
        "steps": 8,
        "cfg": 1.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
    "omni_turbo_4step": {
        "unet_name": "qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors",
        "turbo_lora": QWEN21_TURBO_4STEP_LORA,
        "turbo_lora_strength": 1.0,
        "steps": 4,
        "cfg": 1.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
    "omni_quality": {
        "unet_name": "qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors",
        "turbo_lora": "",
        "turbo_lora_strength": 0.0,
        "steps": 35,
        "cfg": 5.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
}
MINIMAX_H3_PRESETS = {
    "triprism_8step": {
        "unet_name": MINIMAX_H3_UNET_INT8,
        "unet_name_low_vram": MINIMAX_H3_UNET_W6A8,
        "video_vae_name": MINIMAX_H3_VIDEO_VAE_FP16,
        "video_vae_low_vram": MINIMAX_H3_VIDEO_VAE_INT8,
        "steps": 8,
        "cfg": 1.0,
        "sampler_name": "res_multistep",
        "scheduler": "simple",
        "default_width": 1216,
        "default_height": 672,
        "default_duration_s": 5.0,
    },
    "triprism_fast_preview": {
        "unet_name": MINIMAX_H3_UNET_INT8,
        "unet_name_low_vram": MINIMAX_H3_UNET_W6A8,
        "video_vae_name": MINIMAX_H3_VIDEO_VAE_FP16,
        "video_vae_low_vram": MINIMAX_H3_VIDEO_VAE_INT8,
        "steps": 8,
        "cfg": 1.0,
        "sampler_name": "res_multistep",
        "scheduler": "simple",
        "default_width": 832,
        "default_height": 480,
        "default_duration_s": 3.0,
    },
    "triprism_12step_hq": {
        "unet_name": MINIMAX_H3_UNET_INT8,
        "unet_name_low_vram": MINIMAX_H3_UNET_W6A8,
        "video_vae_name": MINIMAX_H3_VIDEO_VAE_FP16,
        "video_vae_low_vram": MINIMAX_H3_VIDEO_VAE_INT8,
        "steps": 12,
        "cfg": 1.0,
        "sampler_name": "res_multistep",
        "scheduler": "simple",
        "default_width": 1280,
        "default_height": 704,
        "default_duration_s": 5.0,
    },
}

_DRIVE_TOKEN = os.environ.pop("AISTUDIO_DRIVE_TOKEN", "")
_ACCESS_TOKEN = os.environ.pop("AISTUDIO_ACCESS_TOKEN", "")
_DRIVE_OUTPUTS_FOLDER_ID = os.environ.get("AISTUDIO_DRIVE_OUTPUTS_ID", "")
_DRIVE_LORA_FOLDER_ID = os.environ.get("AISTUDIO_DRIVE_LORA_ID", "")
_DRIVE_PROMPT_PACKS_FOLDER_ID = os.environ.get("AISTUDIO_DRIVE_PROMPT_PACKS_ID", "")
_LORA_ARCH_DIR = os.environ.get("AISTUDIO_LORA_ARCH_DIR", "anima")
_SETTINGS = {
    "auto_archive_drive": os.environ.get("AISTUDIO_AUTO_ARCHIVE", "1") != "0",
}
_ARCHIVE_INFLIGHT = 0
_ARCHIVE_LOCK = threading.Lock()
_TAG_CACHE = None
_AUTH_FAILS: dict[str, list[float]] = {}
_AUTH_COOKIE_NAME = "ai_studio_session"


def _expected_cookie_value(token: str) -> str:
    return hmac.new(token.encode("utf-8"), b"ai_studio_auth_v1", hashlib.sha256).hexdigest()


def _is_direct_local_request(request) -> bool:
    """Allow direct 127.0.0.1 OpenSSH tunnel traffic while forcing auth on any tunneled/remote Host."""
    host = (request.headers.get("Host") or "").strip().lower()
    if host not in ("127.0.0.1:8188", "localhost:8188"):
        return False
    for proxy_hdr in ("CF-Ray", "CF-Connecting-IP", "X-Forwarded-For", "X-Forwarded-Host"):
        if request.headers.get(proxy_hdr):
            return False
    return (request.remote or "") in ("127.0.0.1", "::1")


def _client_key(request) -> str:
    return (
        request.headers.get("CF-Connecting-IP")
        or (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        or (request.remote or "unknown")
    )


def _is_rate_limited(ip: str, now: float) -> bool:
    hist = [ts for ts in _AUTH_FAILS.get(ip, []) if now - ts < 300]
    _AUTH_FAILS[ip] = hist
    return len(hist) >= 10


def _record_auth_fail(ip: str, now: float) -> None:
    hist = [ts for ts in _AUTH_FAILS.get(ip, []) if now - ts < 300]
    hist.append(now)
    _AUTH_FAILS[ip] = hist


def verify_access_request(request, token: str = "") -> bool:
    """Return True if request is authorized (no token configured, direct local SSH, valid cookie, or header token)."""
    secret = token or _ACCESS_TOKEN
    if not secret:
        return True
    if _is_direct_local_request(request):
        return True
    hdr_tok = (request.headers.get("X-AIStudio-Token") or "").strip()
    if hdr_tok and hmac.compare_digest(hdr_tok, secret):
        return True
    cookie_val = (request.cookies.get(_AUTH_COOKIE_NAME) or "").strip()
    if cookie_val and hmac.compare_digest(cookie_val, _expected_cookie_value(secret)):
        return True
    return False


_LOCK_SCREEN_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>AI Studio — 私人访问验证</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0a0c14;color:#eef1ff;font-family:-apple-system,sans-serif;padding:20px}
.box{width:100%;max-width:380px;background:#131726;border:1px solid #283252;border-radius:16px;padding:24px;box-shadow:0 20px 50px rgba(0,0,0,.5)}
h2{margin:0 0 8px;font-size:18px}p{margin:0 0 16px;font-size:13px;color:#93a0c5;line-height:1.5}
input{width:100%;box-sizing:border-box;padding:11px 12px;border-radius:10px;border:1px solid #283252;background:#0e1220;color:#fff;font-size:14px;margin-bottom:12px}
button{width:100%;padding:11px;border-radius:10px;border:none;background:linear-gradient(135deg,#7c6cff,#4f8dff);color:#fff;font-size:15px;font-weight:700;cursor:pointer}
</style></head><body><div class="box"><h2>AI Studio 私人画室</h2>
<p>当前通道受强访问口令保护，请使用启动时生成的专属直达链接，或输入本次会话口令进入。</p>
<form method="GET" action="/ai_studio/auth"><input name="token" type="password" placeholder="输入本次访问口令..." required autofocus/>
<button type="submit">解锁进入画室</button></form></div></body></html>"""

_DYNAMIC_BRACES_RE = re.compile(r"\{([^{}]+)\}")
_KEEP_UNDERSCORE_RE = re.compile(r"^(?:score_[0-9]+|@.+)$", re.IGNORECASE)
_ANIMA_SCORE_RE = re.compile(r"^score_[0-9]+(?:_up)?$", re.IGNORECASE)
_WEIGHT_WRAP_RE = re.compile(r"^\((.+):([0-9]+(?:\.[0-9]+)?)\)$")
# Standalone VM ships without the Python package. Keep this projection in sync via contract tests.
_CLOTHING = {
    "keep": ("", []),
    "sheer": ("sensitive", ["oversized white shirt", "off shoulder", "sheer fabric", "collarbone", "see-through"]),
    "swimwear": ("sensitive", ["bikini", "swimsuit", "wet skin", "bare shoulders"]),
    "lingerie": ("nsfw", ["black lace lingerie", "lace bra", "panties", "garter straps", "thighhighs"]),
    "undressing": ("nsfw", ["undressing", "clothes lift", "partially unbuttoned", "exposed shoulders", "blush"]),
    "nude": ("explicit", ["completely nude", "nude", "uncensored"]),
}
_ZH_UNCLOTHED_RE = re.compile(r"不要?穿衣服|没穿衣服|无衣物|全裸|一丝不挂|脱光|裸体|全脱|赤裸")
_ZH_UNCENSORED_RE = re.compile(r"无遮挡|无码|无修正")
_CENSOR_NEGATIVES = ["censored", "mosaic censoring", "bar censor"]
_ANTI_CLOTHING_NEGATIVES = [
    "clothes", "clothing", "dress", "shirt", "underwear", "panties", "bra", "covered",
    *_CENSOR_NEGATIVES,
]
_SWIMWEAR = {"swimwear", "swimsuit", "bikini", "swim"}
_LINGERIE = {"lingerie", "bra", "underwear", "panties", "garter", "thighhighs", "stockings"}
_GARMENTS = _SWIMWEAR | _LINGERIE | {
    "dress", "uniform", "shirt", "skirt", "coat", "jacket", "hoodie", "kimono", "hanfu",
    "clothes", "clothing", "outfit", "sweater", "blazer", "apron", "cape", "suit", "robe",
    "vest", "shorts", "pants", "trousers", "leotard", "bodysuit", "nightgown", "corset",
    "towel", "socks", "pantyhose", "gown", "jeans", "blouse", "tshirt", "overcoat",
}


def _conflicting_outfit(token, state):
    if state not in ("swimwear", "lingerie", "nude"):
        return False
    bare = token.strip("()").split(":")[0].lower().replace("_", " ")
    if re.search(r"\b(?:no|without)\s", bare):
        return False
    garments = set(re.findall(r"[a-z]+", bare)) & _GARMENTS
    if state == "swimwear":
        garments -= _SWIMWEAR | {"suit"}
    elif state == "lingerie":
        garments -= _LINGERIE
    return bool(garments)


def _resolve_intent(state, legacy, rating, free, capsules, rewrites):
    """Resolve only selected wildcard branches. Capsules are expanded (text, metadata) pairs."""
    state = str(state or "keep").strip().lower()
    if state not in _CLOTHING:
        state = "keep"
    raw = ",".join([free, *(text for text, _ in capsules)])
    tags = {part.strip().strip("()").split(":")[0].lower().replace("_", " ")
            for part in re.split(r"[,，\n]", raw)}
    nude_hits = _ZH_UNCLOTHED_RE.findall(raw)
    clean_hits = _ZH_UNCENSORED_RE.findall(raw)
    if nude_hits or (state == "keep" and (legacy or tags & {"nude", "completely nude", "naked"})):
        state = "nude"
    if nude_hits:
        rewrites.append({"from": " / ".join(dict.fromkeys(nude_hits)), "to": "completely nude, nude, uncensored",
                         "reason": "识别到明确的无衣意图，已启用服装冲突检查"})
    if clean_hits:
        rewrites.append({"from": " / ".join(dict.fromkeys(clean_hits)), "to": "uncensored",
                         "reason": "仅去除打码与马赛克，保持穿着状态"})

    def clean(text):
        return _ZH_UNCENSORED_RE.sub("", _ZH_UNCLOTHED_RE.sub("", text)).strip(" ,，")

    minimum, extra = _CLOTHING[state]
    levels = ("auto", "safe", "sensitive", "nsfw", "explicit")
    if rating not in levels:
        rating = "auto"
    if rating == "auto":
        rating = next((r for r in ("explicit", "nsfw", "sensitive") if r in tags), "auto")
    if minimum and levels.index(rating) < levels.index(minimum):
        rating = minimum
    pos, neg = {
        "auto": ([], []),
        "safe": (["safe"], ["nsfw", "explicit", "nude"]),
        "sensitive": (["sensitive"], ["explicit"]),
        "nsfw": (["nsfw"], ["safe", "censored"]),
        "explicit": (["explicit", "nsfw"], ["safe", "sensitive", *_CENSOR_NEGATIVES]),
    }[rating]
    pos.extend(extra)
    if state == "nude":
        neg.extend(_ANTI_CLOTHING_NEGATIVES)
    if clean_hits or "uncensored" in tags:
        pos.append("uncensored")
        neg.extend(_CENSOR_NEGATIVES)
    return state, rating, pos, neg, clean(free), [(clean(t), c) for t, c in capsules]


def _compile_warnings(family, cfg, references, regions, video):
    warnings = []
    if references and family not in ("qwen-image-2.1", "minimax-h3-video"):
        warnings.append("已保留多参考图字段（当前纯文生图模型暂不使用，切至 Qwen-Image-2.1 或 MiniMax H3 Video 时自动生效）。")
    if regions and family != "moss-image":
        warnings.append("已保留区域画框字段（当前模型暂不使用，切至 MOSS-Image 时自动生效）。")
    if video and family != "minimax-h3-video":
        warnings.append("已保留视频运镜/音效字段（当前模型暂不使用，切至 MiniMax H3 Video 时自动生效）。")
    ignored = family == "minimax-h3-video" or (family in ("krea-2", "qwen-image-2.1") and cfg <= 1.05)
    if family == "minimax-h3-video":
        warnings.append("MiniMax H3 Video 不使用负面提示词，已保留原稿。")
    elif ignored:
        warnings.append(f"{family} 当前 CFG={cfg:g} ≤ 1.05，采样时忽略负面提示词，已保留原稿。")
    return warnings, ignored


_QUALITY_TOKENS = frozenset({"masterpiece", "best quality", "absurdres", "highres", "score_7", "score_8", "score_9"})
_SUBJECT_TOKENS = frozenset({"1girl", "2girls", "3girls", "1boy", "2boys", "solo", "1girl and 1boy", "multiple girls"})
_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PNG_META_CHUNKS = frozenset({b"tEXt", b"zTXt", b"iTXt", b"eXIf"})
_STEP_KEY_RE = re.compile(r"\b(Steps|Sampler|CFG scale|Seed|Size|Model|Clip skip):\s*([^,\n]+)")
_WD14_LOCK = threading.Lock()
_WD14_DIR = Path("/tmp/ai_studio_wd14")
_WD14_REPO = "SmilingWolf/wd-swinv2-tagger-v3"
_WD14_MODEL_URL = f"https://huggingface.co/{_WD14_REPO}/resolve/main/model.onnx"
_WD14_TAGS_URL = f"https://huggingface.co/{_WD14_REPO}/resolve/main/selected_tags.csv"


def _read_png_text_chunks(raw: bytes) -> dict:
    if not raw or not raw.startswith(_PNG_SIG):
        return {}
    out = {}
    pos = len(_PNG_SIG)
    n = len(raw)
    while pos + 12 <= n:
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        d0 = pos + 8
        d1 = d0 + length
        if d1 + 4 > n:
            break
        data = raw[d0:d1]
        pos = d1 + 4
        if ctype == b"tEXt":
            sep = data.find(b"\x00")
            if sep > 0:
                out[data[:sep].decode("latin-1", errors="replace")] = data[sep + 1 :].decode("utf-8", errors="replace")
        elif ctype == b"zTXt":
            sep = data.find(b"\x00")
            if sep > 0 and sep + 2 <= len(data):
                try:
                    out[data[:sep].decode("latin-1", errors="replace")] = zlib.decompress(data[sep + 2 :]).decode("utf-8", errors="replace")
                except Exception:
                    pass
        elif ctype == b"iTXt":
            sep = data.find(b"\x00")
            if sep > 0 and sep + 3 <= len(data):
                key = data[:sep].decode("latin-1", errors="replace")
                cflag = data[sep + 1]
                rest = data[sep + 3 :]
                z1 = rest.find(b"\x00")
                if z1 >= 0:
                    rest2 = rest[z1 + 1 :]
                    z2 = rest2.find(b"\x00")
                    if z2 >= 0:
                        traw = rest2[z2 + 1 :]
                        try:
                            if cflag == 1:
                                traw = zlib.decompress(traw)
                            out[key] = traw.decode("utf-8", errors="replace")
                        except Exception:
                            pass
        elif ctype == b"IEND":
            break
    return out


def _trace_comfy_text(graph: dict, ref, depth: int = 0) -> str:
    if depth > 6 or not isinstance(ref, list) or not ref:
        return ""
    node = graph.get(str(ref[0]))
    if not isinstance(node, dict):
        return ""
    inp = node.get("inputs") or {}
    for k in ("text", "text_g", "text_l", "prompt", "string"):
        v = inp.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, list):
            t = _trace_comfy_text(graph, v, depth + 1)
            if t:
                return t
    for k in ("conditioning", "conditioning_1", "positive", "negative"):
        if isinstance(inp.get(k), list):
            t = _trace_comfy_text(graph, inp[k], depth + 1)
            if t:
                return t
    return ""


def _extract_image_prompt_metadata(raw: bytes) -> dict:
    chunks = _read_png_text_chunks(raw)
    if not chunks:
        return {"found": False, "format": "", "positive": "", "negative": "", "params": {}}
    if "parameters" in chunks:
        txt = (chunks["parameters"] or "").strip()
        if txt:
            pos_p, neg_p, meta_p = txt, "", ""
            ni = txt.find("Negative prompt:")
            si = txt.find("\nSteps:")
            if si < 0 and txt.startswith("Steps:"):
                si = 0
            if ni >= 0:
                pos_p = txt[:ni].strip()
                if si > ni:
                    neg_p = txt[ni + 16 : si].strip()
                    meta_p = txt[si:].strip()
                else:
                    neg_p = txt[ni + 16 :].strip()
            elif si >= 0:
                pos_p = txt[:si].strip()
                meta_p = txt[si:].strip()
            params = {}
            for k, v in _STEP_KEY_RE.findall(meta_p):
                kl, vs = k.lower(), v.strip()
                if kl == "steps" and vs.isdigit():
                    params["steps"] = int(vs)
                elif kl == "cfg scale":
                    try:
                        params["cfg"] = float(vs)
                    except ValueError:
                        pass
                elif kl == "seed" and vs.lstrip("-").isdigit():
                    params["seed"] = int(vs)
                elif kl == "size" and "x" in vs.lower():
                    ps = vs.lower().split("x", 1)
                    if ps[0].strip().isdigit() and ps[1].strip().isdigit():
                        params["width"], params["height"] = int(ps[0].strip()), int(ps[1].strip())
            if pos_p or neg_p:
                return {"found": True, "format": "A1111 / Civitai", "positive": pos_p, "negative": neg_p, "params": params}
    if "prompt" in chunks:
        try:
            g = json.loads(chunks["prompt"])
        except Exception:
            g = None
        if isinstance(g, dict):
            pos_p, neg_p, params = "", "", {}
            for node in g.values():
                if not isinstance(node, dict):
                    continue
                ct = str(node.get("class_type") or "")
                inp = node.get("inputs") or {}
                if "KSampler" in ct:
                    if not pos_p and "positive" in inp:
                        pos_p = _trace_comfy_text(g, inp["positive"])
                    if not neg_p and "negative" in inp:
                        neg_p = _trace_comfy_text(g, inp["negative"])
                    if isinstance(inp.get("steps"), int):
                        params.setdefault("steps", inp["steps"])
                    if isinstance(inp.get("cfg"), (int, float)):
                        params.setdefault("cfg", float(inp["cfg"]))
                    if isinstance(inp.get("seed"), int):
                        params.setdefault("seed", inp["seed"])
                elif ct == "EmptyLatentImage":
                    if isinstance(inp.get("width"), int):
                        params.setdefault("width", inp["width"])
                    if isinstance(inp.get("height"), int):
                        params.setdefault("height", inp["height"])
            if not pos_p:
                txts = [
                    str((n.get("inputs") or {}).get("text") or "").strip()
                    for n in g.values()
                    if isinstance(n, dict) and ("CLIPTextEncode" in str(n.get("class_type") or ""))
                ]
                txts = [t for t in txts if t]
                if txts:
                    pos_p = txts[0]
                    neg_p = txts[1] if len(txts) > 1 else ""
            if pos_p or neg_p:
                return {"found": True, "format": "ComfyUI", "positive": pos_p, "negative": neg_p, "params": params}
    if "Comment" in chunks or "Description" in chunks:
        pos_p = str(chunks.get("Description") or "").strip()
        neg_p, params = "", {}
        if "Comment" in chunks:
            try:
                co = json.loads(chunks["Comment"])
                if isinstance(co, dict):
                    pos_p = str(co.get("prompt") or pos_p).strip()
                    neg_p = str(co.get("uc") or "").strip()
            except Exception:
                pass
        if pos_p or neg_p:
            return {"found": True, "format": "NovelAI", "positive": pos_p, "negative": neg_p, "params": params}
    return {"found": False, "format": "", "positive": "", "negative": "", "params": {}}


def _decode_image_b64(data_str: str) -> bytes:
    s = (data_str or "").strip()
    if "," in s and s.lower().startswith("data:"):
        s = s.split(",", 1)[1]
    raw = base64.b64decode(s)
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError("Uploaded image exceeds 20 MB limit")
    return raw


def _parse_prompt_text_to_capsules(raw: str) -> list:
    en_map = _get_tag_db()["en_map"]
    caps = []
    for seg in (raw or "").replace("\n", ",").replace("，", ",").split(","):
        tok = seg.strip()
        if not tok:
            continue
        w = 1.0
        m = _WEIGHT_WRAP_RE.match(tok)
        if m:
            tok = m.group(1).strip()
            w = float(m.group(2))
        norm = tok.lower() if tok.lower().startswith("score_") else tok.replace("_", " ").strip()
        hit = en_map.get(norm.lower())
        caps.append({
            "en": hit["en"] if hit else norm,
            "zh": hit.get("zh", "") if hit else "",
            "weight": round(w, 2),
            "category": hit.get("cat", "general") if hit else "general",
            "enabled": True,
        })
    return caps


def _split_pos_neg_paste(raw: str) -> tuple[str, str]:
    txt = (raw or "").strip()
    if not txt:
        return "", ""
    m = re.search(r"(?im)^\s*(?:negative\s*prompt|negative|负面提示词|负面)\s*[:：]\s*", txt)
    if m:
        pos_part = txt[: m.start()].strip()
        neg_part = txt[m.end() :].strip()
    else:
        pos_part, neg_part = txt, ""
    pos_part = re.sub(r"(?im)^\s*(?:positive\s*prompt|positive|正向提示词|正向)\s*[:：]\s*", "", pos_part).strip()
    # Strip trailing Steps: metadata line if user pasted whole Civitai block
    neg_part = re.split(r"(?im)^\s*steps\s*:", neg_part, maxsplit=1)[0].strip()
    return pos_part, neg_part


def _ensure_wd14_assets() -> tuple[Path, Path]:
    _WD14_DIR.mkdir(parents=True, exist_ok=True)
    model_p = _WD14_DIR / "model.onnx"
    tags_p = _WD14_DIR / "selected_tags.csv"
    for url, dst in ((_WD14_TAGS_URL, tags_p), (_WD14_MODEL_URL, model_p)):
        if dst.is_file() and dst.stat().st_size > 1000:
            continue
        tmp = dst.with_suffix(dst.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "AI-Studio-WD14/2.8"})
        with urllib.request.urlopen(req, timeout=180) as r, open(tmp, "wb") as fh:
            while True:
                blk = r.read(1 << 20)
                if not blk:
                    break
                fh.write(blk)
        os.replace(tmp, dst)
    return model_p, tags_p


def _run_wd14_tagger_sync(raw: bytes, general_threshold: float = 0.35, character_threshold: float = 0.85) -> dict:
    """On-demand WD14 v3 image tagger on CPU ONNX (0 bytes GPU VRAM, unloaded immediately after run)."""
    t0 = time.time()
    with _WD14_LOCK:
        try:
            import onnxruntime as ort
        except ImportError:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "-q", "onnxruntime"],
                check=True,
                timeout=180,
            )
            import onnxruntime as ort
        import numpy as np
        from PIL import Image

        model_p, tags_p = _ensure_wd14_assets()
        rows = []
        with open(tags_p, "r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                rows.append((str(row["name"]), int(row["category"])))

        # Official SmilingWolf WD14 v3 preprocessing: white-padded square -> 448x448 -> RGB->BGR float32
        im = Image.open(io.BytesIO(raw))
        if im.mode in ("RGBA", "LA") or ("transparency" in im.info):
            rgba = im.convert("RGBA")
            canvas = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            canvas.alpha_composite(rgba)
            im = canvas.convert("RGB")
        else:
            im = im.convert("RGB")

        w, h = im.size
        side = max(w, h)
        sq = Image.new("RGB", (side, side), (255, 255, 255))
        sq.paste(im, ((side - w) // 2, (side - h) // 2))
        if side != 448:
            sq = sq.resize((448, 448), Image.Resampling.BICUBIC)
        arr = np.asarray(sq, dtype=np.float32)[:, :, ::-1]  # RGB -> BGR
        inp = np.expand_dims(arr, axis=0)

        sess = ort.InferenceSession(str(model_p), providers=["CPUExecutionProvider"])
        try:
            inp_name = sess.get_inputs()[0].name
            out_name = sess.get_outputs()[0].name
            probs = sess.run([out_name], {inp_name: inp})[0][0]
        finally:
            del sess
            gc.collect()

    en_map = _get_tag_db()["en_map"]
    ratings = {}
    char_tags = []
    gen_tags = []
    for idx, (raw_name, cat) in enumerate(rows):
        if idx >= len(probs):
            break
        score = float(probs[idx])
        if cat == 9:
            ratings[raw_name] = round(score, 4)
            continue
        clean = raw_name.replace("_", " ") if len(raw_name) > 3 else raw_name
        hit = en_map.get(clean.lower()) or en_map.get(raw_name.lower())
        item = {
            "en": hit["en"] if hit else clean,
            "zh": hit.get("zh", "") if hit else "",
            "score": round(score, 3),
            "category": "character" if cat == 4 else (hit.get("cat", "general") if hit else "general"),
        }
        if cat == 4 and score >= character_threshold:
            char_tags.append(item)
        elif cat == 0 and score >= general_threshold:
            gen_tags.append(item)

    char_tags.sort(key=lambda x: -x["score"])
    gen_tags.sort(key=lambda x: -x["score"])
    top_rating = max(ratings.items(), key=lambda kv: kv[1])[0] if ratings else "general"
    rating_map = {"general": "safe", "sensitive": "sensitive", "questionable": "nsfw", "explicit": "explicit"}
    return {
        "ok": True,
        "model": _WD14_REPO,
        "vram_used_mb": 0,
        "elapsed_s": round(time.time() - t0, 2),
        "rating_raw": top_rating,
        "suggested_rating": rating_map.get(top_rating, "auto"),
        "ratings": ratings,
        "character_tags": char_tags[:12],
        "general_tags": gen_tags[:60],
    }


def _safe_under(base_dir: Path, untrusted: str):
    raw = (untrusted or "").strip()
    if not raw or "\x00" in raw or raw.startswith(("/", "\\")):
        return None
    base = base_dir.resolve()
    cand = (base / raw).resolve()
    if not cand.is_relative_to(base) or cand == base:
        return None
    return cand


def strip_png_metadata_bytes(png_bytes: bytes) -> bytes:
    if not png_bytes or not png_bytes.startswith(_PNG_SIG):
        return png_bytes
    out = bytearray(_PNG_SIG)
    pos = len(_PNG_SIG)
    n = len(png_bytes)
    while pos + 8 <= n:
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        ctype = png_bytes[pos + 4 : pos + 8]
        cend = pos + 12 + length
        if cend > n:
            return png_bytes
        if ctype not in _PNG_META_CHUNKS:
            out.extend(png_bytes[pos:cend])
        pos = cend
        if ctype == b"IEND":
            break
    return bytes(out)


def _list_arch_loras(arch_dir: str = _LORA_ARCH_DIR) -> list[str]:
    if folder_paths is None:
        return []
    try:
        all_loras = folder_paths.get_filename_list("loras") or []
    except Exception:
        return []
    prefix = arch_dir.strip("/\\").lower() + "/"
    return sorted(
        str(i).replace("\\", "/")
        for i in all_loras
        if str(i).replace("\\", "/").lower().startswith(prefix) and str(i).lower().endswith(".safetensors")
    )


class AIStudioOptionalLora:
    """Zero-dependency optional LoRA loader strictly scoped to the active model architecture."""

    @classmethod
    def INPUT_TYPES(cls):
        choices = [NONE_LORA_LABEL] + _list_arch_loras(_LORA_ARCH_DIR)
        return {
            "required": {
                "model": ("MODEL",),
                "lora_name": (choices, {"default": NONE_LORA_LABEL}),
                "strength_model": ("FLOAT", {"default": 0.8, "min": -2.0, "max": 2.0, "step": 0.05}),
            }
        }

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "apply"
    CATEGORY = "AI Studio"

    def apply(self, model, lora_name: str, strength_model: float):
        if (
            not lora_name
            or lora_name == NONE_LORA_LABEL
            or abs(float(strength_model)) < 1e-4
            or folder_paths is None
            or comfy is None
        ):
            return (model,)
        lora_path = folder_paths.get_full_path("loras", lora_name)
        if not lora_path:
            return (model,)
        lora = comfy.utils.load_torch_file(lora_path, safe_load=True)
        model_lora, _ = comfy.sd.load_lora_for_models(model, None, lora, float(strength_model), 0.0)
        return (model_lora,)


def _load_catalog_bundle() -> dict:
    if CATALOG_JSON_FILE.is_file():
        try:
            return json.loads(CATALOG_JSON_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"catalog": {"aspect_presets": [], "style_cards": [], "character_cards": [], "conflict_rules": []}, "models": []}


def _get_tag_db() -> dict:
    global _TAG_CACHE
    if _TAG_CACHE is not None:
        return _TAG_CACHE
    tags, chars, stats = [], [], {}
    if TAGS_GZ_FILE.is_file():
        try:
            with gzip.open(TAGS_GZ_FILE, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
            tags = data.get("tags") or []
            chars = data.get("characters") or []
            stats = data.get("stats") or {}
        except Exception:
            pass
    en_map = {}
    rows = []
    for t in tags:
        en_l = str(t.get("en") or "").strip().lower()
        zh_l = str(t.get("zh") or "").strip().lower()
        al_l = " ".join(str(a).lower() for a in (t.get("aliases") or []))
        if en_l and en_l not in en_map:
            en_map[en_l] = t
        rows.append((en_l, zh_l, al_l, t))
    _TAG_CACHE = {"tags": tags, "characters": chars, "stats": stats, "en_map": en_map, "rows": rows}
    return _TAG_CACHE


def _search_tags(q="", cat="", include_nsfw=True, nsfw_only=False, zh_only=False, limit=80):
    db = _get_tag_db()
    ql = (q or "").strip().lower()
    cf = (cat or "").strip()
    exact, prefix, contains = [], [], []
    for en_l, zh_l, al_l, t in db["rows"]:
        is_n = bool(t.get("nsfw"))
        if not include_nsfw and is_n:
            continue
        if nsfw_only and not is_n:
            continue
        if zh_only and not zh_l:
            continue
        if cf and t.get("cat") != cf:
            continue
        if not ql:
            contains.append(t)
            if len(contains) >= limit:
                break
            continue
        if ql == en_l or ql == zh_l:
            exact.append(t)
        elif en_l.startswith(ql) or zh_l.startswith(ql):
            prefix.append(t)
        elif ql in zh_l or ql in en_l or ql in al_l:
            contains.append(t)
        if len(exact) + len(prefix) + len(contains) >= limit * 3:
            break
    if not ql and not cf and not zh_only:
        contains.sort(key=lambda t: (0 if t.get("zh") else 1, -int(t.get("count") or 0)))
    return (exact + prefix + contains)[:limit]


def _tag_categories(include_nsfw=True):
    db = _get_tag_db()
    counts = {}
    for t in db["tags"]:
        if not include_nsfw and t.get("nsfw"):
            continue
        c = str(t.get("cat") or "通用")
        counts[c] = counts.get(c, 0) + 1
    prio = ["分级尺度", "身体与尺度", "画质与构图", "外形", "动作", "服装", "场景", "道具", "角色", "画师风格", "通用英文", "自定义"]
    idx = {n: i for i, n in enumerate(prio)}
    ordered = sorted(counts.items(), key=lambda kv: (idx.get(kv[0], 99), -kv[1]))
    return [{"id": k, "label": k, "count": v} for k, v in ordered]


def _expand_dynamic(text: str, rng: random.Random):
    log = []
    cur = text or ""
    for _ in range(8):
        m = _DYNAMIC_BRACES_RE.search(cur)
        if not m:
            break
        opts = [o.strip() for o in m.group(1).split("|") if o.strip()]
        chosen = rng.choice(opts) if opts else ""
        log.append({"expr": m.group(0), "chosen": chosen})
        cur = cur[: m.start()] + chosen + cur[m.end() :]
    return cur, log


def _norm_token(tok: str, is_illustrious: bool = False) -> str:
    cleaned = " ".join((tok or "").strip().split())
    if not cleaned:
        return ""
    if is_illustrious and _ANIMA_SCORE_RE.match(cleaned):
        return ""
    out = []
    for part in cleaned.split(" "):
        if is_illustrious:
            if _ANIMA_SCORE_RE.match(part):
                continue
            if part.startswith("@") and len(part) > 1:
                part = part[1:]
            if "_" in part and not part.startswith("http"):
                out.append(part.replace("_", " "))
            else:
                out.append(part)
        else:
            if _KEEP_UNDERSCORE_RE.match(part):
                out.append(part.lower() if part.lower().startswith("score_") else part)
            elif "_" in part and not part.startswith("http"):
                out.append(part.replace("_", " "))
            else:
                out.append(part)
    return " ".join(" ".join(out).split())


def _compile_ir_payload(data: dict, conflict_rules: list) -> dict:
    fam = str(data.get("model_family") or "anima").strip().lower()
    is_ill = fam == "illustrious-xl"
    is_moss = fam == "moss-image"
    is_krea2 = fam == "krea-2"
    is_qwen21 = fam == "qwen-image-2.1"
    is_h3 = fam == "minimax-h3-video"
    is_nl = is_moss or is_krea2 or is_qwen21 or is_h3
    if is_ill:
        preset = str(data.get("preset") or "wai_v17").strip().lower()
        if preset not in ILLUSTRIOUS_PRESETS:
            preset = "wai_v17"
        pcfg = ILLUSTRIOUS_PRESETS[preset]
    elif is_moss:
        preset = str(data.get("preset") or "deband_quality").strip().lower()
        if preset not in MOSS_PRESETS:
            preset = "deband_quality"
        pcfg = MOSS_PRESETS[preset]
    elif is_krea2:
        preset = str(data.get("preset") or "turbo_int8").strip().lower()
        if preset not in KREA2_PRESETS:
            preset = "turbo_int8"
        pcfg = KREA2_PRESETS[preset]
    elif is_qwen21:
        preset = str(data.get("preset") or "omni_turbo_8step").strip().lower()
        if preset not in QWEN21_PRESETS:
            preset = "omni_turbo_8step"
        pcfg = QWEN21_PRESETS[preset]
    elif is_h3:
        preset = str(data.get("preset") or "triprism_8step").strip().lower()
        if preset not in MINIMAX_H3_PRESETS:
            preset = "triprism_8step"
        pcfg = MINIMAX_H3_PRESETS[preset]
    else:
        preset = str(data.get("preset") or "aesthetic").strip().lower()
        if preset not in ANIMA_PRESETS:
            preset = "aesthetic"
        pcfg = ANIMA_PRESETS[preset]

    seed_in = int(data.get("seed", -1))
    resolved_seed = seed_in if seed_in >= 0 else random.randint(1, 2**50)
    rng = random.Random(resolved_seed)

    cfg_raw = data.get("cfg")
    cfg = max(0.5, min(20.0, float(cfg_raw))) if cfg_raw not in (None, "") else pcfg["cfg"]
    warnings, negative_ignored = _compile_warnings(
        fam, cfg, data.get("references"), data.get("regions"), data.get("video")
    )
    rewrites, expansions, expanded_caps = [], [], []
    for cap in data.get("positive_capsules") or []:
        if isinstance(cap, dict) and cap.get("enabled", True):
            txt, log = _expand_dynamic(str(cap.get("en") or "").strip(), rng)
            expansions.extend(log)
            expanded_caps.append((txt, cap))
    free, log = _expand_dynamic(str(data.get("positive_freeform") or ""), rng)
    expansions.extend(log)
    clothing, rating_applied, rating_pos, rating_neg, cleaned_free, expanded_caps = _resolve_intent(
        data.get("clothing_state"), data.get("anti_clothing"), str(data.get("rating") or "auto").strip().lower(),
        free, expanded_caps, rewrites,
    )

    q_b, s_b, c_b, d_b, clothing_conflicts = [], [], [], [], []
    for txt, cap in expanded_caps:
        base = _norm_token(txt, is_illustrious=(is_ill or is_nl))
        if not base:
            continue
        w = round(float(cap.get("weight", 1.0)), 2)
        fmt = base if abs(w - 1.0) < 0.01 else f"({base}:{w:.2f})"
        bare = fmt.strip("()").split(":")[0].strip().lower()
        cat = str(cap.get("category") or "")
        if _conflicting_outfit(fmt, clothing):
            clothing_conflicts.append(fmt)
            rewrites.append({"from": fmt, "to": "(已自动跳过)", "reason": f"与穿着状态 {clothing} 冲突"})
            continue
        if bare in ("explicit", "nsfw", "sensitive", "safe"):
            rating_pos.append(fmt)
        elif bare in _QUALITY_TOKENS or cat in ("quality", "画质与构图", "画质元标签"):
            q_b.append(fmt)
        elif bare in _SUBJECT_TOKENS or cat == "subject":
            s_b.append(fmt)
        elif cat in ("character", "角色", "角色英文", "外形"):
            c_b.append(fmt)
        else:
            d_b.append(fmt)

    if cleaned_free.strip():
        txt = cleaned_free
        if is_nl:
            clean_sent = " ".join(txt.strip().split())
            if clean_sent:
                d_b.append(clean_sent)
        else:
            for seg in txt.replace("\n", ",").replace("，", ",").split(","):
                n = _norm_token(seg, is_illustrious=is_ill)
                if n:
                    d_b.append(n)

    if is_h3 and isinstance(data.get("video"), dict):
        vraw = data.get("video") or {}
        cam_note = str(vraw.get("camera_motion") or "").strip()
        audio_note = str(vraw.get("audio_prompt") or "").strip()
        joined_low = " ".join(d_b).lower()
        if cam_note and cam_note.lower() not in joined_low:
            d_b.append(cam_note)
        if audio_note and audio_note.lower() not in " ".join(d_b).lower():
            d_b.append(audio_note)

    if is_ill and not q_b:
        q_b = ["masterpiece", "best quality", "amazing quality", "very aesthetic", "absurdres"]

    def _dedup(seq):
        seen, res = set(), []
        for s in seq:
            k = s.lower()
            if k and k not in seen:
                seen.add(k)
                res.append(s)
        return res

    positive_str = ", ".join(_dedup(rating_pos + q_b + s_b + c_b + d_b))

    neg_parts = list(rating_neg)
    for cap in data.get("negative_capsules") or []:
        if not isinstance(cap, dict) or not cap.get("enabled", True):
            continue
        txt, elog = _expand_dynamic(str(cap.get("en") or ""), rng)
        expansions.extend(elog)
        base = _norm_token(txt, is_illustrious=(is_ill or is_nl))
        if not base:
            continue
        w = round(float(cap.get("weight", 1.0)), 2)
        neg_parts.append(base if abs(w - 1.0) < 0.01 else f"({base}:{w:.2f})")

    free_neg = str(data.get("negative_freeform") or "").strip()
    if free_neg:
        txt, elog = _expand_dynamic(free_neg, rng)
        expansions.extend(elog)
        for seg in txt.replace("\n", ",").replace("，", ",").split(","):
            n = _norm_token(seg, is_illustrious=(is_ill or is_nl))
            if n:
                neg_parts.append(n)

    if not (data.get("negative_capsules") or []) and not free_neg:
        if is_ill:
            dneg = ILLUSTRIOUS_DEFAULT_NEGATIVE
        elif is_moss:
            dneg = MOSS_DEFAULT_NEGATIVE
        elif is_krea2:
            dneg = KREA2_DEFAULT_NEGATIVE
        elif is_qwen21:
            dneg = QWEN21_DEFAULT_NEGATIVE
        elif is_h3:
            dneg = MINIMAX_H3_DEFAULT_NEGATIVE
        else:
            dneg = DEFAULT_NEGATIVE
        neg_parts.extend(s.strip() for s in dneg.split(",") if s.strip())
    neg_parts = _dedup(neg_parts)

    pos_low = positive_str.lower()
    prune_map = {}
    for rule in conflict_rules or []:
        triggers = [t.lower() for t in (rule.get("positive_triggers") or [])]
        hit = next((t for t in triggers if t and t in pos_low), None)
        if not hit:
            continue
        reason = str(rule.get("reason") or f"与正向词 '{hit}' 冲突")
        for nkw in rule.get("prune_negatives") or []:
            prune_map[nkw.lower()] = reason

    kept_neg, removed_neg = [], []
    for tok in neg_parts:
        bare = tok.strip().strip("()").split(":")[0].strip().lower()
        reason = next((r for kw, r in prune_map.items() if bare == kw or kw in bare), None)
        if reason:
            removed_neg.append({"token": tok, "reason": reason})
        else:
            kept_neg.append(tok)

    active_loras = []
    seen_loras = set()
    for item in data.get("loras") or []:
        if not isinstance(item, dict) or not item.get("enabled", True):
            continue
        name = str(item.get("name") or "").strip()
        if not name or name.startswith("("):
            continue
        arch = str(item.get("arch") or "anima")
        if arch and arch != fam:
            warnings.append(f"已隔离跨架构 LoRA '{name}'（属于 {arch}，禁止混入 {fam}）。")
            continue
        k = name.lower()
        if k in seen_loras:
            continue
        seen_loras.add(k)
        active_loras.append({
            "name": name,
            "strength": round(max(-2.0, min(2.0, float(item.get("strength", 0.8)))), 2),
        })
        if len(active_loras) >= 8:
            break

    active_lora = active_loras[0]["name"] if active_loras else None
    active_lora_strength = active_loras[0]["strength"] if active_loras else 0.8
    hires_fix = bool(data.get("hires_fix", False))
    hires_scale = round(max(1.2, min(1.75, float(data.get("hires_scale", 1.5)))), 2)
    hires_denoise = round(max(0.25, min(0.65, float(data.get("hires_denoise", 0.45)))), 2)

    active_references = []
    if is_qwen21 or is_h3:
        max_refs = MINIMAX_H3_MAX_REFS if is_h3 else QWEN21_MAX_REFS
        seen_refs = set()
        for ref in data.get("references") or []:
            if not isinstance(ref, dict):
                continue
            fn = str(ref.get("filename") or ref.get("name") or "").strip().replace("\\", "/").lstrip("/")
            if not fn or ".." in fn.split("/"):
                continue
            if fn in seen_refs:
                continue
            if len(active_references) >= max_refs:
                warnings.append(f"{fam} 最多支持 {max_refs} 张参考图，超出部分已忽略。")
                break
            seen_refs.add(fn)
            active_references.append({
                "filename": fn,
                "label": str(ref.get("label") or (f"<Picture {len(active_references) + 1}>" if is_h3 else f"图{len(active_references) + 1}")),
                "width": int(ref.get("width") or 0),
                "height": int(ref.get("height") or 0),
            })

    def _clean_safe_rel(raw_path):
        clean = str(raw_path or "").strip().replace("\\", "/").lstrip("/")
        if not clean or ".." in clean.split("/"):
            return ""
        return clean

    safe_init_image = _clean_safe_rel(data.get("init_image"))
    safe_mask_image = _clean_safe_rel(data.get("mask_image")) if safe_init_image else ""
    safe_img2img_denoise = round(max(0.10, min(0.98, float(data.get("img2img_denoise", 0.32)))), 2)

    out_w = max(256, min(2048, int(data.get("width", 1024))))
    out_h = max(256, min(2048, int(data.get("height", 1024))))
    video_config = {}
    if is_h3:
        vraw = data.get("video") if isinstance(data.get("video"), dict) else {}
        vmode = str(vraw.get("mode") or "").strip().lower()
        if vmode not in ("t2v", "i2v", "fl2v", "r2v"):
            if len(active_references) >= 2:
                vmode = "r2v"
            elif safe_init_image or active_references:
                vmode = "i2v"
            else:
                vmode = "t2v"
        dur = max(1.5, min(15.0, float(vraw.get("duration_s", pcfg.get("default_duration_s", 5.0)))))
        raw_f = max(5, min(362, round(dur * MINIMAX_H3_FPS)))
        while raw_f % 17 != 5:
            raw_f += 1
        frames = min(362, raw_f)
        vw = max(320, min(1344, out_w))
        vh = max(320, min(1344, out_h))
        if vw * vh > MINIMAX_H3_MAX_PIXELS:
            sc = math.sqrt(MINIMAX_H3_MAX_PIXELS / float(vw * vh))
            vw, vh = int(vw * sc), int(vh * sc)
        out_w = max(320, (vw // 32) * 32)
        out_h = max(320, (vh // 32) * 32)
        first_fn = _clean_safe_rel(vraw.get("first_frame")) or safe_init_image or (
            active_references[0]["filename"] if active_references else ""
        )
        last_fn = _clean_safe_rel(vraw.get("last_frame")) or (
            active_references[1]["filename"] if (vmode == "fl2v" and len(active_references) >= 2) else ""
        )
        video_config = {
            "mode": vmode,
            "duration_s": round(dur, 1),
            "frames": frames,
            "fps": MINIMAX_H3_FPS,
            "enable_audio": bool(vraw.get("enable_audio", True)),
            "ref_image_size": str(vraw.get("ref_image_size") or "match"),
            "first_frame": first_fn if vmode in ("i2v", "fl2v") else "",
            "last_frame": last_fn if vmode == "fl2v" else "",
            "camera_motion": str(vraw.get("camera_motion") or "").strip(),
            "audio_prompt": str(vraw.get("audio_prompt") or "").strip(),
        }

    steps_raw = data.get("steps")
    return {
        "model_family": fam,
        "preset": preset,
        "rating_applied": rating_applied,
        "positive": positive_str,
        "negative": ", ".join(kept_neg),
        "resolved_seed": resolved_seed,
        "steps": max(1, min(100, int(steps_raw))) if steps_raw not in (None, "") else pcfg["steps"],
        "cfg": cfg,
        "width": out_w,
        "height": out_h,
        "batch_size": 1 if is_h3 else max(1, min(8, int(data.get("batch_size", 1)))),
        "active_lora": active_lora,
        "active_lora_strength": active_lora_strength,
        "active_loras": active_loras,
        "hires_fix": False if is_h3 else hires_fix,
        "hires_scale": hires_scale,
        "hires_denoise": hires_denoise,
        "init_image": safe_init_image,
        "mask_image": safe_mask_image,
        "img2img_denoise": safe_img2img_denoise,
        "active_references": active_references,
        "video_config": video_config,
        "removed_negatives": removed_neg,
        "rewrites": rewrites,
        "clothing_conflicts": clothing_conflicts,
        "dynamic_expansions": expansions,
        "warnings": warnings,
        "negative_ignored": negative_ignored,
        "clothing_state_applied": clothing,
    }


def _drive_req_json(method: str, url: str, body: bytes | None = None, content_type: str | None = None) -> dict:
    headers = {"Authorization": f"Bearer {_DRIVE_TOKEN}"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _drive_ensure_folder(name: str, parent_id: str) -> str:
    safe_name = name.replace("'", "\\'")
    q = f"name = '{safe_name}' and '{parent_id}' in parents and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    url = "https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode({"q": q, "fields": "files(id,name)", "pageSize": 5})
    res = _drive_req_json("GET", url)
    files = res.get("files") or []
    if files:
        return files[0]["id"]
    meta = json.dumps({"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent_id]}).encode("utf-8")
    return _drive_req_json("POST", "https://www.googleapis.com/drive/v3/files?fields=id,name", body=meta, content_type="application/json; charset=UTF-8")["id"]


def _drive_upload_multipart(parent_id: str, filename: str, raw: bytes, mime: str) -> dict:
    boundary = f"aistudio_{int(time.time() * 1000)}"
    meta = json.dumps({"name": filename, "parents": [parent_id]}).encode("utf-8")
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode("utf-8")
        + meta
        + f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode("utf-8")
        + raw
        + f"\r\n--{boundary}--\r\n".encode("utf-8")
    )
    url = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,name,size,owners(emailAddress),sha256Checksum"
    return _drive_req_json("POST", url, body=body, content_type=f"multipart/related; boundary={boundary}")


def _drive_upsert_small_file(parent_id: str, filename: str, raw: bytes, mime: str) -> dict:
    safe_name = filename.replace("'", "\\'")
    q = f"name = '{safe_name}' and '{parent_id}' in parents and trashed = false"
    url = "https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode({"q": q, "fields": "files(id,name)", "pageSize": 10})
    try:
        old = _drive_req_json("GET", url).get("files") or []
        for item in old:
            try:
                req = urllib.request.Request(
                    f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(item['id'], safe='')}",
                    headers={"Authorization": f"Bearer {_DRIVE_TOKEN}"},
                    method="DELETE",
                )
                urllib.request.urlopen(req, timeout=20).read()
            except Exception:
                pass
    except Exception:
        pass
    return _drive_upload_multipart(parent_id, filename, raw, mime)


def _guess_media_mime(path: Path) -> str:
    suf = path.suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
        ".gif": "image/gif",
    }.get(suf, "application/octet-stream")


def _drive_upload_resumable(parent_id: str, filename: str, raw: bytes, mime: str) -> dict:
    total = len(raw)
    meta = json.dumps({"name": filename, "parents": [parent_id], "mimeType": mime}).encode("utf-8")
    init_req = urllib.request.Request(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,name,size,owners(emailAddress),sha256Checksum",
        data=meta,
        headers={
            "Authorization": f"Bearer {_DRIVE_TOKEN}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": mime,
            "X-Upload-Content-Length": str(total),
        },
        method="POST",
    )
    with urllib.request.urlopen(init_req, timeout=60) as resp:
        upload_url = resp.headers.get("Location") or resp.headers.get("location")
    if not upload_url:
        raise RuntimeError("Drive resumable upload init missing Location")
    chunk_sz = 16 * 1024 * 1024
    offset = 0
    final_meta = {}
    while offset < total:
        chunk = raw[offset : offset + chunk_sz]
        end = offset + len(chunk) - 1
        req = urllib.request.Request(
            upload_url,
            data=chunk,
            headers={
                "Authorization": f"Bearer {_DRIVE_TOKEN}",
                "Content-Length": str(len(chunk)),
                "Content-Range": f"bytes {offset}-{end}/{total}",
            },
            method="PUT",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                if r.status in (200, 201):
                    final_meta = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            if err.code != 308:
                raise
        offset += len(chunk)
    return final_meta


def _archive_file_to_drive(local_path: Path, filename: str, metadata: dict, profile_id: str = "anima") -> dict:
    global _ARCHIVE_INFLIGHT
    if not _DRIVE_TOKEN or not _DRIVE_OUTPUTS_FOLDER_ID:
        return {"ok": False, "reason": "drive_token_unavailable"}
    with _ARCHIVE_LOCK:
        _ARCHIVE_INFLIGHT += 1
    try:
        raw = local_path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        mime = _guess_media_mime(local_path)
        ym = time.strftime("%Y-%m")
        job_id = f"studio_{int(time.time())}_{random.randint(100, 999)}"
        p_id = _drive_ensure_folder(profile_id or "anima", _DRIVE_OUTPUTS_FOLDER_ID)
        ym_id = _drive_ensure_folder(ym, p_id)
        job_id_folder = _drive_ensure_folder(job_id, ym_id)
        if len(raw) > 8 * 1024 * 1024:
            img_meta = _drive_upload_resumable(job_id_folder, filename, raw, mime)
        else:
            img_meta = _drive_upload_multipart(job_id_folder, filename, raw, mime)
        job_payload = {
            **(metadata or {}),
            "job_id": job_id,
            "profile_id": profile_id or "anima",
            "output_filename": filename,
            "output_mime": mime,
            "output_file_id": img_meta.get("id", ""),
            "output_sha256": sha,
            "output_size_bytes": len(raw),
            "archived_at": int(time.time()),
        }
        _drive_upload_multipart(job_id_folder, "job.json", json.dumps(job_payload, indent=2, ensure_ascii=False).encode("utf-8"), "application/json")
        return {
            "ok": True,
            "file_id": img_meta.get("id", ""),
            "sha256_match": str(img_meta.get("sha256Checksum") or "").lower() == sha,
            "owners": [o.get("emailAddress") for o in (img_meta.get("owners") or [])],
        }
    except Exception as exc:
        return {"ok": False, "reason": str(exc)[:200]}
    finally:
        with _ARCHIVE_LOCK:
            _ARCHIVE_INFLIGHT = max(0, _ARCHIVE_INFLIGHT - 1)


def _local_comfy_json(path: str, payload: dict | None = None, timeout: int = 30) -> dict:
    url = f"http://127.0.0.1:8188{path}"
    hdrs = {}
    if _ACCESS_TOKEN:
        hdrs["X-AIStudio-Token"] = _ACCESS_TOKEN
    if payload is None:
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=hdrs,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8").strip()
        return json.loads(raw) if raw else {}


def _safe_hires_scale(w: int, h: int, req: float) -> float:
    scale = max(1.2, min(1.75, float(req)))
    ms = max(int(w), int(h))
    if ms * scale > 1920:
        scale = max(1.1, round(1920.0 / float(ms), 2))
    return round(scale, 2)


def _extract_lora_list(comp: dict) -> list:
    items = comp.get("active_loras") or []
    if items:
        return [i for i in items if isinstance(i, dict) and i.get("name")][:8]
    if comp.get("active_lora"):
        return [{"name": comp["active_lora"], "strength": float(comp.get("active_lora_strength", 0.8))}]
    return []


def _attach_pixel_img2img_and_mask(graph: dict, comp: dict, vae_ref: list, width: int, height: int) -> None:
    """Wire optional pixel-space img2img (Workflow B/F) and native mask inpainting (Workflow D) onto KSampler #7."""
    init_img = str(comp.get("init_image") or "").strip().replace("\\", "/").lstrip("/")
    if not init_img or ".." in init_img.split("/"):
        return
    dn = round(max(0.10, min(0.98, float(comp.get("img2img_denoise", 0.32)))), 2)
    graph["30"] = {"class_type": "LoadImage", "inputs": {"image": init_img}}
    graph["31"] = {
        "class_type": "ImageScale",
        "inputs": {
            "image": ["30", 0],
            "upscale_method": "lanczos",
            "width": int(width),
            "height": int(height),
            "crop": "disabled",
        },
    }
    graph["32"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["31", 0], "vae": vae_ref}}
    latent_ref = ["32", 0]

    mask_img = str(comp.get("mask_image") or "").strip().replace("\\", "/").lstrip("/")
    if mask_img and ".." not in mask_img.split("/"):
        graph["33"] = {"class_type": "LoadImage", "inputs": {"image": mask_img}}
        graph["34"] = {
            "class_type": "ImageScale",
            "inputs": {
                "image": ["33", 0],
                "upscale_method": "bilinear",
                "width": int(width),
                "height": int(height),
                "crop": "disabled",
            },
        }
        graph["35"] = {"class_type": "ImageToMask", "inputs": {"image": ["34", 0], "channel": "red"}}
        graph["36"] = {"class_type": "GrowMask", "inputs": {"mask": ["35", 0], "expand": 8, "tapered_corners": True}}
        graph["37"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["32", 0], "mask": ["36", 0]}}
        latent_ref = ["37", 0]

    graph["7"]["inputs"]["latent_image"] = latent_ref
    graph["7"]["inputs"]["denoise"] = dn


def _build_anima_graph(comp: dict) -> dict:
    pcfg = ANIMA_PRESETS[comp["preset"]]
    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": pcfg["unet_name"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_06b_base.safetensors", "type": "stable_diffusion", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["positive"]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["negative"]}},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": comp["width"], "height": comp["height"], "batch_size": comp["batch_size"]}},
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
                "seed": comp["resolved_seed"],
                "steps": comp["steps"],
                "cfg": comp["cfg"],
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": f"AIStudio_Anima_{comp['preset']}"}},
    }
    model_ref = ["1", 0]
    for idx, item in enumerate(_extract_lora_list(comp)):
        nid = str(10 + idx) if idx < 3 else str(100 + idx)
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": item["name"],
                "strength_model": float(item.get("strength", 0.8)),
            },
        }
        model_ref = [nid, 0]
    graph["7"]["inputs"]["model"] = model_ref
    _attach_pixel_img2img_and_mask(graph, comp, ["3", 0], comp["width"], comp["height"])

    if comp.get("hires_fix"):
        sc = _safe_hires_scale(comp["width"], comp["height"], comp.get("hires_scale", 1.5))
        dn = round(max(0.25, min(0.65, float(comp.get("hires_denoise", 0.45)))), 2)
        h_steps = 8 if comp["preset"] == "turbo" else max(12, min(18, round(comp["steps"] * 0.55)))
        graph["20"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["8", 0], "upscale_method": "lanczos", "scale_by": sc}}
        graph["21"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": ["3", 0]}}
        graph["22"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["21", 0],
                "seed": int(comp["resolved_seed"]) + 1,
                "steps": h_steps,
                "cfg": comp["cfg"],
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": dn,
            },
        }
        graph["23"] = {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": ["3", 0]}}
        graph["9"]["inputs"]["images"] = ["23", 0]
    return graph


def _build_illustrious_graph(comp: dict) -> dict:
    pcfg = ILLUSTRIOUS_PRESETS.get(comp["preset"], ILLUSTRIOUS_PRESETS["wai_v17"])
    graph = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": pcfg["ckpt_name"]}},
        "2": {"class_type": "CLIPSetLastLayer", "inputs": {"clip": ["1", 1], "stop_at_clip_layer": int(pcfg["clip_skip"])}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["positive"]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["negative"]}},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": comp["width"], "height": comp["height"], "batch_size": comp["batch_size"]}},
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
                "seed": comp["resolved_seed"],
                "steps": comp["steps"],
                "cfg": comp["cfg"],
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["1", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": f"AIStudio_Illustrious_{comp['preset']}"}},
    }
    model_ref = ["1", 0]
    clip_ref = ["2", 0]
    for idx, item in enumerate(_extract_lora_list(comp)):
        nid = str(10 + idx) if idx < 3 else str(100 + idx)
        st = float(item.get("strength", 0.8))
        graph[nid] = {
            "class_type": "LoraLoader",
            "inputs": {
                "model": model_ref,
                "clip": clip_ref,
                "lora_name": item["name"],
                "strength_model": st,
                "strength_clip": st,
            },
        }
        model_ref = [nid, 0]
        clip_ref = [nid, 1]
    graph["7"]["inputs"]["model"] = model_ref
    graph["4"]["inputs"]["clip"] = clip_ref
    graph["5"]["inputs"]["clip"] = clip_ref
    _attach_pixel_img2img_and_mask(graph, comp, ["1", 2], comp["width"], comp["height"])

    if comp.get("hires_fix"):
        sc = _safe_hires_scale(comp["width"], comp["height"], comp.get("hires_scale", 1.5))
        dn = round(max(0.25, min(0.65, float(comp.get("hires_denoise", 0.45)))), 2)
        h_steps = max(12, min(20, round(comp["steps"] * 0.6)))
        graph["20"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["8", 0], "upscale_method": "lanczos", "scale_by": sc}}
        graph["21"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": ["1", 2]}}
        graph["22"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["21", 0],
                "seed": int(comp["resolved_seed"]) + 1,
                "steps": h_steps,
                "cfg": comp["cfg"],
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": dn,
            },
        }
        graph["23"] = {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": ["1", 2]}}
        graph["9"]["inputs"]["images"] = ["23", 0]
    return graph


def _build_moss_graph(comp: dict) -> dict:
    pcfg = MOSS_PRESETS.get(comp["preset"], MOSS_PRESETS["deband_quality"])
    w16 = max(512, min(2048, (int(comp["width"]) // 16) * 16))
    h16 = max(512, min(2048, (int(comp["height"]) // 16) * 16))
    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": pcfg["unet_name"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3.5_9b_int8_convrot.safetensors", "type": "moss_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["positive"]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["negative"]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": w16, "height": h16, "batch_size": comp["batch_size"]}},
        "15": {
            "class_type": "SkipLayerGuidanceDiTSimple",
            "inputs": {
                "model": ["1", 0],
                "double_layers": "",
                "single_layers": str(pcfg["slg_layers"]),
                "start_percent": float(pcfg["slg_start"]),
                "end_percent": float(pcfg["slg_end"]),
            },
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["15", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
                "seed": comp["resolved_seed"],
                "steps": comp["steps"],
                "cfg": comp["cfg"],
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": f"AIStudio_MOSS_{comp['preset']}"}},
    }
    model_ref = ["1", 0]
    for idx, item in enumerate(_extract_lora_list(comp)):
        nid = str(10 + idx) if idx < 3 else str(100 + idx)
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": item["name"],
                "strength_model": float(item.get("strength", 0.8)),
            },
        }
        model_ref = [nid, 0]
    graph["15"]["inputs"]["model"] = model_ref
    _attach_pixel_img2img_and_mask(graph, comp, ["3", 0], w16, h16)

    if comp.get("hires_fix"):
        sc = max(1.2, min(1.65, float(comp.get("hires_scale", 1.4))))
        if max(w16, h16) * sc > 1792:
            sc = max(1.1, round(1792.0 / float(max(w16, h16)), 2))
        sc = round(sc, 2)
        dn = round(max(0.25, min(0.60, float(comp.get("hires_denoise", 0.42)))), 2)
        h_steps = 8 if comp["preset"] == "deband_fast" else max(10, min(16, round(comp["steps"] * 0.55)))
        graph["20"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["8", 0], "upscale_method": "lanczos", "scale_by": sc}}
        graph["21"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": ["3", 0]}}
        graph["22"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": ["15", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["21", 0],
                "seed": int(comp["resolved_seed"]) + 1,
                "steps": h_steps,
                "cfg": comp["cfg"],
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": dn,
            },
        }
        graph["23"] = {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": ["3", 0]}}
        graph["9"]["inputs"]["images"] = ["23", 0]
    return graph


def _build_krea2_graph(comp: dict) -> dict:
    pcfg = KREA2_PRESETS.get(comp["preset"], KREA2_PRESETS["turbo_int8"])
    w16 = max(512, min(2048, (int(comp["width"]) // 16) * 16))
    h16 = max(512, min(2048, (int(comp["height"]) // 16) * 16))
    actual_cfg = float(comp["cfg"])
    if actual_cfg <= 1.05:
        neg_node = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}}
    else:
        neg_node = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["negative"]}}
    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": pcfg["unet_name"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_4b_int8_convrot.safetensors", "type": "krea2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": comp["positive"]}},
        "5": neg_node,
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": w16, "height": h16, "batch_size": comp["batch_size"]}},
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
                "seed": comp["resolved_seed"],
                "steps": comp["steps"],
                "cfg": actual_cfg,
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": f"AIStudio_Krea2_{comp['preset']}"}},
    }
    model_ref = ["1", 0]
    for idx, item in enumerate(_extract_lora_list(comp)):
        nid = str(10 + idx) if idx < 3 else str(100 + idx)
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": item["name"],
                "strength_model": float(item.get("strength", 0.8)),
            },
        }
        model_ref = [nid, 0]
    graph["7"]["inputs"]["model"] = model_ref
    _attach_pixel_img2img_and_mask(graph, comp, ["3", 0], w16, h16)

    if comp.get("hires_fix"):
        sc = max(1.2, min(1.65, float(comp.get("hires_scale", 1.4))))
        if max(w16, h16) * sc > 1792:
            sc = max(1.1, round(1792.0 / float(max(w16, h16)), 2))
        sc = round(sc, 2)
        dn = round(max(0.22, min(0.55, float(comp.get("hires_denoise", 0.38)))), 2)
        h_steps = 6 if comp["preset"] == "turbo_int8" else max(12, min(18, round(comp["steps"] * 0.55)))
        graph["20"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["8", 0], "upscale_method": "lanczos", "scale_by": sc}}
        graph["21"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": ["3", 0]}}
        graph["22"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["21", 0],
                "seed": int(comp["resolved_seed"]) + 1,
                "steps": h_steps,
                "cfg": actual_cfg,
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": dn,
            },
        }
        graph["23"] = {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": ["3", 0]}}
        graph["9"]["inputs"]["images"] = ["23", 0]
    return graph


def _detect_image_format_and_size(raw: bytes) -> tuple[str, int, int]:
    """Identify PNG / JPEG / WebP magic header and dimensions using stdlib only."""
    if not raw or len(raw) < 16:
        raise ValueError("图片数据无效或为空")
    if len(raw) > 25 * 1024 * 1024:
        raise ValueError("单张参考图不能超过 25 MB")
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        w, h = struct.unpack(">II", raw[16:24])
        return ".png", int(w), int(h)
    if raw[:3] == b"\xff\xd8\xff":
        pos = 2
        w = h = 0
        while pos + 4 < len(raw):
            if raw[pos] != 0xFF:
                pos += 1
                continue
            marker = raw[pos + 1]
            pos += 2
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if pos + 2 > len(raw):
                break
            seg_len = struct.unpack(">H", raw[pos : pos + 2])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB) and pos + 7 <= len(raw):
                h, w = struct.unpack(">HH", raw[pos + 3 : pos + 7])
                break
            pos += max(2, seg_len)
        return ".jpg", int(w), int(h)
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        w = h = 0
        if raw[12:16] == b"VP8X" and len(raw) >= 30:
            w = 1 + int.from_bytes(raw[24:27], "little")
            h = 1 + int.from_bytes(raw[27:30], "little")
        elif raw[12:16] == b"VP8 " and len(raw) >= 30:
            w, h = struct.unpack("<HH", raw[26:30])
            w &= 0x3FFF
            h &= 0x3FFF
        elif raw[12:16] == b"VP8L" and len(raw) >= 25:
            b0, b1, b2, b3 = raw[21:25]
            w = 1 + (((b1 & 0x3F) << 8) | b0)
            h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
        return ".webp", int(w), int(h)
    raise ValueError("仅支持 PNG / JPEG / WebP 格式参考图")


def _save_ref_image_bytes(raw: bytes, orig_name: str = "ref.png", ref_dir: Path | None = None) -> dict:
    """Persist an uploaded reference image strictly inside ComfyUI `input/ai_studio_refs/` (never Drive)."""
    ext, w, h = _detect_image_format_and_size(raw)
    target_dir = (ref_dir or REF_UPLOAD_DIR).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(orig_name or "ref").stem).strip("_")[:24] or "ref"
    digest = hashlib.sha256(raw).hexdigest()[:10]
    fn = f"{int(time.time() * 1000)}_{stem}_{digest}{ext}"
    out_path = _safe_under(target_dir, fn)
    if out_path is None:
        raise ValueError("invalid reference filename")
    out_path.write_bytes(raw)
    rel_name = f"ai_studio_refs/{fn}"
    return {
        "filename": rel_name,
        "basename": fn,
        "subfolder": "ai_studio_refs",
        "width": w,
        "height": h,
        "size_bytes": len(raw),
    }


def _build_qwen21_graph(comp: dict) -> dict:
    pcfg = QWEN21_PRESETS.get(comp["preset"], QWEN21_PRESETS["omni_turbo_8step"])
    w32 = max(512, min(2048, (int(comp["width"]) // 32) * 32))
    h32 = max(512, min(2048, (int(comp["height"]) // 32) * 32))
    actual_cfg = float(comp["cfg"])
    effective_neg = "" if actual_cfg <= 1.05 else str(comp.get("negative") or "")

    refs = []
    seen_refs = set()
    for item in comp.get("active_references") or []:
        fn = str((item.get("filename") if isinstance(item, dict) else item) or "").strip().replace("\\", "/").lstrip("/")
        if not fn or ".." in fn.split("/") or fn in seen_refs:
            continue
        seen_refs.add(fn)
        refs.append(fn)
        if len(refs) >= QWEN21_MAX_REFS:
            break

    encode_inputs = {
        "clip": ["2", 0],
        "prompt": comp["positive"],
        "negative_prompt": effective_neg,
        "vae": ["3", 0],
        "resolution": 1024,
    }

    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": pcfg["unet_name"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"}},
        "4": {"class_type": "TextEncodeQwenImage21", "inputs": encode_inputs},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": w32, "height": h32, "batch_size": comp["batch_size"]}},
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["15", 0],
                "positive": ["4", 0],
                "negative": ["4", 1],
                "latent_image": ["6", 0],
                "seed": comp["resolved_seed"],
                "steps": comp["steps"],
                "cfg": actual_cfg,
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": f"AIStudio_Qwen21_{comp['preset']}"}},
    }

    for idx, fn in enumerate(refs, start=1):
        load_id = str(30 + (idx - 1) * 2)
        join_id = str(31 + (idx - 1) * 2)
        graph[load_id] = {"class_type": "LoadImage", "inputs": {"image": fn}}
        graph[join_id] = {"class_type": "JoinImageWithAlpha", "inputs": {"image": [load_id, 0], "alpha": [load_id, 1]}}
        encode_inputs[f"images.image_{idx}"] = [join_id, 0]

    model_ref = ["1", 0]
    turbo_lora = str(pcfg.get("turbo_lora") or "").strip()
    if turbo_lora:
        graph["10"] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": turbo_lora,
                "strength_model": float(pcfg.get("turbo_lora_strength", 1.0)),
            },
        }
        model_ref = ["10", 0]

    skip_lower = {
        turbo_lora.lower(),
        QWEN21_TURBO_8STEP_LORA.lower() if turbo_lora else "",
        QWEN21_TURBO_4STEP_LORA.lower() if turbo_lora else "",
    }
    user_slot = 0
    for item in _extract_lora_list(comp):
        if item["name"].lower() in skip_lower:
            continue
        nid = str(11 + user_slot) if user_slot < 3 else str(100 + user_slot)
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": item["name"],
                "strength_model": float(item.get("strength", 0.8)),
            },
        }
        model_ref = [nid, 0]
        user_slot += 1
        if user_slot >= 8:
            break

    graph["14"] = {"class_type": "QwenImage21Cache", "inputs": {"model": model_ref, "device": "auto", "dtype": "default"}}
    graph["15"] = {
        "class_type": "ModelSamplingFlux",
        "inputs": {
            "model": ["14", 0],
            "max_shift": QWEN21_MAX_SHIFT,
            "base_shift": QWEN21_BASE_SHIFT,
            "width": w32,
            "height": h32,
        },
    }
    graph["7"]["inputs"]["model"] = ["15", 0]

    if comp.get("hires_fix"):
        sc = max(1.2, min(1.65, float(comp.get("hires_scale", 1.4))))
        if max(w32, h32) * sc > 1792:
            sc = max(1.1, round(1792.0 / float(max(w32, h32)), 2))
        sc = round(sc, 2)
        dn = round(max(0.20, min(0.55, float(comp.get("hires_denoise", 0.35)))), 2)
        h_steps = 4 if comp["preset"] == "omni_turbo_4step" else (6 if comp["preset"] == "omni_turbo_8step" else max(12, min(18, round(comp["steps"] * 0.5))))
        h_w = max(512, min(2048, (round(w32 * sc) // 32) * 32))
        h_h = max(512, min(2048, (round(h32 * sc) // 32) * 32))
        graph["20"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["8", 0], "upscale_method": "lanczos", "scale_by": sc}}
        graph["21"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": ["3", 0]}}
        graph["24"] = {
            "class_type": "ModelSamplingFlux",
            "inputs": {
                "model": ["14", 0],
                "max_shift": QWEN21_MAX_SHIFT,
                "base_shift": QWEN21_BASE_SHIFT,
                "width": h_w,
                "height": h_h,
            },
        }
        graph["22"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": ["24", 0],
                "positive": ["4", 0],
                "negative": ["4", 1],
                "latent_image": ["21", 0],
                "seed": int(comp["resolved_seed"]) + 1,
                "steps": h_steps,
                "cfg": actual_cfg,
                "sampler_name": pcfg["sampler_name"],
                "scheduler": pcfg["scheduler"],
                "denoise": dn,
            },
        }
        graph["23"] = {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": ["3", 0]}}
        graph["9"]["inputs"]["images"] = ["23", 0]
    return graph


def _resolve_h3_installed_weights(pcfg: dict) -> tuple[str, str]:
    """Detect whether High-VRAM INT8/FP16 or Mid-VRAM W6A8/INT8 weights are present on disk."""
    dm_dir = COMFY_ROOT / "models" / "diffusion_models"
    vae_dir = COMFY_ROOT / "models" / "vae"
    unet_hi = pcfg.get("unet_name", MINIMAX_H3_UNET_INT8)
    unet_lo = pcfg.get("unet_name_low_vram", MINIMAX_H3_UNET_W6A8)
    vae_hi = pcfg.get("video_vae_name", MINIMAX_H3_VIDEO_VAE_FP16)
    vae_lo = pcfg.get("video_vae_low_vram", MINIMAX_H3_VIDEO_VAE_INT8)
    if (dm_dir / unet_hi).is_file():
        unet = unet_hi
    elif (dm_dir / unet_lo).is_file():
        unet = unet_lo
    else:
        unet = unet_hi
    if (vae_dir / vae_hi).is_file():
        vvae = vae_hi
    elif (vae_dir / vae_lo).is_file():
        vvae = vae_lo
    else:
        vvae = vae_hi
    return unet, vvae


def _build_minimax_h3_graph(comp: dict) -> dict:
    pcfg = MINIMAX_H3_PRESETS.get(comp["preset"], MINIMAX_H3_PRESETS["triprism_8step"])
    unet_name, video_vae_name = _resolve_h3_installed_weights(pcfg)
    vcfg = comp.get("video_config") or {}
    vmode = str(vcfg.get("mode") or "t2v").strip().lower()
    frames = int(vcfg.get("frames") or 124)
    enable_audio = bool(vcfg.get("enable_audio", True))
    ref_image_size = str(vcfg.get("ref_image_size") or "match")
    first_fn = str(vcfg.get("first_frame") or "").strip().replace("\\", "/").lstrip("/")
    last_fn = str(vcfg.get("last_frame") or "").strip().replace("\\", "/").lstrip("/")
    refs = []
    seen_refs = set()
    for item in comp.get("active_references") or []:
        fn = str((item.get("filename") if isinstance(item, dict) else item) or "").strip().replace("\\", "/").lstrip("/")
        if not fn or ".." in fn.split("/") or fn in seen_refs:
            continue
        seen_refs.add(fn)
        refs.append(fn)
        if len(refs) >= MINIMAX_H3_MAX_REFS:
            break

    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet_name, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": MINIMAX_H3_CLIP_NAME, "type": "minimax", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": video_vae_name}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": MINIMAX_H3_AUDIO_VAE_NAME}},
    }

    model_ref = ["1", 0]
    for idx, item in enumerate(_extract_lora_list(comp)):
        nid = str(10 + idx) if idx < 3 else str(100 + idx)
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": item["name"],
                "strength_model": float(item.get("strength", 0.8)),
            },
        }
        model_ref = [nid, 0]

    if vmode == "r2v" and refs:
        cond_inputs = {
            "clip": ["2", 0],
            "vae": ["3", 0],
            "audio_vae": ["4", 0],
            "prompt": comp["positive"],
            "width": int(comp["width"]),
            "height": int(comp["height"]),
            "length": frames,
            "ref_image_size": ref_image_size if ref_image_size in ("match", "max") else "match",
        }
        for idx, fn in enumerate(refs, start=1):
            lid = str(30 + idx)
            graph[lid] = {"class_type": "LoadImage", "inputs": {"image": fn}}
            cond_inputs[f"ref_images.ref_image_{idx}"] = [lid, 0]
        graph["5"] = {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": cond_inputs}
    else:
        cond_inputs = {
            "clip": ["2", 0],
            "vae": ["3", 0],
            "prompt": comp["positive"],
            "width": int(comp["width"]),
            "height": int(comp["height"]),
            "length": frames,
        }
        if vmode in ("i2v", "fl2v") and first_fn and ".." not in first_fn.split("/"):
            graph["31"] = {"class_type": "LoadImage", "inputs": {"image": first_fn}}
            cond_inputs["first_frame"] = ["31", 0]
        if vmode == "fl2v" and last_fn and ".." not in last_fn.split("/"):
            graph["32"] = {"class_type": "LoadImage", "inputs": {"image": last_fn}}
            cond_inputs["last_frame"] = ["32", 0]
        graph["5"] = {"class_type": "MiniMaxH3ImageToVideo", "inputs": cond_inputs}

    graph["6"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": int(comp["resolved_seed"])}}
    graph["7"] = {"class_type": "BasicGuider", "inputs": {"model": model_ref, "conditioning": ["5", 0]}}
    graph["8"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": pcfg["sampler_name"]}}
    graph["9"] = {
        "class_type": "BasicScheduler",
        "inputs": {
            "model": model_ref,
            "scheduler": pcfg["scheduler"],
            "steps": int(comp["steps"]),
            "denoise": 1.0,
        },
    }
    graph["14"] = {
        "class_type": "SamplerCustomAdvanced",
        "inputs": {
            "noise": ["6", 0],
            "guider": ["7", 0],
            "sampler": ["8", 0],
            "sigmas": ["9", 0],
            "latent_image": ["5", 1],
        },
    }
    graph["15"] = {"class_type": "VAEDecode", "inputs": {"samples": ["14", 0], "vae": ["3", 0]}}
    create_inputs = {"images": ["15", 0], "fps": float(MINIMAX_H3_FPS)}
    if enable_audio:
        graph["16"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["14", 0], "vae": ["4", 0]}}
        create_inputs["audio"] = ["16", 0]
    graph["17"] = {"class_type": "CreateVideo", "inputs": create_inputs}
    graph["18"] = {
        "class_type": "SaveVideo",
        "inputs": {
            "video": ["17", 0],
            "filename_prefix": f"video/AIStudio_MiniMaxH3_{vmode}_{comp['preset']}",
            "format": "mp4",
        },
    }
    return graph


def _run_generation_sync(comp: dict, auto_archive: bool, client_id: str = "") -> dict:
    t0 = time.time()
    fam = comp.get("model_family", "anima")
    if fam == "illustrious-xl":
        graph = _build_illustrious_graph(comp)
    elif fam == "moss-image":
        graph = _build_moss_graph(comp)
    elif fam == "krea-2":
        graph = _build_krea2_graph(comp)
    elif fam == "qwen-image-2.1":
        graph = _build_qwen21_graph(comp)
    elif fam == "minimax-h3-video":
        graph = _build_minimax_h3_graph(comp)
    else:
        graph = _build_anima_graph(comp)
    payload = {"prompt": graph}
    if client_id:
        payload["client_id"] = client_id
    resp = _local_comfy_json("/prompt", payload)
    pid = resp["prompt_id"]
    deadline = time.time() + (1200 if fam == "minimax-h3-video" else 600)
    while time.time() < deadline:
        time.sleep(1.0)
        hist = _local_comfy_json(f"/history/{pid}")
        if pid not in hist:
            continue
        item = hist[pid]
        status = item.get("status") or {}
        if status.get("status_str") == "error":
            raise RuntimeError(f"ComfyUI execution error: {json.dumps(status.get('messages'))[:500]}")
        images = []
        gen_s = round(time.time() - t0, 2)
        for node_out in (item.get("outputs") or {}).values():
            media_entries = []
            for key in ("images", "videos", "gifs"):
                for entry in node_out.get(key) or []:
                    if isinstance(entry, dict) and entry.get("filename"):
                        media_entries.append(entry)
            for img in media_entries:
                fn = img["filename"]
                sub = img.get("subfolder", "")
                typ = img.get("type", "output")
                is_vid = Path(fn).suffix.lower() in (".mp4", ".webm", ".mov", ".mkv")
                arch_res = {"ok": False, "reason": "privacy_mode_disabled"}
                if auto_archive:
                    base = TEMP_ROOT if typ == "temp" else OUTPUT_ROOT
                    rel = f"{sub}/{fn}" if sub else fn
                    p = _safe_under(base, rel)
                    if p and p.is_file():
                        arch_res = _archive_file_to_drive(
                            p,
                            fn,
                            {
                                "preset": comp["preset"],
                                "rating": comp.get("rating_applied", "auto"),
                                "prompt": comp["positive"],
                                "negative_prompt": comp["negative"],
                                "seed": comp["resolved_seed"],
                                "steps": comp["steps"],
                                "cfg": comp["cfg"],
                                "width": comp["width"],
                                "height": comp["height"],
                                "lora": comp["active_lora"],
                                "loras": comp.get("active_loras") or [],
                                "reference_count": len(comp.get("active_references") or []),
                                "video_config": comp.get("video_config") or {},
                                "media_type": "video" if is_vid else "image",
                                "hires_fix": bool(comp.get("hires_fix", False)),
                                "gen_seconds": gen_s,
                            },
                            profile_id=fam,
                        )
                images.append({
                    "filename": fn,
                    "subfolder": sub,
                    "type": typ,
                    "media_type": "video" if is_vid else "image",
                    "drive_archive": arch_res,
                })
        return {
            "ok": True,
            "prompt_id": pid,
            "gen_seconds": gen_s,
            "auto_archived": bool(auto_archive and any(i["drive_archive"].get("ok") for i in images)),
            "compiled": comp,
            "images": images,
        }
    raise TimeoutError(f"ComfyUI generation timed out for prompt {pid}")


_ONLINE_LORA_GLOSSARY = {
    "画风": "style", "风格": "style", "厚涂": "impasto style", "薄涂": "flat cel style",
    "水彩": "watercolor", "油画": "oil painting", "复古": "retro 90s anime", "赛璐璐": "cel shading anime",
    "胶片": "film photography", "写实": "realism photoreal", "摄影": "photography realism",
    "二次元": "anime style", "动漫": "anime", "国风": "chinese style hanfu", "古风": "hanfu chinese",
    "水墨": "ink wash", "赛博": "cyberpunk neon", "哥特": "gothic", "暗黑": "dark fantasy",
    "滑块": "slider", "细节": "detailer", "画质": "aesthetic detailer", "光影": "lighting",
    "眼神": "eyes", "三视图": "character sheet", "运镜": "camera motion", "环绕": "360 orbit",
    "打斗": "fight action", "物理": "physics", "成人": "nsfw", "无审查": "uncensored nsfw",
    "色情": "nsfw hentai", "里番": "hentai anime nsfw", "漫画": "hentai comic",
    "裸体": "nude nsfw", "全裸": "nude nsfw", "内衣": "lingerie", "蕾丝": "lace lingerie",
    "情趣": "lingerie nsfw", "泳装": "swimsuit bikini", "比基尼": "bikini",
    "丝袜": "stockings thighhighs", "黑丝": "black pantyhose stockings", "白丝": "white stockings",
    "渔网": "fishnets", "兔女郎": "bunnysuit", "女仆": "maid", "旗袍": "china dress cheongsam",
    "婚纱": "bridal wedding", "jk": "school uniform", "乳胶": "latex bodysuit", "紧身衣": "bodysuit",
    "透视": "see-through sheer", "湿身": "wet clothes", "猫娘": "catgirl kemonomimi",
    "魅魔": "succubus", "修女": "nun", "足": "feet barefoot", "裸足": "barefoot feet",
    "巨乳": "huge breasts breast slider", "丰满": "curvy breasts", "表情": "ahegao expression",
    "高潮脸": "ahegao", "姿势": "poses nsfw", "后入": "doggystyle sex from behind",
    "骑乘": "cowgirl position", "口交": "fellatio oral", "乳交": "paizuri",
    "捆绑": "bondage shibari", "触手": "tentacles", "双人": "couple sex",
    "原神": "genshin impact", "绝区零": "zenless zone zero", "崩铁": "honkai star rail",
    "蔚蓝档案": "blue archive", "雷电将军": "raiden shogun", "初音": "hatsune miku",
    "蒂法": "tifa lockhart", "2b": "yorha 2b", "换装": "outfit edit", "多视角": "multiple angles",
}
_ONLINE_ARCH_DIR = {
    "illustrious-xl": "sdxl_illustrious", "anima": "anima", "moss-image": "moss",
    "krea-2": "krea2", "qwen-image-2.1": "qwen21", "minimax-h3-video": "minimax_h3",
}
_ONLINE_CIVITAI_BM = {
    "illustrious-xl": "Illustrious", "anima": "Anima", "moss-image": "MOSS Image",
    "krea-2": "Krea 2", "qwen-image-2.1": "Qwen", "minimax-h3-video": "MiniMax H3",
}
_ONLINE_HF_BASE = {
    "illustrious-xl": "illustrious lora", "anima": "anima lora", "moss-image": "moss-image lora",
    "krea-2": "krea-2 lora", "qwen-image-2.1": "qwen-image-2.1 lora", "minimax-h3-video": "minimax-h3 lora",
}


class _StoreNoRedir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_STORE_NO_REDIR_OPENER = urllib.request.build_opener(_StoreNoRedir)


def _translate_lora_query_vm(query: str):
    raw = (query or "").strip()
    if not raw or not re.search(r"[\u4e00-\u9fff]", raw):
        return raw, []
    tokens, notes, rem = [], [], raw
    for zh in sorted(_ONLINE_LORA_GLOSSARY.keys(), key=len, reverse=True):
        if zh in rem.lower() or zh in rem:
            en = _ONLINE_LORA_GLOSSARY[zh]
            tokens.append(en)
            notes.append(f"{zh}→{en}")
            rem = re.sub(re.escape(zh), " ", rem, flags=re.IGNORECASE)
    for chunk in re.findall(r"[\u4e00-\u9fff]+", rem)[:3]:
        hits = _search_tags(chunk, include_nsfw=True, zh_only=True, limit=1)
        if hits and hits[0].get("en"):
            en = str(hits[0]["en"]).strip()
            tokens.append(en)
            notes.append(f"{chunk}→{en}")
    tokens.extend(re.findall(r"[a-zA-Z0-9_+-]+", rem))
    dedup = []
    for p in " ".join(tokens).split():
        if p.lower() not in {d.lower() for d in dedup}:
            dedup.append(p)
    return (" ".join(dedup[:6]).strip() or raw), notes


def _search_online_loras_sync(query: str = "", model_family: str = "illustrious-xl", source: str = "all",
                              include_nsfw: bool = True, nsfw_only: bool = False, sort: str = "downloads", limit: int = 18) -> dict:
    fam = (model_family or "illustrious-xl").strip().lower()
    if fam not in _ONLINE_ARCH_DIR:
        fam = "illustrious-xl"
    arch_dir = _ONLINE_ARCH_DIR[fam]
    q_en, notes = _translate_lora_query_vm(query)
    hdrs = {"User-Agent": "Mozilla/5.0 AI-Studio/4.6"}

    def _fjson(u, timeout=12):
        with urllib.request.urlopen(urllib.request.Request(u, headers=hdrs), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", errors="ignore"))

    def _probe(u):
        try:
            resp = _STORE_NO_REDIR_OPENER.open(urllib.request.Request(u, method="HEAD", headers=hdrs), timeout=4.5)
            return resp.status == 200
        except urllib.error.HTTPError as e:
            loc = (e.headers.get("Location") or "").lower()
            return e.code in (301, 302, 303, 307, 308) and ("b2.civitai.com" in loc or "r2.cloudflarestorage" in loc or "civitai-delivery" in loc)
        except Exception:
            return False

    def _run_civ(lim):
        bm = _ONLINE_CIVITAI_BM.get(fam, "")
        if not bm:
            return []
        smap = {"downloads": "Most Downloaded", "likes": "Highest Rated", "newest": "Newest"}
        ps = {"types": "LORA", "baseModels": bm, "sort": smap.get(sort, "Most Downloaded"),
              "nsfw": "true" if (include_nsfw or nsfw_only) else "false", "limit": str(max(6, min(30, lim + 6)))}
        if q_en:
            ps["query"] = q_en
        try:
            items = _fjson("https://civitai.com/api/v1/models?" + urllib.parse.urlencode(ps)).get("items") or []
        except Exception:
            return []
        out = []
        for it in items:
            is_n = bool(it.get("nsfw"))
            if (not include_nsfw and is_n) or (nsfw_only and not is_n):
                continue
            name = str(it.get("name") or "")
            ln = name.lower()
            if fam == "minimax-h3-video" and "h3-image" in ln:
                continue
            if fam == "qwen-image-2.1" and any(k in ln for k in ("2509", "2511", "2512")):
                continue
            mv = next((v for v in (it.get("modelVersions") or []) if str(v.get("baseModel") or "").lower() == bm.lower()), None)
            if not mv:
                continue
            f0 = next((f for f in (mv.get("files") or []) if str(f.get("name") or "").lower().endswith(".safetensors")), None)
            if not f0 or not str(f0.get("downloadUrl") or "").startswith("https://"):
                continue
            sha = str((f0.get("hashes") or {}).get("SHA256") or "").lower()
            sfn = re.sub(r"[^a-zA-Z0-9._-]", "_", str(f0.get("name") or "lora.safetensors"))
            imgs = [im.get("url") for im in (mv.get("images") or []) if im.get("type", "image") == "image" and str(im.get("url") or "").startswith("https://")]
            tw = [str(w).strip(" ,") for w in (mv.get("trainedWords") or []) if str(w).strip(" ,") and "<lora:" not in str(w) and len(str(w)) <= 90][:4]
            st = it.get("stats") or {}
            out.append({
                "id": f"civ_{it.get('id')}_{mv.get('id')}", "source": "civitai",
                "source_url": f"https://civitai.com/models/{it.get('id')}",
                "file": f"{arch_dir}/{sfn}", "filename": sfn, "arch": fam, "arch_dir": arch_dir,
                "zh_name": name, "role": "nsfw" if is_n else "style", "role_zh": "成年向" if is_n else "社区 LoRA",
                "nsfw": is_n, "downloads": int(st.get("downloadCount") or 0),
                "likes": int(st.get("thumbsUpCount") or st.get("favoriteCount") or 0),
                "size_mb": round(float(f0.get("sizeKB") or 0) / 1024.0, 1),
                "download_url": str(f0.get("downloadUrl") or ""), "sha256": sha if len(sha) == 64 else "",
                "preview": imgs[0] if imgs else "", "preview_type": "remote_official" if imgs else "none",
                "trigger_words": tw, "default": 0.75, "recommended_range": "0.55 ~ 0.90",
                "summary": f"Civitai · 底模 {mv.get('baseModel')} · {int(st.get('downloadCount') or 0):,} 次下载" + (f" · 触发词：{', '.join(tw[:2])}" if tw else ""),
                "best_for": ", ".join((it.get("tags") or [])[:5]) or "社区热门 LoRA",
            })
            if len(out) >= lim:
                break
        if out:
            with ThreadPoolExecutor(max_workers=8) as ex:
                for c, ok in zip(out, ex.map(lambda x: _probe(x["download_url"]), out)):
                    c["no_auth"] = bool(ok)
                    c["badge"] = "⚡ 免登录直装" if ok else "🔑 需 Civitai Key"
        return out

    def _run_hf(lim):
        parts = [_ONLINE_HF_BASE.get(fam, "lora")]
        if nsfw_only and "nsfw" not in q_en.lower():
            parts.append("nsfw")
        if q_en:
            parts.append(q_en)
        try:
            ms = _fjson("https://huggingface.co/api/models?" + urllib.parse.urlencode({"search": " ".join(parts), "sort": "downloads", "direction": "-1", "limit": str(max(8, lim + 4))}), timeout=10)
        except Exception:
            return []
        if not isinstance(ms, list):
            return []

        def _res_m(m):
            rid = str(m.get("id") or "")
            if not rid or m.get("private") or m.get("gated"):
                return None
            lr = rid.lower()
            if "gguf" in lr:
                return None
            if fam == "minimax-h3-video" and any(k in lr for k in ("h3-image", "image-character", "image-outpaint")):
                return None
            if fam == "anima" and any(k in lr for k in ("animatediff", "animagine", "animate-lora", "wan", "ltx")):
                return None
            if fam == "qwen-image-2.1" and any(k in lr for k in ("2509", "2511", "2512")):
                return None
            try:
                tree = _fjson(f"https://huggingface.co/api/models/{rid}/tree/main?recursive=true", timeout=8)
            except Exception:
                return None
            sfs = [x for x in tree if str(x.get("path") or "").lower().endswith(".safetensors") and (x.get("size") or 0) <= 1600 * 1024 * 1024]
            if not sfs:
                return None
            sfs.sort(key=lambda x: (0 if "comfy" in x["path"].lower() else 1, len(x["path"].split("/")), -(x.get("size") or 0)))
            ch = sfs[0]
            p = str(ch["path"])
            sha = str((ch.get("lfs") or {}).get("oid") or "").lower()
            imgs = [x.get("path") for x in tree if str(x.get("path") or "").lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
            is_n = any(k in lr for k in ("nsfw", "nude", "sex", "hentai", "pussy", "breast", "cum", "ahegao", "uncensored", "xxx", "erotic", "feet", "lingerie"))
            sfn = re.sub(r"[^a-zA-Z0-9._-]", "_", p.rsplit("/", 1)[-1])
            return {
                "id": "hf_" + re.sub(r"[^a-zA-Z0-9_-]", "_", rid)[:56], "source": "huggingface",
                "source_url": f"https://huggingface.co/{rid}", "file": f"{arch_dir}/{sfn}", "filename": sfn,
                "arch": fam, "arch_dir": arch_dir, "zh_name": rid.split("/", 1)[-1].replace("-", " ").replace("_", " "),
                "role": "nsfw" if is_n else "style", "role_zh": "成年向" if is_n else "HF 开源",
                "badge": "⚡ HF 免登录直装", "nsfw": is_n, "no_auth": True,
                "downloads": int(m.get("downloads") or 0), "likes": int(m.get("likes") or 0),
                "size_mb": round(float(ch.get("size") or 0) / (1024.0 * 1024.0), 1),
                "download_url": f"https://huggingface.co/{rid}/resolve/main/" + urllib.parse.quote(p, safe="/"),
                "sha256": sha if len(sha) == 64 else "",
                "preview": (f"https://huggingface.co/{rid}/resolve/main/" + urllib.parse.quote(str(imgs[0]), safe="/")) if imgs else "",
                "preview_type": "remote_official" if imgs else "none",
                "trigger_words": [], "default": 0.75, "recommended_range": "0.55 ~ 0.90",
                "summary": f"Hugging Face · {rid} · {int(m.get('downloads') or 0):,} 次下载 · 100% 免登录高速直装",
                "best_for": f"{fam} 开源社区权重",
            }

        with ThreadPoolExecutor(max_workers=6) as ex:
            res = [r for r in ex.map(_res_m, ms[:12]) if r]
        return [r for r in res if (include_nsfw or not r["nsfw"]) and (not nsfw_only or r["nsfw"])][:lim]

    src = (source or "all").strip().lower()
    civ_res, hf_res = [], []
    with ThreadPoolExecutor(max_workers=2) as ex:
        fc = ex.submit(_run_civ, limit if src == "civitai" else max(8, int(limit * 0.65))) if src in ("all", "civitai") else None
        fh = ex.submit(_run_hf, limit if src in ("huggingface", "hf") else max(6, limit - int(limit * 0.65))) if src in ("all", "huggingface", "hf") else None
        if fc:
            try:
                civ_res = fc.result(timeout=20)
            except Exception:
                civ_res = []
        if fh:
            try:
                hf_res = fh.result(timeout=20)
            except Exception:
                hf_res = []
    merged, seen = [], set()
    for it in civ_res + hf_res:
        k = it.get("sha256") or it.get("filename", "").lower()
        if k not in seen:
            seen.add(k)
            merged.append(it)
    merged.sort(key=lambda x: (0 if x.get("no_auth") else 1, -(x.get("downloads") or 0)))
    return {
        "ok": True, "model_family": fam, "query": query, "translated_query": q_en,
        "translation_notes": notes, "items": merged[:limit], "total": len(merged[:limit]),
        "counts": {"civitai": len(civ_res), "huggingface": len(hf_res)},
    }


def _persist_user_lora_card_sync(card_meta: dict) -> dict:
    """Update local catalog.json and sync user_lora_cards.json to 5TB Drive prompt_packs/."""
    if not isinstance(card_meta, dict) or not card_meta.get("id"):
        return {"ok": False, "reason": "empty_card_meta"}
    user_pack_path = KIT_WEB_DIR / "user_lora_cards.json"
    user_cards = []
    if user_pack_path.is_file():
        try:
            loaded = json.loads(user_pack_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("lora_cards"), list):
                user_cards = [c for c in loaded["lora_cards"] if isinstance(c, dict)]
        except Exception:
            pass
    elif _DRIVE_TOKEN and _DRIVE_PROMPT_PACKS_FOLDER_ID:
        # Merge existing remote user_lora_cards.json before writing so a fresh/missed-sync VM never clobbers prior cards
        try:
            q = urllib.parse.quote(f"name = 'user_lora_cards.json' and '{_DRIVE_PROMPT_PACKS_FOLDER_ID}' in parents and trashed = false", safe="")
            hits = _drive_req_json("GET", f"https://www.googleapis.com/drive/v3/files?q={q}&fields=files(id)&pageSize=5").get("files") or []
            if hits:
                dl_req = urllib.request.Request(
                    f"https://www.googleapis.com/drive/v3/files/{hits[0]['id']}?alt=media",
                    headers={"Authorization": f"Bearer {_DRIVE_TOKEN}"},
                )
                with urllib.request.urlopen(dl_req, timeout=30) as resp:
                    loaded = json.loads(resp.read().decode("utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("lora_cards"), list):
                    user_cards = [c for c in loaded["lora_cards"] if isinstance(c, dict)]
        except Exception:
            pass
    cid = str(card_meta.get("id") or "")
    cfile = str(card_meta.get("file") or "")
    updated = False
    for idx, ex in enumerate(user_cards):
        if (cid and ex.get("id") == cid) or (cfile and ex.get("file") == cfile):
            user_cards[idx] = {**ex, **{k: v for k, v in card_meta.items() if v not in ("", None)}}
            updated = True
            break
    if not updated:
        user_cards.insert(0, card_meta)
    pack_bytes = json.dumps({"lora_cards": user_cards}, ensure_ascii=False, indent=2).encode("utf-8")
    user_pack_path.write_bytes(pack_bytes)

    # Also update active catalog.json in place so reloads immediately reflect the new card/preview
    if CATALOG_JSON_FILE.is_file():
        try:
            bundle = json.loads(CATALOG_JSON_FILE.read_text(encoding="utf-8"))
            lcards = (bundle.get("catalog") or {}).setdefault("lora_cards", [])
            hit_i = next((i for i, c in enumerate(lcards) if (cid and c.get("id") == cid) or (cfile and c.get("file") == cfile)), None)
            if hit_i is not None:
                lcards[hit_i] = {**lcards[hit_i], **{k: v for k, v in card_meta.items() if v not in ("", None)}}
            else:
                lcards.insert(0, card_meta)
            CATALOG_JSON_FILE.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    drive_sync = {"ok": False, "reason": "drive_prompt_packs_unavailable"}
    if not _SETTINGS.get("auto_archive_drive", True):
        drive_sync = {"ok": False, "reason": "privacy_mode_no_drive_write"}
    elif _DRIVE_TOKEN and _DRIVE_PROMPT_PACKS_FOLDER_ID:
        try:
            meta = _drive_upsert_small_file(_DRIVE_PROMPT_PACKS_FOLDER_ID, "user_lora_cards.json", pack_bytes, "application/json")
            drive_sync = {"ok": bool(meta.get("id")), "file_id": meta.get("id", "")}
        except Exception as exc:
            drive_sync = {"ok": False, "reason": str(exc)[:180]}
    return {"ok": True, "drive_sync": drive_sync}


def _install_lora_sync(url: str, filename: str, expected_sha256: str = "", arch_dir: str = "",
                       civitai_token: str = "", card_meta: dict | None = None) -> dict:
    """Download a verified `.safetensors` LoRA directly inside Colab VM -> SHA-256 -> archive to 5TB Drive."""
    u = str(url or "").strip()
    parsed = urllib.parse.urlparse(u)
    host = parsed.netloc.lower()
    if parsed.scheme != "https" or host not in ("huggingface.co", "hf.co", "civitai.com"):
        raise ValueError("出于安全要求，仅支持 https://huggingface.co 或 https://civitai.com 的 .safetensors 直链")
    target_arch = re.sub(r"[^a-zA-Z0-9_-]", "", arch_dir or _LORA_ARCH_DIR) or _LORA_ARCH_DIR
    raw_name = Path(filename or urllib.parse.unquote(parsed.path.rsplit("/", 1)[-1])).name
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", raw_name)
    if not safe_name.lower().endswith(".safetensors"):
        raise ValueError("仅允许安装安全的 .safetensors 格式权重文件")
    lora_root = (COMFY_ROOT / "models" / "loras" / target_arch).resolve()
    lora_root.mkdir(parents=True, exist_ok=True)
    dst = _safe_under(lora_root, safe_name)
    if dst is None:
        raise ValueError("非法 LoRA 文件名")

    t0 = time.time()
    tmp_path = dst.with_suffix(".safetensors.part")
    req_headers = {"User-Agent": "ai-studio/4.6"}
    dl_url = u
    tok = str(civitai_token or "").strip()
    if tok and host == "civitai.com":
        req_headers["Authorization"] = f"Bearer {tok}"
        sep = "&" if "?" in dl_url else "?"
        dl_url = f"{dl_url}{sep}token={urllib.parse.quote(tok, safe='')}"
    req = urllib.request.Request(dl_url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=300) as resp, open(tmp_path, "wb") as fh:
            ct = str(resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ct:
                raise ValueError("该 Civitai 模型需要登录权限才能下载，请在商店上方粘贴你的免费 Civitai API Key 后重试。")
            first_chunk = True
            while True:
                blk = resp.read(4 << 20)
                if not blk:
                    break
                if first_chunk:
                    first_chunk = False
                    head_low = blk[:64].lstrip().lower()
                    if head_low.startswith((b"<!doctype", b"<html", b"{\"error\"")):
                        raise ValueError("下载返回了登录页或错误响应（非 .safetensors）；若为 Civitai 模型请填写 API Key 后重试。")
                fh.write(blk)
    except urllib.error.HTTPError as exc:
        tmp_path.unlink(missing_ok=True)
        if exc.code in (401, 403) and host == "civitai.com":
            raise ValueError("该 Civitai 模型需登录权限（HTTP 401/403），请在商店顶部填一下免费 Civitai API Key 即可一键直装。") from None
        raise ValueError(f"下载失败（HTTP {exc.code}）") from None
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    actual_sha = hashlib.sha256(tmp_path.read_bytes()).hexdigest().lower()
    exp = str(expected_sha256 or "").strip().lower()
    if exp and actual_sha != exp:
        tmp_path.unlink(missing_ok=True)
        raise ValueError(f"SHA-256 校验失败：{actual_sha[:16]} != {exp[:16]}")
    os.replace(tmp_path, dst)
    dl_s = round(time.time() - t0, 2)

    drive_res = {"ok": False, "reason": "drive_lora_folder_unavailable"}
    if not _SETTINGS.get("auto_archive_drive", True):
        drive_res = {"ok": False, "reason": "privacy_mode_no_drive_write"}
    elif _DRIVE_TOKEN and _DRIVE_LORA_FOLDER_ID and target_arch == _LORA_ARCH_DIR:
        try:
            raw = dst.read_bytes()
            meta = _drive_upload_resumable(_DRIVE_LORA_FOLDER_ID, safe_name, raw, "application/octet-stream")
            drive_res = {
                "ok": bool(meta.get("id")),
                "file_id": meta.get("id", ""),
                "sha256_match": str(meta.get("sha256Checksum") or "").lower() == actual_sha,
            }
        except Exception as exc:
            drive_res = {"ok": False, "reason": str(exc)[:180]}

    card_res = {"ok": False, "reason": "no_card_meta"}
    if isinstance(card_meta, dict) and card_meta.get("id"):
        clean_meta = {**card_meta, "file": f"{target_arch}/{safe_name}", "sha256": actual_sha}
        card_res = _persist_user_lora_card_sync(clean_meta)

    return {
        "ok": True,
        "file": f"{target_arch}/{safe_name}",
        "filename": safe_name,
        "size_bytes": dst.stat().st_size,
        "sha256": actual_sha,
        "download_s": dl_s,
        "drive_archive": drive_res,
        "card_persisted": card_res,
        "loras": _list_arch_loras(target_arch),
    }


def _set_lora_preview_sync(lora_id: str, filename: str, subfolder: str = "", img_type: str = "output") -> dict:
    """Bind a user-generated output image as the custom preview cover for a LoRA card (and persist to 5TB Drive)."""
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", str(lora_id or "")).strip("_")[:64]
    if not safe_id:
        raise ValueError("无效的 LoRA ID")
    base = TEMP_ROOT if img_type == "temp" else OUTPUT_ROOT
    rel = f"{subfolder}/{filename}" if subfolder else filename
    src = _safe_under(base, rel)
    if src is None or not src.is_file() or src.suffix.lower() not in (".png", ".webp", ".jpg", ".jpeg"):
        raise ValueError("找不到对应的成片图片")
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    out_name = f"custom_lora_{safe_id}{src.suffix.lower()}"
    dst = _safe_under(PREVIEWS_DIR, out_name)
    if dst is None:
        raise ValueError("非法预览文件名")
    img_bytes = src.read_bytes()
    dst.write_bytes(img_bytes)

    preview_path = f"/ai_studio/previews/{out_name}"
    drive_sync = {"ok": False, "reason": "drive_prompt_packs_unavailable"}
    if not _SETTINGS.get("auto_archive_drive", True):
        drive_sync = {"ok": False, "reason": "privacy_mode_no_drive_write"}
    elif _DRIVE_TOKEN and _DRIVE_PROMPT_PACKS_FOLDER_ID:
        try:
            meta = _drive_upsert_small_file(_DRIVE_PROMPT_PACKS_FOLDER_ID, out_name, img_bytes, _guess_media_mime(dst))
            drive_sync = {"ok": bool(meta.get("id")), "file_id": meta.get("id", "")}
        except Exception as exc:
            drive_sync = {"ok": False, "reason": str(exc)[:180]}
    _persist_user_lora_card_sync({
        "id": safe_id,
        "preview": preview_path,
        "preview_type": "custom_user",
        "preview_note": "我的云端实拍封面（已同步 5TB Drive）" if drive_sync.get("ok") else "我的实拍封面",
    })
    return {
        "ok": True,
        "lora_id": safe_id,
        "preview_url": f"{preview_path}?t={int(time.time())}",
        "drive_sync": drive_sync,
    }


def _schedule_safe_unassign():
    def _worker():
        for _ in range(30):
            with _ARCHIVE_LOCK:
                if _ARCHIVE_INFLIGHT <= 0:
                    break
            time.sleep(1)
        time.sleep(1.5)
        try:
            subprocess.run(
                ["tailscale", "--socket=/tmp/tailscaled.sock", "logout"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
        except Exception:
            pass
        try:
            subprocess.run(["bash", "-lc", "pkill -f cloudflared || true"], timeout=5)
        except Exception:
            pass
        try:
            from google.colab import runtime
            runtime.unassign()
        except Exception:
            pass
        subprocess.run(["bash", "-lc", "pkill -f 'main.py --listen' || true"])

    threading.Thread(target=_worker, daemon=True).start()


if PromptServer is not None and getattr(PromptServer, "instance", None) is not None:

    @web.middleware
    async def _auth_mw(request, handler):
        if _ACCESS_TOKEN and request.path != "/ai_studio/auth":
            if not verify_access_request(request, _ACCESS_TOKEN):
                accept = (request.headers.get("Accept") or "").lower()
                if "text/html" in accept and request.method == "GET" and not request.path.startswith(("/ws", "/api", "/ai_studio/")):
                    return web.Response(status=401, text=_LOCK_SCREEN_HTML, content_type="text/html")
                return web.Response(status=401, text="Unauthorized: valid AI Studio session required")
        return await handler(request)

    @web.middleware
    async def _hb_mw(request, handler):
        try:
            Path(HB_FILE).write_text(str(time.time()), encoding="utf-8")
        except Exception:
            pass
        return await handler(request)

    try:
        if hasattr(PromptServer.instance, "app"):
            mws = PromptServer.instance.app.middlewares
            if _auth_mw not in mws:
                mws.insert(0, _auth_mw)
            if _hb_mw not in mws:
                mws.append(_hb_mw)
    except Exception:
        pass

    @PromptServer.instance.routes.get("/ai_studio/auth")
    async def _auth_login(request):
        if not _ACCESS_TOKEN:
            raise web.HTTPFound("/studio/")
        ip = _client_key(request)
        now = time.time()
        if _is_rate_limited(ip, now):
            return web.Response(status=429, text="Too many failed authentication attempts. Please retry later.")
        provided = (request.query.get("token") or "").strip()
        if not provided or not hmac.compare_digest(provided, _ACCESS_TOKEN):
            _record_auth_fail(ip, now)
            return web.Response(status=401, text=_LOCK_SCREEN_HTML, content_type="text/html")
        resp = web.HTTPFound("/studio/")
        is_https = (
            request.headers.get("X-Forwarded-Proto", "").lower() == "https"
            or request.scheme == "https"
        )
        resp.set_cookie(
            _AUTH_COOKIE_NAME,
            _expected_cookie_value(_ACCESS_TOKEN),
            httponly=True,
            secure=is_https,
            samesite="Lax",
            path="/",
            max_age=43200,
        )
        return resp

    @PromptServer.instance.routes.get("/studio")
    @PromptServer.instance.routes.get("/studio/")
    async def _studio_page(request):
        if STUDIO_HTML_FILE.is_file():
            return web.FileResponse(STUDIO_HTML_FILE, headers={"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"})
        return web.Response(status=404, text="studio.html not found")

    @PromptServer.instance.routes.get("/ai_studio/info")
    async def _info(request):
        data = {}
        if KIT_INFO_PATH.is_file():
            try:
                data = json.loads(KIT_INFO_PATH.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data["auto_archive_drive"] = _SETTINGS["auto_archive_drive"]
        data["drive_archive_ready"] = bool(_DRIVE_TOKEN and _DRIVE_OUTPUTS_FOLDER_ID)
        data["archiving_inflight"] = _ARCHIVE_INFLIGHT
        return web.json_response(data)

    @PromptServer.instance.routes.get("/ai_studio/catalog")
    async def _catalog(request):
        return web.json_response(_load_catalog_bundle())

    @PromptServer.instance.routes.get("/ai_studio/loras")
    async def _loras(request):
        return web.json_response({"arch_dir": _LORA_ARCH_DIR, "loras": _list_arch_loras(_LORA_ARCH_DIR)})

    @PromptServer.instance.routes.get("/ai_studio/search_loras")
    async def _search_loras(request):
        q = request.query.get("q", "")
        fam = request.query.get("model_family", "illustrious-xl")
        src = request.query.get("source", "all")
        inc_nsfw = request.query.get("nsfw", "1") != "0"
        nsfw_only = request.query.get("nsfw_only", "0") == "1"
        sort = request.query.get("sort", "downloads")
        limit = max(4, min(30, int(request.query.get("limit", "18"))))
        res = await asyncio.to_thread(_search_online_loras_sync, q, fam, src, inc_nsfw, nsfw_only, sort, limit)
        return web.json_response(res)

    @PromptServer.instance.routes.post("/ai_studio/install_lora")
    async def _install_lora(request):
        try:
            body = await request.json()
            res = await asyncio.to_thread(
                _install_lora_sync,
                str(body.get("download_url") or body.get("url") or ""),
                str(body.get("filename") or ""),
                str(body.get("sha256") or ""),
                str(body.get("arch_dir") or _LORA_ARCH_DIR),
                str(body.get("civitai_token") or ""),
                body.get("card_meta") if isinstance(body.get("card_meta"), dict) else None,
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

    @PromptServer.instance.routes.post("/ai_studio/set_lora_preview")
    async def _set_lora_preview(request):
        try:
            body = await request.json()
            res = await asyncio.to_thread(
                _set_lora_preview_sync,
                str(body.get("lora_id") or ""),
                str(body.get("filename") or ""),
                str(body.get("subfolder") or ""),
                str(body.get("type") or "output"),
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

    @PromptServer.instance.routes.get("/ai_studio/tags/categories")
    async def _tag_cats(request):
        inc_nsfw = request.query.get("nsfw", "1") != "0"
        db = _get_tag_db()
        return web.json_response({"categories": _tag_categories(include_nsfw=inc_nsfw), "stats": db["stats"]})

    @PromptServer.instance.routes.get("/ai_studio/tags/search")
    async def _tag_search(request):
        q = request.query.get("q", "")
        cat = request.query.get("cat", "")
        inc_nsfw = request.query.get("nsfw", "1") != "0"
        nsfw_only = request.query.get("nsfw_only", "0") == "1"
        zh_only = request.query.get("zh_only", "0") == "1"
        limit = max(1, min(150, int(request.query.get("limit", "80"))))
        items = _search_tags(q, cat=cat, include_nsfw=inc_nsfw, nsfw_only=nsfw_only, zh_only=zh_only, limit=limit)
        return web.json_response({"items": items, "total": len(items)})

    @PromptServer.instance.routes.get("/ai_studio/characters/search")
    async def _char_search(request):
        q = request.query.get("q", "").strip().lower()
        limit = max(1, min(100, int(request.query.get("limit", "36"))))
        chars = _get_tag_db()["characters"]
        if not q:
            items = chars[:limit]
        else:
            items = [
                c for c in chars
                if q in str(c.get("zh") or "").lower()
                or q in str(c.get("en") or "").lower()
                or q in str(c.get("hair_zh") or "").lower()
                or q in str(c.get("outfit_zh") or "").lower()
            ][:limit]
        return web.json_response({"items": items, "total": len(items)})

    @PromptServer.instance.routes.post("/ai_studio/parse_prompt")
    async def _parse_prompt(request):
        body = await request.json()
        raw = str(body.get("text") or "")
        pos_txt, neg_txt = _split_pos_neg_paste(raw)
        pos_caps = _parse_prompt_text_to_capsules(pos_txt)
        neg_caps = _parse_prompt_text_to_capsules(neg_txt) if neg_txt else []
        return web.json_response({
            "capsules": pos_caps,
            "positive_capsules": pos_caps,
            "negative_capsules": neg_caps,
        })

    @PromptServer.instance.routes.post("/ai_studio/inspect_image")
    async def _inspect_image(request):
        try:
            body = await request.json()
            raw = _decode_image_b64(str(body.get("image_b64") or ""))
            meta = _extract_image_prompt_metadata(raw)
            pos_caps = _parse_prompt_text_to_capsules(meta.get("positive") or "") if meta.get("found") else []
            neg_caps = _parse_prompt_text_to_capsules(meta.get("negative") or "") if meta.get("found") else []
            return web.json_response({
                "ok": True,
                "metadata": meta,
                "positive_capsules": pos_caps,
                "negative_capsules": neg_caps,
            })
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

    @PromptServer.instance.routes.post("/ai_studio/wd14_tag")
    async def _wd14_tag(request):
        try:
            body = await request.json()
            raw = _decode_image_b64(str(body.get("image_b64") or ""))
            gt = max(0.15, min(0.85, float(body.get("general_threshold", 0.35))))
            ct = max(0.30, min(0.95, float(body.get("character_threshold", 0.85))))
            res = await asyncio.to_thread(_run_wd14_tagger_sync, raw, gt, ct)
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=500)

    @PromptServer.instance.routes.post("/ai_studio/upload_ref")
    async def _upload_ref(request):
        try:
            body = await request.json()
            raw = _decode_image_b64(str(body.get("image_b64") or ""))
            orig = str(body.get("filename") or "ref.png")
            saved = await asyncio.to_thread(_save_ref_image_bytes, raw, orig)
            saved["ok"] = True
            saved["preview_url"] = (
                f"/view?filename={urllib.parse.quote(saved['basename'])}"
                f"&subfolder={urllib.parse.quote(saved['subfolder'])}&type=input"
            )
            return web.json_response(saved)
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

    @PromptServer.instance.routes.post("/ai_studio/promote_output_to_ref")
    async def _promote_output_to_ref(request):
        try:
            body = await request.json()
            fn = str(body.get("filename") or "")
            sub = str(body.get("subfolder") or "")
            typ = str(body.get("type") or "output")
            base = TEMP_ROOT if typ == "temp" else OUTPUT_ROOT
            rel = f"{sub}/{fn}" if sub else fn
            p = _safe_under(base, rel)
            if not p or not p.is_file():
                return web.json_response({"ok": False, "error": "找不到对应的生成图"}, status=404)
            saved = await asyncio.to_thread(_save_ref_image_bytes, p.read_bytes(), p.name)
            saved["ok"] = True
            saved["preview_url"] = (
                f"/view?filename={urllib.parse.quote(saved['basename'])}"
                f"&subfolder={urllib.parse.quote(saved['subfolder'])}&type=input"
            )
            return web.json_response(saved)
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

    @PromptServer.instance.routes.post("/ai_studio/settings")
    async def _settings(request):
        body = await request.json()
        if "auto_archive_drive" in body:
            _SETTINGS["auto_archive_drive"] = bool(body["auto_archive_drive"])
        return web.json_response({"ok": True, **_SETTINGS})

    @PromptServer.instance.routes.post("/ai_studio/compile")
    async def _compile(request):
        body = await request.json()
        bundle = _load_catalog_bundle()
        rules = (bundle.get("catalog") or {}).get("conflict_rules") or []
        return web.json_response(_compile_ir_payload(body, rules))

    @PromptServer.instance.routes.post("/ai_studio/interrupt")
    async def _interrupt(request):
        try:
            await asyncio.to_thread(_local_comfy_json, "/interrupt", {})
        except Exception:
            pass
        return web.json_response({"ok": True})

    @PromptServer.instance.routes.post("/ai_studio/generate")
    async def _generate(request):
        body = await request.json()
        # Guard against generating on a model family that does not match the loaded GPU profile
        if not KIT_INFO_PATH.is_file():
            return web.json_response(
                {"ok": False, "error": "云端模型状态配置文件缺失，已安全拒绝本次生成请求。"},
                status=500,
            )
        try:
            loaded_profile = str(json.loads(KIT_INFO_PATH.read_text(encoding="utf-8")).get("profile_id") or "").strip().lower()
        except Exception:
            return web.json_response(
                {"ok": False, "error": "无法读取当前云端已加载模型状态，已安全拒绝本次生成请求。"},
                status=500,
            )
        if not loaded_profile:
            return web.json_response(
                {"ok": False, "error": "当前云端模型状态未知（profile_id 为空），已安全拒绝本次生成请求。"},
                status=500,
            )
        req_fam = str(body.get("model_family") or loaded_profile).strip().lower()
        if req_fam != loaded_profile:
            return web.json_response(
                {
                    "ok": False,
                    "error": f"当前云端 GPU 加载的是 {loaded_profile}，不能直接生成 {req_fam}；请切回 {loaded_profile} 或启动对应模型脚本。",
                },
                status=409,
            )
        body["model_family"] = req_fam
        bundle = _load_catalog_bundle()
        rules = (bundle.get("catalog") or {}).get("conflict_rules") or []
        comp = _compile_ir_payload(body, rules)
        auto_arch = bool(body.get("auto_archive_drive", _SETTINGS["auto_archive_drive"]))
        client_id = str(body.get("client_id") or "")
        try:
            res = await asyncio.to_thread(_run_generation_sync, comp, auto_arch, client_id)
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=500)

    @PromptServer.instance.routes.post("/ai_studio/archive")
    async def _archive(request):
        body = await request.json()
        fn = str(body.get("filename") or "")
        sub = str(body.get("subfolder") or "")
        typ = str(body.get("type") or "output")
        base = TEMP_ROOT if typ == "temp" else OUTPUT_ROOT
        rel = f"{sub}/{fn}" if sub else fn
        p = _safe_under(base, rel)
        if not p or not p.is_file():
            return web.json_response({"ok": False, "reason": "file_not_found"}, status=404)
        res = await asyncio.to_thread(_archive_file_to_drive, p, fn, body.get("metadata") or {})
        return web.json_response(res)

    @PromptServer.instance.routes.get("/ai_studio/download")
    async def _download(request):
        fn = request.query.get("filename", "")
        sub = request.query.get("subfolder", "")
        typ = request.query.get("type", "output")
        strip = request.query.get("strip", "0") == "1"
        inline = request.query.get("inline", "0") == "1"
        base = TEMP_ROOT if typ == "temp" else OUTPUT_ROOT
        rel = f"{sub}/{fn}" if sub else fn
        p = _safe_under(base, rel)
        if not p or not p.is_file():
            return web.Response(status=404, text="media not found")
        mime = _guess_media_mime(p)
        safe_fn = Path(fn).name.replace('"', "")
        disp = "inline" if inline else f'attachment; filename="{safe_fn}"'
        if not strip or p.suffix.lower() != ".png":
            return web.FileResponse(
                p,
                headers={
                    "Content-Type": mime,
                    "Content-Disposition": disp,
                    "Cache-Control": "no-store",
                },
            )
        raw = strip_png_metadata_bytes(p.read_bytes())
        return web.Response(
            body=raw,
            headers={
                "Content-Type": "image/png",
                "Content-Disposition": disp,
                "Cache-Control": "no-store",
            },
        )

    @PromptServer.instance.routes.post("/ai_studio/privacy/clear")
    async def _privacy_clear(request):
        removed = 0
        for root in (OUTPUT_ROOT, TEMP_ROOT, REF_UPLOAD_DIR):
            if not root.is_dir():
                continue
            for item in root.rglob("*"):
                if item.is_file() and item.name != ".gitignore":
                    try:
                        item.unlink()
                        removed += 1
                    except Exception:
                        pass
        try:
            _local_comfy_json("/history", {"clear": True})
        except Exception:
            pass
        return web.json_response({"ok": True, "removed_files": removed})

    @PromptServer.instance.routes.post("/ai_studio/stop_runtime")
    async def _stop_runtime(request):
        _schedule_safe_unassign()
        return web.json_response({"ok": True, "message": "已收到安全停机指令，归档完成后将立即释放 Colab GPU 并使燃速归零。"})

    @PromptServer.instance.routes.get("/ai_studio/previews/{name}")
    async def _preview_asset(request):
        name = request.match_info.get("name", "")
        p = _safe_under(PREVIEWS_DIR, name)
        if p is None or not p.is_file() or p.suffix.lower() not in (".webp", ".png", ".jpg", ".jpeg"):
            return web.Response(status=404, text="preview not found")
        ct_map = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
        return web.FileResponse(
            p,
            headers={"Content-Type": ct_map[p.suffix.lower()], "Cache-Control": "public, max-age=3600"},
        )

    @PromptServer.instance.routes.get("/ai_studio/assets/{name}")
    async def _web_asset(request):
        name = request.match_info.get("name", "")
        p = _safe_under(ASSETS_DIR, name)
        if p is None or not p.is_file() or p.suffix.lower() not in (".js", ".css"):
            return web.Response(status=404, text="asset not found")
        ct_map = {".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
        return web.FileResponse(
            p,
            headers={"Content-Type": ct_map[p.suffix.lower()], "Cache-Control": "no-cache"},
        )

    @PromptServer.instance.routes.get("/ai_studio/workflows/{name:.*}")
    async def _wf(request):
        p = _safe_under(WF_ROOT, request.match_info.get("name", ""))
        if p is None or not p.is_file():
            return web.Response(status=404, text="workflow not found")
        return web.FileResponse(p, headers={"Content-Type": "application/json", "Cache-Control": "no-cache"})


NODE_CLASS_MAPPINGS = {"AIStudioOptionalLora": AIStudioOptionalLora}
NODE_DISPLAY_NAME_MAPPINGS = {"AIStudioOptionalLora": "AI Studio 可选 LoRA (架构隔离)"}
WEB_DIRECTORY = "./web"
