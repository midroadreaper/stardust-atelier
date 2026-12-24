"""Stage 3A CPU unit tests: Illustrious XL (WAI-NSFW-illustrious-SDXL v17.0) profile, workflow, compiler, and VM parity."""

from __future__ import annotations

import pytest

from ai_studio.anima_workflow import NONE_LORA_LABEL
from ai_studio.illustrious_workflow import (
    build_illustrious_api_prompt,
    build_illustrious_app_mode_workflow,
)
from ai_studio.prompt_studio import (
    LoraSelection,
    PromptIR,
    TagCapsule,
    compile_prompt,
    load_merged_catalog,
    supported_model_cards,
)
from ai_studio.stage1b import load_profile
from ai_studio.vm_bootstrap import VM_BOOT_SCRIPT, VM_KIT_INIT_SCRIPT
from ai_studio.vm_kit_node import _build_illustrious_graph, _compile_ir_payload


def test_illustrious_profile_sha256_and_isolation():
    prof = load_profile("illustrious-xl")
    assert prof["family"] == "illustrious-xl"
    assert prof["lora_arch_dir"] == "sdxl_illustrious"
    assert len(prof["models"]) == 9
    m = prof["models"][0]
    assert m["filename"] == "waiIllustriousSDXL_v170.safetensors"
    assert m["sha256"] == "f116b0c78ff441467b0cdc8f1936e1ed18ea31e9997c7b132b1b8db533f0bd04"
    assert m["size_bytes"] == 6938040682
    assert m["drive_subdir"] == "models/checkpoints"
    loras = [x for x in prof["models"] if x["role"] == "lora"]
    assert len(loras) == 8
    for l in loras:
        assert l["filename"].endswith(".safetensors")
        assert l["drive_subdir"] == "models/loras/sdxl_illustrious"

    cards = {c["id"]: c for c in supported_model_cards()}
    assert cards["illustrious-xl"]["active"] is True
    assert len(cards["illustrious-xl"]["presets"]) == 2


def test_illustrious_api_graph_and_app_mode_invariants():
    api = build_illustrious_api_prompt(prompt="masterpiece, 1girl", preset="wai_v17", seed=100)
    assert api["1"]["class_type"] == "CheckpointLoaderSimple"
    assert api["1"]["inputs"]["ckpt_name"] == "waiIllustriousSDXL_v170.safetensors"
    assert api["2"]["class_type"] == "CLIPSetLastLayer"
    assert api["2"]["inputs"]["stop_at_clip_layer"] == -2
    assert api["7"]["inputs"]["sampler_name"] == "euler_ancestral"
    assert api["7"]["inputs"]["steps"] == 28
    assert api["7"]["inputs"]["cfg"] == 6.0
    assert "10" not in api

    api_lora = build_illustrious_api_prompt(
        prompt="1girl",
        lora_name="sdxl_illustrious/char_v1.safetensors",
        lora_strength=0.75,
    )
    assert api_lora["10"]["class_type"] == "LoraLoader"
    assert api_lora["7"]["inputs"]["model"] == ["10", 0]
    assert api_lora["4"]["inputs"]["clip"] == ["10", 1]

    api_none = build_illustrious_api_prompt(prompt="1girl", lora_name=NONE_LORA_LABEL)
    assert "10" not in api_none

    wf = build_illustrious_app_mode_workflow(include_optional_lora=True)
    assert wf["extra"]["linearMode"] is True
    assert [10, "lora_name"] in wf["extra"]["linearData"]["inputs"]
    assert wf["extra"]["linearData"]["outputs"] == [9]
    for node in wf["nodes"]:
        assert "widgets" not in node


