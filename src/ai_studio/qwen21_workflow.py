"""Qwen-Image-2.1 (Community Uncensored Omni v0.2 INT8 + Qwen3-VL-8B) ComfyUI API & App Mode workflow builder.

Follows ComfyUI 0.46 (f40a4fb) native nodes and App Mode invariants strictly:
- NEVER injects a `widgets` key onto node dictionaries.
- Zero third-party custom nodes: uses native `UNETLoader`, `CLIPLoader(type="qwen_image")`,
  `VAELoader(qwen_image_2.1_vae_bf16)`, `LoraLoaderModelOnly`, `QwenImage21Cache`,
  `ModelSamplingFlux(max_shift=0.6935483870967742, base_shift=0.5)`,
  `TextEncodeQwenImage21` (with `images.image_1` .. `images.image_10` V3 Autogrow slots),
  `LoadImage` + `JoinImageWithAlpha` (preserving RGBA alpha masks), `EmptyLatentImage`,
  `KSampler(er_sde / simple)`, `VAEDecode`, and `SaveImage`.
- Prompt Enhancer (PE) checkpoints are intentionally omitted so natural-language instructions
  go directly to the uncensored Omni v0.2 DiT without upstream VLM censorship.
"""

from __future__ import annotations

import random
from typing import Any

from .anima_workflow import NONE_LORA_LABEL

QWEN21_UNET_NAME = "qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors"
QWEN21_CLIP_NAME = "qwen3vl_8b_int8_convrot.safetensors"
QWEN21_VAE_NAME = "qwen_image_2.1_vae_bf16.safetensors"
QWEN21_TURBO_8STEP_LORA = "qwen21/chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors"
QWEN21_TURBO_4STEP_LORA = "qwen21/chatrlabs-omni-turbo-v0.2-4step-fp32.safetensors"
QWEN21_MAX_SHIFT = 0.6935483870967742
QWEN21_BASE_SHIFT = 0.5
QWEN21_MAX_REFS = 10

QWEN21_DEFAULT_NEGATIVE = (
    "worst quality, low quality, blurry, deformed anatomy, extra fingers, distorted face, "
    "plastic 3d figurine look, mismatched lighting, floating shadows, watermark, text artifacts, jpeg artifacts"
)

