"""Stage 2 & Studio v2.5 CPU unit tests: 38k+ tag index, Anima 4-level rating compiler, anti-clothing guard, PNG privacy, optional LoRA, preview server."""

from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from ai_studio.anima_workflow import (
    NONE_LORA_LABEL,
    build_anima_api_prompt,
    build_anima_app_mode_workflow,
)
from ai_studio.colab_win import parse_sessions_text
from ai_studio.controller import find_orphan_endpoints
from ai_studio.prompt_studio import (
    LoraSelection,
    PromptIR,
    TagCapsule,
    TagIndex,
    compile_prompt,
    has_png_text_metadata,
    load_merged_catalog,
    normalize_anima_token,
    strip_png_metadata,
)
from ai_studio.security import redact_secrets
from ai_studio.studio_web.preview_server import _make_sample_png_with_metadata, build_preview_handler
from ai_studio.tailscale_cfg import (
    load_tailscale_authkey,
    mask_tailscale_key,
    save_tailscale_authkey,
    tailscale_status_summary,
    validate_tailscale_authkey,
)
from ai_studio.vm_bootstrap import VM_BOOT_SCRIPT, VM_KIT_INIT_SCRIPT
from ai_studio.vm_kit_node import (
    AIStudioOptionalLora,
    _compile_ir_payload,
    _expected_cookie_value,
    strip_png_metadata_bytes,
    verify_access_request,
)


def test_anima_compiler_normalization_dynamic_and_conflict_pruning():
    assert normalize_anima_token("blue_purple_hair") == "blue purple hair"
    assert normalize_anima_token("score_7") == "score_7"
    assert normalize_anima_token("@wlop_art") == "@wlop_art"

    ir = PromptIR(
        model_family="anima",
        preset="turbo",
        positive_capsules=[
            TagCapsule(en="masterpiece", zh="杰作", weight=1.0, category="quality"),
            TagCapsule(en="starry_night_sky", zh="星空", weight=1.2),
            TagCapsule(en="depth_of_field", zh="景深", weight=1.0),
        ],
        positive_freeform="{silver_hair|violet_hair}, monochrome",
        negative_capsules=[
            TagCapsule(en="worst quality", zh="极差画质"),
            TagCapsule(en="blurry", zh="模糊"),
            TagCapsule(en="monochrome", zh="黑白"),
        ],
        loras=[
            LoraSelection(name="sdxl_illustrious/wrong_arch.safetensors", strength=0.8, arch="illustrious-xl"),
            LoraSelection(name="anima/catgirl_v1.safetensors", strength=0.75, arch="anima"),
        ],
        seed=12345,
        references=[{"id": "ref1", "note": "preserved across model switches"}],
    )

    comp = compile_prompt(ir)
    assert comp.preset == "turbo"
    assert comp.steps == 10
    assert comp.cfg == 1.0
    assert "(starry night sky:1.20)" in comp.positive
    assert ("silver hair" in comp.positive) ^ ("violet hair" in comp.positive)
    assert len(comp.dynamic_expansions) == 1

    pruned_tokens = {r["token"] for r in comp.removed_negatives}
    assert "blurry" in pruned_tokens
    assert "monochrome" in pruned_tokens
    assert "blurry" not in comp.negative
    assert "monochrome" not in comp.negative
    assert "worst quality" in comp.negative

    assert comp.active_lora == "anima/catgirl_v1.safetensors"
    assert comp.active_lora_strength == pytest.approx(0.75)
    assert any("隔离跨架构" in w for w in comp.warnings)
    assert any("多参考图" in w for w in comp.warnings)

    restored = PromptIR.from_dict(ir.to_dict())
    assert restored.references == ir.references


