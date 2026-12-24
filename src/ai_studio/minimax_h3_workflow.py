"""MiniMax H3 Video (TriPRISM TurboFusion 8-Step + 32kHz Stereo Audio) ComfyUI API & App Mode workflow builder.

Follows ComfyUI 0.46 (f40a4fb) native nodes and App Mode invariants strictly:
- Zero third-party custom nodes: uses native `UNETLoader`, `CLIPLoader(type="minimax")`,
  `VAELoader` (Video VAE + Audio VAE), `MiniMaxH3ImageToVideo` (T2V / I2V / First+Last Frame),
  `MiniMaxH3ReferenceToVideo` (Ref2VA, up to 9 reference images via `<Picture i>`),
  `RandomNoise`, `BasicGuider`, `KSamplerSelect(res_multistep)`, `BasicScheduler(simple)`,
  `SamplerCustomAdvanced`, `VAEDecode`, `VAEDecodeAudio`, `CreateVideo(24 fps)`, and `SaveVideo(mp4)`.
- NEVER injects a `widgets` key onto node dictionaries.
- Strictly Video-only (MiniMax H3-Image is explicitly excluded).
"""

from __future__ import annotations

import math
import random
from typing import Any

from .anima_workflow import NONE_LORA_LABEL

MINIMAX_H3_UNET_INT8 = "Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_int8_convrot.safetensors"
MINIMAX_H3_UNET_W6A8 = "Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_pruned_w6a8_g32.safetensors"
MINIMAX_H3_CLIP_NAME = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
MINIMAX_H3_VIDEO_VAE_FP16 = "minimax_h3_video_vae_fp16.safetensors"
MINIMAX_H3_VIDEO_VAE_INT8 = "minimax_h3_video_vae_int8_convrot.safetensors"
MINIMAX_H3_AUDIO_VAE_NAME = "minimax_h3_audio_vae_fp32.safetensors"
MINIMAX_H3_FPS = 24
MINIMAX_H3_MAX_REFS = 9
MINIMAX_H3_MAX_PIXELS = 768 * 1344  # 1,032,192 px (native 768p 16:9 cap)

MINIMAX_H3_DEFAULT_NEGATIVE = ""

