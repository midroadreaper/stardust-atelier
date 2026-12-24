"""Illustrious XL (WAI-NSFW-illustrious-SDXL v17.0) ComfyUI API prompt & App Mode workflow builder.

Follows ComfyUI App Mode invariants strictly:
- NEVER injects a `widgets` key onto node dictionaries.
- Uses standard native SDXL `CheckpointLoaderSimple` + `CLIPSetLastLayer(stop_at_clip_layer=-2)`
  (Clip Skip 2, officially recommended by WAI0731 for crisp anime eyes, linework, and tag adherence)
  + `AIStudioOptionalLora` strictly scoped to `models/loras/sdxl_illustrious/`.
"""

from __future__ import annotations

import random
from typing import Any

from .anima_workflow import NONE_LORA_LABEL

ILLUSTRIOUS_DEFAULT_NEGATIVE = (
    "bad quality, worst quality, worst detail, sketch, censor, mosaic censoring, bar censor, "
    "bad anatomy, extra digits, blurry, watermark, signature"
)

ILLUSTRIOUS_PRESETS: dict[str, dict[str, Any]] = {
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


def _safe_hires_scale(width: int, height: int, requested_scale: float) -> float:
    scale = max(1.2, min(1.75, float(requested_scale)))
    max_side = max(int(width), int(height))
    if max_side * scale > 1920:
        scale = max(1.1, round(1920.0 / float(max_side), 2))
    return round(scale, 2)


def build_illustrious_api_prompt(
    *,
    prompt: str,
    negative_prompt: str = ILLUSTRIOUS_DEFAULT_NEGATIVE,
    preset: str = "wai_v17",
    width: int = 896,
    height: int = 1152,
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
    filename_prefix: str = "AIStudio_Illustrious_WAI17",
) -> dict[str, Any]:
    """Build a ComfyUI `/prompt` API graph for Illustrious XL (WAI v17.0, Clip Skip 2, multi-LoRA, optional Hires Fix)."""
    cfg_p = ILLUSTRIOUS_PRESETS.get(preset, ILLUSTRIOUS_PRESETS["wai_v17"])
    actual_seed = seed if (seed is not None and seed >= 0) else random.randint(1, 2**50)
    actual_steps = int(steps) if steps is not None else int(cfg_p["steps"])
    actual_cfg = float(cfg) if cfg is not None else float(cfg_p["cfg"])

    graph: dict[str, Any] = {
        "1": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {
                "ckpt_name": cfg_p["ckpt_name"],
            },
        },
        "2": {
            "class_type": "CLIPSetLastLayer",
            "inputs": {
                "clip": ["1", 1],
                "stop_at_clip_layer": int(cfg_p["clip_skip"]),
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
                "vae": ["1", 2],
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
    clip_ref: list[Any] = ["2", 0]
    for idx, item in enumerate(lora_items[:8]):
        nid = str(10 + idx) if idx < 3 else str(100 + idx)
        st = float(item["strength"])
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

    if hires_fix:
        eff_scale = _safe_hires_scale(width, height, hires_scale)
        eff_denoise = round(max(0.25, min(0.65, float(hires_denoise))), 2)
        hires_steps = max(12, min(20, round(actual_steps * 0.6)))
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
                "vae": ["1", 2],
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
                "vae": ["1", 2],
            },
        }
        graph["9"]["inputs"]["images"] = ["23", 0]

    return graph


def build_illustrious_app_mode_workflow(
    *,
    default_preset: str = "wai_v17",
    default_prompt: str = (
        "masterpiece, best quality, amazing quality, very aesthetic, absurdres, "
        "1girl, solo, blue-purple wavy hair, starry night sky, soft rim light, detailed eyes"
    ),
    include_optional_lora: bool = True,
) -> dict[str, Any]:
    """Build a beginner-friendly ComfyUI App Mode (Linear Mode) workflow JSON for WAI Illustrious v17."""
    cfg_p = ILLUSTRIOUS_PRESETS.get(default_preset, ILLUSTRIOUS_PRESETS["wai_v17"])
    model_out_link = 10 if include_optional_lora else 1

    nodes: list[dict[str, Any]] = [
        {
            "id": 1,
            "type": "CheckpointLoaderSimple",
            "title": "主模型 (Illustrious WAI v17.0)",
            "pos": [40, 80],
            "size": [340, 100],
            "flags": {},
            "order": 0,
            "mode": 0,
            "inputs": [
                {
                    "name": "ckpt_name",
                    "type": "COMBO",
                    "widget": {"name": "ckpt_name"},
                    "label": "Illustrious Checkpoint 模型",
                    "link": None,
                }
            ],
            "outputs": [
                {"name": "MODEL", "type": "MODEL", "links": [model_out_link]},
                {"name": "CLIP", "type": "CLIP", "links": [11]},
                {"name": "VAE", "type": "VAE", "links": [7]},
            ],
            "properties": {"Node name for S&R": "CheckpointLoaderSimple"},
            "widgets_values": [cfg_p["ckpt_name"]],
        },
        {
            "id": 2,
            "type": "CLIPSetLastLayer",
            "title": "CLIP 跳过层 (Clip Skip -2)",
            "pos": [40, 220],
            "size": [320, 70],
            "flags": {},
            "order": 1,
            "mode": 0,
            "inputs": [{"name": "clip", "type": "CLIP", "link": 11}],
            "outputs": [{"name": "CLIP", "type": "CLIP", "links": [2, 3]}],
            "properties": {"Node name for S&R": "CLIPSetLastLayer"},
            "widgets_values": [cfg_p["clip_skip"]],
        },
        {
            "id": 4,
            "type": "CLIPTextEncode",
            "title": "正向提示词 (Positive Prompt)",
            "pos": [430, 80],
            "size": [420, 200],
            "flags": {},
            "order": 3,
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
            "pos": [430, 320],
            "size": [420, 140],
            "flags": {},
            "order": 4,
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
            "widgets_values": [ILLUSTRIOUS_DEFAULT_NEGATIVE],
        },
        {
            "id": 6,
            "type": "EmptyLatentImage",
            "title": "图像尺寸与张数 (Size & Batch)",
            "pos": [430, 500],
            "size": [320, 130],
            "flags": {},
            "order": 5,
            "mode": 0,
            "inputs": [
                {"name": "width", "type": "INT", "widget": {"name": "width"}, "label": "图像宽度 (Width)", "link": None},
                {"name": "height", "type": "INT", "widget": {"name": "height"}, "label": "图像高度 (Height)", "link": None},
                {"name": "batch_size", "type": "INT", "widget": {"name": "batch_size"}, "label": "生成张数 (Batch Size)", "link": None},
            ],
            "outputs": [{"name": "LATENT", "type": "LATENT", "links": [6]}],
            "properties": {"Node name for S&R": "EmptyLatentImage"},
            "widgets_values": [896, 1152, 1],
        },
        {
            "id": 7,
            "type": "KSampler",
            "title": "采样参数 (Euler a · CFG 6.0)",
            "pos": [910, 80],
            "size": [320, 290],
            "flags": {},
            "order": 6,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 1},
                {"name": "positive", "type": "CONDITIONING", "link": 4},
                {"name": "negative", "type": "CONDITIONING", "link": 5},
                {"name": "latent_image", "type": "LATENT", "link": 6},
                {"name": "seed", "type": "INT", "widget": {"name": "seed"}, "label": "随机种子 (Seed)", "link": None},
                {"name": "steps", "type": "INT", "widget": {"name": "steps"}, "label": "采样步数 (推荐 24-30)", "link": None},
                {"name": "cfg", "type": "FLOAT", "widget": {"name": "cfg"}, "label": "引导系数 CFG (推荐 5.5-7.0)", "link": None},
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
            "pos": [1270, 120],
            "size": [210, 50],
            "flags": {},
            "order": 7,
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
            "pos": [1510, 80],
            "size": [360, 360],
            "flags": {},
            "order": 8,
            "mode": 0,
            "inputs": [{"name": "images", "type": "IMAGE", "link": 9}],
            "outputs": [],
            "properties": {"Node name for S&R": "SaveImage"},
            "widgets_values": ["AIStudio_Illustrious_WAI17"],
        },
    ]

    links: list[list[Any]] = [
        [11, 1, 1, 2, 0, "CLIP"],
        [2, 2, 0, 4, 0, "CLIP"],
        [3, 2, 0, 5, 0, "CLIP"],
        [4, 4, 0, 7, 1, "CONDITIONING"],
        [5, 5, 0, 7, 2, "CONDITIONING"],
        [6, 6, 0, 7, 3, "LATENT"],
        [7, 1, 2, 8, 1, "VAE"],
        [8, 7, 0, 8, 0, "LATENT"],
        [9, 8, 0, 9, 0, "IMAGE"],
    ]

    linear_inputs: list[list[Any]] = [
        [1, "ckpt_name"],
        [4, "text"],
        [5, "text"],
    ]

    if include_optional_lora:
        nodes.append(
            {
                "id": 10,
                "type": "AIStudioOptionalLora",
                "title": "可选角色/画风 LoRA (Illustrious SDXL 专属)",
                "pos": [40, 340],
                "size": [340, 110],
                "flags": {},
                "order": 2,
                "mode": 0,
                "inputs": [
                    {"name": "model", "type": "MODEL", "link": 10},
                    {
                        "name": "lora_name",
                        "type": "COMBO",
                        "widget": {"name": "lora_name"},
                        "label": "可选 Illustrious LoRA (未选则直通原模型)",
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
        "last_link_id": 11,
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
