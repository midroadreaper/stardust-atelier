"""Stage 5 CPU unit tests: MiniMax H3 Video (TriPRISM 8-Step + 32kHz Stereo Audio) & Studio v3.1."""

from __future__ import annotations

from pathlib import Path

from ai_studio import vm_kit_node
from ai_studio.minimax_h3_workflow import (
    MINIMAX_H3_AUDIO_VAE_NAME,
    MINIMAX_H3_CLIP_NAME,
    MINIMAX_H3_MAX_PIXELS,
    MINIMAX_H3_UNET_INT8,
    MINIMAX_H3_UNET_W6A8,
    MINIMAX_H3_VIDEO_VAE_FP16,
    MINIMAX_H3_VIDEO_VAE_INT8,
    align_h3_dimensions,
    align_h3_frame_count,
    build_minimax_h3_api_prompt,
    build_minimax_h3_app_mode_workflow,
    seconds_to_h3_frames,
)
from ai_studio.prompt_studio import LoraSelection, PromptIR, compile_prompt, supported_model_cards
from ai_studio.stage1b import load_profile
from ai_studio.studio_web import load_studio_html


def _select_models_for_vram(models: list[dict], vram_mb: int) -> list[dict]:
    out = []
    for m in models:
        min_v = int(m.get("min_vram_mb") or 0)
        max_v = int(m.get("max_vram_mb") or 0)
        if vram_mb > 0:
            if min_v and vram_mb < min_v:
                continue
            if max_v and vram_mb > max_v:
                continue
        elif min_v:
            continue
        out.append(m)
    return out


def test_minimax_h3_profile_security_and_vram_adaptive_selection():
    prof = load_profile("minimax-h3-video")
    assert prof["id"] == "minimax-h3-video"
    assert prof["family"] == "minimax-h3-video"
    assert prof["lora_arch_dir"] == "minimax_h3"
    assert prof["high_mem"] is True

    models = prof["models"]
    assert len(models) == 6
    for m in models:
        assert m["filename"].endswith(".safetensors")
        assert len(m["sha256"]) == 64
        # Strictly exclude any MiniMax H3-Image checkpoint
        low = (m["id"] + " " + m["filename"] + " " + m["url"]).lower()
        assert "h3_image" not in low and "h3-image" not in low and "p-h3-image" not in low

    # A100-80G / G4-96G -> INT8 DiT + FP16 Video VAE + NVFP4 TE + FP32 Audio VAE (4 files)
    hi = _select_models_for_vram(models, 81920)
    hi_names = {m["filename"] for m in hi}
    assert len(hi) == 4
    assert MINIMAX_H3_UNET_INT8 in hi_names
    assert MINIMAX_H3_VIDEO_VAE_FP16 in hi_names
    assert MINIMAX_H3_CLIP_NAME in hi_names
    assert MINIMAX_H3_AUDIO_VAE_NAME in hi_names
    assert MINIMAX_H3_UNET_W6A8 not in hi_names

    # A100-40G / L4-24G -> W6A8 DiT + INT8 Video VAE + NVFP4 TE + FP32 Audio VAE (4 files)
    lo = _select_models_for_vram(models, 40960)
    lo_names = {m["filename"] for m in lo}
    assert len(lo) == 4
    assert MINIMAX_H3_UNET_W6A8 in lo_names
    assert MINIMAX_H3_VIDEO_VAE_INT8 in lo_names
    assert MINIMAX_H3_CLIP_NAME in lo_names
    assert MINIMAX_H3_AUDIO_VAE_NAME in lo_names
    assert MINIMAX_H3_UNET_INT8 not in lo_names


def test_h3_frame_grid_and_dimension_alignment():
    assert align_h3_frame_count(5) == 5
    assert align_h3_frame_count(70) == 73
    assert seconds_to_h3_frames(3.0) == 73
    assert seconds_to_h3_frames(5.0) == 124
    assert seconds_to_h3_frames(7.0) == 175
    for s in (2.0, 3.0, 4.0, 5.0, 6.5, 8.0):
        f = seconds_to_h3_frames(s)
        assert f % 17 == 5

    w, h = align_h3_dimensions(1920, 1080)
    assert w % 32 == 0 and h % 32 == 0
    assert w * h <= MINIMAX_H3_MAX_PIXELS


