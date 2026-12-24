"""Pure-Python PNG generation metadata extractor (A1111/Civitai, ComfyUI, NovelAI).

Reads embedded `tEXt`, `zTXt`, and `iTXt` chunks strictly in-memory without writing uploaded
user images to disk or cloud storage. Zero third-party dependencies.
"""

from __future__ import annotations

import json
import re
import struct
import zlib
from typing import Any

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_STEP_KEY_RE = re.compile(r"\b(Steps|Sampler|CFG scale|Seed|Size|Model|Clip skip):\s*([^,\n]+)")


def read_png_text_chunks(raw: bytes) -> dict[str, str]:
    """Extract all `tEXt`, `zTXt`, and `iTXt` keyword->text entries from PNG bytes."""
    if not raw or not raw.startswith(_PNG_SIG):
        return {}
    out: dict[str, str] = {}
    pos = len(_PNG_SIG)
    n = len(raw)
    while pos + 12 <= n:
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        data_start = pos + 8
        data_end = data_start + length
        if data_end + 4 > n:
            break
        data = raw[data_start:data_end]
        pos = data_end + 4

        if ctype == b"tEXt":
            sep = data.find(b"\x00")
            if sep > 0:
                key = data[:sep].decode("latin-1", errors="replace")
                val = data[sep + 1 :].decode("utf-8", errors="replace")
                out[key] = val
        elif ctype == b"zTXt":
            sep = data.find(b"\x00")
            if sep > 0 and sep + 2 <= len(data):
                key = data[:sep].decode("latin-1", errors="replace")
                try:
                    val = zlib.decompress(data[sep + 2 :]).decode("utf-8", errors="replace")
                    out[key] = val
                except Exception:
                    pass
        elif ctype == b"iTXt":
            sep = data.find(b"\x00")
            if sep > 0 and sep + 3 <= len(data):
                key = data[:sep].decode("latin-1", errors="replace")
                comp_flag = data[sep + 1]
                rest = data[sep + 3 :]
                z1 = rest.find(b"\x00")
                if z1 >= 0:
                    rest2 = rest[z1 + 1 :]
                    z2 = rest2.find(b"\x00")
                    if z2 >= 0:
                        text_raw = rest2[z2 + 1 :]
                        try:
                            if comp_flag == 1:
                                text_raw = zlib.decompress(text_raw)
                            out[key] = text_raw.decode("utf-8", errors="replace")
                        except Exception:
                            pass
        elif ctype == b"IEND":
            break
    return out


def _parse_a1111_parameters(text: str) -> dict[str, Any]:
    """Parse AUTOMATIC1111 / Forge / Civitai `parameters` metadata string."""
    raw = (text or "").strip()
    if not raw:
        return {"found": False}

    pos_part = raw
    neg_part = ""
    meta_part = ""

    neg_idx = raw.find("Negative prompt:")
    steps_idx = raw.find("\nSteps:")
    if steps_idx < 0 and raw.startswith("Steps:"):
        steps_idx = 0

    if neg_idx >= 0:
        pos_part = raw[:neg_idx].strip()
        if steps_idx > neg_idx:
            neg_part = raw[neg_idx + len("Negative prompt:") : steps_idx].strip()
            meta_part = raw[steps_idx:].strip()
        else:
            neg_part = raw[neg_idx + len("Negative prompt:") :].strip()
    elif steps_idx >= 0:
        pos_part = raw[:steps_idx].strip()
        meta_part = raw[steps_idx:].strip()

    params: dict[str, Any] = {}
    for k, v in _STEP_KEY_RE.findall(meta_part):
        kl = k.lower()
        vs = v.strip()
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
            parts = vs.lower().split("x", 1)
            if parts[0].strip().isdigit() and parts[1].strip().isdigit():
                params["width"] = int(parts[0].strip())
                params["height"] = int(parts[1].strip())
        elif kl == "model":
            params["model"] = vs

    return {
        "found": bool(pos_part or neg_part),
        "format": "A1111 / Civitai",
        "positive": pos_part,
        "negative": neg_part,
        "params": params,
    }