QWEN21_PRESETS: dict[str, dict[str, Any]] = {
    "omni_turbo_8step": {
        "unet_name": QWEN21_UNET_NAME,
        "turbo_lora": QWEN21_TURBO_8STEP_LORA,
        "turbo_lora_strength": 1.0,
        "steps": 8,
        "cfg": 1.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
    "omni_turbo_4step": {
        "unet_name": QWEN21_UNET_NAME,
        "turbo_lora": QWEN21_TURBO_4STEP_LORA,
        "turbo_lora_strength": 1.0,
        "steps": 4,
        "cfg": 1.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
    "omni_quality": {
        "unet_name": QWEN21_UNET_NAME,
        "turbo_lora": "",
        "turbo_lora_strength": 0.0,
        "steps": 35,
        "cfg": 5.0,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    },
}


def _align32(v: int) -> int:
    return max(512, min(2048, (int(v) // 32) * 32))


def _safe_hires_scale(width: int, height: int, requested_scale: float) -> float:
    scale = max(1.2, min(1.65, float(requested_scale)))
    max_side = max(int(width), int(height))
    if max_side * scale > 1792:
        scale = max(1.1, round(1792.0 / float(max_side), 2))
    return round(scale, 2)


def _normalize_ref_filenames(reference_images: list[Any] | None) -> list[str]:
    """Extract up to 10 safe ComfyUI `input/` relative filenames for multi-reference encoding."""
    out: list[str] = []
    seen: set[str] = set()
    for item in reference_images or []:
        if isinstance(item, dict):
            fn = str(item.get("filename") or item.get("name") or "").strip()
        else:
            fn = str(item or "").strip()
        if not fn:
            continue
        clean = fn.replace("\\", "/").lstrip("/")
        if ".." in clean.split("/"):
            continue
        if clean not in seen:
            seen.add(clean)
            out.append(clean)
        if len(out) >= QWEN21_MAX_REFS:
            break
    return out


def build_qwen21_api_prompt(
    *,
    prompt: str,
    negative_prompt: str = QWEN21_DEFAULT_NEGATIVE,
    preset: str = "omni_turbo_8step",
    width: int = 1024,
    height: int = 1024,
    batch_size: int = 1,
    seed: int | None = None,
    steps: int | None = None,
    cfg: float | None = None,
    lora_name: str | None = None,
    lora_strength: float = 0.8,
    loras: list[dict[str, Any]] | None = None,
    reference_images: list[Any] | None = None,
    ref_resolution: int = 1024,
    cache_device: str = "auto",
    cache_dtype: str = "default",
    hires_fix: bool = False,
    hires_scale: float = 1.4,
    hires_denoise: float = 0.35,
    filename_prefix: str = "AIStudio_Qwen21",
) -> dict[str, Any]:
    """Build a ComfyUI `/prompt` API graph for Qwen-Image-2.1 (T2I + up to 10-image fusion/editing)."""
    cfg_p = QWEN21_PRESETS.get(preset, QWEN21_PRESETS["omni_turbo_8step"])
    actual_seed = seed if (seed is not None and seed >= 0) else random.randint(1, 2**50)
    actual_steps = int(steps) if steps is not None else int(cfg_p["steps"])
    actual_cfg = float(cfg) if cfg is not None else float(cfg_p["cfg"])
    w32 = _align32(width)
    h32 = _align32(height)
    eff_ref_res = _align32(ref_resolution) if int(ref_resolution) > 0 else 0

    # Match chatrlabs official v0.2 workflows: empty negative prompt at CFG ~1.0 (Turbo 8/4-step),
    # full negative prompt at CFG > 1.05 (35-step Quality).
    effective_neg = "" if actual_cfg <= 1.05 else (negative_prompt or "")

    refs = _normalize_ref_filenames(reference_images)

    encode_inputs: dict[str, Any] = {
        "clip": ["2", 0],
        "prompt": prompt,
        "negative_prompt": effective_neg,
        "vae": ["3", 0],
        "resolution": eff_ref_res,
    }

    graph: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": cfg_p["unet_name"],
                "weight_dtype": "default",
            },
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": QWEN21_CLIP_NAME,
                "type": "qwen_image",
                "device": "default",
            },
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {
                "vae_name": QWEN21_VAE_NAME,
            },
        },
        "4": {
            "class_type": "TextEncodeQwenImage21",
            "inputs": encode_inputs,
        },
        "6": {
            "class_type": "EmptyLatentImage",
            "inputs": {
                "width": w32,
                "height": h32,
                "batch_size": int(batch_size),
            },
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["15", 0],
                "positive": ["4", 0],
                "negative": ["4", 1],
                "latent_image": ["6", 0],
                "seed": int(actual_seed),
                "steps": actual_steps,
                "cfg": actual_cfg,
                "sampler_name": cfg_p["sampler_name"],
                "scheduler": cfg_p["scheduler"],
                "denoise": 1.0,
            },
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {
                "samples": ["7", 0],
                "vae": ["3", 0],
            },
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {
                "images": ["8", 0],
                "filename_prefix": filename_prefix,
            },
        },
    }

    # Wire up to 10 reference images via LoadImage -> JoinImageWithAlpha -> TextEncodeQwenImage21 (images.image_k)
    for idx, fn in enumerate(refs, start=1):
        load_id = str(30 + (idx - 1) * 2)
        join_id = str(31 + (idx - 1) * 2)
        graph[load_id] = {
            "class_type": "LoadImage",
            "inputs": {
                "image": fn,
            },
        }
        graph[join_id] = {
            "class_type": "JoinImageWithAlpha",
            "inputs": {
                "image": [load_id, 0],
                "alpha": [load_id, 1],
            },
        }
        encode_inputs[f"images.image_{idx}"] = [join_id, 0]

    # Model chain: UNET -> [Preset Turbo LoRA] -> [User LoRAs up to 3] -> QwenImage21Cache -> ModelSamplingFlux
    model_ref: list[Any] = ["1", 0]
    turbo_lora = str(cfg_p.get("turbo_lora") or "").strip()
    if turbo_lora:
        graph["10"] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": turbo_lora,
                "strength_model": float(cfg_p.get("turbo_lora_strength", 1.0)),
            },
        }
        model_ref = ["10", 0]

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

    skip_lower = {
        turbo_lora.lower(),
        QWEN21_TURBO_8STEP_LORA.lower() if turbo_lora else "",
        QWEN21_TURBO_4STEP_LORA.lower() if turbo_lora else "",
    }
    user_slot = 0
    for item in lora_items:
        if item["name"].lower() in skip_lower:
            continue
        nid = str(11 + user_slot) if user_slot < 3 else str(100 + user_slot)
        graph[nid] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": model_ref,
                "lora_name": item["name"],
                "strength_model": float(item["strength"]),
            },
        }
        model_ref = [nid, 0]
        user_slot += 1
        if user_slot >= 8:
            break

    graph["14"] = {
        "class_type": "QwenImage21Cache",
        "inputs": {
            "model": model_ref,
            "device": cache_device if cache_device in ("auto", "gpu", "cpu", "off") else "auto",
            "dtype": cache_dtype if cache_dtype in ("default", "int8", "int4") else "default",
        },
    }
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

    if hires_fix:
        eff_scale = _safe_hires_scale(w32, h32, hires_scale)
        eff_denoise = round(max(0.20, min(0.55, float(hires_denoise))), 2)
        hires_steps = 4 if preset == "omni_turbo_4step" else (6 if preset == "omni_turbo_8step" else max(12, min(18, round(actual_steps * 0.5))))
        hires_w = _align32(round(w32 * eff_scale))
        hires_h = _align32(round(h32 * eff_scale))
        graph["20"] = {
            "class_type": "ImageScaleBy",
            "inputs": {
                "image": ["8", 0],
                "upscale_method": "lanczos",
                "scale_by": eff_scale,
            },
        }
        graph["21"] = {
            "class_type": "VAEEncode",
            "inputs": {
                "pixels": ["20", 0],
                "vae": ["3", 0],
            },
        }
        graph["24"] = {
            "class_type": "ModelSamplingFlux",
            "inputs": {
                "model": ["14", 0],
                "max_shift": QWEN21_MAX_SHIFT,
                "base_shift": QWEN21_BASE_SHIFT,
                "width": hires_w,
                "height": hires_h,
            },
        }
        graph["22"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": ["24", 0],
                "positive": ["4", 0],
                "negative": ["4", 1],
                "latent_image": ["21", 0],
                "seed": int(actual_seed) + 1,
                "steps": hires_steps,
                "cfg": actual_cfg,
                "sampler_name": cfg_p["sampler_name"],
                "scheduler": cfg_p["scheduler"],
                "denoise": eff_denoise,
            },
        }
        graph["23"] = {
            "class_type": "VAEDecode",
            "inputs": {
                "samples": ["22", 0],
                "vae": ["3", 0],
            },
        }
        graph["9"]["inputs"]["images"] = ["23", 0]

    return graph


