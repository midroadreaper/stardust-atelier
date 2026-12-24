"""Studio v4 compiler and DOM-free editor contracts. No live GPU or network."""
import json
from pathlib import Path
import subprocess

import pytest

from ai_studio import vm_kit_node as vm
from ai_studio.prompt_studio import (
    CLOTHING_STATES, DEFAULT_CONFLICT_RULES, DEFAULT_STARTER_CATALOG, LORA_CARDS,
    MODEL_CAPABILITIES, VALID_CLOTHING_STATES, PromptIR, TagCapsule,
    compile_prompt, supported_model_cards,
)

ASSETS = Path(__file__).resolve().parents[1] / "src/ai_studio/studio_web/assets"


def compare(**fields):
    payload = {"seed": 42, **fields}
    ir = PromptIR.from_dict(payload)
    output = compile_prompt(ir)
    assert vm._compile_ir_payload(payload, DEFAULT_CONFLICT_RULES) == output.to_dict()
    assert vm._compile_ir_payload(ir.to_dict(), DEFAULT_CONFLICT_RULES) == output.to_dict()
    return output


@pytest.mark.parametrize("family", MODEL_CAPABILITIES)
def test_model_parity(family):
    model = next(m for m in supported_model_cards() if m["id"] == family)
    for preset in model["presets"]:
        for state in VALID_CLOTHING_STATES:
            out = compare(
                model_family=family, preset=preset["id"], clothing_state=state,
                positive_capsules=[{"en": "white_shirt"}, {"en": "@artist_name", "weight": 0.8},
                                   {"en": "{blue|red}_hair"}, {"en": "nude", "enabled": False}],
                positive_freeform="无遮挡，{river|garden}, bokeh", negative_freeform="blurry, {logo|text}",
                loras=[{"name": "x", "arch": "other"}, {"name": "ok", "arch": family}],
                references=[{"filename": f"ref{i}.png"} for i in range(12)], regions=[{}],
                video={"duration_s": 5.2, "camera_motion": "pan", "audio_prompt": "wind"},
                width=1232, height=999, hires_fix=True, batch_size=2,
            )
            assert out.clothing_state_applied == state
            assert out.active_lora == "ok" and any("隔离跨架构" in w for w in out.warnings)
            assert any("参考图" in w for w in out.warnings)
            assert out.dynamic_expansions and out.removed_negatives
            assert out.negative_ignored == (family == "minimax-h3-video" or (
                family in ("krea-2", "qwen-image-2.1") and preset["cfg"] <= 1.05))
        compare(model_family=family, preset=preset["id"])


@pytest.mark.parametrize("family", ["krea-2", "qwen-image-2.1", "minimax-h3-video"])
def test_actual_cfg(family):
    for cfg in (1, 1.05, 1.051, 4):
        out = compare(model_family=family, cfg=cfg, negative_freeform="logo")
        assert out.negative_ignored == (cfg <= 1.05 or family == "minimax-h3-video")
        assert any("负面" in w for w in out.warnings) == out.negative_ignored
        assert "logo" in out.negative


@pytest.mark.parametrize("phrase", ["无码", "无修正", "无遮挡"])
def test_uncensored_only(phrase):
    for payload in ({"positive_freeform": phrase}, {"positive_capsules": [{"en": phrase}]}):
        out = compare(**payload)
        assert out.clothing_state_applied == "keep" and out.rating_applied == "auto"
        assert out.positive == "uncensored" and "mosaic censoring" in out.negative
        assert not out.clothing_conflicts and out.rewrites


@pytest.mark.parametrize("phrase", ["全裸", "不穿衣服", "不要穿衣服", "脱光", "一丝不挂"])
def test_explicit_intent(phrase):
    out = compare(positive_freeform=phrase, positive_capsules=[{"en": "red_dress"}])
    assert out.clothing_state_applied == "nude" and out.rating_applied == "explicit"
    assert "nude" in out.positive and "red dress" not in out.positive
    assert out.clothing_conflicts == ["red dress"] and len(out.rewrites) == 2


