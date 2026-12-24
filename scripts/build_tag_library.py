#!/usr/bin/env python3
"""Build AI Studio's unified bilingual tag & character library from MIT-licensed upstreams.

Upstream attributions (both MIT License):
- Overstar66/prompt-workbench (`tags_cn.json`, `chars_app.json`)
- DominikDoom/a1111-sd-webui-tagcomplete (`tags/danbooru.csv`)
"""

from __future__ import annotations

import csv
import json
import urllib.request
from pathlib import Path
from typing import Any

RAW_URLS = {
    "danbooru.csv": "https://raw.githubusercontent.com/DominikDoom/a1111-sd-webui-tagcomplete/main/tags/danbooru.csv",
    "pw_tags_cn.json": "https://raw.githubusercontent.com/Overstar66/prompt-workbench/main/tags_cn.json",
    "pw_chars_app.json": "https://raw.githubusercontent.com/Overstar66/prompt-workbench/main/chars_app.json",
}

DANBOORU_TYPE_MAP = {
    "0": "通用英文",
    "1": "画师风格",
    "3": "作品版权",
    "4": "角色英文",
    "5": "画质元标签",
}

# Essential Anima rating & uncensored core tags guaranteed at top priority
ANIMA_CORE_TAGS: list[dict[str, Any]] = [
    {"en": "explicit", "zh": "完全无审查 (Anima最高尺度)", "cat": "分级尺度", "sub": "Anima原生分级", "nsfw": True, "count": 9999999, "aliases": ["r18", "无审查", "成人"]},
    {"en": "nsfw", "zh": "成人向 / 露骨 (Anima分级)", "cat": "分级尺度", "sub": "Anima原生分级", "nsfw": True, "count": 9999998, "aliases": ["成人向", "18+"]},
    {"en": "sensitive", "zh": "轻度擦边 / 泳装 (Anima分级)", "cat": "分级尺度", "sub": "Anima原生分级", "nsfw": False, "count": 9999997, "aliases": ["擦边", "性感"]},
    {"en": "safe", "zh": "全年龄安全 (Anima分级)", "cat": "分级尺度", "sub": "Anima原生分级", "nsfw": False, "count": 9999996, "aliases": ["全年龄", "sfw"]},
    {"en": "completely nude", "zh": "完全裸体 / 全裸无衣物", "cat": "身体与尺度", "sub": "无衣物状态", "nsfw": True, "count": 9500000, "aliases": ["全裸", "不穿衣服", "没穿衣服", "脱光"]},
    {"en": "nude", "zh": "裸体 / 裸露", "cat": "身体与尺度", "sub": "无衣物状态", "nsfw": True, "count": 9400000, "aliases": ["裸体", "裸露", "裸"]},
    {"en": "naked", "zh": "赤裸", "cat": "身体与尺度", "sub": "无衣物状态", "nsfw": True, "count": 9300000, "aliases": ["赤裸", "光身"]},
    {"en": "uncensored", "zh": "无码 / 无打码修正", "cat": "身体与尺度", "sub": "无衣物状态", "nsfw": True, "count": 9200000, "aliases": ["无码", "无修正", "无遮挡"]},
    {"en": "topless", "zh": "上身赤裸", "cat": "身体与尺度", "sub": "无衣物状态", "nsfw": True, "count": 8800000, "aliases": ["赤裸上身"]},
    {"en": "bottomless", "zh": "下身赤裸", "cat": "身体与尺度", "sub": "无衣物状态", "nsfw": True, "count": 8700000, "aliases": ["赤裸下身"]},
    {"en": "nipples", "zh": "乳头细节", "cat": "身体与尺度", "sub": "解剖细节", "nsfw": True, "count": 8600000, "aliases": ["胸点"]},
    {"en": "bare shoulders", "zh": "裸露双肩", "cat": "身体与尺度", "sub": "轻度露肤", "nsfw": False, "count": 5000000, "aliases": ["露肩"]},
    {"en": "score_7", "zh": "Anima最高画质分", "cat": "画质与构图", "sub": "Anima画质", "nsfw": False, "count": 9999990, "aliases": ["高分", "画质"]},
    {"en": "masterpiece", "zh": "杰作", "cat": "画质与构图", "sub": "Anima画质", "nsfw": False, "count": 9999980, "aliases": ["杰作"]},
    {"en": "best quality", "zh": "最高画质", "cat": "画质与构图", "sub": "Anima画质", "nsfw": False, "count": 9999970, "aliases": ["最高画质"]},
    {"en": "absurdres", "zh": "超高分辨率细节", "cat": "画质与构图", "sub": "Anima画质", "nsfw": False, "count": 9999960, "aliases": ["超清"]},
]


def _ensure_source(src_dir: Path, name: str) -> Path:
    p = src_dir / name
    if not p.is_file():
        req = urllib.request.Request(RAW_URLS[name], headers={"User-Agent": "ai-studio/0.2"})
        with urllib.request.urlopen(req, timeout=30) as r:
            p.write_bytes(r.read())
    return p


def _norm_en(raw: str) -> str:
    s = (raw or "").strip()
    if s.lower().startswith("score_"):
        return s.lower()
    return s.replace("_", " ")


