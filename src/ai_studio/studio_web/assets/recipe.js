import { getModelCaps, pushUndo } from "./state.js";

// Public actions mutate state once per undo step. Helpers never write history.
const result = (changed = true, warnings = []) => ({ changed, warnings });
const blocked = message => result(false, [message]);
const find = (items, id) => items?.find(item => item.id === id);
const byFile = (s, name) => s.catalog.lora_cards?.find(c => c.file === name);
const available = (s, card) => card.arch === s.activeModel && (!s.loras || s.loras.includes(card.file));
const isCharacter = c => ["character", "subject", "角色", "角色英文", "外形"].includes(c.category);

function capsule(item, source, group, category) {
  const tag = typeof item === "string" ? { en: item } : item;
  return {
    en: tag.en, zh: tag.zh || "", weight: tag.weight ?? 1,
    category: tag.category || category, enabled: tag.enabled !== false,
    source, group, locked: Boolean(tag.locked),
  };
}

function replace(list, remove, incoming) {
  const kept = list.filter(c => c.locked || !remove(c));
  const seen = new Set(kept.map(c => c.en.trim().toLowerCase()));
  for (const item of incoming) {
    const key = item.en?.trim().toLowerCase();
    if (key && !seen.has(key)) {
      kept.push(item);
      seen.add(key);
    }
  }
  return kept;
}

function strength(card, value) {
  const low = card.bidirectional ? card.min : Math.max(0, card.min);
  const clamp = x => Math.min(card.max, Math.max(low, x));
  // The catalog includes calibrated defaults (0.72, 0.78) between slider ticks.
  if (value == null || value === "" || !Number.isFinite(Number(value)) || Number(value) === card.default) {
    return clamp(card.default);
  }
  const ticks = Math.round((clamp(Number(value)) - low) / card.step + 1e-9);
  return clamp(Number((low + ticks * card.step).toFixed(6)));
}

function slot(card, value) {
  return { name: card.file, arch: card.arch, strength: strength(card, value), locked: false };
}

function conflicts(s) {
  const active = s.loraSlots.filter(l => l.name && l.enabled !== false && Math.abs(Number(l.strength || 0)) > 1e-4);
  const styles = active.map(l => byFile(s, l.name)).filter(c => c?.role === "style" && c.arch === s.activeModel);
  const warns = [];
  if (styles.length > 1) {
    warns.push("多个主画风同时生效，建议只保留一个。", ...styles.flatMap(c => c.conflicts || []));
  }
  if (active.length > 4) {
    warns.push(`当前已同时启用 ${active.length} 个 LoRA，如出现过曝或细节杂乱，可把辅助 LoRA 强度适当调低至 0.4~0.6。`);
  }
  return warns;
}

export function toggleLoraCard(state, card, value = card.default) {
  const slots = state.loraSlots;
  const limit = getModelCaps(state).max_loras ?? 8;
  while (slots.length < limit) {
    slots.push({ name: "", strength: 0.5, locked: false });
  }
  let i = slots.findIndex(l => l.name === card.file);
  const removing = i >= 0;
  if (!removing) {
    if (!available(state, card)) return blocked("该 LoRA 与当前模型不兼容或未安装。");
    i = slots.findIndex((l, index) => index < limit && !l.name && !l.locked);
    if (i < 0) return blocked(`已达当前上限（最多同时启用 ${limit} 个 LoRA）。`);
  }
  if (slots[i].locked) return blocked("请先解锁该 LoRA 槽位。");
  pushUndo(state);
  slots[i] = removing ? { name: "", strength: 0.5, locked: false } : slot(card, value);
  return result(true, conflicts(state));
}

export function setLoraSlotStrength(state, index, value) {
  const current = state.loraSlots[index];
  const card = current?.name && byFile(state, current.name);
  if (!card || !available(state, card)) return blocked("未找到兼容的 LoRA 图鉴卡。");
  if (current.locked) return blocked("请先解锁该 LoRA 槽位。");
  const next = strength(card, value);
  const changed = current.strength !== next;
  if (changed) {
    pushUndo(state);
    current.strength = next;
  }
  return result(changed, conflicts(state));
}

function style(s, card, { applyRecommendedLoras = true }) {
  const warnings = [];
  s.selectedStyleId = card.id;
  for (const [key, tags] of [["posCapsules", card.positive], ["negCapsules", card.negative]]) {
    s[key] = replace(s[key], c => c.source === "style",
      (tags || []).map(t => capsule(t, "style", card.id, key === "posCapsules" ? "style" : "negative")));
  }
  if (!applyRecommendedLoras || !card.recommended_loras?.length) return warnings;
  const locked = new Set(s.loraSlots.filter(l => l.locked).map(l => l.name));
  const pending = [];
  for (const rec of card.recommended_loras) {
    if (locked.has(rec.name)) continue;
    const meta = byFile(s, rec.name);
    if (!meta || !available(s, meta)) {
      warnings.push("已跳过未安装或不兼容的 LoRA：" + (meta?.zh_name || rec.name));
    } else {
      pending.push(slot(meta, rec.strength));
    }
  }
  if (pending.length) {
    const limit = getModelCaps(s).max_loras ?? 8;
    while (s.loraSlots.length < limit) {
      s.loraSlots.push({ name: "", strength: 0.5, locked: false });
    }
    s.loraSlots = s.loraSlots.map((l, i) => l.locked || i >= limit ? l :
      pending.shift() ?? { name: "", strength: 0.5, locked: false });
    if (pending.length) warnings.push("槽位不足，部分推荐 LoRA 未加载。");
  }
  return warnings.concat(conflicts(s));
}