def test_clothing_and_legacy_contract():
    assert tuple(c["id"] for c in CLOTHING_STATES) == VALID_CLOTHING_STATES
    assert vm._CLOTHING == {c["id"]: (c["min_rating"], c["positive_tags"]) for c in CLOTHING_STATES}
    for c in CLOTHING_STATES:
        out = compare(clothing_state=c["id"], rating="safe",
                      positive_capsules=[{"en": "dress"}, {"en": "braided hair"}])
        assert out.rating_applied == (c["min_rating"] or "safe")
        assert set(c["positive_tags"]) <= set(out.positive.split(", "))
        assert "braided hair" in out.positive
        assert ("dress" in out.positive) != c["strip_clothing"]
        assert bool(out.clothing_conflicts) == bool(out.rewrites) == c["strip_clothing"]
        assert compare(clothing_state=c["id"], rating="explicit").rating_applied == "explicit"
    assert compare(anti_clothing=True).clothing_state_applied == "nude"
    assert compare(anti_clothing=True, clothing_state="keep").clothing_state_applied == "nude"
    assert compare(anti_clothing=True, clothing_state="sheer").clothing_state_applied == "sheer"
    assert compare(clothing_state="swimwear", positive_capsules=[{"en": "red bikini"}]).clothing_conflicts == []
    assert compare(clothing_state="lingerie", positive_capsules=[{"en": "lace bra"}]).clothing_conflicts == []
    assert compare(positive_freeform="不穿内衣").clothing_state_applied == "keep"
    assert compare(positive_freeform="{sun|全裸}").clothing_state_applied == "keep"
    assert TagCapsule.from_dict({"en": "old"}).source == "user"
    tag = TagCapsule("x", source="style", group="foo", locked=True)
    assert TagCapsule.from_dict(tag.to_dict()) == tag


def test_catalog_contract():
    assert set(MODEL_CAPABILITIES) == {m["id"] for m in supported_model_cards()}
    for caps in MODEL_CAPABILITIES.values():
        assert {"prompt_mode", "negative_mode", "low_cfg_ignores_negative", "max_refs", "max_loras",
                "supports_hires", "supports_video", "supports_artist_mix", "supports_director_blocks",
                "supports_clothing_state", "supports_rating_tags", "supports_img2img"} <= caps.keys()
        assert caps["max_loras"] == 8 and 0 <= caps["max_refs"] <= 10
    assert len({c["file"] for c in LORA_CARDS}) == len({c["id"] for c in LORA_CARDS}) == len(LORA_CARDS) >= 100
    assert {c["arch"] for c in LORA_CARDS} == set(MODEL_CAPABILITIES)
    arch_counts = {}
    for c in LORA_CARDS:
        arch_counts[c["arch"]] = arch_counts.get(c["arch"], 0) + 1
    for fam in MODEL_CAPABILITIES:
        assert arch_counts.get(fam, 0) >= 10, f"{fam} has only {arch_counts.get(fam, 0)} LoRAs"
    arch_prefix = {
        "anima": "anima/",
        "illustrious-xl": "sdxl_illustrious/",
        "moss-image": "moss/",
        "krea-2": "krea2/",
        "qwen-image-2.1": "qwen21/",
        "minimax-h3-video": "minimax_h3/",
    }
    for card in LORA_CARDS:
        assert card["arch"] in arch_prefix and card["file"].startswith(arch_prefix[card["arch"]])
        assert card["min"] <= card["default"] <= card["max"] and card["step"] > 0
        assert (card["min"] < 0) == card["bidirectional"] == bool(card["effect_neg"])
        assert card["zh_name"] and card["summary"] and card["effect_pos"] and card["role"]
        assert card["preview_type"] and isinstance(card["conflicts"], list)
        if card.get("preview"):
            if str(card["preview"]).startswith("https://"):
                assert card["preview_type"] == "remote_official"
            else:
                assert (ASSETS.parent / "previews" / Path(card["preview"]).name).is_file()
        if card.get("download_url"):
            assert card["download_url"].startswith("https://") and len(card.get("sha256", "")) == 64


def test_lora_store_translation_and_persistence(tmp_path):
    from ai_studio.prompt_studio import TagIndex, load_merged_catalog, translate_lora_query, upsert_user_lora_card_file

    en1, notes1 = translate_lora_query("黑丝 兔女郎")
    assert "pantyhose" in en1 and "bunnysuit" in en1 and len(notes1) >= 2
    en2, _ = translate_lora_query("watercolor anime")
    assert en2 == "watercolor anime"
    en3, _ = translate_lora_query("后入")
    assert "doggystyle" in en3

    idx = TagIndex.load_default()
    en4, notes4 = translate_lora_query("猫耳", tag_index=idx)
    assert "cat ears" in en4.lower() or notes4

    pack_file = tmp_path / "user_lora_cards.json"
    upsert_user_lora_card_file(pack_file, {
        "id": "il_usnr",
        "preview": "/ai_studio/previews/custom_lora_il_usnr.png",
        "preview_type": "custom_user",
    })
    upsert_user_lora_card_file(pack_file, {
        "id": "user_store_demo",
        "file": "anima/demo_store.safetensors",
        "arch": "anima",
        "zh_name": "商店安装的演示LoRA",
        "role": "style",
        "role_zh": "商店安装",
        "summary": "测试持久化",
        "effect_pos": "0.5~0.9",
        "effect_neg": "",
        "bidirectional": False,
        "min": 0.0, "max": 1.2, "step": 0.05, "default": 0.75,
        "recommended_range": "0.5~0.9",
        "best_for": "测试",
        "conflicts": [],
        "preview": "", "preview_type": "none",
    })
    merged = load_merged_catalog([tmp_path])
    by_id = {c["id"]: c for c in merged["lora_cards"]}
    assert by_id["il_usnr"]["preview"] == "/ai_studio/previews/custom_lora_il_usnr.png"
    assert by_id["il_usnr"]["preview_type"] == "custom_user"
    assert "user_store_demo" in by_id and by_id["user_store_demo"]["zh_name"] == "商店安装的演示LoRA"


