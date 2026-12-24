"""Compile IR v2 with model-specific defaults and transparent intent rewrites."""

from __future__ import annotations

import random
import re
from typing import Any

from ..anima_workflow import ANIMA_PRESETS, DEFAULT_NEGATIVE
from ..illustrious_workflow import ILLUSTRIOUS_DEFAULT_NEGATIVE, ILLUSTRIOUS_PRESETS
from ..krea2_workflow import KREA2_DEFAULT_NEGATIVE, KREA2_PRESETS
from ..moss_workflow import MOSS_DEFAULT_NEGATIVE, MOSS_PRESETS
from ..minimax_h3_workflow import (
    MINIMAX_H3_DEFAULT_NEGATIVE,
    MINIMAX_H3_MAX_REFS,
    MINIMAX_H3_PRESETS,
    align_h3_dimensions,
    seconds_to_h3_frames,
)
from ..qwen21_workflow import QWEN21_DEFAULT_NEGATIVE, QWEN21_MAX_REFS, QWEN21_PRESETS
from .catalog import CLOTHING_STATES, DEFAULT_CONFLICT_RULES
from .ir import CompiledPrompt, PromptIR, TagCapsule

_DYNAMIC_BRACES_RE = re.compile(r"\{([^{}]+)\}")
_KEEP_UNDERSCORE_RE = re.compile(r"^(?:score_[0-9]+|@.+)$", re.IGNORECASE)
_ANIMA_SCORE_RE = re.compile(r"^score_[0-9]+(?:_up)?$", re.IGNORECASE)

_CLOTHING = {c["id"]: (c["min_rating"], c["positive_tags"]) for c in CLOTHING_STATES}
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


_QUALITY_TOKENS: frozenset[str] = frozenset(
    {"masterpiece", "best quality", "absurdres", "highres", "score_7", "score_8", "score_9"}
)
_SUBJECT_TOKENS: frozenset[str] = frozenset(
    {"1girl", "2girls", "3girls", "1boy", "2boys", "solo", "1girl and 1boy", "multiple girls"}
)


def expand_dynamic_syntax(text: str, rng: random.Random) -> tuple[str, list[dict[str, str]]]:
    """Deterministically expand `{a|b|c}` wildcard choices using `rng`."""
    log: list[dict[str, str]] = []
    cur = text or ""
    for _ in range(8):
        m = _DYNAMIC_BRACES_RE.search(cur)
        if not m:
            break
        raw_expr = m.group(0)
        options = [opt.strip() for opt in m.group(1).split("|") if opt.strip()]
        chosen = rng.choice(options) if options else ""
        log.append({"expr": raw_expr, "chosen": chosen})
        cur = cur[: m.start()] + chosen + cur[m.end() :]
    return cur, log


def normalize_anima_token(token: str) -> str:
    """Convert Danbooru underscores to spaces for Qwen3-0.6B while preserving `score_N` and `@artist`."""
    cleaned = " ".join((token or "").strip().split())
    if not cleaned:
        return ""
    words = []
    for part in cleaned.split(" "):
        if _KEEP_UNDERSCORE_RE.match(part):
            words.append(part.lower() if part.lower().startswith("score_") else part)
        elif "_" in part and not part.startswith("http"):
            words.append(part.replace("_", " "))
        else:
            words.append(part)
    return " ".join(" ".join(words).split())


def normalize_illustrious_token(token: str) -> str:
    """Normalize tags for Illustrious XL (WAI v17): spaces instead of underscores, bare artist names (strip `@`), drop Pony/Anima `score_N`."""
    cleaned = " ".join((token or "").strip().split())
    if not cleaned:
        return ""
    if _ANIMA_SCORE_RE.match(cleaned):
        return ""
    words = []
    for part in cleaned.split(" "):
        if _ANIMA_SCORE_RE.match(part):
            continue
        if part.startswith("@") and len(part) > 1:
            part = part[1:]
        if "_" in part and not part.startswith("http"):
            words.append(part.replace("_", " "))
        else:
            words.append(part)
    return " ".join(" ".join(words).split())


def format_weighted_capsule(cap: TagCapsule, normalize_fn=normalize_anima_token) -> str:
    base = normalize_fn(cap.normalized_en())
    if not base:
        return ""
    w = round(float(cap.weight), 2)
    if abs(w - 1.0) < 0.01:
        return base
    return f"({base}:{w:.2f})"


def _split_csv_tokens(text: str) -> list[str]:
    out: list[str] = []
    for seg in (text or "").replace("\n", ",").replace("，", ",").split(","):
        s = seg.strip()
        if s:
            out.append(s)
    return out


def _dedup_preserve_order(tokens: list[str]) -> list[str]:
    seen: set[str] = set()
    res: list[str] = []
    for tok in tokens:
        key = tok.strip().lower()
        if key and key not in seen:
            seen.add(key)
            res.append(tok.strip())
    return res


