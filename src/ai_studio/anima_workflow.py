"""Anima ComfyUI API prompt builder and App Mode (Linear Mode) bilingual UI workflow generator.

Follows ComfyUI App Mode invariants strictly:
- NEVER injects a `widgets` key onto node dictionaries (which destroys live LiteGraph widgets).
- Widget display labels are serialized solely via canonical backing slots in `node["inputs"]`.
- Uses native ComfyUI core nodes plus the tiny zero-dependency `AIStudioOptionalLora` passthrough
  node (bundled in `ai_studio_kit`) so optional LoRA works cleanly even when `models/loras/anima/`
  is empty.
"""

from __future__ import annotations

import random
from typing import Any

DEFAULT_NEGATIVE = (
    "worst quality, low quality, score_1, score_2, score_3, blurry, jpeg artifacts, watermark"
)

NONE_LORA_LABEL = "(不使用 LoRA / None)"

ANIMA_PRESETS: dict[str, dict[str, Any]] = {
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


def build_anima_api_prompt(
    *,
    prompt: str,
    negative_prompt: str = DEFAULT_NEGATIVE,
    preset: str = "turbo",
    width: int = 1024,
    height: int = 1024,
    batch_size: int = 1,
    seed: int | None = None,
    steps: int | None = None,
    cfg: float | None = None,
    lora_name: str | None = None,
    lora_strength: float = 0.8,
    loras: list[dict[str, Any]] | None = None,
    hires_fix: bool = False,
    hires_scale: float = 1.5,
    hires_denoise: float = 0.45,
    filename_prefix: str = "AIStudio_Anima",
) -> dict[str, Any]:
    """Build a ComfyUI `/prompt` API graph for Anima (verified against official image_anima_base_v1, with multi-LoRA & optional Hires Fix)."""
    cfg_p = ANIMA_PRESETS.get(preset, ANIMA_PRESETS["turbo"])
    actual_seed = seed if (seed is not None and seed >= 0) else random.randint(1, 2**50)
    actual_steps = int(steps) if steps is not None else int(cfg_p["steps"])
    actual_cfg = float(cfg) if cfg is not None else float(cfg_p["cfg"])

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
                "clip_name": "qwen_3_06b_base.safetensors",
                "type": "stable_diffusion",
                "device": "default",
            },
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {
                "vae_name": "qwen_image_vae.safetensors",
            },
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {
                "clip": ["2", 0],
                "text": prompt,
            },
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {
                "clip": ["2", 0],
                "text": negative_prompt,
            },
        },
        "6": {
            "class_type": "EmptyLatentImage",
            "inputs": {
                "width": int(width),
                "height": int(height),
                "batch_size": int(batch_size),
            },
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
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
    graph["7"]["inputs"]["model"] = model_ref

    if hires_fix:
        eff_scale = max(1.2, min(1.75, float(hires_scale)))
        max_side = max(int(width), int(height))
        if max_side * eff_scale > 1920:
            eff_scale = max(1.1, round(1920.0 / float(max_side), 2))
        eff_scale = round(eff_scale, 2)
        eff_denoise = round(max(0.25, min(0.65, float(hires_denoise))), 2)
        hires_steps = 8 if preset == "turbo" else max(12, min(18, round(actual_steps * 0.55)))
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
        graph["22"] = {
            "class_type": "KSampler",
            "inputs": {
                "model": model_ref,
                "positive": ["4", 0],
                "negative": ["5", 0],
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


def build_anima_app_mode_workflow(
    *,
    default_preset: str = "aesthetic",
    default_prompt: str = (
        "masterpiece, best quality, score_7, 1girl, starry night sky, flowing blue-purple hair, "
        "soft cinematic rim lighting, anime illustration, crisp linework"
    ),
    include_optional_lora: bool = True,
) -> dict[str, Any]:
    """Build a beginner-friendly ComfyUI App Mode (Linear Mode) workflow JSON for Anima.

    Opens cleanly in App Mode by default while keeping the full node graph editable in Graph Mode.
    Includes an optional Anima-scoped LoRA selector & strength slider (`AIStudioOptionalLora`)
    that safely passes the model through untouched when no LoRA is selected.
    """
    cfg_p = ANIMA_PRESETS.get(default_preset, ANIMA_PRESETS["aesthetic"])

    model_out_link = 10 if include_optional_lora else 1

    nodes: list[dict[str, Any]] = [
        {
            "id": 1,
            "type": "UNETLoader",
            "title": "模型版本 (Anima Model)",
            "pos": [40, 80],
            "size": [320, 90],
            "flags": {},
            "order": 0,
            "mode": 0,
            "inputs": [
                {
                    "name": "unet_name",
                    "type": "COMBO",
                    "widget": {"name": "unet_name"},
                    "label": "Anima 模型版本 (Aesthetic 精画 / Turbo 极速)",
                    "link": None,
                }
            ],
            "outputs": [{"name": "MODEL", "type": "MODEL", "links": [model_out_link]}],
            "properties": {"Node name for S&R": "UNETLoader"},
            "widgets_values": [cfg_p["unet_name"], "default"],
        },
        {
            "id": 2,
            "type": "CLIPLoader",
            "title": "文本编码器 (Qwen3 0.6B)",
            "pos": [40, 220],
            "size": [320, 110],
            "flags": {},
            "order": 1,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "CLIP", "type": "CLIP", "links": [2, 3]}],
            "properties": {"Node name for S&R": "CLIPLoader"},
            "widgets_values": ["qwen_3_06b_base.safetensors", "stable_diffusion", "default"],
        },
        {
            "id": 3,
            "type": "VAELoader",
            "title": "VAE 解码器 (Qwen Image VAE)",
            "pos": [40, 380],
            "size": [320, 70],
            "flags": {},
            "order": 2,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "VAE", "type": "VAE", "links": [7]}],
            "properties": {"Node name for S&R": "VAELoader"},
            "widgets_values": ["qwen_image_vae.safetensors"],
        },
        {
            "id": 4,
            "type": "CLIPTextEncode",
            "title": "正向提示词 (Positive Prompt)",
            "pos": [420, 80],
            "size": [420, 200],
            "flags": {},
            "order": 4,
            "mode": 0,
            "inputs": [
                {"name": "clip", "type": "CLIP", "link": 2},
                {
                    "name": "text",
                    "type": "STRING",
                    "widget": {"name": "text"},
                    "label": "正向提示词 (Positive Prompt)",
                    "link": None,
                },
            ],
            "outputs": [{"name": "CONDITIONING", "type": "CONDITIONING", "links": [4]}],
            "properties": {"Node name for S&R": "CLIPTextEncode"},
            "widgets_values": [default_prompt],
        },
        {
            "id": 5,
            "type": "CLIPTextEncode",
            "title": "负面提示词 (Negative Prompt)",
            "pos": [420, 320],
            "size": [420, 140],
            "flags": {},
            "order": 5,
            "mode": 0,
            "inputs": [
                {"name": "clip", "type": "CLIP", "link": 3},
                {
                    "name": "text",
                    "type": "STRING",
                    "widget": {"name": "text"},
                    "label": "负面提示词 (Negative Prompt)",
                    "link": None,
                },
            ],
            "outputs": [{"name": "CONDITIONING", "type": "CONDITIONING", "links": [5]}],
            "properties": {"Node name for S&R": "CLIPTextEncode"},
            "widgets_values": [DEFAULT_NEGATIVE],
        },
        {
            "id": 6,
            "type": "EmptyLatentImage",
            "title": "图像尺寸与张数 (Size & Batch)",
            "pos": [420, 500],
            "size": [320, 130],
            "flags": {},
            "order": 6,
            "mode": 0,
            "inputs": [
                {
                    "name": "width",
                    "type": "INT",
                    "widget": {"name": "width"},
                    "label": "图像宽度 (Width)",
                    "link": None,
                },
                {
                    "name": "height",
                    "type": "INT",
                    "widget": {"name": "height"},
                    "label": "图像高度 (Height)",
                    "link": None,
                },
                {
                    "name": "batch_size",
                    "type": "INT",
                    "widget": {"name": "batch_size"},
                    "label": "生成张数 (Batch Size)",
                    "link": None,
                },
            ],
            "outputs": [{"name": "LATENT", "type": "LATENT", "links": [6]}],
            "properties": {"Node name for S&R": "EmptyLatentImage"},
            "widgets_values": [1024, 1024, 1],
        },
        {
            "id": 7,
            "type": "KSampler",
            "title": "采样参数 (Sampler)",
            "pos": [900, 80],
            "size": [320, 290],
            "flags": {},
            "order": 7,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 1},
                {"name": "positive", "type": "CONDITIONING", "link": 4},
                {"name": "negative", "type": "CONDITIONING", "link": 5},
                {"name": "latent_image", "type": "LATENT", "link": 6},
                {
                    "name": "seed",
                    "type": "INT",
                    "widget": {"name": "seed"},
                    "label": "随机种子 (Seed)",
                    "link": None,
                },
                {
                    "name": "steps",
                    "type": "INT",
                    "widget": {"name": "steps"},
                    "label": "采样步数 (Turbo 建议 10 / Aesthetic 建议 30)",
                    "link": None,
                },
                {
                    "name": "cfg",
                    "type": "FLOAT",
                    "widget": {"name": "cfg"},
                    "label": "引导系数 CFG (Turbo 1.0 / Aesthetic 4.0)",
                    "link": None,
                },
            ],
            "outputs": [{"name": "LATENT", "type": "LATENT", "links": [8]}],
            "properties": {"Node name for S&R": "KSampler"},
            "widgets_values": [
                1024001,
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
            "pos": [1260, 120],
            "size": [210, 50],
            "flags": {},
            "order": 8,
            "mode": 0,
            "inputs": [
                {"name": "samples", "type": "LATENT", "link": 8},
                {"name": "vae", "type": "VAE", "link": 7},
            ],
            "outputs": [{"name": "IMAGE", "type": "IMAGE", "links": [9]}],
            "properties": {"Node name for S&R": "VAEDecode"},
            "widgets_values": [],
        },
        {
            "id": 9,
            "type": "SaveImage",
            "title": "生成成品 (Output)",
            "pos": [1500, 80],
            "size": [360, 360],
            "flags": {},
            "order": 9,
            "mode": 0,
            "inputs": [{"name": "images", "type": "IMAGE", "link": 9}],
            "outputs": [],
            "properties": {"Node name for S&R": "SaveImage"},
            "widgets_values": ["AIStudio_Anima"],
        },
    ]

    links: list[list[Any]] = [
        [2, 2, 0, 4, 0, "CLIP"],
        [3, 2, 0, 5, 0, "CLIP"],
        [4, 4, 0, 7, 1, "CONDITIONING"],
        [5, 5, 0, 7, 2, "CONDITIONING"],
        [6, 6, 0, 7, 3, "LATENT"],
        [7, 3, 0, 8, 1, "VAE"],
        [8, 7, 0, 8, 0, "LATENT"],
        [9, 8, 0, 9, 0, "IMAGE"],
    ]

    linear_inputs: list[list[Any]] = [
        [1, "unet_name"],
        [4, "text"],
        [5, "text"],
    ]

    if include_optional_lora:
        nodes.append(
            {
                "id": 10,
                "type": "AIStudioOptionalLora",
                "title": "可选角色/画风 LoRA (Anima 专属)",
                "pos": [40, 500],
                "size": [320, 110],
                "flags": {},
                "order": 3,
                "mode": 0,
                "inputs": [
                    {"name": "model", "type": "MODEL", "link": 10},
                    {
                        "name": "lora_name",
                        "type": "COMBO",
                        "widget": {"name": "lora_name"},
                        "label": "可选 Anima LoRA (未选则直通原模型)",
                        "link": None,
                    },
                    {
                        "name": "strength_model",
                        "type": "FLOAT",
                        "widget": {"name": "strength_model"},
                        "label": "LoRA 强度 (0.0 ~ 1.5)",
                        "link": None,
                    },
                ],
                "outputs": [{"name": "MODEL", "type": "MODEL", "links": [1]}],
                "properties": {"Node name for S&R": "AIStudioOptionalLora"},
                "widgets_values": [NONE_LORA_LABEL, 0.8],
            }
        )
        links.insert(0, [10, 1, 0, 10, 0, "MODEL"])
        links.insert(1, [1, 10, 0, 7, 0, "MODEL"])
        linear_inputs.extend([[10, "lora_name"], [10, "strength_model"]])
    else:
        links.insert(0, [1, 1, 0, 7, 0, "MODEL"])

    linear_inputs.extend(
        [
            [6, "width"],
            [6, "height"],
            [6, "batch_size"],
            [7, "steps"],
            [7, "cfg"],
            [7, "seed"],
        ]
    )

    return {
        "last_node_id": 10 if include_optional_lora else 9,
        "last_link_id": 10 if include_optional_lora else 9,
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