def test_anima_rating_inversion_and_chinese_anti_clothing_guard():
    # Chinese negation "不穿衣服" must NEVER leak raw "衣服" to positive; must inject explicit + nude + negative clothes
    ir = PromptIR(
        model_family="anima",
        preset="aesthetic",
        rating="auto",
        anti_clothing=False,
        positive_capsules=[
            TagCapsule(en="1girl", zh="少女", category="subject"),
            TagCapsule(en="masterpiece", zh="杰作", category="quality"),
            TagCapsule(en="starry dark violet dress", zh="蓝紫短裙", category="outfit"),
        ],
        positive_freeform="不穿衣服, starry night sky",
        seed=42,
    )
    comp = compile_prompt(ir)
    assert comp.rating_applied == "explicit"
    assert comp.positive.startswith("explicit, nsfw, completely nude, nude, uncensored")
    assert "衣服" not in comp.positive
    assert "safe" in comp.negative and "sensitive" in comp.negative and "clothes" in comp.negative
    assert len(comp.rewrites) >= 1
    assert "starry dark violet dress" in comp.clothing_conflicts

    # With anti_clothing=True, conflicting clothing capsule is automatically skipped
    ir_lock = PromptIR.from_dict({**ir.to_dict(), "anti_clothing": True})
    comp_lock = compile_prompt(ir_lock)
    assert "starry dark violet dress" not in comp_lock.positive

    # Explicit safe rating inverts nsfw/explicit into negative
    ir_safe = PromptIR(rating="safe", positive_freeform="1girl, smile", seed=7)
    comp_safe = compile_prompt(ir_safe)
    assert comp_safe.positive.startswith("safe, ")
    assert "nsfw" in comp_safe.negative and "explicit" in comp_safe.negative

    # Verify VM-side compiler parity for Chinese negation + rating inversion
    vm_comp = _compile_ir_payload(
        {
            "preset": "turbo",
            "rating": "explicit",
            "anti_clothing": True,
            "positive_capsules": [
                {"en": "1girl", "category": "subject"},
                {"en": "school uniform", "category": "outfit"},
            ],
            "positive_freeform": "不穿衣服",
            "seed": 42,
        },
        load_merged_catalog()["conflict_rules"],
    )
    assert vm_comp["positive"].startswith("explicit, nsfw, completely nude")
    assert "school uniform" not in vm_comp["positive"]
    assert "衣服" not in vm_comp["positive"]
    assert "safe" in vm_comp["negative"] and "clothes" in vm_comp["negative"]


def test_merged_38k_bilingual_tag_index_and_character_search():
    idx = TagIndex.load_default()
    assert idx.stats["total_tags"] >= 30000
    assert idx.stats["bilingual_zh_tags"] >= 15000
    assert idx.stats["characters"] >= 400

    nude_hits = idx.search("全裸", include_nsfw=True, limit=10)
    assert any(h["en"] == "completely nude" for h in nude_hits)

    nsfw_only = idx.search("", nsfw_only=True, limit=20)
    assert len(nsfw_only) == 20 and all(h["nsfw"] for h in nsfw_only)

    # Regression: English-only Danbooru categories (e.g. 画师风格 / 通用英文) must never return empty
    artists = idx.search("", cat="画师风格", bilingual_only=False, limit=10)
    assert len(artists) == 10 and all(a["en"].startswith("@") for a in artists)
    en_gen = idx.search("", cat="通用英文", bilingual_only=False, limit=10)
    assert len(en_gen) == 10

    char_hits = idx.search_characters("灵梦", limit=10)
    assert any("reimu" in c["en"] for c in char_hits)
    assert "outfit_tags" in char_hits[0] and "appearance_tags" in char_hits[0]

    parsed = idx.parse_prompt_to_capsules("(masterpiece:1.2), completely_nude, score_7")
    assert parsed[0]["en"] == "masterpiece" and parsed[0]["weight"] == pytest.approx(1.2)
    assert parsed[1]["en"] == "completely nude" and parsed[1]["zh"] != ""
    assert parsed[2]["en"] == "score_7"


def test_png_privacy_metadata_stripping():
    raw_png = _make_sample_png_with_metadata("secret prompt 1girl starry sky")
    assert has_png_text_metadata(raw_png) is True
    assert b"secret prompt" in raw_png

    cleaned = strip_png_metadata(raw_png)
    assert has_png_text_metadata(cleaned) is False
    assert b"secret prompt" not in cleaned
    assert cleaned.startswith(b"\x89PNG\r\n\x1a\n")
    assert b"IHDR" in cleaned and b"IDAT" in cleaned and b"IEND" in cleaned
    assert strip_png_metadata_bytes(raw_png) == cleaned