def test_illustrious_compiler_strips_score_and_artist_at_and_matches_vm():
    ir = PromptIR(
        model_family="illustrious-xl",
        preset="wai_v17",
        rating="explicit",
        anti_clothing=True,
        positive_capsules=[
            TagCapsule(en="masterpiece", zh="杰作", category="quality"),
            TagCapsule(en="score_7", zh="Anima分", category="quality"),
            TagCapsule(en="@wlop", zh="画师", category="画师风格"),
            TagCapsule(en="1girl", zh="少女", category="subject"),
            TagCapsule(en="school uniform", zh="制服", category="outfit"),
        ],
        positive_freeform="不穿衣服, starry_night_sky",
        loras=[
            LoraSelection(name="anima/wrong_anima.safetensors", strength=0.8, arch="anima"),
            LoraSelection(name="sdxl_illustrious/good_char.safetensors", strength=0.7, arch="illustrious-xl"),
        ],
        seed=2026,
    )

    comp = compile_prompt(ir)
    assert comp.preset == "wai_v17"
    assert comp.steps == 28 and comp.cfg == 6.0
    assert comp.positive.startswith("explicit, nsfw, completely nude, nude, uncensored")
    assert "score_7" not in comp.positive
    assert "@wlop" not in comp.positive and "wlop" in comp.positive
    assert "school uniform" not in comp.positive
    assert "衣服" not in comp.positive
    assert "safe" in comp.negative and "clothes" in comp.negative
    assert comp.active_lora == "sdxl_illustrious/good_char.safetensors"
    assert any("隔离跨架构" in w for w in comp.warnings)

    # Verify VM compiler + graph builder parity
    vm_comp = _compile_ir_payload(ir.to_dict(), load_merged_catalog()["conflict_rules"])
    assert vm_comp["preset"] == "wai_v17"
    assert "score_7" not in vm_comp["positive"]
    assert "@wlop" not in vm_comp["positive"] and "wlop" in vm_comp["positive"]
    assert "school uniform" not in vm_comp["positive"]
    graph = _build_illustrious_graph(vm_comp)
    assert graph["1"]["class_type"] == "CheckpointLoaderSimple"
    assert graph["2"]["inputs"]["stop_at_clip_layer"] == -2
    assert graph["7"]["inputs"]["sampler_name"] == "euler_ancestral"

    compile(VM_BOOT_SCRIPT, "vm_boot_script.py", "exec")
    compile(VM_KIT_INIT_SCRIPT, "vm_kit_node.py", "exec")