def _trace_text_from_node(graph: dict[str, Any], node_ref: Any, depth: int = 0) -> str:
    if depth > 6 or not isinstance(node_ref, list) or not node_ref:
        return ""
    nid = str(node_ref[0])
    node = graph.get(nid)
    if not isinstance(node, dict):
        return ""
    inputs = node.get("inputs") or {}
    for key in ("text", "text_g", "text_l", "prompt", "string"):
        val = inputs.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, list):
            traced = _trace_text_from_node(graph, val, depth + 1)
            if traced:
                return traced
    for key in ("conditioning", "conditioning_1", "positive", "negative"):
        if isinstance(inputs.get(key), list):
            traced = _trace_text_from_node(graph, inputs[key], depth + 1)
            if traced:
                return traced
    return ""


def _parse_comfy_prompt(prompt_json_str: str) -> dict[str, Any]:
    try:
        graph = json.loads(prompt_json_str)
    except Exception:
        return {"found": False}
    if not isinstance(graph, dict):
        return {"found": False}

    positive = ""
    negative = ""
    params: dict[str, Any] = {}

    for node in graph.values():
        if not isinstance(node, dict):
            continue
        ct = str(node.get("class_type") or "")
        inp = node.get("inputs") or {}
        if "KSampler" in ct:
            if not positive and "positive" in inp:
                positive = _trace_text_from_node(graph, inp["positive"])
            if not negative and "negative" in inp:
                negative = _trace_text_from_node(graph, inp["negative"])
            if "steps" in inp and isinstance(inp["steps"], int):
                params.setdefault("steps", inp["steps"])
            if "cfg" in inp and isinstance(inp["cfg"], (int, float)):
                params.setdefault("cfg", float(inp["cfg"]))
            if "seed" in inp and isinstance(inp["seed"], int):
                params.setdefault("seed", inp["seed"])
        elif ct == "EmptyLatentImage":
            if isinstance(inp.get("width"), int):
                params.setdefault("width", inp["width"])
            if isinstance(inp.get("height"), int):
                params.setdefault("height", inp["height"])

    # Fallback: collect CLIPTextEncode texts if sampler graph is custom
    if not positive:
        texts = []
        for node in graph.values():
            if not isinstance(node, dict):
                continue
            ct = str(node.get("class_type") or "")
            if "CLIPTextEncode" in ct or "Prompt" in ct:
                txt = (node.get("inputs") or {}).get("text")
                if isinstance(txt, str) and txt.strip():
                    texts.append(txt.strip())
        if texts:
            positive = texts[0]
            if len(texts) > 1:
                negative = texts[1]

    return {
        "found": bool(positive or negative),
        "format": "ComfyUI",
        "positive": positive,
        "negative": negative,
        "params": params,
    }


def extract_image_prompt_metadata(raw: bytes) -> dict[str, Any]:
    """Inspect image bytes and extract embedded prompts if present (A1111/Civitai, ComfyUI, NovelAI)."""
    chunks = read_png_text_chunks(raw)
    if not chunks:
        return {"found": False, "format": "", "positive": "", "negative": "", "params": {}}

    if "parameters" in chunks:
        parsed = _parse_a1111_parameters(chunks["parameters"])
        if parsed.get("found"):
            return parsed

    if "prompt" in chunks:
        parsed = _parse_comfy_prompt(chunks["prompt"])
        if parsed.get("found"):
            return parsed

    if "Comment" in chunks or "Description" in chunks:
        pos = str(chunks.get("Description") or "").strip()
        neg = ""
        params: dict[str, Any] = {}
        if "Comment" in chunks:
            try:
                cobj = json.loads(chunks["Comment"])
                if isinstance(cobj, dict):
                    pos = str(cobj.get("prompt") or pos).strip()
                    neg = str(cobj.get("uc") or "").strip()
                    for k in ("steps", "seed", "width", "height"):
                        if isinstance(cobj.get(k), int):
                            params[k] = cobj[k]
                    if isinstance(cobj.get("scale"), (int, float)):
                        params["cfg"] = float(cobj["scale"])
            except Exception:
                pass
        if pos or neg:
            return {"found": True, "format": "NovelAI", "positive": pos, "negative": neg, "params": params}

    return {"found": False, "format": "", "positive": "", "negative": "", "params": {}}
