"""MOSS-Image (5B DiT + Qwen3.5-9B + FLUX.2 VAE) ComfyUI API prompt & App Mode workflow builder.

Follows ComfyUI App Mode invariants strictly:
- NEVER injects a `widgets` key onto node dictionaries.
- Uses native ComfyUI 0.46 core nodes only (`UNETLoader`, `CLIPLoader(type="moss_image")`,
  `VAELoader(flux2-vae)`, `SkipLayerGuidanceDiTSimple(single_layers="22")`,
  `EmptyFlux2LatentImage`, `KSampler(er_sde/simple)`).
- Prompt Enhancer (`TextGenerate`) is intentionally omitted so raw natural-language Chinese/English
  prompts go directly to the uncensored DiT without upstream VLM refusal.
"""

from __future__ import annotations

import random
from typing import Any

from .anima_workflow import NONE_LORA_LABEL

MOSS_DEFAULT_NEGATIVE = "worst quality, bad anatomy, watermark, jpeg artifact"

MOSS_PRESETS: dict[str, dict[str, Any]] = {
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


def _align16(v: int) -> int:
    return max(512, min(2048, (int(v) // 16) * 16))


def _safe_hires_scale(width: int, height: int, requested_scale: float) -> float:
    scale = max(1.2, min(1.65, float(requested_scale)))
    max_side = max(int(width), int(height))
    if max_side * scale > 1792:
        scale = max(1.1, round(1792.0 / float(max_side), 2))
    return round(scale, 2)


def _clean_rel_img(path: str | None) -> str:
    clean = str(path or "").strip().replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/"):
        return ""
    return clean


def build_moss_api_prompt(
    *,
    prompt: str,
    negative_prompt: str = MOSS_DEFAULT_NEGATIVE,
    preset: str = "deband_quality",
    width: int = 1024,
    height: int = 1024,
    batch_size: int = 1,
    seed: int | None = None,
    steps: int | None = None,
    cfg: float | None = None,
    lora_name: str | None = None,
    lora_strength: float = 0.8,
    loras: list[dict[str, Any]] | None = None,
    init_image: str | None = None,
    mask_image: str | None = None,
    img2img_denoise: float = 0.35,
    hires_fix: bool = False,
    hires_scale: float = 1.4,
    hires_denoise: float = 0.42,
    filename_prefix: str = "AIStudio_MOSS",
) -> dict[str, Any]:
    """Build a ComfyUI `/prompt` API graph for MOSS-Image (DeBand INT8, pixel img2img/inpaint, multi-LoRA, optional Hires Fix)."""
    cfg_p = MOSS_PRESETS.get(preset, MOSS_PRESETS["deband_quality"])
    actual_seed = seed if (seed is not None and seed >= 0) else random.randint(1, 2**50)
    actual_steps = int(steps) if steps is not None else int(cfg_p["steps"])
    actual_cfg = float(cfg) if cfg is not None else float(cfg_p["cfg"])
    w16 = _align16(width)
    h16 = _align16(height)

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
                "clip_name": "qwen3.5_9b_int8_convrot.safetensors",
                "type": "moss_image",
                "device": "default",
            },
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {
                "vae_name": "flux2-vae.safetensors",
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
            "class_type": "EmptyFlux2LatentImage",
            "inputs": {
                "width": w16,
                "height": h16,
                "batch_size": int(batch_size),
            },
        },
        "15": {
            "class_type": "SkipLayerGuidanceDiTSimple",
            "inputs": {
                "model": ["1", 0],
                "double_layers": "",
                "single_layers": str(cfg_p["slg_layers"]),
                "start_percent": float(cfg_p["slg_start"]),
                "end_percent": float(cfg_p["slg_end"]),
            },
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["15", 0],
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

    graph["15"]["inputs"]["model"] = model_ref
    slg_ref: list[Any] = ["15", 0]

    clean_init = _clean_rel_img(init_image)
    if clean_init:
        dn_init = round(max(0.10, min(0.98, float(img2img_denoise))), 2)
        graph["30"] = {"class_type": "LoadImage", "inputs": {"image": clean_init}}
        graph["31"] = {
            "class_type": "ImageScale",
            "inputs": {
                "image": ["30", 0],
                "upscale_method": "lanczos",
                "width": w16,
                "height": h16,
                "crop": "disabled",
            },
        }
        graph["32"] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": ["31", 0], "vae": ["3", 0]},
        }
        latent_ref: list[Any] = ["32", 0]
        clean_mask = _clean_rel_img(mask_image)
        if clean_mask:
            graph["33"] = {"class_type": "LoadImage", "inputs": {"image": clean_mask}}
            graph["34"] = {
                "class_type": "ImageScale",
                "inputs": {
                    "image": ["33", 0],
                    "upscale_method": "bilinear",
                    "width": w16,
                    "height": h16,
                    "crop": "disabled",
                },
            }
            graph["35"] = {"class_type": "ImageToMask", "inputs": {"image": ["34", 0], "channel": "red"}}
            graph["36"] = {"class_type": "GrowMask", "inputs": {"mask": ["35", 0], "expand": 8, "tapered_corners": True}}
            graph["37"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["32", 0], "mask": ["36", 0]}}
            latent_ref = ["37", 0]
        graph["7"]["inputs"]["latent_image"] = latent_ref
        graph["7"]["inputs"]["denoise"] = dn_init

    if hires_fix:
        eff_scale = _safe_hires_scale(w16, h16, hires_scale)
        eff_denoise = round(max(0.25, min(0.60, float(hires_denoise))), 2)
        hires_steps = 8 if preset == "deband_fast" else max(10, min(16, round(actual_steps * 0.55)))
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
                "model": slg_ref,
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


def build_moss_app_mode_workflow(
    *,
    default_preset: str = "deband_quality",
    default_prompt: str = (
        "一幅电影感十足的日系精致插画：一位拥有蓝紫色长卷发、粉金异色瞳和绒毛猫耳的少女，"
        "身穿宽松露肩白衬衫靠在午后阳光洒满的木质窗台边回眸微笑，百叶窗的斑驳斜影落在她的肩颈与发丝上，"
        "白色轻纱窗帘随微风飘动，空气中漂浮着金色微尘光斑，浅景深构图，极其通透细腻的画集质感。"
    ),
    include_optional_lora: bool = True,
) -> dict[str, Any]:
    """Build a beginner-friendly ComfyUI App Mode (Linear Mode) workflow JSON for MOSS-Image."""
    cfg_p = MOSS_PRESETS.get(default_preset, MOSS_PRESETS["deband_quality"])
    model_out_link = 10 if include_optional_lora else 12

    nodes: list[dict[str, Any]] = [
        {
            "id": 1,
            "type": "UNETLoader",
            "title": "主模型 (MOSS-Image DeBand INT8)",
            "pos": [40, 80],
            "size": [340, 90],
            "flags": {},
            "order": 0,
            "mode": 0,
            "inputs": [
                {
                    "name": "unet_name",
                    "type": "COMBO",
                    "widget": {"name": "unet_name"},
                    "label": "MOSS-Image 版本 (DeBand 25步精画 / Fast 10步极速)",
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
            "title": "文本编码器 (Qwen3.5-9B INT8)",
            "pos": [40, 210],
            "size": [340, 110],
            "flags": {},
            "order": 1,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "CLIP", "type": "CLIP", "links": [2, 3]}],
            "properties": {"Node name for S&R": "CLIPLoader"},
            "widgets_values": ["qwen3.5_9b_int8_convrot.safetensors", "moss_image", "default"],
        },
        {
            "id": 3,
            "type": "VAELoader",
            "title": "VAE 解码器 (FLUX.2 VAE)",
            "pos": [40, 360],
            "size": [340, 70],
            "flags": {},
            "order": 2,
            "mode": 0,
            "inputs": [],
            "outputs": [{"name": "VAE", "type": "VAE", "links": [7]}],
            "properties": {"Node name for S&R": "VAELoader"},
            "widgets_values": ["flux2-vae.safetensors"],
        },
        {
            "id": 15,
            "type": "SkipLayerGuidanceDiTSimple",
            "title": "SLG 细节增强 (官方推荐第 22 层)",
            "pos": [40, 580],
            "size": [340, 130],
            "flags": {},
            "order": 4,
            "mode": 0,
            "inputs": [{"name": "model", "type": "MODEL", "link": 12}],
            "outputs": [{"name": "MODEL", "type": "MODEL", "links": [1]}],
            "properties": {"Node name for S&R": "SkipLayerGuidanceDiTSimple"},
            "widgets_values": ["", str(cfg_p["slg_layers"]), float(cfg_p["slg_start"]), float(cfg_p["slg_end"])],
        },
        {
            "id": 4,
            "type": "CLIPTextEncode",
            "title": "正向提示词 (直接写流利中文或英文长句)",
            "pos": [430, 80],
            "size": [430, 220],
            "flags": {},
            "order": 5,
            "mode": 0,
            "inputs": [
                {"name": "clip", "type": "CLIP", "link": 2},
                {
                    "name": "text",
                    "type": "STRING",
                    "widget": {"name": "text"},
                    "label": "正向提示词 (支持直接写中文大白话长句子)",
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
            "pos": [430, 340],
            "size": [430, 120],
            "flags": {},
            "order": 6,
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
            "widgets_values": [MOSS_DEFAULT_NEGATIVE],
        },
        {
            "id": 6,
            "type": "EmptyFlux2LatentImage",
            "title": "图像尺寸与张数 (16 像素对齐)",
            "pos": [430, 500],
            "size": [320, 130],
            "flags": {},
            "order": 7,
            "mode": 0,
            "inputs": [
                {"name": "width", "type": "INT", "widget": {"name": "width"}, "label": "图像宽度 (Width)", "link": None},
                {"name": "height", "type": "INT", "widget": {"name": "height"}, "label": "图像高度 (Height)", "link": None},
                {"name": "batch_size", "type": "INT", "widget": {"name": "batch_size"}, "label": "生成张数 (Batch Size)", "link": None},
            ],
            "outputs": [{"name": "LATENT", "type": "LATENT", "links": [6]}],
            "properties": {"Node name for S&R": "EmptyFlux2LatentImage"},
            "widgets_values": [1024, 1024, 1],
        },
        {
            "id": 7,
            "type": "KSampler",
            "title": "采样参数 (ER-SDE · CFG 2.5)",
            "pos": [910, 80],
            "size": [320, 290],
            "flags": {},
            "order": 8,
            "mode": 0,
            "inputs": [
                {"name": "model", "type": "MODEL", "link": 1},
                {"name": "positive", "type": "CONDITIONING", "link": 4},
                {"name": "negative", "type": "CONDITIONING", "link": 5},
                {"name": "latent_image", "type": "LATENT", "link": 6},
                {"name": "seed", "type": "INT", "widget": {"name": "seed"}, "label": "随机种子 (Seed)", "link": None},
                {"name": "steps", "type": "INT", "widget": {"name": "steps"}, "label": "采样步数 (DeBand 25 / Fast 10)", "link": None},
                {"name": "cfg", "type": "FLOAT", "widget": {"name": "cfg"}, "label": "引导系数 CFG (推荐 2.5)", "link": None},
            ],
            "outputs": [{"name": "LATENT", "type": "LATENT", "links": [8]}],
            "properties": {"Node name for S&R": "KSampler"},
            "widgets_values": [
                20261221,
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
            "order": 9,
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
            "order": 10,
            "mode": 0,
            "inputs": [{"name": "images", "type": "IMAGE", "link": 9}],
            "outputs": [],
            "properties": {"Node name for S&R": "SaveImage"},
            "widgets_values": ["AIStudio_MOSS"],
        },
    ]

    links: list[list[Any]] = [
        [1, 15, 0, 7, 0, "MODEL"],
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
                "title": "可选 MOSS-Image 专属 LoRA",
                "pos": [40, 460],
                "size": [340, 100],
                "flags": {},
                "order": 3,
                "mode": 0,
                "inputs": [
                    {"name": "model", "type": "MODEL", "link": 10},
                    {
                        "name": "lora_name",
                        "type": "COMBO",
                        "widget": {"name": "lora_name"},
                        "label": "可选 MOSS LoRA (未选则直通原模型)",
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
                "outputs": [{"name": "MODEL", "type": "MODEL", "links": [12]}],
                "properties": {"Node name for S&R": "AIStudioOptionalLora"},
                "widgets_values": [NONE_LORA_LABEL, 0.8],
            }
        )
        links.insert(0, [10, 1, 0, 10, 0, "MODEL"])
        links.insert(1, [12, 10, 0, 15, 0, "MODEL"])
        linear_inputs.extend([[10, "lora_name"], [10, "strength_model"]])
    else:
        links.insert(0, [12, 1, 0, 15, 0, "MODEL"])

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