export function applyStyleCardSafe(state, card, options = {}) {
  pushUndo(state);
  return result(true, style(state, card, options));
}

function artist(s, mix) {
  s.selectedArtistMixId = mix.id;
  s.posCapsules = replace(s.posCapsules, c => c.source === "artist",
    mix.artists.map(t => capsule(t, "artist", mix.id, "artist")));
}

export function applyArtistMixSafe(state, mix) {
  if (getModelCaps(state).supports_artist_mix === false) return blocked("当前模型不支持画师串。");
  pushUndo(state);
  artist(state, mix);
  return result();
}

function character(s, card, includeOutfit) {
  const tags = card.tags ?? [card.en, ...(card.appearance_tags || [])].filter(Boolean);
  const incoming = tags.filter(t => includeOutfit || t.category !== "outfit")
    .map(t => capsule(t, "character", card.id || card.en, "character"));
  if (includeOutfit) {
    incoming.push(...(card.outfit_tags || []).map(t => capsule(t, "character", card.id || card.en, "outfit")));
  }
  s.selectedCharacterId = card.id || card.en;
  s.posCapsules = replace(s.posCapsules, c => isCharacter(c) || (includeOutfit && c.category === "outfit"), incoming);
}

export function applyCharacterSafe(state, card, { includeOutfit = false } = {}) {
  pushUndo(state);
  character(state, card, includeOutfit);
  return result();
}

export function applyShowcaseSafe(state, recipe, options = {}) {
  pushUndo(state);
  const card = find(state.catalog.style_cards, recipe.style_id);
  const warnings = card ? style(state, card, options) : [];
  state.posCapsules = replace(state.posCapsules, c => ["showcase", "random"].includes(c.source),
    recipe.capsules.map(c => capsule(c, "showcase", recipe.id, "general")));
  state.rating = recipe.rating ?? state.rating;
  state.clothingState = recipe.clothing_state || (recipe.anti_clothing ? "nude" : "keep");
  state.width = recipe.width ?? state.width;
  state.height = recipe.height ?? state.height;
  state.hiresFix = recipe.hires_fix ?? state.hiresFix;
  return result(true, warnings);
}

export function applyClothingState(state, id) {
  if (getModelCaps(state).supports_clothing_state === false) return blocked("该模型不支持穿着切换。");
  if (!find(state.catalog.clothing_states, id)) return blocked("未知穿着状态。");
  if (state.clothingState === id) return result(false);
  pushUndo(state);
  // The compiler derives the effective rating and tags, leaving the user's base choice intact.
  state.clothingState = id;
  return result();
}

function toggle(s, source, item, group) {
  const match = c => c.source === source && c.group === group && c.en === item.en;
  const existing = s.posCapsules.find(match);
  if (existing?.locked) return blocked("请先解锁该提示词。");
  pushUndo(s);
  if (existing) s.posCapsules = s.posCapsules.filter(c => !match(c));
  else s.posCapsules.push(capsule(item, source, group, "director"));
  return result();
}

export function toggleDirectorItem(state, item, group = item.id) {
  if (getModelCaps(state).supports_director_blocks === false) return blocked("当前模型不支持导演积木。");
  return toggle(state, "director", item, group);
}

export function toggleNsfwQuickItem(state, item, group = item.id) {
  return toggle(state, "nsfw", item, group);
}

export function rollControlledRandom(state, {
  lockCharacter = true, lockClothing = true, lockStyle = false,
  rng = Math.random, applyRecommendedLoras = true,
} = {}) {
  const caps = getModelCaps(state);
  if (caps.supports_director_blocks === false) return blocked("当前模型不支持导演积木。");
  const scenes = state.catalog.randomizer_scenes || [];
  if (!scenes.length) return blocked("暂无可用场景。");
  const pick = items => items?.length ? items[Math.floor(rng() * items.length)] : null;
  const scene = pick(scenes.length > 1 ? scenes.filter(c => c.id !== state.lastRandomSceneId) : scenes);
  pushUndo(state);
  state.lastRandomSceneId = scene.id;
  if (!lockCharacter) {
    const next = pick(state.catalog.character_cards);
    if (next) character(state, next, false);
  }
  if (!lockClothing && caps.supports_clothing_state !== false) {
    const outfit = pick(state.catalog.clothing_states);
    if (outfit) state.clothingState = outfit.id;
  }
  const warnings = [];
  if (!lockStyle) {
    const card = find(state.catalog.style_cards, scene.style_id);
    if (card) warnings.push(...style(state, card, { applyRecommendedLoras }));
    const mix = find(state.catalog.artist_mixes, scene.artist_mix_id);
    if (mix && caps.supports_artist_mix !== false) artist(state, mix);
  }
  // Catalog scenes carry matched camera and lighting cues. Fill missing cues for sparse packs.
  const tags = scene.capsules.filter(c => !(lockCharacter && isCharacter(c)) &&
    !(lockClothing && c.category === "outfit") &&
    !(lockStyle && ["style", "artist", "quality"].includes(c.category)));
  const cues = tags.filter(c => c.category === "director").length;
  for (const id of ["camera", "lighting"].slice(cues)) {
    const item = pick(find(state.catalog.director_blocks, id)?.items);
    if (item) tags.push({ ...item, category: "director" });
  }
  state.posCapsules = replace(state.posCapsules, c => c.source === "random" ||
    (c.source === "showcase" && ["scene", "director"].includes(c.category)),
    tags.map(c => capsule(c, "random", scene.id, "scene")));
  return result(true, warnings);
}