def test_studio_v26_multi_lora_hires_and_aesthetic_catalog():
    from ai_studio.anima_workflow import build_anima_api_prompt
    from ai_studio.vm_kit_node import _build_anima_graph

    ir = PromptIR(
        model_family="illustrious-xl",
        preset="wai_v17",
        positive_capsules=[TagCapsule(en="1girl", zh="少女", category="subject")],
        loras=[
            LoraSelection(name="sdxl_illustrious/USNR_STYLE_ILL_V1_lokr3-000024.safetensors", strength=0.72, arch="illustrious-xl"),
            LoraSelection(name="sdxl_illustrious/Smooth_Booster_v5.safetensors", strength=0.45, arch="illustrious-xl"),
            LoraSelection(name="sdxl_illustrious/AddMicroDetails_Illustrious_v6.safetensors", strength=0.40, arch="illustrious-xl"),
            LoraSelection(name="sdxl_illustrious/extra_4th_allowed.safetensors", strength=0.50, arch="illustrious-xl"),
        ],
        width=896,
        height=1152,
        hires_fix=True,
        hires_scale=1.5,
        hires_denoise=0.45,
        seed=42,
    )
    comp = compile_prompt(ir)
    assert len(comp.active_loras) == 4
    assert comp.active_lora == "sdxl_illustrious/USNR_STYLE_ILL_V1_lokr3-000024.safetensors"
    assert comp.hires_fix is True
    assert comp.hires_scale == 1.5
    assert comp.hires_denoise == 0.45

    # Local + VM multi-LoRA chaining & Hires Fix graph parity
    g_local = build_illustrious_api_prompt(
        prompt=comp.positive,
        negative_prompt=comp.negative,
        loras=comp.active_loras,
        hires_fix=True,
        hires_scale=1.5,
        hires_denoise=0.45,
        width=896,
        height=1152,
        seed=42,
    )
    assert g_local["10"]["inputs"]["model"] == ["1", 0]
    assert g_local["11"]["inputs"]["model"] == ["10", 0]
    assert g_local["12"]["inputs"]["model"] == ["11", 0]
    assert g_local["103"]["inputs"]["model"] == ["12", 0]
    assert g_local["7"]["inputs"]["model"] == ["103", 0]
    assert g_local["4"]["inputs"]["clip"] == ["103", 1]
    assert g_local["20"]["class_type"] == "ImageScaleBy"
    assert g_local["20"]["inputs"]["scale_by"] == 1.5
    assert g_local["21"]["class_type"] == "VAEEncode"
    assert g_local["22"]["class_type"] == "KSampler"
    assert g_local["22"]["inputs"]["denoise"] == 0.45
    assert g_local["22"]["inputs"]["model"] == ["103", 0]
    assert g_local["9"]["inputs"]["images"] == ["23", 0]

    # Guardrail: oversized base dimensions clamp hires_scale to keep max side <= 1920px
    g_clamp = build_illustrious_api_prompt(prompt="1girl", width=1536, height=1536, hires_fix=True, hires_scale=1.75)
    assert g_clamp["20"]["inputs"]["scale_by"] <= 1.25

    vm_comp = _compile_ir_payload(ir.to_dict(), load_merged_catalog()["conflict_rules"])
    assert len(vm_comp["active_loras"]) == 4
    assert vm_comp["hires_fix"] is True
    g_vm = _build_illustrious_graph(vm_comp)
    assert g_vm["12"]["class_type"] == "LoraLoader"
    assert g_vm["103"]["class_type"] == "LoraLoader"
    assert g_vm["22"]["class_type"] == "KSampler"
    assert g_vm["9"]["inputs"]["images"] == ["23", 0]

    # Anima multi-LoRA + Hires Fix parity
    g_an = build_anima_api_prompt(
        prompt="1girl",
        preset="turbo",
        loras=[{"name": "anima/a.safetensors", "strength": 0.7}, {"name": "anima/b.safetensors", "strength": 0.5}],
        hires_fix=True,
        seed=7,
    )
    assert g_an["10"]["class_type"] == "LoraLoaderModelOnly"
    assert g_an["11"]["inputs"]["model"] == ["10", 0]
    assert g_an["22"]["inputs"]["steps"] == 8
    assert g_an["9"]["inputs"]["images"] == ["23", 0]

    vm_an = _compile_ir_payload(
        PromptIR(
            model_family="anima",
            preset="turbo",
            loras=[LoraSelection(name="anima/a.safetensors", strength=0.7, arch="anima")],
            hires_fix=True,
            seed=7,
        ).to_dict(),
        [],
    )
    g_vm_an = _build_anima_graph(vm_an)
    assert g_vm_an["22"]["inputs"]["steps"] == 8
    assert g_vm_an["9"]["inputs"]["images"] == ["23", 0]

    # Catalog v2.7 presets, artist mixes, randomizer scenes, director blocks, showcase recipes, and comparison showcase
    cat = load_merged_catalog()
    assert len(cat["style_cards"]) == 8
    assert len(cat["artist_mixes"]) == 8
    assert len(cat["randomizer_scenes"]) == 12
    assert len(cat["director_blocks"]) == 4
    assert len(cat["showcase_recipes"]) == 16
    assert cat["comparison_showcase"]["before_image"].endswith(".webp")
    assert cat["comparison_showcase"]["after_image"].endswith(".webp")
    for sc in cat["style_cards"]:
        assert sc.get("preview", "").startswith("/ai_studio/previews/")
        assert isinstance(sc.get("recommended_loras"), list)
    for mx in cat["artist_mixes"]:
        assert mx.get("preview", "").startswith("/ai_studio/previews/")
        assert len(mx.get("artists") or []) >= 2

    # Verify rendered preview WebP assets served safely (and path traversal blocked)
    from http.server import ThreadingHTTPServer
    import threading
    import urllib.error
    import urllib.request
    from ai_studio.studio_web import STUDIO_HTML_PATH
    from ai_studio.studio_web.preview_server import build_preview_handler

    prev_dir = STUDIO_HTML_PATH.parent / "previews"
    expected_urls = {
        cat["comparison_showcase"]["before_image"],
        cat["comparison_showcase"]["after_image"],
        *(sc["preview"] for sc in cat["style_cards"]),
        *(mx["preview"] for mx in cat["artist_mixes"]),
        *(rec["preview"] for rec in cat["showcase_recipes"]),
    }
    assert len(expected_urls) == 33
    for url in sorted(expected_urls):
        fpath = prev_dir / url.rsplit("/", 1)[-1]
        assert fpath.is_file() and fpath.stat().st_size > 10_000, f"Missing preview: {fpath}"
    existing_urls = sorted(expected_urls)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), build_preview_handler())
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        sample = existing_urls[0]
        raw = urllib.request.urlopen(f"http://127.0.0.1:{port}{sample}", timeout=5).read()
        assert raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/ai_studio/previews/..%2Findex.html", timeout=5)
        assert exc.value.code == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_studio_v28_png_metadata_extract_multiline_paste_and_menu_builder():
    import base64
    import json
    import struct
    import zlib
    from http.server import ThreadingHTTPServer
    import threading
    import urllib.request

    from ai_studio.prompt_studio import extract_image_prompt_metadata, load_merged_catalog
    from ai_studio.studio_web.preview_server import build_preview_handler
    from ai_studio.vm_kit_node import _extract_image_prompt_metadata, _split_pos_neg_paste

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    def _make_png(text_entries: dict[str, str]) -> bytes:
        ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
        idat = zlib.compress(b"\x00" + b"\x00" * 6 + b"\x00" + b"\x00" * 6)
        chunks = [b"\x89PNG\r\n\x1a\n", _chunk(b"IHDR", ihdr)]
        for k, v in text_entries.items():
            chunks.append(_chunk(b"tEXt", k.encode("latin-1") + b"\x00" + v.encode("utf-8")))
        chunks.append(_chunk(b"IDAT", idat))
        chunks.append(_chunk(b"IEND", b""))
        return b"".join(chunks)

    # 1. A1111 / Civitai PNG metadata
    a1111_png = _make_png(
        {
            "parameters": (
                "masterpiece, best quality, 1girl, cat ears, venetian blinds shadow\n"
                "Negative prompt: worst quality, blurry, bad anatomy\n"
                "Steps: 28, Sampler: Euler a, CFG scale: 6.0, Seed: 123456, Size: 896x1152"
            )
        }
    )
    m1 = extract_image_prompt_metadata(a1111_png)
    m1_vm = _extract_image_prompt_metadata(a1111_png)
    assert m1["found"] and m1["format"] == "A1111 / Civitai"
    assert "cat ears" in m1["positive"] and "bad anatomy" in m1["negative"]
    assert m1["params"]["width"] == 896 and m1["params"]["height"] == 1152 and m1["params"]["steps"] == 28
    assert m1_vm == m1

    # 2. ComfyUI graph PNG metadata
    comfy_graph = {
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "1girl, starry night sky, rim lighting"}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "worst quality, watermark"}},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024}},
        "7": {"class_type": "KSampler", "inputs": {"positive": ["4", 0], "negative": ["5", 0], "steps": 30, "cfg": 4.0, "seed": 99}},
    }
    comfy_png = _make_png({"prompt": json.dumps(comfy_graph)})
    m2 = extract_image_prompt_metadata(comfy_png)
    assert m2["found"] and m2["format"] == "ComfyUI"
    assert "starry night sky" in m2["positive"] and "watermark" in m2["negative"]
    assert m2["params"]["steps"] == 30 and m2["params"]["width"] == 1024
    assert _extract_image_prompt_metadata(comfy_png) == m2

    # 3. Multiline assistant Positive/Negative paste split
    p_txt, n_txt = _split_pos_neg_paste("Positive:\n1girl, glossy skin, warm lamp\nNegative:\nworst quality, flat lighting\nSteps: 28")
    assert "glossy skin" in p_txt and "flat lighting" in n_txt and "Steps" not in n_txt

    # 4. 6-step Chinese Menu Builder structure
    cat = load_merged_catalog()
    steps = cat["menu_builder"]["steps"]
    assert len(steps) == 6
    assert any(it.get("anti_clothing") for it in steps[1]["items"])

    # 5. Local preview server /ai_studio/inspect_image & /ai_studio/parse_prompt E2E
    srv = ThreadingHTTPServer(("127.0.0.1", 0), build_preview_handler())
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/ai_studio/inspect_image",
            data=json.dumps({"image_b64": "data:image/png;base64," + base64.b64encode(a1111_png).decode("ascii")}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        res = json.loads(urllib.request.urlopen(req, timeout=5).read().decode("utf-8"))
        assert res["ok"] is True and res["metadata"]["found"] is True
        assert any(c["en"] == "cat ears" for c in res["positive_capsules"])
        assert any(c["en"] == "bad anatomy" for c in res["negative_capsules"])
    finally:
        srv.shutdown()
        srv.server_close()