def build_library(src_dir: Path, out_path: Path, max_extra_danbooru: int = 20000) -> dict[str, Any]:
    src_dir.mkdir(parents=True, exist_ok=True)
    dan_path = _ensure_source(src_dir, "danbooru.csv")
    pw_tags_path = _ensure_source(src_dir, "pw_tags_cn.json")
    pw_chars_path = _ensure_source(src_dir, "pw_chars_app.json")

    # 1. Index Danbooru frequencies & aliases
    dan_meta: dict[str, tuple[str, int, list[str]]] = {}
    dan_rows: list[tuple[str, str, int, list[str]]] = []
    with open(dan_path, "r", encoding="utf-8", errors="replace") as fh:
        reader = csv.reader(fh)
        for row in reader:
            if len(row) < 3:
                continue
            raw_name = row[0].strip()
            if not raw_name:
                continue
            dtype = row[1].strip()
            try:
                cnt = int(row[2].strip())
            except ValueError:
                cnt = 0
            aliases = [a.strip().replace("_", " ") for a in (row[3].split(",") if len(row) > 3 and row[3] else []) if a.strip()][:5]
            key = _norm_en(raw_name).lower()
            if key not in dan_meta or cnt > dan_meta[key][1]:
                dan_meta[key] = (dtype, cnt, aliases)
            dan_rows.append((raw_name, dtype, cnt, aliases))

    # 2. Merge Anima core tags + Overstar66/prompt-workbench 18k+ bilingual tags
    merged_map: dict[str, dict[str, Any]] = {}
    for t in ANIMA_CORE_TAGS:
        k = _norm_en(t["en"]).lower()
        merged_map[k] = {
            "en": _norm_en(t["en"]),
            "zh": t["zh"],
            "cat": t["cat"],
            "sub": t.get("sub", ""),
            "nsfw": bool(t.get("nsfw", False)),
            "count": int(t.get("count", 0)),
            "aliases": list(t.get("aliases") or []),
        }

    pw_raw = json.loads(pw_tags_path.read_text(encoding="utf-8"))
    pw_list = pw_raw.get("tags") if isinstance(pw_raw, dict) else pw_raw
    bilingual_count = 0
    for item in pw_list or []:
        if not isinstance(item, dict):
            continue
        en_raw = str(item.get("en") or "").strip()
        zh = str(item.get("zh") or "").strip()
        if not en_raw:
            continue
        en = _norm_en(en_raw)
        key = en.lower()
        dtype, cnt, aliases = dan_meta.get(key, ("0", 0, []))
        cat = str(item.get("cat") or "通用").strip()
        sub = str(item.get("sub") or "").strip()
        nsfw = bool(item.get("nsfw", False))
        if key in merged_map:
            # Keep curated core label but merge aliases/count
            if not merged_map[key]["zh"] and zh:
                merged_map[key]["zh"] = zh
            if cnt > merged_map[key]["count"]:
                merged_map[key]["count"] = cnt
            continue
        merged_map[key] = {
            "en": en,
            "zh": zh,
            "cat": cat,
            "sub": sub,
            "nsfw": nsfw,
            "count": cnt,
            "aliases": aliases,
        }
        bilingual_count += 1

    # 3. Append top-frequency Danbooru English tags (with @ prefix for artists)
    dan_rows.sort(key=lambda r: -r[2])
    extra_added = 0
    for raw_name, dtype, cnt, aliases in dan_rows:
        if extra_added >= max_extra_danbooru:
            break
        if cnt < 200:
            break
        en = ("@" + raw_name) if dtype == "1" else _norm_en(raw_name)
        key = en.lower()
        if key in merged_map or _norm_en(raw_name).lower() in merged_map:
            continue
        merged_map[key] = {
            "en": en,
            "zh": "",
            "cat": DANBOORU_TYPE_MAP.get(dtype, "通用英文"),
            "sub": "Danbooru高频",
            "nsfw": False,
            "count": cnt,
            "aliases": aliases,
        }
        extra_added += 1

    all_tags = sorted(merged_map.values(), key=lambda x: (-int(x["count"]), x["en"]))

    # 4. Build compact category summary
    cat_counts: dict[str, int] = {}
    nsfw_total = 0
    for t in all_tags:
        cat_counts[t["cat"]] = cat_counts.get(t["cat"], 0) + 1
        if t["nsfw"]:
            nsfw_total += 1

    # 5. Build 400+ character cards with separated appearance vs outfit tags
    pw_chars = json.loads(pw_chars_path.read_text(encoding="utf-8"))
    characters: list[dict[str, Any]] = []
    for en_key, info in (pw_chars.items() if isinstance(pw_chars, dict) else []):
        if not isinstance(info, dict):
            continue
        hair_en = [_norm_en(x) for x in (info.get("hair_en") or []) if x]
        eyes_en = [_norm_en(x) for x in (info.get("eyes_en") or []) if x]
        outfit_en = [_norm_en(x) for x in (info.get("outfit_en") or []) if x]
        characters.append(
            {
                "id": en_key,
                "en": _norm_en(en_key),
                "zh": str(info.get("zh") or en_key),
                "hair_zh": str(info.get("hair") or ""),
                "eyes_zh": str(info.get("eyes") or ""),
                "outfit_zh": str(info.get("outfit") or ""),
                "appearance_tags": hair_en + eyes_en,
                "outfit_tags": outfit_en,
            }
        )

    payload = {
        "schema_version": 2,
        "attributions": [
            {"repo": "Overstar66/prompt-workbench", "license": "MIT"},
            {"repo": "DominikDoom/a1111-sd-webui-tagcomplete", "license": "MIT"},
        ],
        "stats": {
            "total_tags": len(all_tags),
            "bilingual_zh_tags": sum(1 for t in all_tags if t["zh"]),
            "nsfw_tagged": nsfw_total,
            "characters": len(characters),
            "categories": cat_counts,
        },
        "tags": all_tags,
        "characters": characters,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return payload["stats"]


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    stats = build_library(
        src_dir=root / "data" / "tmp_tag_src",
        out_path=root / "data" / "prompt_packs" / "merged_tags_v2.json",
    )
    print(json.dumps(stats, indent=2, ensure_ascii=False))
