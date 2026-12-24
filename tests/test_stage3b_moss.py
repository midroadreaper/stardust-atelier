"""Stage 3B CPU unit tests: MOSS-Image (DeBand INT8 + Qwen3.5-9B + FLUX.2 VAE) profile, workflow, compiler, and VM parity."""

from __future__ import annotations

from ai_studio.anima_workflow import NONE_LORA_LABEL
from ai_studio.moss_workflow import build_moss_api_prompt, build_moss_app_mode_workflow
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
from ai_studio.vm_kit_node import _build_moss_graph, _compile_ir_payload


def test_moss_profile_sha256_and_isolation():
    prof = load_profile("moss-image")
    assert prof["family"] == "moss-image"
    assert prof["lora_arch_dir"] == "moss"
    assert prof["accelerator"] == "L4"
    assert len(prof["models"]) == 4
    by_id = {m["id"]: m for m in prof["models"]}
    assert by_id["moss-sft-deband-int8"]["sha256"] == "25082f19aaa11a4ebb3309080b5dd8bce59f0557bfd542976a7d6287e4869634"
    assert by_id["moss-sft-deband-fast-int8"]["sha256"] == "ae5470cc8afb6a1b632d19ad28156c47ce9631fdceb69f3239ccceccd03a1e33"
    assert by_id["moss-te-qwen35-9b-int8"]["sha256"] == "32e3787472f708fa5f83624acbf5ef23f7fc89c439e05065ea57cfe5a97f025a"
    assert by_id["moss-flux2-vae"]["sha256"] == "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3"
    for m in prof["models"]:
        assert m["license"] == "apache-2.0"
        assert m["filename"].endswith(".safetensors")

    cards = {c["id"]: c for c in supported_model_cards()}
    assert cards["moss-image"]["active"] is True
    assert len(cards["moss-image"]["presets"]) == 2


def test_moss_api_graph_slg_flux2_latent_multi_lora_and_hires():
    # Non-16-aligned input dimensions must align down to multiples of 16
    g = build_moss_api_prompt(
        prompt="夜晚东京街头的霓虹灯光，招牌上写着「深夜食堂」",
        preset="deband_quality",
        width=1030,
        height=1025,
        seed=123,
    )
    assert g["1"]["class_type"] == "UNETLoader"
    assert g["1"]["inputs"]["unet_name"] == "moss_image_sft_deband_int8_convrot.safetensors"
    assert g["2"]["class_type"] == "CLIPLoader"
    assert g["2"]["inputs"]["type"] == "moss_image"
    assert g["3"]["inputs"]["vae_name"] == "flux2-vae.safetensors"
    assert g["6"]["class_type"] == "EmptyFlux2LatentImage"
    assert g["6"]["inputs"]["width"] == 1024 and g["6"]["inputs"]["height"] == 1024
    assert g["15"]["class_type"] == "SkipLayerGuidanceDiTSimple"
    assert g["15"]["inputs"]["single_layers"] == "22"
    assert g["7"]["inputs"]["model"] == ["15", 0]
    assert g["7"]["inputs"]["sampler_name"] == "er_sde"
    assert g["7"]["inputs"]["steps"] == 25 and g["7"]["inputs"]["cfg"] == 2.5
    assert "10" not in g

    # Multi-LoRA + Hires Fix
    g2 = build_moss_api_prompt(
        prompt="test",
        preset="deband_fast",
        loras=[
            {"name": "moss/style_a.safetensors", "strength": 0.7},
            {"name": "moss/detail_b.safetensors", "strength": 0.5},
        ],
        hires_fix=True,
        hires_scale=1.4,
        hires_denoise=0.42,
        seed=55,
    )
    assert g2["1"]["inputs"]["unet_name"] == "moss_image_sft_deband_fast_dmd035_int8_convrot.safetensors"
    assert g2["7"]["inputs"]["steps"] == 10
    assert g2["10"]["class_type"] == "LoraLoaderModelOnly"
    assert g2["11"]["inputs"]["model"] == ["10", 0]
    assert g2["15"]["inputs"]["model"] == ["11", 0]
    assert g2["20"]["class_type"] == "ImageScaleBy"
    assert g2["21"]["inputs"]["vae"] == ["3", 0]
    assert g2["22"]["inputs"]["steps"] == 8
    assert g2["22"]["inputs"]["model"] == ["15", 0]
    assert g2["9"]["inputs"]["images"] == ["23", 0]

    assert "10" not in build_moss_api_prompt(prompt="x", lora_name=NONE_LORA_LABEL)

    wf = build_moss_app_mode_workflow(include_optional_lora=True)
    assert wf["extra"]["linearMode"] is True
    assert [10, "lora_name"] in wf["extra"]["linearData"]["inputs"]
    assert wf["extra"]["linearData"]["outputs"] == [9]
    for node in wf["nodes"]:
        assert "widgets" not in node


def test_moss_compiler_preserves_natural_chinese_and_matches_vm():
    zh_sentence = "一位蓝紫卷发异色瞳猫耳少女靠在午后百叶窗阳光卧室的窗台边回眸微笑，窗户木牌写着「AI Studio」"
    ir = PromptIR(
        model_family="moss-image",
        preset="deband_fast",
        positive_capsules=[
            TagCapsule(en="score_7", zh="Anima分", category="quality"),
        ],
        positive_freeform=zh_sentence,
        loras=[
            LoraSelection(name="sdxl_illustrious/wrong.safetensors", strength=0.8, arch="illustrious-xl"),
            LoraSelection(name="moss/good_moss.safetensors", strength=0.65, arch="moss-image"),
        ],
        width=1024,
        height=1024,
        seed=2026,
    )

    comp = compile_prompt(ir)
    assert comp.preset == "deband_fast"
    assert comp.steps == 10 and comp.cfg == 2.5
    assert zh_sentence in comp.positive
    assert "score_7" not in comp.positive
    assert comp.active_lora == "moss/good_moss.safetensors"
    assert any("隔离跨架构" in w for w in comp.warnings)

    vm_comp = _compile_ir_payload(ir.to_dict(), load_merged_catalog()["conflict_rules"])
    assert vm_comp["preset"] == "deband_fast"
    assert zh_sentence in vm_comp["positive"]
    assert "score_7" not in vm_comp["positive"]
    graph = _build_moss_graph(vm_comp)
    assert graph["2"]["inputs"]["type"] == "moss_image"
    assert graph["6"]["class_type"] == "EmptyFlux2LatentImage"
    assert graph["15"]["class_type"] == "SkipLayerGuidanceDiTSimple"
    assert graph["7"]["inputs"]["sampler_name"] == "er_sde"

    compile(VM_BOOT_SCRIPT, "vm_boot_script.py", "exec")
    compile(VM_KIT_INIT_SCRIPT, "vm_kit_node.py", "exec")