def test_minimax_h3_api_graphs_t2v_i2v_fl2v_r2v_and_app_mode():
    # 1) T2V with stereo audio
    g_t2v = build_minimax_h3_api_prompt(
        prompt="东京雨夜咖啡馆窗外细雨与温暖灯光",
        video_mode="t2v",
        width=1216,
        height=672,
        duration_s=5.0,
        seed=42,
        enable_audio=True,
    )
    assert g_t2v["2"]["class_type"] == "CLIPLoader"
    assert g_t2v["2"]["inputs"]["type"] == "minimax"
    assert g_t2v["5"]["class_type"] == "MiniMaxH3ImageToVideo"
    assert g_t2v["5"]["inputs"]["length"] == 124
    assert "first_frame" not in g_t2v["5"]["inputs"]
    assert g_t2v["8"]["inputs"]["sampler_name"] == "res_multistep"
    assert g_t2v["14"]["class_type"] == "SamplerCustomAdvanced"
    assert g_t2v["16"]["class_type"] == "VAEDecodeAudio"
    assert g_t2v["17"]["inputs"]["audio"] == ["16", 0]
    assert g_t2v["18"]["class_type"] == "SaveVideo"
    assert g_t2v["18"]["inputs"]["format"] == "mp4"
    assert "codec" not in g_t2v["18"]["inputs"]  # avoid DynamicCombo str bug

    # 2) I2V + First/Last Frame (FL2V) without audio
    g_fl2v = build_minimax_h3_api_prompt(
        prompt="微风吹动发丝缓慢转身",
        video_mode="fl2v",
        first_frame="ai_studio_refs/start.png",
        last_frame="ai_studio_refs/end.png",
        duration_s=3.0,
        enable_audio=False,
    )
    assert g_fl2v["5"]["class_type"] == "MiniMaxH3ImageToVideo"
    assert g_fl2v["5"]["inputs"]["first_frame"] == ["31", 0]
    assert g_fl2v["5"]["inputs"]["last_frame"] == ["32", 0]
    assert "16" not in g_fl2v
    assert "audio" not in g_fl2v["17"]["inputs"]

    # 3) Multi-reference Ref2V (up to 9 images)
    g_r2v = build_minimax_h3_api_prompt(
        prompt="<Picture 1> 中的少女走进 <Picture 2> 咖啡馆",
        video_mode="r2v",
        reference_images=["ai_studio_refs/char.png", "../evil.png", "ai_studio_refs/bg.png"],
        duration_s=5.0,
    )
    assert g_r2v["5"]["class_type"] == "MiniMaxH3ReferenceToVideo"
    assert g_r2v["5"]["inputs"]["ref_images.ref_image_1"] == ["31", 0]
    assert g_r2v["5"]["inputs"]["ref_images.ref_image_2"] == ["32", 0]
    assert "ref_images.ref_image_3" not in g_r2v["5"]["inputs"]  # ../evil.png rejected

    # 4) App Mode Linear JSON invariants
    wf = build_minimax_h3_app_mode_workflow()
    assert wf["extra"]["linearMode"] is True
    assert wf["extra"]["linearData"]["outputs"] == [18]
    for node in wf["nodes"]:
        assert "widgets" not in node


def test_minimax_h3_compiler_vm_kit_parity_and_studio_v31():
    # All 6 approved model cards are now active
    cards = supported_model_cards()
    assert len(cards) == 6
    assert all(c["active"] for c in cards)
    h3_card = next(c for c in cards if c["id"] == "minimax-h3-video")
    assert len(h3_card["presets"]) == 3

    payload = {
        "model_family": "minimax-h3-video",
        "preset": "triprism_fast_preview",
        "positive_freeform": "东京雨夜咖啡馆内黑发少女微笑喝咖啡",
        "width": 832,
        "height": 480,
        "seed": 12345,
        "loras": [
            {"name": "sdxl_illustrious/wrong.safetensors", "strength": 0.8, "arch": "illustrious-xl", "enabled": True},
            {"name": "minimax_h3/custom_motion.safetensors", "strength": 0.7, "arch": "minimax-h3-video", "enabled": True},
        ],
        "references": [
            {"filename": "ai_studio_refs/hero.png"},
            {"filename": "../escape.png"},
        ],
        "video": {
            "mode": "i2v",
            "duration_s": 3.0,
            "enable_audio": True,
            "camera_motion": "缓慢推进镜头",
            "audio_prompt": "柔和雨滴声与温暖爵士钢琴",
        },
    }

    ir = PromptIR.from_dict(payload)
    local_comp = compile_prompt(ir)
    vm_comp = vm_kit_node._compile_ir_payload(payload, [])

    assert local_comp.preset == vm_comp["preset"] == "triprism_fast_preview"
    assert local_comp.width == vm_comp["width"] == 832
    assert local_comp.height == vm_comp["height"] == 480
    assert local_comp.video_config["mode"] == vm_comp["video_config"]["mode"] == "i2v"
    assert local_comp.video_config["frames"] == vm_comp["video_config"]["frames"] == 73
    assert local_comp.video_config["first_frame"] == vm_comp["video_config"]["first_frame"] == "ai_studio_refs/hero.png"
    assert "缓慢推进镜头" in local_comp.positive and "缓慢推进镜头" in vm_comp["positive"]
    assert "柔和雨滴声与温暖爵士钢琴" in local_comp.positive and "柔和雨滴声与温暖爵士钢琴" in vm_comp["positive"]
    assert local_comp.active_lora == vm_comp["active_lora"] == "minimax_h3/custom_motion.safetensors"

    # Build VM graph from compiled dict
    graph = vm_kit_node._build_minimax_h3_graph(vm_comp)
    assert graph["5"]["class_type"] == "MiniMaxH3ImageToVideo"
    assert graph["5"]["inputs"]["first_frame"] == ["31", 0]
    assert graph["10"]["class_type"] == "LoraLoaderModelOnly"
    assert graph["18"]["class_type"] == "SaveVideo"
    assert vm_kit_node._guess_media_mime(Path("demo.mp4")) == "video/mp4"

    # Studio v4.0 modular HTML + JS checks
    html = load_studio_html()
    app_js = (Path(__file__).resolve().parents[1] / "src" / "ai_studio" / "studio_web" / "assets" / "app.js").read_text(encoding="utf-8")
    assert "Studio v4." in html
    assert 'id="h3VideoCard"' in html
    assert 'id="activeVideo"' in app_js
