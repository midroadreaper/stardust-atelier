"""Versioned semantic prompt draft (IR v2) and model-specific compilation types."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ..config import APPROVED_MODEL_FAMILIES, validate_model_family

IR_SCHEMA_VERSION = 2
VALID_RATINGS: tuple[str, ...] = ("auto", "safe", "sensitive", "nsfw", "explicit")
VALID_CLOTHING_STATES = ("keep", "sheer", "swimwear", "lingerie", "undressing", "nude")


@dataclass
class TagCapsule:
    """A single bilingual tag or phrase capsule in the unified Prompt Studio."""

    en: str
    zh: str = ""
    weight: float = 1.0
    category: str = "general"
    enabled: bool = True
    source: str = "user"
    group: str = ""
    locked: bool = False

    def normalized_en(self) -> str:
        return " ".join((self.en or "").strip().split())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "TagCapsule":
        return TagCapsule(
            en=str(data.get("en") or "").strip(),
            zh=str(data.get("zh") or "").strip(),
            weight=float(data.get("weight", 1.0)),
            category=str(data.get("category") or "general"),
            enabled=bool(data.get("enabled", True)),
            source=str(data.get("source") or "user"),
            group=str(data.get("group") or ""),
            locked=bool(data.get("locked", False)),
        )


@dataclass
class LoraSelection:
    """Architecture-isolated LoRA reference."""

    name: str
    strength: float = 0.8
    arch: str = "anima"
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "LoraSelection":
        return LoraSelection(
            name=str(data.get("name") or "").strip(),
            strength=float(data.get("strength", 0.8)),
            arch=str(data.get("arch") or "anima"),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class PromptIR:
    """Unified, model-agnostic creative draft (schema v2).

    Unsupported fields for the active model family are preserved intact rather than
    silently discarded so users can switch between approved models without losing work.
    """

    schema_version: int = IR_SCHEMA_VERSION
    model_family: str = "anima"
    preset: str = "aesthetic"
    rating: str = "auto"  # auto | safe | sensitive | nsfw | explicit
    anti_clothing: bool = False
    positive_capsules: list[TagCapsule] = field(default_factory=list)
    positive_freeform: str = ""
    negative_capsules: list[TagCapsule] = field(default_factory=list)
    negative_freeform: str = ""
    style_card_id: str = ""
    character_card_id: str = ""
    loras: list[LoraSelection] = field(default_factory=list)
    width: int = 1024
    height: int = 1024
    batch_size: int = 1
    seed: int = -1
    steps: int | None = None
    cfg: float | None = None
    hires_fix: bool = False
    hires_scale: float = 1.5
    hires_denoise: float = 0.45
    init_image: str = ""
    mask_image: str = ""
    img2img_denoise: float = 0.32
    auto_archive_drive: bool = True
    strip_png_metadata: bool = False
    # Model-specific extension slots preserved across model switches:
    references: list[dict[str, Any]] = field(default_factory=list)
    regions: list[dict[str, Any]] = field(default_factory=list)
    video: dict[str, Any] = field(default_factory=dict)
    clothing_state: str = "keep"

    def __post_init__(self) -> None:
        state = str(self.clothing_state or "keep").strip().lower()
        self.clothing_state = state if state in VALID_CLOTHING_STATES else "keep"
        if self.anti_clothing and self.clothing_state == "keep":
            self.clothing_state = "nude"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "model_family": self.model_family,
            "preset": self.preset,
            "rating": self.rating,
            "anti_clothing": bool(self.anti_clothing),
            "clothing_state": self.clothing_state,
            "positive_capsules": [c.to_dict() for c in self.positive_capsules],
            "positive_freeform": self.positive_freeform,
            "negative_capsules": [c.to_dict() for c in self.negative_capsules],
            "negative_freeform": self.negative_freeform,
            "style_card_id": self.style_card_id,
            "character_card_id": self.character_card_id,
            "loras": [l.to_dict() for l in self.loras],
            "width": int(self.width),
            "height": int(self.height),
            "batch_size": int(self.batch_size),
            "seed": int(self.seed),
            "steps": int(self.steps) if self.steps is not None else None,
            "cfg": float(self.cfg) if self.cfg is not None else None,
            "hires_fix": bool(self.hires_fix),
            "hires_scale": float(self.hires_scale),
            "hires_denoise": float(self.hires_denoise),
            "init_image": self.init_image,
            "mask_image": self.mask_image,
            "img2img_denoise": float(self.img2img_denoise),
            "auto_archive_drive": bool(self.auto_archive_drive),
            "strip_png_metadata": bool(self.strip_png_metadata),
            "references": list(self.references),
            "regions": list(self.regions),
            "video": dict(self.video),
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "PromptIR":
        fam = validate_model_family(str(data.get("model_family") or "anima"))
        steps_raw = data.get("steps")
        cfg_raw = data.get("cfg")
        rating = str(data.get("rating") or "auto").strip().lower()
        if rating not in VALID_RATINGS:
            rating = "auto"
        return PromptIR(
            schema_version=int(data.get("schema_version", IR_SCHEMA_VERSION)),
            model_family=fam,
            preset=str(data.get("preset") or "aesthetic").strip().lower(),
            rating=rating,
            anti_clothing=bool(data.get("anti_clothing", False)),
            clothing_state=str(data.get("clothing_state") or "keep"),
            positive_capsules=[
                TagCapsule.from_dict(x) for x in (data.get("positive_capsules") or []) if isinstance(x, dict)
            ],
            positive_freeform=str(data.get("positive_freeform") or ""),
            negative_capsules=[
                TagCapsule.from_dict(x) for x in (data.get("negative_capsules") or []) if isinstance(x, dict)
            ],
            negative_freeform=str(data.get("negative_freeform") or ""),
            style_card_id=str(data.get("style_card_id") or ""),
            character_card_id=str(data.get("character_card_id") or ""),
            loras=[LoraSelection.from_dict(x) for x in (data.get("loras") or []) if isinstance(x, dict)],
            width=max(256, min(2048, int(data.get("width", 1024)))),
            height=max(256, min(2048, int(data.get("height", 1024)))),
            batch_size=max(1, min(8, int(data.get("batch_size", 1)))),
            seed=int(data.get("seed", -1)),
            steps=int(steps_raw) if steps_raw not in (None, "") else None,
            cfg=float(cfg_raw) if cfg_raw not in (None, "") else None,
            hires_fix=bool(data.get("hires_fix", False)),
            hires_scale=max(1.2, min(1.75, float(data.get("hires_scale", 1.5)))),
            hires_denoise=max(0.25, min(0.65, float(data.get("hires_denoise", 0.45)))),
            init_image=str(data.get("init_image") or "").strip(),
            mask_image=str(data.get("mask_image") or "").strip(),
            img2img_denoise=max(0.10, min(0.98, float(data.get("img2img_denoise", 0.32)))),
            auto_archive_drive=bool(data.get("auto_archive_drive", True)),
            strip_png_metadata=bool(data.get("strip_png_metadata", False)),
            references=list(data.get("references") or []),
            regions=list(data.get("regions") or []),
            video=dict(data.get("video") or {}),
        )


@dataclass
class CompiledPrompt:
    """Output of a model-specific compiler with full transparency logs."""

    model_family: str
    preset: str
    rating_applied: str
    positive: str
    negative: str
    resolved_seed: int
    steps: int
    cfg: float
    width: int
    height: int
    batch_size: int
    active_lora: str | None = None
    active_lora_strength: float = 0.8
    active_loras: list[dict[str, Any]] = field(default_factory=list)
    hires_fix: bool = False
    hires_scale: float = 1.5
    hires_denoise: float = 0.45
    init_image: str = ""
    mask_image: str = ""
    img2img_denoise: float = 0.32
    active_references: list[dict[str, Any]] = field(default_factory=list)
    video_config: dict[str, Any] = field(default_factory=dict)
    removed_negatives: list[dict[str, str]] = field(default_factory=list)
    rewrites: list[dict[str, str]] = field(default_factory=list)
    clothing_conflicts: list[str] = field(default_factory=list)
    dynamic_expansions: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    clothing_state_applied: str = "keep"
    negative_ignored: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def supported_model_cards() -> list[dict[str, Any]]:
    """Return metadata for the strictly locked 6 approved model families."""
    return [
        {
            "id": "anima",
            "title": "Anima",
            "subtitle": "官方无审查二次元 (Aesthetic v1.1 / Turbo v1.2b)",
            "active": True,
            "stage": "阶段 1B-2 已就绪",
            "presets": [
                {"id": "aesthetic", "label": "Aesthetic v1.1 精画 (30步)", "steps": 30, "cfg": 4.0},
                {"id": "turbo", "label": "Turbo v1.2b 极速 (10步)", "steps": 10, "cfg": 1.0},
            ],
        },
        {
            "id": "illustrious-xl",
            "title": "Illustrious XL",
            "subtitle": "WAI-NSFW-illustrious v17.0 · 日系无审查 & 角色 LoRA 标杆",
            "active": True,
            "stage": "阶段 3 已就绪",
            "presets": [
                {"id": "wai_v17", "label": "WAI v17.0 精画 (28步 · Euler a)", "steps": 28, "cfg": 6.0},
                {"id": "wai_v17_fast", "label": "WAI v17.0 快速 (18步 · Euler a)", "steps": 18, "cfg": 5.5},
            ],
        },
        {
            "id": "moss-image",
            "title": "MOSS-Image",
            "subtitle": "5B DiT + Qwen3.5-9B · 直接听懂中文长句与复杂构图 (DeBand INT8)",
            "active": True,
            "stage": "阶段 3B 已就绪",
            "presets": [
                {"id": "deband_quality", "label": "DeBand 精画 (25步 · ER-SDE)", "steps": 25, "cfg": 2.5},
                {"id": "deband_fast", "label": "DeBand 极速 (10步 · DMD)", "steps": 10, "cfg": 2.5},
            ],
        },
        {
            "id": "krea-2",
            "title": "Krea 2",
            "subtitle": "12B DiT + Qwen3-VL-4B · 电影级写实摄影光影 & 跨模型二采 (INT8)",
            "active": True,
            "stage": "阶段 3C 已就绪",
            "presets": [
                {"id": "turbo_int8", "label": "Turbo 极速摄影 (8步 · CFG 1.0)", "steps": 8, "cfg": 1.0},
                {"id": "raw_int8", "label": "Raw 未蒸馏精画 (28步 · CFG 3.5)", "steps": 28, "cfg": 3.5},
            ],
        },
        {
            "id": "qwen-image-2.1",
            "title": "Qwen-Image-2.1",
            "subtitle": "Omni v0.2 社区无审查 · 多图融合 / 改图 / 破次元壁 (最多 10 图)",
            "active": True,
            "stage": "阶段 3D 已就绪",
            "presets": [
                {"id": "omni_turbo_8step", "label": "Omni Turbo 8步主力 (CFG 1.0)", "steps": 8, "cfg": 1.0},
                {"id": "omni_turbo_4step", "label": "Omni Turbo 4步极速 (CFG 1.0)", "steps": 4, "cfg": 1.0},
                {"id": "omni_quality", "label": "Omni 35步未蒸馏精画 (CFG 5.0)", "steps": 35, "cfg": 5.0},
            ],
        },
        {
            "id": "minimax-h3-video",
            "title": "MiniMax H3 Video",
            "subtitle": "33B 全模态视频 + 32kHz 立体声 · TriPRISM 8步无审查 (T2V / I2V / 首尾帧 / Ref2V)",
            "active": True,
            "stage": "阶段 5 已就绪",
            "presets": [
                {"id": "triprism_8step", "label": "TriPRISM 8步主力 (720p · 5秒 · 立体声)", "steps": 8, "cfg": 1.0},
                {"id": "triprism_fast_preview", "label": "TriPRISM 极速预览 (480p · 3秒 · 省算力)", "steps": 8, "cfg": 1.0},
                {"id": "triprism_12step_hq", "label": "TriPRISM 12步精炼 (704p · 5秒 · 高清)", "steps": 12, "cfg": 1.0},
            ],
        },
    ]


assert tuple(c["id"] for c in supported_model_cards()) == APPROVED_MODEL_FAMILIES
