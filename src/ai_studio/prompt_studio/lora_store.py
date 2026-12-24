"""Online LoRA discovery (Civitai + Hugging Face) with Chinese-to-English query translation
and user LoRA metadata persistence helpers.

All searches strictly filter to the active approved model family to prevent beginners from
installing incompatible LoRA architectures.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

_HEADERS = {"User-Agent": "Mozilla/5.0 AI-Studio/4.6"}

ARCH_DIR_MAP: dict[str, str] = {
    "illustrious-xl": "sdxl_illustrious",
    "anima": "anima",
    "moss-image": "moss",
    "krea-2": "krea2",
    "qwen-image-2.1": "qwen21",
    "minimax-h3-video": "minimax_h3",
}

CIVITAI_BASE_MODEL_MAP: dict[str, str] = {
    "illustrious-xl": "Illustrious",
    "anima": "Anima",
    "moss-image": "MOSS Image",
    "krea-2": "Krea 2",
    "qwen-image-2.1": "Qwen",
    "minimax-h3-video": "MiniMax H3",
}

HF_BASE_QUERY_MAP: dict[str, str] = {
    "illustrious-xl": "illustrious lora",
    "anima": "anima lora",
    "moss-image": "moss-image lora",
    "krea-2": "krea-2 lora",
    "qwen-image-2.1": "qwen-image-2.1 lora",
    "minimax-h3-video": "minimax-h3 lora",
}

# Curated high-frequency Chinese -> English LoRA discovery glossary
ZH_LORA_GLOSSARY: dict[str, str] = {
    "画风": "style",
    "风格": "style",
    "厚涂": "impasto style",
    "薄涂": "flat cel style",
    "水彩": "watercolor",
    "油画": "oil painting",
    "复古": "retro 90s anime",
    "赛璐璐": "cel shading anime",
    "胶片": "film photography",
    "写实": "realism photoreal",
    "摄影": "photography realism",
    "二次元": "anime style",
    "动漫": "anime",
    "国风": "chinese style hanfu",
    "古风": "hanfu chinese",
    "水墨": "ink wash",
    "赛博": "cyberpunk neon",
    "哥特": "gothic",
    "暗黑": "dark fantasy",
    "梦幻": "dreamy aesthetic",
    "滑块": "slider",
    "细节": "detailer",
    "画质": "aesthetic detailer",
    "光影": "lighting",
    "眼神": "eyes",
    "手部": "hands",
    "三视图": "character sheet",
    "运镜": "camera motion",
    "环绕": "360 orbit",
    "打斗": "fight action",
    "物理": "physics",
    "成人": "nsfw",
    "无审查": "uncensored nsfw",
    "色情": "nsfw hentai",
    "里番": "hentai anime nsfw",
    "漫画": "hentai comic",
    "裸体": "nude nsfw",
    "全裸": "nude nsfw",
    "内衣": "lingerie",
    "蕾丝": "lace lingerie",
    "情趣": "lingerie nsfw",
    "泳装": "swimsuit bikini",
    "比基尼": "bikini",
    "死库水": "school swimsuit",
    "丝袜": "stockings thighhighs",
    "黑丝": "black pantyhose stockings",
    "白丝": "white stockings",
    "渔网": "fishnets",
    "兔女郎": "bunnysuit",
    "女仆": "maid",
    "旗袍": "china dress cheongsam",
    "婚纱": "bridal wedding",
    "jk": "school uniform",
    "制服": "uniform",
    "乳胶": "latex bodysuit",
    "紧身衣": "bodysuit",
    "透视": "see-through sheer",
    "湿身": "wet clothes",
    "爆衣": "torn clothes",
    "猫娘": "catgirl kemonomimi",
    "魅魔": "succubus",
    "精灵": "elf",
    "修女": "nun",
    "足": "feet barefoot",
    "裸足": "barefoot feet",
    "美足": "feet foot focus",
    "巨乳": "huge breasts breast slider",
    "丰满": "curvy breasts",
    "平胸": "flat chest",
    "身材": "body slider",
    "表情": "ahegao expression",
    "高潮脸": "ahegao",
    "潮红": "blush sweat",
    "姿势": "poses nsfw",
    "后入": "doggystyle sex from behind",
    "骑乘": "cowgirl position",
    "口交": "fellatio oral",
    "乳交": "paizuri",
    "捆绑": "bondage shibari",
    "触手": "tentacles",
    "双人": "couple sex",
    "多人群交": "group sex",
    "原神": "genshin impact",
    "绝区零": "zenless zone zero",
    "崩铁": "honkai star rail",
    "蔚蓝档案": "blue archive",
    "明日方舟": "arknights",
    "碧蓝航线": "azur lane",
    "雷电将军": "raiden shogun",
    "芙宁娜": "furina",
    "初音": "hatsune miku",
    "蒂法": "tifa lockhart",
    "2b": "yorha 2b",
    "朝凪": "asanagi",
    "换装": "outfit edit",
    "多视角": "multiple angles",
    "角色": "character",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


def translate_lora_query(query: str, tag_index: Any = None) -> tuple[str, list[str]]:
    """Translate a Chinese or mixed query into clean English search terms for Civitai/HF.

    Returns `(translated_query, matched_notes)`.
    """
    raw = (query or "").strip()
    if not raw:
        return "", []
    if not _CJK_RE.search(raw):
        return raw, []

    tokens: list[str] = []
    notes: list[str] = []
    rem = raw
    # Longest Chinese glossary match first
    for zh in sorted(ZH_LORA_GLOSSARY.keys(), key=len, reverse=True):
        if zh in rem.lower() or zh in rem:
            en = ZH_LORA_GLOSSARY[zh]
            tokens.append(en)
            notes.append(f"{zh}→{en}")
            rem = re.sub(re.escape(zh), " ", rem, flags=re.IGNORECASE)

    # Fallback lookup in local 38K TagIndex for any leftover Chinese chunks
    leftover_cjk = _CJK_RE.findall(rem)
    if leftover_cjk and tag_index is not None:
        for chunk in leftover_cjk[:3]:
            try:
                hits = tag_index.search(chunk, include_nsfw=True, bilingual_only=True, limit=2)
                if hits:
                    en = str(hits[0].get("en") or "").strip()
                    if en:
                        tokens.append(en)
                        notes.append(f"{chunk}→{en}")
                        continue
                chars = tag_index.search_characters(chunk, limit=1)
                if chars:
                    en = str(chars[0].get("en") or "").split("(")[0].strip()
                    if en:
                        tokens.append(en)
                        notes.append(f"{chunk}→{en}")
            except Exception:
                pass

    # Keep any ASCII words the user also typed
    ascii_parts = re.findall(r"[a-zA-Z0-9_+-]+", rem)
    tokens.extend(ascii_parts)
    dedup: list[str] = []
    for part in " ".join(tokens).split():
        if part.lower() not in {d.lower() for d in dedup}:
            dedup.append(part)
    translated = " ".join(dedup[:6]).strip()
    return (translated or raw), notes


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_NO_REDIR_OPENER = urllib.request.build_opener(_NoRedirect)


def _fetch_json(url: str, timeout: float = 12.0) -> Any:
    req = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _probe_civitai_noauth(download_url: str, timeout: float = 4.5) -> bool:
    if not download_url:
        return False
    req = urllib.request.Request(download_url, method="HEAD", headers=_HEADERS)
    try:
        resp = _NO_REDIR_OPENER.open(req, timeout=timeout)
        return resp.status == 200
    except urllib.error.HTTPError as exc:
        loc = (exc.headers.get("Location") or "").lower()
        return exc.code in (301, 302, 303, 307, 308) and (
            "b2.civitai.com" in loc
            or "r2.cloudflarestorage" in loc
            or "civitai-delivery" in loc
        )
    except Exception:
        return False


def _search_civitai(
    query_en: str,
    model_family: str,
    *,
    include_nsfw: bool = True,
    nsfw_only: bool = False,
    sort: str = "downloads",
    limit: int = 16,
) -> list[dict[str, Any]]:
    bm = CIVITAI_BASE_MODEL_MAP.get(model_family, "")
    if not bm:
        return []
    sort_map = {
        "downloads": "Most Downloaded",
        "likes": "Highest Rated",
        "newest": "Newest",
    }
    params: dict[str, str] = {
        "types": "LORA",
        "baseModels": bm,
        "sort": sort_map.get(sort, "Most Downloaded"),
        "nsfw": "true" if (include_nsfw or nsfw_only) else "false",
        "limit": str(max(6, min(30, limit + 6))),
    }
    if query_en:
        params["query"] = query_en
    url = "https://civitai.com/api/v1/models?" + urllib.parse.urlencode(params)
    try:
        data = _fetch_json(url, timeout=12.0)
    except Exception:
        return []

    arch_dir = ARCH_DIR_MAP.get(model_family, "sdxl_illustrious")
    candidates: list[dict[str, Any]] = []
    for item in data.get("items") or []:
        is_nsfw = bool(item.get("nsfw"))
        if not include_nsfw and is_nsfw:
            continue
        if nsfw_only and not is_nsfw:
            continue
        name = str(item.get("name") or "")
        # Strict model boundary guards
        low_name = name.lower()
        if model_family == "minimax-h3-video" and "h3-image" in low_name:
            continue
        if model_family == "qwen-image-2.1" and ("2509" in low_name or "2511" in low_name or "2512" in low_name):
            continue

        # Pick the version matching target baseModel
        mv = None
        for ver in item.get("modelVersions") or []:
            if str(ver.get("baseModel") or "").lower() == bm.lower():
                mv = ver
                break
        if mv is None:
            continue
        sfs = [f for f in (mv.get("files") or []) if str(f.get("name") or "").lower().endswith(".safetensors")]
        if not sfs:
            continue
        f0 = sfs[0]
        dl_url = str(f0.get("downloadUrl") or "")
        if not dl_url.startswith("https://"):
            continue
        sha = str((f0.get("hashes") or {}).get("SHA256") or "").lower()
        sz_mb = round(float(f0.get("sizeKB") or 0) / 1024.0, 1)
        safe_fn = re.sub(r"[^a-zA-Z0-9._-]", "_", str(f0.get("name") or "lora.safetensors"))
        imgs = [
            im.get("url")
            for im in (mv.get("images") or [])
            if im.get("type", "image") == "image" and str(im.get("url") or "").startswith("https://")
        ]
        tw = [
            str(w).strip(" ,")
            for w in (mv.get("trainedWords") or [])
            if str(w).strip(" ,") and "<lora:" not in str(w) and len(str(w)) <= 90
        ][:4]
        stats = item.get("stats") or {}
        candidates.append(
            {
                "id": f"civ_{item.get('id')}_{mv.get('id')}",
                "source": "civitai",
                "source_url": f"https://civitai.com/models/{item.get('id')}",
                "file": f"{arch_dir}/{safe_fn}",
                "filename": safe_fn,
                "arch": model_family,
                "arch_dir": arch_dir,
                "zh_name": name,
                "role": "nsfw" if is_nsfw else "style",
                "role_zh": "成年向" if is_nsfw else "社区 LoRA",
                "nsfw": is_nsfw,
                "downloads": int(stats.get("downloadCount") or 0),
                "likes": int(stats.get("thumbsUpCount") or stats.get("favoriteCount") or 0),
                "size_mb": sz_mb,
                "download_url": dl_url,
                "sha256": sha if len(sha) == 64 else "",
                "preview": imgs[0] if imgs else "",
                "preview_type": "remote_official" if imgs else "none",
                "trigger_words": tw,
                "default": 0.75,
                "recommended_range": "0.55 ~ 0.90",
                "summary": f"Civitai · 底模 {mv.get('baseModel')} · {int(stats.get('downloadCount') or 0):,} 次下载"
                + (f" · 触发词：{', '.join(tw[:2])}" if tw else ""),
                "best_for": ", ".join((item.get("tags") or [])[:5]) or "社区热门 LoRA",
            }
        )
        if len(candidates) >= limit:
            break

    # Concurrently probe no-auth downloadability so UI clearly marks instant-install vs API-key-required
    if candidates:
        with ThreadPoolExecutor(max_workers=8) as ex:
            flags = list(ex.map(lambda c: _probe_civitai_noauth(c["download_url"]), candidates))
        for c, ok in zip(candidates, flags):
            c["no_auth"] = bool(ok)
            c["badge"] = "⚡ 免登录直装" if ok else "🔑 需 Civitai Key"
    return candidates


def _resolve_hf_repo_card(repo_item: dict[str, Any], model_family: str) -> dict[str, Any] | None:
    repo_id = str(repo_item.get("id") or "")
    if not repo_id or repo_item.get("private") or repo_item.get("gated"):
        return None
    low = repo_id.lower()
    # Strict architecture safety filters
    if model_family == "minimax-h3-video" and ("h3-image" in low or "image-character" in low or "image-outpaint" in low):
        return None
    if model_family == "anima" and ("animatediff" in low or "animagine" in low or "animate-lora" in low or "wan" in low or "ltx" in low):
        return None
    if model_family == "qwen-image-2.1" and ("2509" in low or "2511" in low or "2512" in low):
        return None
    if "gguf" in low:
        return None

    try:
        tree = _fetch_json(f"https://huggingface.co/api/models/{repo_id}/tree/main?recursive=true", timeout=8.0)
    except Exception:
        return None
    sfs = [x for x in tree if str(x.get("path") or "").lower().endswith(".safetensors")]
    if not sfs:
        return None
    # Prefer comfy-named or smallest reasonable non-checkpoint safetensors <= 1500MB
    sfs_ok = [x for x in sfs if (x.get("size") or 0) <= 1600 * 1024 * 1024]
    if not sfs_ok:
        return None
    sfs_ok.sort(key=lambda x: (0 if "comfy" in x["path"].lower() else 1, len(x["path"].split("/")), -(x.get("size") or 0)))
    chosen = sfs_ok[0]
    p = str(chosen["path"])
    sha = str((chosen.get("lfs") or {}).get("oid") or "").lower()
    sz_mb = round(float(chosen.get("size") or 0) / (1024.0 * 1024.0), 1)
    dl_url = f"https://huggingface.co/{repo_id}/resolve/main/" + urllib.parse.quote(p, safe="/")
    imgs = [x.get("path") for x in tree if str(x.get("path") or "").lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
    img_url = (
        f"https://huggingface.co/{repo_id}/resolve/main/" + urllib.parse.quote(str(imgs[0]), safe="/")
        if imgs
        else ""
    )
    arch_dir = ARCH_DIR_MAP.get(model_family, "sdxl_illustrious")
    safe_fn = re.sub(r"[^a-zA-Z0-9._-]", "_", p.rsplit("/", 1)[-1])
    is_nsfw = any(k in low for k in ("nsfw", "nude", "sex", "hentai", "pussy", "breast", "cum", "ahegao", "uncensored", "xxx", "erotic", "feet", "lingerie"))
    dl_cnt = int(repo_item.get("downloads") or 0)
    likes = int(repo_item.get("likes") or 0)
    return {
        "id": "hf_" + re.sub(r"[^a-zA-Z0-9_-]", "_", repo_id)[:56],
        "source": "huggingface",
        "source_url": f"https://huggingface.co/{repo_id}",
        "file": f"{arch_dir}/{safe_fn}",
        "filename": safe_fn,
        "arch": model_family,
        "arch_dir": arch_dir,
        "zh_name": repo_id.split("/", 1)[-1].replace("-", " ").replace("_", " "),
        "role": "nsfw" if is_nsfw else "style",
        "role_zh": "成年向" if is_nsfw else "HF 开源",
        "badge": "⚡ HF 免登录直装",
        "nsfw": is_nsfw,
        "no_auth": True,
        "downloads": dl_cnt,
        "likes": likes,
        "size_mb": sz_mb,
        "download_url": dl_url,
        "sha256": sha if len(sha) == 64 else "",
        "preview": img_url,
        "preview_type": "remote_official" if img_url else "none",
        "trigger_words": [],
        "default": 0.75,
        "recommended_range": "0.55 ~ 0.90",
        "summary": f"Hugging Face · {repo_id} · {dl_cnt:,} 次下载 · 100% 免登录高速直装",
        "best_for": f"{model_family} 开源社区权重",
    }


def _search_hf(
    query_en: str,
    model_family: str,
    *,
    include_nsfw: bool = True,
    nsfw_only: bool = False,
    limit: int = 10,
) -> list[dict[str, Any]]:
    base_q = HF_BASE_QUERY_MAP.get(model_family, "lora")
    q_parts = [base_q]
    if nsfw_only and "nsfw" not in query_en.lower():
        q_parts.append("nsfw")
    if query_en:
        q_parts.append(query_en)
    full_q = " ".join(q_parts).strip()
    url = (
        "https://huggingface.co/api/models?"
        + urllib.parse.urlencode({"search": full_q, "sort": "downloads", "direction": "-1", "limit": str(max(8, limit + 4))})
    )
    try:
        models = _fetch_json(url, timeout=10.0)
    except Exception:
        return []
    if not isinstance(models, list):
        return []
    with ThreadPoolExecutor(max_workers=6) as ex:
        resolved = [r for r in ex.map(lambda m: _resolve_hf_repo_card(m, model_family), models[:12]) if r]
    out: list[dict[str, Any]] = []
    for item in resolved:
        if not include_nsfw and item.get("nsfw"):
            continue
        if nsfw_only and not item.get("nsfw"):
            continue
        out.append(item)
        if len(out) >= limit:
            break
    return out


def search_online_loras(
    query: str = "",
    model_family: str = "illustrious-xl",
    *,
    source: str = "all",
    include_nsfw: bool = True,
    nsfw_only: bool = False,
    sort: str = "downloads",
    limit: int = 20,
    tag_index: Any = None,
) -> dict[str, Any]:
    """Search Civitai and/or Hugging Face for architecture-matched `.safetensors` LoRAs."""
    fam = (model_family or "illustrious-xl").strip().lower()
    if fam not in ARCH_DIR_MAP:
        fam = "illustrious-xl"
    query_en, notes = translate_lora_query(query, tag_index=tag_index)
    src = (source or "all").strip().lower()

    civ_items: list[dict[str, Any]] = []
    hf_items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = {}
        if src in ("all", "civitai"):
            civ_lim = limit if src == "civitai" else max(8, int(limit * 0.65))
            futs["civ"] = ex.submit(
                _search_civitai, query_en, fam, include_nsfw=include_nsfw, nsfw_only=nsfw_only, sort=sort, limit=civ_lim
            )
        if src in ("all", "huggingface", "hf"):
            hf_lim = limit if src in ("huggingface", "hf") else max(6, limit - int(limit * 0.65))
            futs["hf"] = ex.submit(
                _search_hf, query_en, fam, include_nsfw=include_nsfw, nsfw_only=nsfw_only, limit=hf_lim
            )
        if "civ" in futs:
            try:
                civ_items = futs["civ"].result(timeout=20)
            except Exception:
                civ_items = []
        if "hf" in futs:
            try:
                hf_items = futs["hf"].result(timeout=20)
            except Exception:
                hf_items = []

    # Merge & deduplicate by sha256/filename, prioritizing no-auth instant install cards first
    merged: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for item in civ_items + hf_items:
        key = item.get("sha256") or item.get("filename", "").lower()
        if key in seen_keys:
            continue
        seen_keys.add(key)
        merged.append(item)

    merged.sort(key=lambda x: (0 if x.get("no_auth") else 1, -(x.get("downloads") or 0)))
    return {
        "ok": True,
        "model_family": fam,
        "query": query,
        "translated_query": query_en,
        "translation_notes": notes,
        "items": merged[:limit],
        "total": len(merged[:limit]),
        "counts": {"civitai": len(civ_items), "huggingface": len(hf_items)},
    }


def upsert_user_lora_card_file(pack_file: Path, card: dict[str, Any]) -> list[dict[str, Any]]:
    """Persist a user-installed LoRA card entry into `user_lora_cards.json` (catalog-compatible)."""
    pack_file.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {"lora_cards": []}
    if pack_file.is_file():
        try:
            loaded = json.loads(pack_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("lora_cards"), list):
                data = loaded
        except Exception:
            pass
    cards = [c for c in data["lora_cards"] if isinstance(c, dict)]
    fid = str(card.get("file") or "")
    cid = str(card.get("id") or "")
    replaced = False
    for idx, existing in enumerate(cards):
        if (fid and existing.get("file") == fid) or (cid and existing.get("id") == cid):
            cards[idx] = {**existing, **card}
            replaced = True
            break
    if not replaced:
        cards.insert(0, card)
    data["lora_cards"] = cards
    pack_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return cards
