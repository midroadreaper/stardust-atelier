"""Stage 3C CPU unit tests: Krea 2 (12B DiT INT8 + Qwen3-VL-4B + shared Qwen Image VAE) profile, workflow, compiler, and VM parity."""

from __future__ import annotations

from ai_studio.anima_workflow import NONE_LORA_LABEL
from ai_studio.krea2_workflow import build_krea2_api_prompt, build_krea2_app_mode_workflow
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
from ai_studio.vm_kit_node import _build_krea2_graph, _compile_ir_payload


def test_krea2_profile_sha256_and_shared_vae_dedup():
    prof = load_profile("krea-2")
    anima_prof = load_profile("anima")
    assert prof["family"] == "krea-2"
    assert prof["lora_arch_dir"] == "krea2"
    assert prof["accelerator"] == "L4"
    assert len(prof["models"]) == 4

    by_id = {m["id"]: m for m in prof["models"]}
    assert by_id["krea2-turbo-int8"]["sha256"] == "8e4eeda70dd5037ab1ba2bef6b417f9f901e26093117cf397f741fc1fdaaf3f1"
    assert by_id["krea2-raw-int8"]["sha256"] == "5585a4a38c4bcfb6fde2d480a4aa6edf7f665721ebde56d30662c35a45f5fa5c"
    assert by_id["krea2-te-qwen3vl-4b-int8"]["sha256"] == "32de113cbf8282b02cbff0794b637b9d6676da09314a1db5a30bcea9bf4ee01c"
    assert by_id["krea2-qwen-image-vae"]["sha256"] == "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f"

    # Verify byte-for-byte VAE sharing with Anima (zero duplicate Drive storage)
    anima_vae = next(m for m in anima_prof["models"] if m["role"] == "vae")
    assert by_id["krea2-qwen-image-vae"]["filename"] == anima_vae["filename"]
    assert by_id["krea2-qwen-image-vae"]["drive_subdir"] == anima_vae["drive_subdir"]
    assert by_id["krea2-qwen-image-vae"]["sha256"] == anima_vae["sha256"]

    for m in prof["models"]:
        assert m["filename"].endswith(".safetensors")

    cards = {c["id"]: c for c in supported_model_cards()}
    assert cards["krea-2"]["active"] is True
    assert [p["id"] for p in cards["krea-2"]["presets"]] == ["turbo_int8", "raw_int8"]


def test_krea2_api_graph_turbo_zeroout_raw_cfg_multi_lora_and_hires():
    # 1. Turbo preset (CFG 1.0 -> ConditioningZeroOut, 8 steps, euler/simple, 16px align)
    g = build_krea2_api_prompt(
        prompt="Candid 35mm Leica street portrait in Tokyo rain at blue hour",
        preset="turbo_int8",
        width=1030,
        height=1025,
        seed=123,
    )
    assert g["1"]["class_type"] == "UNETLoader"
    assert g["1"]["inputs"]["unet_name"] == "krea2_turbo_int8_convrot.safetensors"
    assert g["2"]["class_type"] == "CLIPLoader"
    assert g["2"]["inputs"]["type"] == "krea2"
    assert g["2"]["inputs"]["clip_name"] == "qwen3vl_4b_int8_convrot.safetensors"
    assert g["3"]["inputs"]["vae_name"] == "qwen_image_vae.safetensors"
    assert g["5"]["class_type"] == "ConditioningZeroOut"
    assert g["5"]["inputs"]["conditioning"] == ["4", 0]
    assert g["6"]["class_type"] == "EmptyLatentImage"
    assert g["6"]["inputs"]["width"] == 1024 and g["6"]["inputs"]["height"] == 1024
    assert g["7"]["inputs"]["steps"] == 8 and g["7"]["inputs"]["cfg"] == 1.0
    assert g["7"]["inputs"]["sampler_name"] == "euler" and g["7"]["inputs"]["scheduler"] == "simple"
    assert "10" not in g
    assert "TextGenerateV2" not in {n["class_type"] for n in g.values()}

    # 2. Raw preset (CFG 3.5 -> CLIPTextEncode negative, 28 steps, dpmpp_2m/beta) + 2 LoRAs + Hires Fix
    g2 = build_krea2_api_prompt(
        prompt="Editorial studio portrait on medium format Hasselblad 80mm f/1.9",
        preset="raw_int8",
        loras=[
            {"name": "krea2/krea2_rainywindow.safetensors", "strength": 0.75},
            {"name": "krea2/krea2_sunsetblur.safetensors", "strength": 0.45},
        ],
        hires_fix=True,
        hires_scale=1.4,
        hires_denoise=0.36,
        seed=77,
    )
    assert g2["1"]["inputs"]["unet_name"] == "krea2_raw_int8_convrot.safetensors"
    assert g2["5"]["class_type"] == "CLIPTextEncode"
    assert g2["7"]["inputs"]["steps"] == 28 and g2["7"]["inputs"]["cfg"] == 3.5
    assert g2["7"]["inputs"]["sampler_name"] == "dpmpp_2m" and g2["7"]["inputs"]["scheduler"] == "beta"
    assert g2["10"]["class_type"] == "LoraLoaderModelOnly"
    assert g2["11"]["inputs"]["model"] == ["10", 0]
    assert g2["7"]["inputs"]["model"] == ["11", 0]
    assert g2["20"]["class_type"] == "ImageScaleBy"
    assert g2["21"]["class_type"] == "VAEEncode" and g2["21"]["inputs"]["vae"] == ["3", 0]
    assert g2["22"]["inputs"]["model"] == ["11", 0]
    assert g2["22"]["inputs"]["denoise"] == 0.36
    assert g2["9"]["inputs"]["images"] == ["23", 0]

    assert "10" not in build_krea2_api_prompt(prompt="x", lora_name=NONE_LORA_LABEL)

    # 3. App Mode Linear workflow invariants
    wf = build_krea2_app_mode_workflow(include_optional_lora=True)
    assert wf["extra"]["linearMode"] is True
    assert [10, "lora_name"] in wf["extra"]["linearData"]["inputs"]
    assert wf["extra"]["linearData"]["outputs"] == [9]
    for node in wf["nodes"]:
        assert "widgets" not in node