MINIMAX_H3_PRESETS: dict[str, dict[str, Any]] = {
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


def align_h3_frame_count(frames: int) -> int:
    """Snap frame count up to MiniMax H3's exact 17k + 5 grid (at 24 fps)."""
    n = max(5, min(362, int(frames)))
    while n % 17 != 5:
        n += 1
    return min(362, n)


def seconds_to_h3_frames(duration_s: float) -> int:
    """Convert desired video duration in seconds (1.5s - 15s) to valid 17k + 5 frame count at 24 fps."""
    clamped = max(1.0, min(15.0, float(duration_s)))
    raw = max(5, round(clamped * MINIMAX_H3_FPS))
    return align_h3_frame_count(raw)


def align_h3_dimensions(width: int, height: int) -> tuple[int, int]:
    """Align video dimensions to 32px multiple while enforcing the native 768*1344 area cap."""
    w = max(320, min(1344, int(width)))
    h = max(320, min(1344, int(height)))
    if w * h > MINIMAX_H3_MAX_PIXELS:
        scale = math.sqrt(MINIMAX_H3_MAX_PIXELS / float(w * h))
        w = int(w * scale)
        h = int(h * scale)
    w32 = max(320, (w // 32) * 32)
    h32 = max(320, (h // 32) * 32)
    return w32, h32


def _clean_ref_filename(raw: Any) -> str:
    if isinstance(raw, dict):
        fn = str(raw.get("filename") or raw.get("name") or "").strip()
    else:
        fn = str(raw or "").strip()
    clean = fn.replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/"):
        return ""
    return clean


def _normalize_ref_list(reference_images: list[Any] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in reference_images or []:
        fn = _clean_ref_filename(item)
        if not fn or fn in seen:
            continue
        seen.add(fn)
        out.append(fn)
        if len(out) >= MINIMAX_H3_MAX_REFS:
            break
    return out


def build_minimax_h3_api_prompt(
    *,
    prompt: str,
    preset: str = "triprism_8step",
    video_mode: str = "t2v",  # t2v | i2v | fl2v | r2v
    width: int = 1216,
    height: int = 672,
    duration_s: float = 5.0,
    length: int | None = None,
    seed: int | None = None,
    steps: int | None = None,
    enable_audio: bool = True,
    first_frame: str | None = None,
    last_frame: str | None = None,
    reference_images: list[Any] | None = None,
    ref_image_size: str = "match",
    lora_name: str | None = None,
    lora_strength: float = 0.8,
    loras: list[dict[str, Any]] | None = None,
    unet_name_override: str | None = None,
    video_vae_override: str | None = None,
    filename_prefix: str = "video/AIStudio_MiniMaxH3",
) -> dict[str, Any]:
    """Build a native ComfyUI 0.46 `/prompt` API graph for MiniMax H3 Video + 32kHz Stereo Audio."""
    cfg_p = MINIMAX_H3_PRESETS.get(preset, MINIMAX_H3_PRESETS["triprism_8step"])
    actual_seed = seed if (seed is not None and seed >= 0) else random.randint(1, 2**50)
    actual_steps = int(steps) if steps is not None else int(cfg_p["steps"])
    w32, h32 = align_h3_dimensions(width, height)
    frame_count = align_h3_frame_count(length) if length is not None else seconds_to_h3_frames(duration_s)

    unet_name = (unet_name_override or "").strip() or cfg_p["unet_name"]
    video_vae_name = (video_vae_override or "").strip() or cfg_p["video_vae_name"]

    refs = _normalize_ref_list(reference_images)
    first_fn = _clean_ref_filename(first_frame)
    last_fn = _clean_ref_filename(last_frame)

    mode = (video_mode or "t2v").strip().lower()
    if mode not in ("t2v", "i2v", "fl2v", "r2v"):
        mode = "t2v"

    # Graceful promotion if user uploaded references in i2v/fl2v mode without explicit first_frame
    if mode in ("i2v", "fl2v"):
        if not first_fn and refs:
            first_fn = refs[0]
        if mode == "fl2v" and not last_fn and len(refs) >= 2:
            last_fn = refs[1]
    elif mode == "r2v" and not refs and first_fn:
        refs = [first_fn]

    graph: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": unet_name,
                "weight_dtype": "default",
            },
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": MINIMAX_H3_CLIP_NAME,
                "type": "minimax",
                "device": "default",
            },
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {
                "vae_name": video_vae_name,
            },
        },
        "4": {
            "class_type": "VAELoader",
            "inputs": {
                "vae_name": MINIMAX_H3_AUDIO_VAE_NAME,
            },
        },
    }

    # Optional user LoRA chain (strictly architecture-isolated minimax_h3 LoRAs, up to 3)
    lora_items: list[dict[str, Any]] = []
    if loras:
        for item in loras:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if name and name != NONE_LORA_LABEL and not name.startswith("("):
                lora_items.append({"name": name, "strength": float(item.get("strength", 0.8))})
    elif lora_name and lora_name != NONE_LORA_LABEL:
        lora_items.append({"name": lora_name, "strength": float(lora_strength)})

    model_ref: list[Any] = ["1", 0]
    for idx, item in enumerate(lora_items[:8]):
        nid = str(10 + idx) if idx < 3 else str(100 + idx)
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": item["name"],
                "strength_model": float(item["strength"]),
            },
        }
        model_ref = [nid, 0]

    # Conditioning + AV Latent node
    if mode == "r2v" and refs:
        cond_inputs: dict[str, Any] = {
            "clip": ["2", 0],
            "vae": ["3", 0],
            "audio_vae": ["4", 0],
            "prompt": prompt,
            "width": w32,
            "height": h32,
            "length": frame_count,
            "ref_image_size": ref_image_size if ref_image_size in ("match", "max") else "match",
        }
        for idx, fn in enumerate(refs, start=1):
            load_id = str(30 + idx)
            graph[load_id] = {
                "class_type": "LoadImage",
                "inputs": {"image": fn},
            }
            cond_inputs[f"ref_images.ref_image_{idx}"] = [load_id, 0]
        graph["5"] = {
            "class_type": "MiniMaxH3ReferenceToVideo",
            "inputs": cond_inputs,
        }
    else:
        cond_inputs = {
            "clip": ["2", 0],
            "vae": ["3", 0],
            "prompt": prompt,
            "width": w32,
            "height": h32,
            "length": frame_count,
        }
        if mode in ("i2v", "fl2v") and first_fn:
            graph["31"] = {
                "class_type": "LoadImage",
                "inputs": {"image": first_fn},
            }
            cond_inputs["first_frame"] = ["31", 0]
        if mode == "fl2v" and last_fn:
            graph["32"] = {
                "class_type": "LoadImage",
                "inputs": {"image": last_fn},
            }
            cond_inputs["last_frame"] = ["32", 0]
        graph["5"] = {
            "class_type": "MiniMaxH3ImageToVideo",
            "inputs": cond_inputs,
        }

    # Sampling chain (native SamplerCustomAdvanced + BasicGuider + res_multistep + simple)
    graph["6"] = {
        "class_type": "RandomNoise",
        "inputs": {
            "noise_seed": int(actual_seed),
        },
    }
    graph["7"] = {
        "class_type": "BasicGuider",
        "inputs": {
            "model": model_ref,
            "conditioning": ["5", 0],
        },
    }
    graph["8"] = {
        "class_type": "KSamplerSelect",
        "inputs": {
            "sampler_name": cfg_p["sampler_name"],
        },
    }
    graph["9"] = {
        "class_type": "BasicScheduler",
        "inputs": {
            "model": model_ref,
            "scheduler": cfg_p["scheduler"],
            "steps": actual_steps,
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

    # Joint Video + optional 32kHz Stereo Audio decode & MP4 mux
    graph["15"] = {
        "class_type": "VAEDecode",
        "inputs": {
            "samples": ["14", 0],
            "vae": ["3", 0],
        },
    }
    create_video_inputs: dict[str, Any] = {
        "images": ["15", 0],
        "fps": float(MINIMAX_H3_FPS),
    }
    if enable_audio:
        graph["16"] = {
            "class_type": "VAEDecodeAudio",
            "inputs": {
                "samples": ["14", 0],
                "vae": ["4", 0],
            },
        }
        create_video_inputs["audio"] = ["16", 0]

    graph["17"] = {
        "class_type": "CreateVideo",
        "inputs": create_video_inputs,
    }
    # Omit `codec` so SaveVideo defaults cleanly to {"codec": "auto"} -> H.264 + AAC MP4
    graph["18"] = {
        "class_type": "SaveVideo",
        "inputs": {
            "video": ["17", 0],
            "filename_prefix": filename_prefix,
            "format": "mp4",
        },
    }
    return graph


def build_minimax_h3_app_mode_workflow(
    *,
    default_preset: str = "triprism_8step",
    default_prompt: str = (
        "电影级实拍镜头，缓慢推进。东京雨夜街角一家温暖的咖啡馆落地窗外，细雨轻打玻璃滑落水痕，"
        "窗内一位黑发少女轻抿热咖啡并微笑望向窗外霓虹倒影。32kHz 立体声环境音：柔和的窗外细雨声、"
        "远处模糊的车流声与咖啡馆内舒缓温暖的爵士钢琴声。"
    ),
    include_optional_lora: bool = True,
) -> dict[str, Any]:
    """Build a beginner-friendly ComfyUI App Mode (Linear Mode) workflow JSON for MiniMax H3 Video."""
    cfg_p = MINIMAX_H3_PRESETS.get(default_preset, MINIMAX_H3_PRESETS["triprism_8step"])
    w32, h32 = align_h3_dimensions(cfg_p["default_width"], cfg_p["default_height"])
    frame_count = seconds_to_h3_frames(cfg_p["default_duration_s"])

    nodes: list[dict[str, Any]] = [
        {
            "id": 1,
            "type": "UNETLoader",
            "title": "视频主模型 (MiniMax H3 TriPRISM 8步无审查)",
            "pos": [40, 80],
            "size": [380, 90],
            "flags": {},
            "order": 0,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "MODEL", "type": "MODEL", "links": [1]}],
            "properties": {"Node name for S&R": "UNETLoader"},
            "widgets_values": [cfg_p["unet_name"], "default"],
        },
        {
            "id": 2,
            "type": "CLIPLoader",
            "title": "多模态文本编码器 (Qwen3-VL-32B NVFP4)",
            "pos": [40, 210],
            "size": [380, 110],
            "flags": {},
            "order": 1,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "CLIP", "type": "CLIP", "links": [2]}],
            "properties": {"Node name for S&R": "CLIPLoader"},
            "widgets_values": [MINIMAX_H3_CLIP_NAME, "minimax", "default"],
        },
        {
            "id": 3,
            "type": "VAELoader",
            "title": "视频 VAE (MiniMax H3 Video VAE)",
            "pos": [40, 360],
            "size": [380, 70],
            "flags": {},
            "order": 2,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "VAE", "type": "VAE", "links": [3, 14]}],
            "properties": {"Node name for S&R": "VAELoader"},
            "widgets_values": [cfg_p["video_vae_name"]],
        },
        {
            "id": 4,
            "type": "VAELoader",
            "title": "立体声音频 VAE (32kHz Stereo Audio)",
            "pos": [40, 470],
            "size": [380, 70],
            "flags": {},
            "order": 3,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "VAE", "type": "VAE", "links": [15]}],
            "properties": {"Node name for S&R": "VAELoader"},
            "widgets_values": [MINIMAX_H3_AUDIO_VAE_NAME],
        },
        {
            "id": 10,
            "type": "AIStudioOptionalLora",
            "title": "可选 MiniMax H3 LoRA (架构隔离)",
            "pos": [40, 580],
            "size": [380, 100],
            "flags": {},
            "order": 4,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 1},
                {
                    "name": "lora_name",
                    "type": "COMBO",
                    "widget": {"name": "lora_name"},
                    "label": "MiniMax H3 LoRA (默认关闭)",
                    "link": None,
                },
                {
                    "name": "strength_model",
                    "type": "FLOAT",
                    "widget": {"name": "strength_model"},
                    "label": "LoRA 强度",
                    "link": None,
                },
            ],
            "outputs": [{"name": "MODEL", "type": "MODEL", "links": [4, 5]}],
            "properties": {"Node name for S&R": "AIStudioOptionalLora"},
            "widgets_values": [NONE_LORA_LABEL, 0.8],
        },
        {
            "id": 5,
            "type": "MiniMaxH3ImageToVideo",
            "title": "MiniMax H3 视频脚本与尺寸 (24fps · 17k+5 帧)",
            "pos": [470, 80],
            "size": [440, 320],
            "flags": {},
            "order": 5,
            "mode": 0,
            "inputs": [
                {"name": "clip", "type": "CLIP", "link": 2},
                {"name": "vae", "type": "VAE", "link": 3},
                {
                    "name": "prompt",
                    "type": "STRING",
                    "widget": {"name": "prompt"},
                    "label": "视频画面 + 运镜 + 声音/对白脚本 (支持中英文自然语言)",
                    "link": None,
                },
                {"name": "width", "type": "INT", "widget": {"name": "width"}, "label": "视频宽度 (32对齐)", "link": None},
                {"name": "height", "type": "INT", "widget": {"name": "height"}, "label": "视频高度 (32对齐)", "link": None},
                {
                    "name": "length",
                    "type": "INT",
                    "widget": {"name": "length"},
                    "label": "总帧数 (73=3秒 / 124=5秒 / 175=7秒)",
                    "link": None,
                },
            ],
            "outputs": [
                {"name": "positive", "type": "CONDITIONING", "links": [6]},
                {"name": "LATENT", "type": "LATENT", "links": [11]},
            ],
            "properties": {"Node name for S&R": "MiniMaxH3ImageToVideo"},
            "widgets_values": [default_prompt, w32, h32, frame_count],
        },
        {
            "id": 6,
            "type": "RandomNoise",
            "title": "随机种子 (Seed)",
            "pos": [470, 440],
            "size": [260, 90],
            "flags": {},
            "order": 6,
            "mode": 0,
            "inputs": [
                {"name": "noise_seed", "type": "INT", "widget": {"name": "noise_seed"}, "label": "随机种子 (Seed)", "link": None},
            ],
            "outputs": [{"name": "NOISE", "type": "NOISE", "links": [7]}],
            "properties": {"Node name for S&R": "RandomNoise"},
            "widgets_values": [20261223, "randomize"],
        },
        {
            "id": 7,
            "type": "BasicGuider",
            "title": "正向引导器 (BasicGuider)",
            "pos": [760, 440],
            "size": [220, 60],
            "flags": {},
            "order": 7,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 4},
                {"name": "conditioning", "type": "CONDITIONING", "link": 6},
            ],
            "outputs": [{"name": "GUIDER", "type": "GUIDER", "links": [8]}],
            "properties": {"Node name for S&R": "BasicGuider"},
            "widgets_values": [],
        },
        {
            "id": 8,
            "type": "KSamplerSelect",
            "title": "采样器 (res_multistep)",
            "pos": [470, 560],
            "size": [240, 70],
            "flags": {},
            "order": 8,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "SAMPLER", "type": "SAMPLER", "links": [9]}],
            "properties": {"Node name for S&R": "KSamplerSelect"},
            "widgets_values": [cfg_p["sampler_name"]],
        },
        {
            "id": 9,
            "type": "BasicScheduler",
            "title": "步数调度器 (8步 TriPRISM TurboFusion)",
            "pos": [740, 540],
            "size": [260, 110],
            "flags": {},
            "order": 9,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 5},
                {"name": "steps", "type": "INT", "widget": {"name": "steps"}, "label": "采样步数 (推荐 8 步)", "link": None},
            ],
            "outputs": [{"name": "SIGMAS", "type": "SIGMAS", "links": [10]}],
            "properties": {"Node name for S&R": "BasicScheduler"},
            "widgets_values": [cfg_p["scheduler"], cfg_p["steps"], 1.0],
        },
        {
            "id": 14,
            "type": "SamplerCustomAdvanced",
            "title": "音视频联合采样器",
            "pos": [1050, 120],
            "size": [260, 160],
            "flags": {},
            "order": 10,
            "mode": 0,
            "inputs": [
                {"name": "noise", "type": "NOISE", "link": 7},
                {"name": "guider", "type": "GUIDER", "link": 8},
                {"name": "sampler", "type": "SAMPLER", "link": 9},
                {"name": "sigmas", "type": "SIGMAS", "link": 10},
                {"name": "latent_image", "type": "LATENT", "link": 11},
            ],
            "outputs": [
                {"name": "output", "type": "LATENT", "links": [12, 13]},
                {"name": "denoised_output", "type": "LATENT", "links": []},
            ],
            "properties": {"Node name for S&R": "SamplerCustomAdvanced"},
            "widgets_values": [],
        },
        {
            "id": 15,
            "type": "VAEDecode",
            "title": "视频帧 VAE 解码",
            "pos": [1350, 100],
            "size": [210, 60],
            "flags": {},
            "order": 11,
            "mode": 0,
            "inputs": [
                {"name": "samples", "type": "LATENT", "link": 12},
                {"name": "vae", "type": "VAE", "link": 14},
            ],
            "outputs": [{"name": "IMAGE", "type": "IMAGE", "links": [16]}],
            "properties": {"Node name for S&R": "VAEDecode"},
            "widgets_values": [],
        },
        {
            "id": 16,
            "type": "VAEDecodeAudio",
            "title": "32kHz 立体声 VAE 解码",
            "pos": [1350, 210],
            "size": [210, 60],
            "flags": {},
            "order": 12,
            "mode": 0,
            "inputs": [
                {"name": "samples", "type": "LATENT", "link": 13},
                {"name": "vae", "type": "VAE", "link": 15},
            ],
            "outputs": [{"name": "AUDIO", "type": "AUDIO", "links": [17]}],
            "properties": {"Node name for S&R": "VAEDecodeAudio"},
            "widgets_values": [],
        },
        {
            "id": 17,
            "type": "CreateVideo",
            "title": "音画合流 (24fps)",
            "pos": [1600, 130],
            "size": [220, 100],
            "flags": {},
            "order": 13,
            "mode": 0,
            "inputs": [
                {"name": "images", "type": "IMAGE", "link": 16},
                {"name": "audio", "type": "AUDIO", "link": 17},
            ],
            "outputs": [{"name": "VIDEO", "type": "VIDEO", "links": [18]}],
            "properties": {"Node name for S&R": "CreateVideo"},
            "widgets_values": [float(MINIMAX_H3_FPS)],
        },
        {
            "id": 18,
            "type": "SaveVideo",
            "title": "输出 MP4 视频成品",
            "pos": [1860, 80],
            "size": [360, 320],
            "flags": {},
            "order": 14,
            "mode": 0,
            "inputs": [
                {"name": "video", "type": "VIDEO", "link": 18},
            ],
            "outputs": [],
            "properties": {"Node name for S&R": "SaveVideo"},
            "widgets_values": ["video/AIStudio_MiniMaxH3", "mp4", "auto"],
        },
    ]

    links: list[list[Any]] = [
        [1, 1, 0, 10, 0, "MODEL"],
        [2, 2, 0, 5, 0, "CLIP"],
        [3, 3, 0, 5, 1, "VAE"],
        [4, 10, 0, 7, 0, "MODEL"],
        [5, 10, 0, 9, 0, "MODEL"],
        [6, 5, 0, 7, 1, "CONDITIONING"],
        [7, 6, 0, 14, 0, "NOISE"],
        [8, 7, 0, 14, 1, "GUIDER"],
        [9, 8, 0, 14, 2, "SAMPLER"],
        [10, 9, 0, 14, 3, "SIGMAS"],
        [11, 5, 1, 14, 4, "LATENT"],
        [12, 14, 0, 15, 0, "LATENT"],
        [13, 14, 0, 16, 0, "LATENT"],
        [14, 3, 0, 15, 1, "VAE"],
        [15, 4, 0, 16, 1, "VAE"],
        [16, 15, 0, 17, 0, "IMAGE"],
        [17, 16, 0, 17, 1, "AUDIO"],
        [18, 17, 0, 18, 0, "VIDEO"],
    ]

    linear_inputs: list[list[Any]] = [
        [5, "prompt"],
        [5, "width"],
        [5, "height"],
        [5, "length"],
        [9, "steps"],
        [6, "noise_seed"],
    ]
    if include_optional_lora:
        linear_inputs.extend([[10, "lora_name"], [10, "strength_model"]])

    return {
        "last_node_id": 18,
        "last_link_id": 18,
        "nodes": nodes,
        "links": links,
        "groups": [],
        "config": {},
        "extra": {
            "linearMode": True,
            "linearData": {
                "inputs": linear_inputs,
                "outputs": [18],
            },
        },
        "version": 0.4,
    }