def test_eight_lora_slots_no_node_id_collision():
    from ai_studio.illustrious_workflow import build_illustrious_api_prompt
    from ai_studio.minimax_h3_workflow import build_minimax_h3_api_prompt
    from ai_studio.qwen21_workflow import build_qwen21_api_prompt

    six_loras = [{"name": f"sdxl_illustrious/l{i}.safetensors", "strength": 0.5, "enabled": True, "arch": "illustrious-xl"} for i in range(6)]
    ir = PromptIR.from_dict({"model_family": "illustrious-xl", "loras": six_loras, "positive_freeform": "1girl"})
    comp = compile_prompt(ir)
    assert len(comp.active_loras) == 6

    g_il = build_illustrious_api_prompt(prompt="1girl", negative_prompt="bad", loras=six_loras)
    for nid in ("10", "11", "12", "103", "104", "105"):
        assert g_il[nid]["class_type"] == "LoraLoader"
    assert g_il["4"]["class_type"] == "CLIPTextEncode"

    q_loras = [{"name": f"qwen21/q{i}.safetensors", "strength": 0.5} for i in range(6)]
    g_q = build_qwen21_api_prompt(prompt="test", loras=q_loras)
    for nid in ("11", "12", "13", "103", "104", "105"):
        assert g_q[nid]["class_type"] == "LoraLoaderModelOnly"
    assert g_q["14"]["class_type"] == "QwenImage21Cache" and g_q["15"]["class_type"] == "ModelSamplingFlux"

    h3_loras = [{"name": f"minimax_h3/h{i}.safetensors", "strength": 0.5} for i in range(6)]
    g_h3 = build_minimax_h3_api_prompt(prompt="test", loras=h3_loras)
    for nid in ("10", "11", "12", "103", "104", "105"):
        assert g_h3[nid]["class_type"] == "LoraLoaderModelOnly"
    assert g_h3["14"]["class_type"] == "SamplerCustomAdvanced"