def test_krea2_compiler_preserves_natural_language_and_matches_vm():
    photo_prompt = (
        "35mm 徕卡实拍夜景人像：雨后东京咖啡馆落地窗旁的年轻女孩，"
        "暖黄钨丝灯光勾勒真实皮肤肌理与发丝高光，窗外蓝调霓虹焦外虚化，柯达 Portra 400 胶片颗粒。"
    )
    ir = PromptIR(
        model_family="krea-2",
        preset="raw_int8",
        positive_capsules=[
            TagCapsule(en="score_7", zh="Anima分", category="quality"),
            TagCapsule(en="@wlop", zh="画师", category="artist"),
        ],
        positive_freeform=photo_prompt,
        loras=[
            LoraSelection(name="anima/wrong_anima.safetensors", strength=0.8, arch="anima"),
            LoraSelection(name="krea2/krea2_rainywindow.safetensors", strength=0.7, arch="krea-2"),
        ],
        width=1024,
        height=1024,
        seed=2026,
    )

    comp = compile_prompt(ir)
    assert comp.preset == "raw_int8"
    assert comp.steps == 28 and comp.cfg == 3.5
    assert photo_prompt in comp.positive
    assert "score_7" not in comp.positive
    assert "@wlop" not in comp.positive and "wlop" in comp.positive
    assert comp.active_lora == "krea2/krea2_rainywindow.safetensors"
    assert any("隔离跨架构" in w for w in comp.warnings)

    vm_comp = _compile_ir_payload(ir.to_dict(), load_merged_catalog()["conflict_rules"])
    assert vm_comp["preset"] == "raw_int8"
    assert vm_comp["steps"] == 28 and vm_comp["cfg"] == 3.5
    assert photo_prompt in vm_comp["positive"]
    assert "score_7" not in vm_comp["positive"]
    assert "@wlop" not in vm_comp["positive"]

    graph_raw = _build_krea2_graph(vm_comp)
    assert graph_raw["2"]["inputs"]["type"] == "krea2"
    assert graph_raw["5"]["class_type"] == "CLIPTextEncode"
    assert graph_raw["6"]["class_type"] == "EmptyLatentImage"
    assert graph_raw["7"]["inputs"]["sampler_name"] == "dpmpp_2m"

    ir_turbo = PromptIR(model_family="krea-2", preset="turbo_int8", positive_freeform=photo_prompt, seed=2026)
    vm_turbo = _compile_ir_payload(ir_turbo.to_dict(), load_merged_catalog()["conflict_rules"])
    graph_turbo = _build_krea2_graph(vm_turbo)
    assert graph_turbo["5"]["class_type"] == "ConditioningZeroOut"
    assert graph_turbo["7"]["inputs"]["steps"] == 8 and graph_turbo["7"]["inputs"]["cfg"] == 1.0

    compile(VM_BOOT_SCRIPT, "vm_boot_script.py", "exec")
    compile(VM_KIT_INIT_SCRIPT, "vm_kit_node.py", "exec")