def prune_conflicting_negatives(
    positive_text: str,
    negative_tokens: list[str],
    rules: list[dict[str, Any]] | None = None,
) -> tuple[list[str], list[dict[str, str]]]:
    """Remove negative tokens that contradict explicit positive intent."""
    pos_low = (positive_text or "").lower()
    active_rules = rules if rules is not None else DEFAULT_CONFLICT_RULES
    prune_map: dict[str, str] = {}

    for rule in active_rules:
        triggers = [t.lower() for t in (rule.get("positive_triggers") or [])]
        matched_trigger = next((t for t in triggers if t and t in pos_low), None)
        if not matched_trigger:
            continue
        reason = str(rule.get("reason") or f"与正向词 '{matched_trigger}' 冲突")
        for neg_kw in rule.get("prune_negatives") or []:
            prune_map[neg_kw.lower()] = reason

    kept: list[str] = []
    removed: list[dict[str, str]] = []
    for tok in negative_tokens:
        bare = tok.strip().strip("()").split(":")[0].strip().lower()
        hit_reason = None
        for kw, reason in prune_map.items():
            if bare == kw or kw in bare:
                hit_reason = reason
                break
        if hit_reason:
            removed.append({"token": tok, "reason": hit_reason})
        else:
            kept.append(tok)
    return kept, removed


