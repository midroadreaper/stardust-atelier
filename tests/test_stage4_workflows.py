"""Stage 4 CPU unit tests: Workflow B (cross-model pixel 2nd-pass), Workflow D (native mask inpaint), Workflow F (upscale refine) & Studio v3.0 UI."""

from __future__ import annotations

from ai_studio.krea2_workflow import build_krea2_api_prompt
from ai_studio.moss_workflow import build_moss_api_prompt
from ai_studio.prompt_studio import PromptIR, compile_prompt, load_merged_catalog
from ai_studio.studio_web import load_studio_html
from ai_studio.vm_bootstrap import VM_BOOT_SCRIPT, VM_KIT_INIT_SCRIPT
from ai_studio.vm_kit_node import (
    _build_anima_graph,
    _build_illustrious_graph,
    _build_krea2_graph,
    _build_moss_graph,
    _compile_ir_payload,
)


def test_workflow_b_cross_model_pixel_second_pass_krea2_and_moss():
    # Krea 2 pixel-space re-encoding 2nd-pass (Workflow B)
    g_k2 = build_krea2_api_prompt(
        prompt="Enhanced cinematic rim lighting and natural fabric texture",
        preset="raw_int8",
        width=1024,
        height=1280,
        init_image="ai_studio_refs/illustrious_stage1.png",
        img2img_denoise=0.28,
        seed=42,
    )
    assert g_k2["30"]["class_type"] == "LoadImage"
    assert g_k2["30"]["inputs"]["image"] == "ai_studio_refs/illustrious_stage1.png"
    assert g_k2["31"]["class_type"] == "ImageScale"
    assert g_k2["31"]["inputs"]["width"] == 1024 and g_k2["31"]["inputs"]["height"] == 1280
    assert g_k2["32"]["class_type"] == "VAEEncode" and g_k2["32"]["inputs"]["vae"] == ["3", 0]
    assert g_k2["7"]["inputs"]["latent_image"] == ["32", 0]
    assert g_k2["7"]["inputs"]["denoise"] == 0.28
    assert "37" not in g_k2

    # Path traversal blocked
    g_bad = build_krea2_api_prompt(prompt="test", init_image="../../etc/passwd", seed=1)
    assert "30" not in g_bad and g_bad["7"]["inputs"]["latent_image"] == ["6", 0]

    # MOSS pixel-space img2img (Workflow B/F)
    g_moss = build_moss_api_prompt(
        prompt="保留原构图，增强皮肤质感与自然暖光",
        preset="deband_quality",
        width=1152,
        height=1440,
        init_image="ai_studio_refs/moss_init.png",
        img2img_denoise=0.32,
        seed=99,
    )
    assert g_moss["30"]["class_type"] == "LoadImage"
    assert g_moss["32"]["class_type"] == "VAEEncode" and g_moss["32"]["inputs"]["vae"] == ["3", 0]
    assert g_moss["7"]["inputs"]["latent_image"] == ["32", 0]
    assert g_moss["7"]["inputs"]["denoise"] == 0.32


def test_workflow_d_native_mask_inpainting_all_architectures():
    rules = load_merged_catalog()["conflict_rules"]
    cases = [
        ("krea-2", "turbo_int8", _build_krea2_graph, ["3", 0]),
        ("moss-image", "deband_fast", _build_moss_graph, ["3", 0]),
        ("illustrious-xl", "wai_v17", _build_illustrious_graph, ["1", 2]),
        ("anima", "turbo", _build_anima_graph, ["3", 0]),
    ]
    for fam, preset, builder, expected_vae in cases:
        ir = PromptIR(
            model_family=fam,
            preset=preset,
            positive_freeform="replace background with snowy lantern street at twilight",
            init_image="ai_studio_refs/base.png",
            mask_image="ai_studio_refs/inpaint_mask.png",
            img2img_denoise=0.68,
            width=1024,
            height=1024,
            seed=777,
        )
        comp = _compile_ir_payload(ir.to_dict(), rules)
        assert comp["init_image"] == "ai_studio_refs/base.png"
        assert comp["mask_image"] == "ai_studio_refs/inpaint_mask.png"
        assert comp["img2img_denoise"] == 0.68

        g = builder(comp)
        assert g["30"]["class_type"] == "LoadImage"
        assert g["32"]["class_type"] == "VAEEncode" and g["32"]["inputs"]["vae"] == expected_vae
        assert g["33"]["class_type"] == "LoadImage" and g["33"]["inputs"]["image"] == "ai_studio_refs/inpaint_mask.png"
        assert g["35"]["class_type"] == "ImageToMask" and g["35"]["inputs"]["channel"] == "red"
        assert g["36"]["class_type"] == "GrowMask"
        assert g["37"]["class_type"] == "SetLatentNoiseMask"
        assert g["7"]["inputs"]["latent_image"] == ["37", 0]
        assert g["7"]["inputs"]["denoise"] == 0.68


def test_stage4_compiler_vm_parity_and_studio_v30_ui():
    rules = load_merged_catalog()["conflict_rules"]
    # Orphan mask without init_image must be cleared cleanly
    ir_orphan = PromptIR(
        model_family="krea-2",
        preset="raw_int8",
        positive_freeform="studio portrait",
        init_image="",
        mask_image="ai_studio_refs/orphan_mask.png",
        img2img_denoise=1.5,
        seed=12,
    )
    c_local = compile_prompt(ir_orphan, conflict_rules=rules)
    c_vm = _compile_ir_payload(ir_orphan.to_dict(), rules)
    assert c_local.init_image == "" and c_local.mask_image == ""
    assert c_vm["init_image"] == "" and c_vm["mask_image"] == ""
    assert c_local.img2img_denoise == 0.98 and c_vm["img2img_denoise"] == 0.98

    html = load_studio_html()
    assert 'id="pixelImg2ImgCard"' in html
    assert 'id="maskModal"' in html
    assert 'id="maskCanvas"' in html
    assert 'id="activeCompareBtn"' in html
    assert 'id="activeUseInitBtn"' in html
    assert "Studio v4." in html

    compile(VM_BOOT_SCRIPT, "vm_boot_script.py", "exec")
    compile(VM_KIT_INIT_SCRIPT, "vm_kit_node.py", "exec")