def build_qwen21_app_mode_workflow(
    *,
    default_preset: str = "omni_turbo_8step",
    default_prompt: str = (
        "电影级实拍融合场景：保留二次元动漫角色的清晰线条、大眼与原画色彩，"
        "让她自然坐在真实东京雨夜咖啡馆靠窗木桌前，桌面有真实玻璃杯倒影与柔和接触阴影，"
        "暖黄室内钨丝灯光微微映在她的发丝与衣袖边缘，窗外是真实失焦的湿漉漉霓虹街景。"
    ),
    include_optional_lora: bool = True,
) -> dict[str, Any]:
    """Build a beginner-friendly ComfyUI App Mode (Linear Mode) workflow JSON for Qwen-Image-2.1."""
    cfg_p = QWEN21_PRESETS.get(default_preset, QWEN21_PRESETS["omni_turbo_8step"])
    turbo_lora = cfg_p.get("turbo_lora") or QWEN21_TURBO_8STEP_LORA

    nodes: list[dict[str, Any]] = [
        {
            "id": 1,
            "type": "UNETLoader",
            "title": "主模型 (Qwen-Image-2.1 Omni v0.2 无审查 INT8)",
            "pos": [40, 80],
            "size": [360, 90],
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
            "title": "视觉文本编码器 (Qwen3-VL-8B INT8)",
            "pos": [40, 210],
            "size": [360, 110],
            "flags": {},
            "order": 1,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "CLIP", "type": "CLIP", "links": [2]}],
            "properties": {"Node name for S&R": "CLIPLoader"},
            "widgets_values": [QWEN21_CLIP_NAME, "qwen_image", "default"],
        },
        {
            "id": 3,
            "type": "VAELoader",
            "title": "VAE 解码器 (Qwen-Image-2.1 BF16)",
            "pos": [40, 360],
            "size": [360, 70],
            "flags": {},
            "order": 2,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "VAE", "type": "VAE", "links": [3, 12]}],
            "properties": {"Node name for S&R": "VAELoader"},
            "widgets_values": [QWEN21_VAE_NAME],
        },
        {
            "id": 4,
            "type": "TextEncodeQwenImage21",
            "title": "Qwen-Image-2.1 多模态自然语言 / 参考图编码器",
            "pos": [450, 80],
            "size": [440, 280],
            "flags": {},
            "order": 6,
            "mode": 0,
            "inputs": [
                {"name": "clip", "type": "CLIP", "link": 2},
                {"name": "vae", "type": "VAE", "link": 3},
                {
                    "name": "prompt",
                    "type": "STRING",
                    "widget": {"name": "prompt"},
                    "label": "正向提示词 / 改图与融合指令 (中英文自然语言，可直接写 图1 / 图2)",
                    "link": None,
                },
                {
                    "name": "negative_prompt",
                    "type": "STRING",
                    "widget": {"name": "negative_prompt"},
                    "label": "负面提示词 (Quality 档 CFG>1 时生效；Turbo 档留空)",
                    "link": None,
                },
            ],
            "outputs": [
                {"name": "positive", "type": "CONDITIONING", "links": [7]},
                {"name": "negative", "type": "CONDITIONING", "links": [8]},
                {"name": "latent", "type": "LATENT", "links": []},
            ],
            "properties": {"Node name for S&R": "TextEncodeQwenImage21"},
            "widgets_values": [default_prompt, "", 1024],
        },
        {
            "id": 6,
            "type": "EmptyLatentImage",
            "title": "图像尺寸与张数 (32 像素对齐)",
            "pos": [450, 400],
            "size": [320, 130],
            "flags": {},
            "order": 7,
            "mode": 0,
            "inputs": [
                {"name": "width", "type": "INT", "widget": {"name": "width"}, "label": "图像宽度 (Width)", "link": None},
                {"name": "height", "type": "INT", "widget": {"name": "height"}, "label": "图像高度 (Height)", "link": None},
                {"name": "batch_size", "type": "INT", "widget": {"name": "batch_size"}, "label": "生成张数 (Batch Size)", "link": None},
            ],
            "outputs": [{"name": "LATENT", "type": "LATENT", "links": [9]}],
            "properties": {"Node name for S&R": "EmptyLatentImage"},
            "widgets_values": [1024, 1024, 1],
        },
        {
            "id": 10,
            "type": "AIStudioOptionalLora",
            "title": "加速 / 专属 LoRA (默认挂 8步 Turbo LoRA)",
            "pos": [40, 470],
            "size": [360, 100],
            "flags": {},
            "order": 3,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 1},
                {
                    "name": "lora_name",
                    "type": "COMBO",
                    "widget": {"name": "lora_name"},
                    "label": "Qwen-Image-2.1 LoRA (8步/4步 Turbo 或自定义)",
                    "link": None,
                },
                {
                    "name": "strength_model",
                    "type": "FLOAT",
                    "widget": {"name": "strength_model"},
                    "label": "LoRA 强度 (Turbo 推荐 1.0)",
                    "link": None,
                },
            ],
            "outputs": [{"name": "MODEL", "type": "MODEL", "links": [4]}],
            "properties": {"Node name for S&R": "AIStudioOptionalLora"},
            "widgets_values": [turbo_lora if include_optional_lora else NONE_LORA_LABEL, 1.0],
        },
        {
            "id": 14,
            "type": "QwenImage21Cache",
            "title": "KV 缓存优化 (auto)",
            "pos": [450, 560],
            "size": [260, 80],
            "flags": {},
            "order": 4,
            "mode": 0,
            "inputs": [{"name": "model", "type": "MODEL", "link": 4}],
            "outputs": [{"name": "MODEL", "type": "MODEL", "links": [5]}],
            "properties": {"Node name for S&R": "QwenImage21Cache"},
            "widgets_values": ["auto", "default"],
        },
        {
            "id": 15,
            "type": "ModelSamplingFlux",
            "title": "时间步 Shift (Qwen-Image-2.1 官方参数)",
            "pos": [740, 560],
            "size": [280, 120],
            "flags": {},
            "order": 5,
            "mode": 0,
            "inputs": [{"name": "model", "type": "MODEL", "link": 5}],
            "outputs": [{"name": "MODEL", "type": "MODEL", "links": [6]}],
            "properties": {"Node name for S&R": "ModelSamplingFlux"},
            "widgets_values": [QWEN21_MAX_SHIFT, QWEN21_BASE_SHIFT, 1024, 1024],
        },
        {
            "id": 7,
            "type": "KSampler",
            "title": "采样参数 (8步/4步 CFG 1.0 · 精画 35步 CFG 5.0)",
            "pos": [960, 80],
            "size": [320, 290],
            "flags": {},
            "order": 8,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 6},
                {"name": "positive", "type": "CONDITIONING", "link": 7},
                {"name": "negative", "type": "CONDITIONING", "link": 8},
                {"name": "latent_image", "type": "LATENT", "link": 9},
                {"name": "seed", "type": "INT", "widget": {"name": "seed"}, "label": "随机种子 (Seed)", "link": None},
                {"name": "steps", "type": "INT", "widget": {"name": "steps"}, "label": "采样步数 (8步 / 4步 / 35步)", "link": None},
                {"name": "cfg", "type": "FLOAT", "widget": {"name": "cfg"}, "label": "引导系数 CFG (Turbo 1.0 / 精画 5.0)", "link": None},
            ],
            "outputs": [{"name": "LATENT", "type": "LATENT", "links": [10]}],
            "properties": {"Node name for S&R": "KSampler"},
            "widgets_values": [
                20261222,
                "randomize",
                cfg_p["steps"],
                cfg_p["cfg"],
                cfg_p["sampler_name"],
                cfg_p["scheduler"],
                1.0,
            ],
        },
        {
            "id": 8,
            "type": "VAEDecode",
            "title": "VAE 解码",
            "pos": [1320, 120],
            "size": [210, 50],
            "flags": {},
            "order": 9,
            "mode": 0,
            "inputs": [
                {"name": "samples", "type": "LATENT", "link": 10},
                {"name": "vae", "type": "VAE", "link": 12},
            ],
            "outputs": [{"name": "IMAGE", "type": "IMAGE", "links": [11]}],
            "properties": {"Node name for S&R": "VAEDecode"},
            "widgets_values": [],
        },
        {
            "id": 9,
            "type": "SaveImage",
            "title": "生成成品 (Output)",
            "pos": [1560, 80],
            "size": [360, 360],
            "flags": {},
            "order": 10,
            "mode": 0,
            "inputs": [{"name": "images", "type": "IMAGE", "link": 11}],
            "outputs": [],
            "properties": {"Node name for S&R": "SaveImage"},
            "widgets_values": ["AIStudio_Qwen21"],
        },
    ]

    links: list[list[Any]] = [
        [1, 1, 0, 10, 0, "MODEL"],
        [2, 2, 0, 4, 0, "CLIP"],
        [3, 3, 0, 4, 1, "VAE"],
        [4, 10, 0, 14, 0, "MODEL"],
        [5, 14, 0, 15, 0, "MODEL"],
        [6, 15, 0, 7, 0, "MODEL"],
        [7, 4, 0, 7, 1, "CONDITIONING"],
        [8, 4, 1, 7, 2, "CONDITIONING"],
        [9, 6, 0, 7, 3, "LATENT"],
        [10, 7, 0, 8, 0, "LATENT"],
        [11, 8, 0, 9, 0, "IMAGE"],
        [12, 3, 0, 8, 1, "VAE"],
    ]

    linear_inputs: list[list[Any]] = [
        [4, "prompt"],
        [4, "negative_prompt"],
        [10, "lora_name"],
        [10, "strength_model"],
        [6, "width"],
        [6, "height"],
        [6, "batch_size"],
        [7, "steps"],
        [7, "cfg"],
        [7, "seed"],
    ]

    return {
        "last_node_id": 15,
        "last_link_id": 12,
        "nodes": nodes,
        "links": links,
        "groups": [],
        "config": {},
        "extra": {
            "linearMode": True,
            "linearData": {
                "inputs": linear_inputs,
                "outputs": [9],
            },
        },
        "version": 0.4,
    }