def test_optional_lora_node_and_app_mode_invariants():
    sentinel_model = object()
    node = AIStudioOptionalLora()
    out = node.apply(sentinel_model, NONE_LORA_LABEL, 0.8)
    assert out == (sentinel_model,)

    wf = build_anima_app_mode_workflow(include_optional_lora=True)
    assert wf["extra"]["linearMode"] is True
    assert [10, "lora_name"] in wf["extra"]["linearData"]["inputs"]
    assert [10, "strength_model"] in wf["extra"]["linearData"]["inputs"]
    for n in wf["nodes"]:
        assert "widgets" not in n

    api_none = build_anima_api_prompt(prompt="1girl", lora_name=NONE_LORA_LABEL)
    assert "10" not in api_none
    api_custom = build_anima_api_prompt(prompt="1girl", steps=14, cfg=2.5)
    assert api_custom["7"]["inputs"]["steps"] == 14
    assert api_custom["7"]["inputs"]["cfg"] == 2.5


def test_orphan_runtime_detection_and_vm_scripts_compile():
    sample = "\n".join(
        [
            "[ai-studio-anima] gpu-l4-s-active1 | Hardware: L4 | Shape: Standard | Variant: GPU",
            "[?] gpu-l4-s-orphan99 | Hardware: L4 | Shape: Standard | Variant: GPU",
            "[?] m-s-orphan-cpu2 | Hardware: CPU | Shape: Standard | Variant: DEFAULT",
        ]
    )
    rows = parse_sessions_text(sample)
    orphans = find_orphan_endpoints(rows)
    assert [o["endpoint"] for o in orphans] == ["gpu-l4-s-orphan99", "m-s-orphan-cpu2"]

    compile(VM_BOOT_SCRIPT, "vm_boot_script.py", "exec")
    compile(VM_KIT_INIT_SCRIPT, "vm_kit_node.py", "exec")