def test_node_editor_contract():
    script = r"""
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import * as S from "./state.js";
import * as R from "./recipe.js";
const {catalog,models} = JSON.parse(readFileSync(0, "utf8"));
const profile_id = "illustrious-xl";
const start = () => S.createInitialState({catalog,models,info:{profile_id},loras:catalog.lora_cards.map(c=>c.file)});
const s = start();
assert(S.isModelExecutable(s));
assert(!S.isModelExecutable(s,"anima"));
assert(!S.isModelExecutable({...s,info:{}}));
assert(S.isModelExecutable({...s,info:{preview_mode:true}},"anima"));
assert(!S.isModelExecutable({...s,info:{preview_mode:true},models:[{id:profile_id,active:false}]}));
assert.equal(S.getModelCaps(s,"minimax-h3-video").max_refs,9);
s.references=[{filename:"ref.png",data:"private",bytes:new Uint8Array(10)}];
s.initImage={filename:"i.png",base64:"private"};
s.gallery=["private"];
s.video={audio_prompt:"rain"};
for(let i=0;i<12;i++){S.pushUndo(s);s.seed=i;}
assert.equal(s.undoStack.length,10);
assert(!JSON.stringify(s.undoStack).includes("private"));
for(const key of ["autoArchiveDrive","stripPngMetadata","gallery","generating","info","catalog","clientId"])
  assert(!(key in s.undoStack[0]));
s.autoArchiveDrive=false;
s.video.audio_prompt="wind";
for(let i=0;i<10;i++) assert(S.undoRecipe(s));
assert.equal(s.seed,1);
assert.equal(s.video.audio_prompt,"rain");
assert(!s.autoArchiveDrive && !S.undoRecipe(s));
for(let i=0;i<10;i++) assert(S.redoRecipe(s));
assert.equal(s.seed,11);
assert(!S.redoRecipe(s));
S.undoRecipe(s);
S.pushUndo(s);
assert(!S.redoRecipe(s));

const a=start();
a.posFree="keep me";
a.negFree="keep negative";
a.posCapsules=[{en:"user",source:"user",category:"style"},{en:"old",source:"style"},
  {en:"locked",source:"style",locked:true},{en:"pose",source:"director"},{en:"hero",source:"character",category:"character"}];
a.negCapsules=[{en:"custom",source:"user"},{en:"old negative",source:"style"}];
a.loraSlots[1]={name:"manual",strength:0.2,locked:true,arch:profile_id};
const before=S.snapshotRecipe(a);
R.applyStyleCardSafe(a,catalog.style_cards[0],{applyRecommendedLoras:false});
assert.deepEqual(a.loraSlots,before.loraSlots);
for(const name of ["user","pose","locked","hero"]) assert(a.posCapsules.some(c=>c.en===name));
assert(!a.posCapsules.some(c=>c.en==="old"));
assert(a.negCapsules.some(c=>c.en==="custom") && !a.negCapsules.some(c=>c.en==="old negative"));
assert.equal(a.posFree,"keep me"); assert.equal(a.negFree,"keep negative");
S.undoRecipe(a);assert.deepEqual(S.snapshotRecipe(a),before);
R.applyStyleCardSafe(a,catalog.style_cards[0]);
assert.equal(a.loraSlots[1].name,"manual");
assert.equal(a.loraSlots[0].strength,0.72);
R.applyArtistMixSafe(a,catalog.artist_mixes[0]);
R.applyClothingState(a,"swimwear");
a.posCapsules.push({en:"red bikini",category:"outfit"},{en:"beach",category:"scene"});
R.applyCharacterSafe(a,catalog.character_cards[0]);
assert.equal(a.clothingState,"swimwear");
for(const name of ["beach","red bikini"]) assert(a.posCapsules.some(c=>c.en===name));
assert.equal(a.selectedStyleId,catalog.style_cards[0].id);
assert(a.posCapsules.some(c=>c.source==="artist"));
const old=S.snapshotRecipe(a);
R.applyShowcaseSafe(a,catalog.showcase_recipes[1]);
S.undoRecipe(a); assert.deepEqual(S.snapshotRecipe(a),old);
const opts={lockCharacter:true,lockStyle:true,lockClothing:true,rng:()=>0};
R.rollControlledRandom(a,opts);
const rolled=S.snapshotRecipe(a);
for(const key of ["selectedCharacterId","clothingState","rating","selectedArtistMixId","selectedStyleId","loraSlots"])
  assert.deepEqual(rolled[key],old[key]);
assert.equal(a.posCapsules.filter(c=>c.source==="random").length,3);
S.undoRecipe(a);assert.deepEqual(S.snapshotRecipe(a),old);
R.rollControlledRandom(a,opts);assert.deepEqual(S.snapshotRecipe(a),rolled);
R.rollControlledRandom(a,opts);assert.notEqual(a.lastRandomSceneId,rolled.lastRandomSceneId);
const l=start();
const [one,two]=catalog.lora_cards;
const slider=catalog.lora_cards.find(c=>c.bidirectional);
R.toggleLoraCard(l,one);
assert(R.toggleLoraCard(l,two).warnings.length);
assert(R.setLoraSlotStrength(l,0,2).warnings.length);
assert.equal(l.loraSlots[0].strength,one.max);
R.setLoraSlotStrength(l,0,-1);assert.equal(l.loraSlots[0].strength,0);
R.toggleLoraCard(l,slider,-2);assert.equal(l.loraSlots[2].strength,slider.min);
R.setLoraSlotStrength(l,2,-0.33);assert.equal(l.loraSlots[2].strength,-0.3);
R.setLoraSlotStrength(l,2,5);assert.equal(l.loraSlots[2].strength,slider.max);
const ilCards=catalog.lora_cards.filter(c=>c.arch===profile_id && c.id!==one.id && c.id!==two.id && c.id!==slider.id);
for(let k=0;k<5;k++) assert(R.toggleLoraCard(l,ilCards[k]).changed);
assert(!R.toggleLoraCard(l,ilCards[5]).changed);
R.toggleLoraCard(l,slider);assert.equal(l.loraSlots[2].name,"");
for(const [action,item] of [[R.toggleDirectorItem,catalog.director_blocks[0].items[0]],
                            [R.toggleNsfwQuickItem,catalog.nsfw_quick_packs[0].items[0]]]){
  action(l,item);assert.equal(l.posCapsules.length,1);
  action(l,item);assert.equal(l.posCapsules.length,0);
}
console.log(JSON.stringify(S.buildIRPayload(a)));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=ASSETS,
        input=json.dumps({"catalog": DEFAULT_STARTER_CATALOG, "models": supported_model_cards()}),
        capture_output=True, encoding="utf-8", timeout=20,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["schema_version"] == 2 and payload["clothing_state"] == "swimwear"
    assert payload["negative_freeform"] == "keep negative"
    payload["seed"] = 42
    assert compare(**payload).clothing_state_applied == "swimwear"