def compile_prompt(
    ir: PromptIR,
    *,
    conflict_rules: list[dict[str, Any]] | None = None,
) -> CompiledPrompt:
    """Compile a unified `PromptIR` into an Anima-ordered `CompiledPrompt`."""
    resolved_seed = ir.seed if ir.seed >= 0 else random.randint(1, 2**50)
    rng = random.Random(resolved_seed)
    rewrites: list[dict[str, str]] = []
    expansions: list[dict[str, str]] = []

    is_illustrious = ir.model_family == "illustrious-xl"
    is_moss = ir.model_family == "moss-image"
    is_krea2 = ir.model_family == "krea-2"
    is_qwen21 = ir.model_family == "qwen-image-2.1"
    is_h3_video = ir.model_family == "minimax-h3-video"
    is_nl_model = is_moss or is_krea2 or is_qwen21 or is_h3_video
    norm_fn = normalize_illustrious_token if (is_illustrious or is_nl_model) else normalize_anima_token

    if is_illustrious:
        preset_key = ir.preset if ir.preset in ILLUSTRIOUS_PRESETS else "wai_v17"
        preset_cfg = ILLUSTRIOUS_PRESETS[preset_key]
    elif is_moss:
        preset_key = ir.preset if ir.preset in MOSS_PRESETS else "deband_quality"
        preset_cfg = MOSS_PRESETS[preset_key]
    elif is_krea2:
        preset_key = ir.preset if ir.preset in KREA2_PRESETS else "turbo_int8"
        preset_cfg = KREA2_PRESETS[preset_key]
    elif is_qwen21:
        preset_key = ir.preset if ir.preset in QWEN21_PRESETS else "omni_turbo_8step"
        preset_cfg = QWEN21_PRESETS[preset_key]
    elif is_h3_video:
        preset_key = ir.preset if ir.preset in MINIMAX_H3_PRESETS else "triprism_8step"
        preset_cfg = MINIMAX_H3_PRESETS[preset_key]
    else:
        preset_key = ir.preset if ir.preset in ANIMA_PRESETS else "aesthetic"
        preset_cfg = ANIMA_PRESETS[preset_key]
    steps = ir.steps if ir.steps is not None else int(preset_cfg["steps"])
    cfg = max(0.5, min(20.0, float(ir.cfg if ir.cfg is not None else preset_cfg["cfg"])))

    warnings, negative_ignored = _compile_warnings(ir.model_family, cfg, ir.references, ir.regions, ir.video)
    expanded_caps = []
    for cap in ir.positive_capsules:
        if cap.enabled:
            text, log = expand_dynamic_syntax(cap.en, rng)
            expansions.extend(log)
            expanded_caps.append((text, cap))
    free, log = expand_dynamic_syntax(ir.positive_freeform, rng)
    expansions.extend(log)
    clothing, rating_applied, rating_pos, rating_neg, cleaned_free_pos, expanded_caps = _resolve_intent(
        ir.clothing_state, ir.anti_clothing, ir.rating, free, expanded_caps, rewrites
    )

    quality_bucket: list[str] = []
    subject_bucket: list[str] = []
    char_bucket: list[str] = []
    detail_bucket: list[str] = []
    clothing_conflicts: list[str] = []

    for expanded_en, cap in expanded_caps:
        formatted = format_weighted_capsule(
            TagCapsule(en=expanded_en, zh=cap.zh, weight=cap.weight, category=cap.category),
            normalize_fn=norm_fn,
        )
        if not formatted:
            continue
        bare = formatted.strip("()").split(":")[0].strip().lower()
        if _conflicting_outfit(formatted, clothing):
            clothing_conflicts.append(formatted)
            rewrites.append({"from": formatted, "to": "(已自动跳过)", "reason": f"与穿着状态 {clothing} 冲突"})
            continue
        if bare in ("explicit", "nsfw", "sensitive", "safe"):
            rating_pos.append(formatted)
        elif bare in _QUALITY_TOKENS or cap.category in ("quality", "画质与构图", "画质元标签"):
            quality_bucket.append(formatted)
        elif bare in _SUBJECT_TOKENS or cap.category == "subject":
            subject_bucket.append(formatted)
        elif cap.category in ("character", "角色", "角色英文", "外形"):
            char_bucket.append(formatted)
        else:
            detail_bucket.append(formatted)

    if cleaned_free_pos.strip():
        expanded_free = cleaned_free_pos
        if is_nl_model:
            # Preserve fluent natural-language Chinese/English sentences intact for Qwen3.5-9B / Qwen3-VL-4B
            clean_sent = " ".join(expanded_free.strip().split())
            if clean_sent:
                detail_bucket.append(clean_sent)
        else:
            for seg in _split_csv_tokens(expanded_free):
                norm = norm_fn(seg)
                if norm:
                    detail_bucket.append(norm)

    if is_h3_video and isinstance(ir.video, dict):
        cam_note = str(ir.video.get("camera_motion") or "").strip()
        audio_note = str(ir.video.get("audio_prompt") or "").strip()
        if cam_note and cam_note.lower() not in " ".join(detail_bucket).lower():
            detail_bucket.append(cam_note)
        if audio_note and audio_note.lower() not in " ".join(detail_bucket).lower():
            detail_bucket.append(audio_note)

    if is_illustrious and not quality_bucket:
        quality_bucket = ["masterpiece", "best quality", "amazing quality", "very aesthetic", "absurdres"]

    pos_parts = _dedup_preserve_order(rating_pos + quality_bucket + subject_bucket + char_bucket + detail_bucket)
    positive_str = ", ".join(pos_parts)

    # 4. Negative assembly + rating inversion + positive-intent pruning
    neg_parts: list[str] = list(rating_neg)
    for cap in ir.negative_capsules:
        if not cap.enabled:
            continue
        expanded_en, exp_log = expand_dynamic_syntax(cap.en, rng)
        expansions.extend(exp_log)
        formatted = format_weighted_capsule(
            TagCapsule(en=expanded_en, zh=cap.zh, weight=cap.weight, category=cap.category),
            normalize_fn=norm_fn,
        )
        if formatted:
            neg_parts.append(formatted)

    if ir.negative_freeform.strip():
        expanded_neg, exp_log = expand_dynamic_syntax(ir.negative_freeform, rng)
        expansions.extend(exp_log)
        for seg in _split_csv_tokens(expanded_neg):
            norm = norm_fn(seg)
            if norm:
                neg_parts.append(norm)

    if not ir.negative_capsules and not ir.negative_freeform.strip():
        if is_illustrious:
            default_neg = ILLUSTRIOUS_DEFAULT_NEGATIVE
        elif is_moss:
            default_neg = MOSS_DEFAULT_NEGATIVE
        elif is_krea2:
            default_neg = KREA2_DEFAULT_NEGATIVE
        elif is_qwen21:
            default_neg = QWEN21_DEFAULT_NEGATIVE
        elif is_h3_video:
            default_neg = MINIMAX_H3_DEFAULT_NEGATIVE
        else:
            default_neg = DEFAULT_NEGATIVE
        neg_parts.extend(_split_csv_tokens(default_neg))

    neg_parts = _dedup_preserve_order(neg_parts)
    kept_neg, removed_neg = prune_conflicting_negatives(positive_str, neg_parts, rules=conflict_rules)
    negative_str = ", ".join(kept_neg)

    # 5. Architecture-isolated multi-LoRA check (up to 3 stacked LoRAs)
    active_loras: list[dict[str, Any]] = []
    seen_lora_names: set[str] = set()
    for lora in ir.loras:
        if not lora.enabled or not lora.name or lora.name.startswith("("):
            continue
        if lora.arch and lora.arch != ir.model_family:
            warnings.append(
                f"已隔离跨架构 LoRA '{lora.name}'（属于 {lora.arch}，禁止混入 {ir.model_family}）。"
            )
            continue
        key = lora.name.strip().lower()
        if key in seen_lora_names:
            continue
        seen_lora_names.add(key)
        active_loras.append(
            {
                "name": lora.name.strip(),
                "strength": round(max(-2.0, min(2.0, float(lora.strength))), 2),
            }
        )
        if len(active_loras) >= 8:
            break

    active_lora: str | None = active_loras[0]["name"] if active_loras else None
    active_lora_strength = float(active_loras[0]["strength"]) if active_loras else 0.8

    # 6. Multi-reference images (active for Qwen-Image-2.1 up to 10 & MiniMax H3 Video up to 9)
    active_references: list[dict[str, Any]] = []
    if (is_qwen21 or is_h3_video) and ir.references:
        max_refs = MINIMAX_H3_MAX_REFS if is_h3_video else QWEN21_MAX_REFS
        seen_refs: set[str] = set()
        for idx, ref in enumerate(ir.references, start=1):
            if not isinstance(ref, dict):
                continue
            fn = str(ref.get("filename") or ref.get("name") or "").strip().replace("\\", "/").lstrip("/")
            if not fn or ".." in fn.split("/"):
                continue
            if fn in seen_refs:
                continue
            if len(active_references) >= max_refs:
                warnings.append(f"{ir.model_family} 最多支持 {max_refs} 张参考图，超出部分已忽略。")
                break
            seen_refs.add(fn)
            active_references.append(
                {
                    "filename": fn,
                    "label": str(ref.get("label") or (f"<Picture {len(active_references) + 1}>" if is_h3_video else f"图{len(active_references) + 1}")),
                    "width": int(ref.get("width") or 0),
                    "height": int(ref.get("height") or 0),
                }
            )

    def _clean_safe_rel_path(raw_path: str) -> str:
        clean = str(raw_path or "").strip().replace("\\", "/").lstrip("/")
        if not clean or ".." in clean.split("/"):
            return ""
        return clean

    safe_init_image = _clean_safe_rel_path(ir.init_image)
    safe_mask_image = _clean_safe_rel_path(ir.mask_image) if safe_init_image else ""
    safe_img2img_denoise = round(max(0.10, min(0.98, float(ir.img2img_denoise))), 2)

    video_config: dict[str, Any] = {}
    out_w, out_h = int(ir.width), int(ir.height)
    if is_h3_video:
        vraw = ir.video if isinstance(ir.video, dict) else {}
        vmode = str(vraw.get("mode") or "").strip().lower()
        if vmode not in ("t2v", "i2v", "fl2v", "r2v"):
            if len(active_references) >= 2:
                vmode = "r2v"
            elif safe_init_image or active_references:
                vmode = "i2v"
            else:
                vmode = "t2v"
        dur = max(1.5, min(15.0, float(vraw.get("duration_s", preset_cfg.get("default_duration_s", 5.0)))))
        frames = seconds_to_h3_frames(dur)
        first_fn = _clean_safe_rel_path(str(vraw.get("first_frame") or "")) or safe_init_image or (
            active_references[0]["filename"] if active_references else ""
        )
        last_fn = _clean_safe_rel_path(str(vraw.get("last_frame") or "")) or (
            active_references[1]["filename"] if (vmode == "fl2v" and len(active_references) >= 2) else ""
        )
        out_w, out_h = align_h3_dimensions(out_w, out_h)
        video_config = {
            "mode": vmode,
            "duration_s": round(dur, 1),
            "frames": frames,
            "fps": 24,
            "enable_audio": bool(vraw.get("enable_audio", True)),
            "ref_image_size": str(vraw.get("ref_image_size") or "match"),
            "first_frame": first_fn if vmode in ("i2v", "fl2v") else "",
            "last_frame": last_fn if vmode == "fl2v" else "",
            "camera_motion": str(vraw.get("camera_motion") or "").strip(),
            "audio_prompt": str(vraw.get("audio_prompt") or "").strip(),
        }

    return CompiledPrompt(
        model_family=ir.model_family,
        preset=preset_key,
        rating_applied=rating_applied,
        clothing_state_applied=clothing,
        negative_ignored=negative_ignored,
        positive=positive_str,
        negative=negative_str,
        resolved_seed=resolved_seed,
        steps=max(1, min(100, int(steps))),
        cfg=cfg,
        width=out_w,
        height=out_h,
        batch_size=1 if is_h3_video else int(ir.batch_size),
        active_lora=active_lora,
        active_lora_strength=active_lora_strength,
        active_loras=active_loras,
        hires_fix=False if is_h3_video else bool(ir.hires_fix),
        hires_scale=round(max(1.2, min(1.75, float(ir.hires_scale))), 2),
        hires_denoise=round(max(0.25, min(0.65, float(ir.hires_denoise))), 2),
        init_image=safe_init_image,
        mask_image=safe_mask_image,
        img2img_denoise=safe_img2img_denoise,
        active_references=active_references,
        video_config=video_config,
        removed_negatives=removed_neg,
        rewrites=rewrites,
        clothing_conflicts=clothing_conflicts,
        dynamic_expansions=expansions,
        warnings=warnings,
    )
