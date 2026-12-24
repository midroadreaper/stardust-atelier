"""Stage 3D CPU unit tests: Qwen-Image-2.1 (Community Uncensored Omni v0.2 INT8 + Multi-Reference Fusion/Editing)."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest

from ai_studio.anima_workflow import NONE_LORA_LABEL
from ai_studio.prompt_studio import (
    LoraSelection,
    PromptIR,
    TagCapsule,
    compile_prompt,
    load_merged_catalog,
    supported_model_cards,
)
from ai_studio.qwen21_workflow import (
    QWEN21_MAX_SHIFT,
    QWEN21_TURBO_4STEP_LORA,
    QWEN21_TURBO_8STEP_LORA,
    build_qwen21_api_prompt,
    build_qwen21_app_mode_workflow,
)
from ai_studio.stage1b import load_profile
from ai_studio.studio_web import load_studio_html
from ai_studio.vm_bootstrap import VM_BOOT_SCRIPT, VM_KIT_INIT_SCRIPT
from ai_studio.vm_kit_node import _build_qwen21_graph, _compile_ir_payload, _save_ref_image_bytes


def _tiny_png(w: int = 16, h: int = 12) -> bytes:
    rows = b"".join(b"\x00" + b"\x11\x22\x33" * w for _ in range(h))

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(rows))
        + _chunk(b"IEND", b"")
    )


def test_qwen21_profile_sha256_and_no_pe_censor_weights():
    prof = load_profile("qwen-image-2.1")
    assert prof["family"] == "qwen-image-2.1"
    assert prof["lora_arch_dir"] == "qwen21"
    assert prof["accelerator"] == "L4"
    assert len(prof["models"]) == 5

    by_id = {m["id"]: m for m in prof["models"]}
    assert by_id["qwen21-omni-v02-int8"]["sha256"] == "ba67cd41420dece1c922005af206dc3fd0dba095870a36922b2de7de7dc69d24"
    assert by_id["qwen21-te-qwen3vl-8b-int8"]["sha256"] == "8bfd0f6e12abf2d2d697ecc888e5e90b0d6741d6708f05799f53afa560452e8f"
    assert by_id["qwen21-vae-bf16"]["sha256"] == "bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9"
    assert by_id["qwen21-turbo-8step-lora"]["sha256"] == "cc3ede9ea9c73f37c599a1de3f19406c5a243ea0646a5efe7123d5ae8e8c2aa4"
    assert by_id["qwen21-turbo-4step-lora"]["sha256"] == "e578eab5051599d5231ca11e6695386d604d737b324b49140a206e77890a7e47"

    for m in prof["models"]:
        assert m["filename"].endswith(".safetensors")
        assert "_pe_" not in m["filename"].lower()

    cards = {c["id"]: c for c in supported_model_cards()}
    assert cards["qwen-image-2.1"]["active"] is True
    assert [p["id"] for p in cards["qwen-image-2.1"]["presets"]] == [
        "omni_turbo_8step",
        "omni_turbo_4step",
        "omni_quality",
    ]


def test_qwen21_api_graph_t2i_multi_ref_turbo_quality_and_hires():
    # 1. Turbo 8-step T2I (no refs, empty neg at CFG 1.0, 32px align, QwenImage21Cache + ModelSamplingFlux)
    g = build_qwen21_api_prompt(
        prompt="二次元少女坐在东京雨夜咖啡馆靠窗位置",
        preset="omni_turbo_8step",
        width=1040,
        height=1025,
        seed=123,
    )
    assert g["1"]["class_type"] == "UNETLoader"
    assert g["1"]["inputs"]["unet_name"] == "qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors"
    assert g["2"]["class_type"] == "CLIPLoader"
    assert g["2"]["inputs"]["type"] == "qwen_image"
    assert g["2"]["inputs"]["clip_name"] == "qwen3vl_8b_int8_convrot.safetensors"
    assert g["3"]["inputs"]["vae_name"] == "qwen_image_2.1_vae_bf16.safetensors"
    assert g["4"]["class_type"] == "TextEncodeQwenImage21"
    assert g["4"]["inputs"]["negative_prompt"] == ""
    assert "images.image_1" not in g["4"]["inputs"]
    assert g["6"]["inputs"]["width"] == 1024 and g["6"]["inputs"]["height"] == 1024
    assert g["10"]["class_type"] == "LoraLoaderModelOnly"
    assert g["10"]["inputs"]["lora_name"] == QWEN21_TURBO_8STEP_LORA
    assert g["14"]["class_type"] == "QwenImage21Cache"
    assert g["14"]["inputs"]["model"] == ["10", 0]
    assert g["15"]["class_type"] == "ModelSamplingFlux"
    assert g["15"]["inputs"]["max_shift"] == pytest.approx(QWEN21_MAX_SHIFT)
    assert g["7"]["inputs"]["model"] == ["15", 0]
    assert g["7"]["inputs"]["positive"] == ["4", 0]
    assert g["7"]["inputs"]["negative"] == ["4", 1]
    assert g["7"]["inputs"]["steps"] == 8 and g["7"]["inputs"]["cfg"] == 1.0
    assert g["7"]["inputs"]["sampler_name"] == "er_sde" and g["7"]["inputs"]["scheduler"] == "simple"

    # 2. Turbo 4-step + 2 reference images (break-dimension fusion) + deduplicate built-in turbo LoRA
    g_ref = build_qwen21_api_prompt(
        prompt="将图1的二次元角色融入图2的东京街头实拍背景，保留动漫线条并生成真实接触阴影",
        preset="omni_turbo_4step",
        reference_images=[
            {"filename": "ai_studio_refs/char1.png"},
            {"filename": "ai_studio_refs/bg2.jpg"},
            {"filename": "../evil.png"},
        ],
        loras=[
            {"name": QWEN21_TURBO_4STEP_LORA, "strength": 1.0},
            {"name": "qwen21/custom_style.safetensors", "strength": 0.65},
        ],
        seed=456,
    )
    assert g_ref["10"]["inputs"]["lora_name"] == QWEN21_TURBO_4STEP_LORA
    assert g_ref["11"]["inputs"]["lora_name"] == "qwen21/custom_style.safetensors"
    assert g_ref["14"]["inputs"]["model"] == ["11", 0]
    assert g_ref["30"]["class_type"] == "LoadImage" and g_ref["30"]["inputs"]["image"] == "ai_studio_refs/char1.png"
    assert g_ref["31"]["class_type"] == "JoinImageWithAlpha" and g_ref["31"]["inputs"]["image"] == ["30", 0]
    assert g_ref["32"]["class_type"] == "LoadImage" and g_ref["32"]["inputs"]["image"] == "ai_studio_refs/bg2.jpg"
    assert g_ref["33"]["class_type"] == "JoinImageWithAlpha"
    assert g_ref["4"]["inputs"]["images.image_1"] == ["31", 0]
    assert g_ref["4"]["inputs"]["images.image_2"] == ["33", 0]
    assert "images.image_3" not in g_ref["4"]["inputs"]
    assert g_ref["7"]["inputs"]["steps"] == 4 and g_ref["7"]["inputs"]["cfg"] == 1.0

    # 3. Quality 35-step (no turbo LoRA, full negative prompt) + Hires Fix
    g_q = build_qwen21_api_prompt(
        prompt="高质量人像编辑",
        preset="omni_quality",
        hires_fix=True,
        hires_scale=1.35,
        hires_denoise=0.35,
        lora_name=NONE_LORA_LABEL,
        seed=789,
    )
    assert "10" not in g_q
    assert g_q["14"]["inputs"]["model"] == ["1", 0]
    assert g_q["4"]["inputs"]["negative_prompt"] != ""
    assert g_q["7"]["inputs"]["steps"] == 35 and g_q["7"]["inputs"]["cfg"] == 5.0
    assert g_q["20"]["class_type"] == "ImageScaleBy"
    assert g_q["21"]["class_type"] == "VAEEncode" and g_q["21"]["inputs"]["vae"] == ["3", 0]
    assert g_q["24"]["class_type"] == "ModelSamplingFlux"
    assert g_q["22"]["inputs"]["model"] == ["24", 0]
    assert g_q["9"]["inputs"]["images"] == ["23", 0]

    # 4. App Mode Linear workflow invariants
    wf = build_qwen21_app_mode_workflow(include_optional_lora=True)
    assert wf["extra"]["linearMode"] is True
    assert [4, "prompt"] in wf["extra"]["linearData"]["inputs"]
    assert wf["extra"]["linearData"]["outputs"] == [9]
    for node in wf["nodes"]:
        assert "widgets" not in node


def test_qwen21_compiler_multi_ref_upload_and_vm_parity(tmp_path: Path):
    edit_prompt = "破次元壁融合：将图1二次元角色保留原画线条融入图2东京雨夜实拍背景，添加真实接触阴影与暖光反射。"
    ir = PromptIR(
        model_family="qwen-image-2.1",
        preset="omni_turbo_8step",
        positive_capsules=[
            TagCapsule(en="score_7", zh="Anima分", category="quality"),
            TagCapsule(en="@ciloranko", zh="画师", category="artist"),
        ],
        positive_freeform=edit_prompt,
        loras=[
            LoraSelection(name="anima/wrong_anima.safetensors", strength=0.8, arch="anima"),
            LoraSelection(name="qwen21/custom_detail.safetensors", strength=0.6, arch="qwen-image-2.1"),
        ],
        references=[
            {"filename": "ai_studio_refs/anime_girl.png", "label": "图1", "width": 896, "height": 1152},
            {"filename": "ai_studio_refs/tokyo_cafe.jpg", "label": "图2", "width": 1024, "height": 1024},
            {"filename": "../../etc/passwd", "label": "bad"},
        ],
        width=1024,
        height=1024,
        seed=2026,
    )

    comp = compile_prompt(ir)
    assert comp.preset == "omni_turbo_8step"
    assert comp.steps == 8 and comp.cfg == 1.0
    assert edit_prompt in comp.positive
    assert "score_7" not in comp.positive
    assert "@ciloranko" not in comp.positive
    assert len(comp.active_references) == 2
    assert comp.active_references[0]["filename"] == "ai_studio_refs/anime_girl.png"
    assert comp.active_lora == "qwen21/custom_detail.safetensors"
    assert not any("暂不使用" in w and "参考图" in w for w in comp.warnings)
    assert any("隔离跨架构" in w for w in comp.warnings)

    vm_comp = _compile_ir_payload(ir.to_dict(), load_merged_catalog()["conflict_rules"])
    assert vm_comp["preset"] == "omni_turbo_8step"
    assert vm_comp["steps"] == 8 and vm_comp["cfg"] == 1.0
    assert edit_prompt in vm_comp["positive"]
    assert len(vm_comp["active_references"]) == 2

    vm_graph = _build_qwen21_graph(vm_comp)
    assert vm_graph["4"]["class_type"] == "TextEncodeQwenImage21"
    assert vm_graph["4"]["inputs"]["images.image_1"] == ["31", 0]
    assert vm_graph["4"]["inputs"]["images.image_2"] == ["33", 0]
    assert vm_graph["10"]["inputs"]["lora_name"] == QWEN21_TURBO_8STEP_LORA
    assert vm_graph["11"]["inputs"]["lora_name"] == "qwen21/custom_detail.safetensors"
    assert vm_graph["14"]["class_type"] == "QwenImage21Cache"
    assert vm_graph["15"]["class_type"] == "ModelSamplingFlux"

    # Reference image safe storage helper
    saved = _save_ref_image_bytes(_tiny_png(32, 24), orig_name="../test_girl.png", ref_dir=tmp_path)
    assert saved["width"] == 32 and saved["height"] == 24
    assert saved["filename"].startswith("ai_studio_refs/")
    assert (tmp_path / saved["basename"]).is_file()
    with pytest.raises(ValueError):
        _save_ref_image_bytes(b"not-an-image-payload", orig_name="bad.bin", ref_dir=tmp_path)

    # Studio HTML contains Qwen-Image-2.1 multi-reference workbench UI & endpoints
    html = load_studio_html()
    app_js = (Path(__file__).resolve().parents[1] / "src" / "ai_studio" / "studio_web" / "assets" / "app.js").read_text(encoding="utf-8")
    assert 'id="qwenRefCard"' in html
    assert "/ai_studio/upload_ref" in app_js
    assert "/ai_studio/promote_output_to_ref" in app_js
    assert "破次元壁模板" in html

    compile(VM_BOOT_SCRIPT, "vm_boot_script.py", "exec")
    compile(VM_KIT_INIT_SCRIPT, "vm_kit_node.py", "exec")