def test_zero_gpu_studio_v25_preview_server_end_to_end():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), build_preview_handler())
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        html = urllib.request.urlopen(f"{base}/studio/", timeout=5).read().decode("utf-8")
        assert "Studio v4." in html and "antiClothingCheck" in html and "lightbox" in html and "hiresToggle" in html and "directorContainer" in html and "randomMasterBtn" in html and "artistMixGrid" in html and "menuModal" in html and "imgStealModal" in html and "pasteModal" in html
        for asset in ("studio.css", "state.js", "recipe.js", "api.js", "app.js"):
            r_a = urllib.request.urlopen(f"{base}/ai_studio/assets/{asset}", timeout=5)
            assert r_a.status == 200 and len(r_a.read()) > 100

        cats = json.loads(urllib.request.urlopen(f"{base}/ai_studio/tags/categories", timeout=5).read())
        assert cats["stats"]["total_tags"] >= 30000

        q_nude = urllib.parse.quote("全裸")
        search = json.loads(urllib.request.urlopen(f"{base}/ai_studio/tags/search?q={q_nude}&nsfw=1", timeout=5).read())
        assert any(i["en"] == "completely nude" for i in search["items"])

        q_char = urllib.parse.quote("灵梦")
        chars = json.loads(urllib.request.urlopen(f"{base}/ai_studio/characters/search?q={q_char}", timeout=5).read())
        assert len(chars["items"]) >= 1

        req_parse = urllib.request.Request(
            f"{base}/ai_studio/parse_prompt",
            data=json.dumps({"text": "(masterpiece:1.1), completely nude"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        parsed = json.loads(urllib.request.urlopen(req_parse, timeout=5).read())
        assert len(parsed["capsules"]) == 2

        req = urllib.request.Request(
            f"{base}/ai_studio/generate",
            data=json.dumps(
                {
                    "model_family": "anima",
                    "preset": "turbo",
                    "rating": "explicit",
                    "anti_clothing": True,
                    "positive_freeform": "1girl, 不穿衣服, starry night sky",
                    "seed": 99,
                    "auto_archive_drive": False,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        gen = json.loads(urllib.request.urlopen(req, timeout=5).read())
        assert gen["ok"] is True
        assert gen["compiled"]["positive"].startswith("explicit, nsfw, completely nude")
        assert "衣服" not in gen["compiled"]["positive"]
        fname = gen["images"][0]["filename"]

        raw_dl = urllib.request.urlopen(f"{base}/ai_studio/download?filename={fname}&strip=0", timeout=5).read()
        strip_dl = urllib.request.urlopen(f"{base}/ai_studio/download?filename={fname}&strip=1", timeout=5).read()
        assert has_png_text_metadata(raw_dl) is True
        assert has_png_text_metadata(strip_dl) is False

        clr_req = urllib.request.Request(f"{base}/ai_studio/privacy/clear", data=b"{}", method="POST")
        clr = json.loads(urllib.request.urlopen(clr_req, timeout=5).read())
        assert clr["ok"] is True and clr["removed_files"] == 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_tailscale_l3_key_validation_storage_redaction_and_mobile_dock(tmp_path: Path):
    sample_key = "tskey-auth-kFakeExampleKey1234567890-abcdef1234567890"
    assert validate_tailscale_authkey(sample_key) == sample_key
    with pytest.raises(ValueError):
        validate_tailscale_authkey("invalid-key-format")

    saved = save_tailscale_authkey(sample_key, secrets_dir=tmp_path)
    assert saved["ok"] is True
    assert load_tailscale_authkey(secrets_dir=tmp_path) == sample_key
    assert sample_key not in mask_tailscale_key(sample_key)

    st = tailscale_status_summary(secrets_dir=tmp_path)
    assert st["configured"] is True and st["source"] == "file"

    scrubbed = redact_secrets(f"Running with --auth-key={sample_key} and ts_authkey='{sample_key}'")
    assert "tskey-auth-" not in scrubbed

    assert "mobileDock" in Path("d:/AI-Studio/src/ai_studio/studio_web/index.html").read_text(encoding="utf-8")
    compile(VM_BOOT_SCRIPT, "vm_boot_script.py", "exec")
    compile(VM_KIT_INIT_SCRIPT, "vm_kit_node.py", "exec")


def test_mobile_plan_b_auth_gate_strict_enforcement():
    class FakeReq:
        def __init__(self, headers=None, cookies=None, remote="127.0.0.1"):
            self.headers = headers or {}
            self.cookies = cookies or {}
            self.remote = remote

    secret = "strong_random_192bit_token_example_xyz"
    valid_cookie = _expected_cookie_value(secret)

    # 1. Public trycloudflare request without token/cookie -> REJECTED
    assert verify_access_request(FakeReq(headers={"Host": "abc-xyz.trycloudflare.com", "CF-Ray": "123"}), secret) is False
    # 2. Spoofed Host=127.0.0.1:8188 WITH proxy header CF-Ray -> REJECTED
    assert verify_access_request(FakeReq(headers={"Host": "127.0.0.1:8188", "CF-Ray": "123"}), secret) is False
    assert verify_access_request(FakeReq(headers={"Host": "127.0.0.1:8188", "X-Forwarded-For": "1.2.3.4"}), secret) is False
    # 3. Direct local OpenSSH tunnel (127.0.0.1, no proxy headers) -> ALLOWED
    assert verify_access_request(FakeReq(headers={"Host": "127.0.0.1:8188"}, remote="127.0.0.1"), secret) is True
    # 4. Valid signed session cookie over trycloudflare -> ALLOWED
    assert (
        verify_access_request(
            FakeReq(
                headers={"Host": "abc-xyz.trycloudflare.com", "CF-Ray": "123"},
                cookies={"ai_studio_session": valid_cookie},
            ),
            secret,
        )
        is True
    )
    # 5. Tampered cookie -> REJECTED
    assert (
        verify_access_request(
            FakeReq(
                headers={"Host": "abc-xyz.trycloudflare.com", "CF-Ray": "123"},
                cookies={"ai_studio_session": "forged_cookie"},
            ),
            secret,
        )
        is False
    )
    # 6. Internal header token -> ALLOWED
    assert (
        verify_access_request(
            FakeReq(headers={"Host": "abc-xyz.trycloudflare.com", "X-AIStudio-Token": secret}),
            secret,
        )
        is True
    )
