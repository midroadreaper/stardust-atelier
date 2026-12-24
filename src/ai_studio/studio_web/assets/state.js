// Mutable editor state. Only the keys defined in recipeDefaults belong in history.
function recipeDefaults() {
  return {
    activeModel: "anima", activePreset: "aesthetic", rating: "auto", clothingState: "keep",
    selectedStyleId: "", selectedArtistMixId: "", selectedCharacterId: "", lastRandomSceneId: "",
    posCapsules: [], negCapsules: [], posFree: "", negFree: "",
    loraSlots: Array.from({ length: 8 }, () => ({ name: "", strength: 0.5, locked: false })),
    width: 1024, height: 1024, batchSize: 1, seed: -1, steps: null, cfg: null,
    hiresFix: false, hiresScale: 1.5, hiresDenoise: 0.45, img2imgDenoise: 0.32,
    initImage: null, maskImage: null, references: [], regions: [], video: {},
  };
}

export function createInitialState(overrides = {}) {
  const state = {
    info: {}, models: [], catalog: {}, loras: null, generating: false, gallery: [],
    autoArchiveDrive: true, stripPngMetadata: false, clientId: "",
    undoStack: [], redoStack: [], ...recipeDefaults(), ...overrides,
  };
  state.activeModel = overrides.activeModel ?? state.info.profile_id ?? "anima";
  const model = state.models.find(m => m.id === state.activeModel);
  const caps = getModelCaps(state);
  state.activePreset = overrides.activePreset ?? model?.presets?.[0]?.id ??
    (state.activeModel === "anima" ? "aesthetic" : "");
  state.width = overrides.width ?? caps.default_width ?? 1024;
  state.height = overrides.height ?? caps.default_height ?? 1024;
  state.autoArchiveDrive = overrides.autoArchiveDrive ?? state.info.auto_archive_drive ?? true;
  return state;
}

export function getModelCaps(state, modelId = state.activeModel) {
  return state.catalog.model_capabilities?.[modelId] ?? {};
}

export function isModelExecutable(state, modelId = state.activeModel) {
  return Boolean(modelId && state.models.some(m => m.id === modelId && m.active === true) &&
    (state.info.preview_mode === true || state.info.profile_id === modelId));
}

function imageRef(image) {
  if (!image) return null;
  const filename = typeof image === "string" ? image : image.filename;
  if (!filename || typeof filename !== "string" || /^(data|blob):/i.test(filename)) return null;
  return { filename, width: image.width ?? 0, height: image.height ?? 0, label: image.label ?? "" };
}

function copyRecipe(value) {
  return JSON.parse(JSON.stringify(value, (key, item) => {
    if (/^(?:base64|bytes|imageData|dataUrl|previewUrl|thumbnail|.*b64)$/i.test(key)) return undefined;
    if (item instanceof ArrayBuffer || ArrayBuffer.isView(item) ||
        (typeof Blob !== "undefined" && item instanceof Blob)) return undefined;
    if (typeof item === "string" && /^data:image\//i.test(item)) return undefined;
    return item;
  }));
}

export function snapshotRecipe(state) {
  const recipe = Object.fromEntries(Object.keys(recipeDefaults()).map(key => [key, state[key]]));
  recipe.references = state.references.map(imageRef).filter(Boolean);
  recipe.initImage = imageRef(state.initImage);
  recipe.maskImage = imageRef(state.maskImage);
  return copyRecipe(recipe);
}

export function pushUndo(state) {
  state.undoStack.push(snapshotRecipe(state));
  if (state.undoStack.length > 10) state.undoStack.shift();
  state.redoStack.length = 0;
}

function restore(state, from, to) {
  if (!from.length) return false;
  to.push(snapshotRecipe(state));
  Object.assign(state, from.pop());
  return true;
}

export function undoRecipe(state) {
  return restore(state, state.undoStack, state.redoStack);
}

export function redoRecipe(state) {
  return restore(state, state.redoStack, state.undoStack);
}

export function buildIRPayload(state) {
  const s = snapshotRecipe(state);
  const caps = getModelCaps(state);
  const video = caps.supports_video ?? (s.activeModel === "minimax-h3-video");
  const clothing = caps.supports_clothing_state === false ? "keep" : s.clothingState;
  return {
    schema_version: 2, model_family: s.activeModel, preset: s.activePreset,
    rating: s.rating, clothing_state: clothing, anti_clothing: clothing === "nude",
    positive_capsules: s.posCapsules, negative_capsules: s.negCapsules,
    positive_freeform: s.posFree, negative_freeform: s.negFree,
    style_card_id: s.selectedStyleId, character_card_id: s.selectedCharacterId,
    loras: s.loraSlots.filter(l => l.name && l.enabled !== false && !l.name.startsWith("("))
      .map(l => ({
        name: l.name, strength: l.strength, enabled: true,
        arch: state.catalog.lora_cards?.find(c => c.file === l.name)?.arch || l.arch || s.activeModel,
      })),
    width: s.width, height: s.height, batch_size: video ? 1 : s.batchSize,
    seed: s.seed, steps: s.steps, cfg: s.cfg,
    hires_fix: caps.supports_hires === false ? false : s.hiresFix,
    hires_scale: s.hiresScale, hires_denoise: s.hiresDenoise,
    init_image: s.initImage?.filename ?? "", mask_image: s.maskImage?.filename ?? "",
    img2img_denoise: s.img2imgDenoise, regions: s.regions, video: s.video,
    references: s.references.map((ref, i) => ({
      ...ref, label: video ? "<Picture " + (i + 1) + ">" : "图" + (i + 1),
    })),
    auto_archive_drive: state.autoArchiveDrive, strip_png_metadata: state.stripPngMetadata,
    client_id: state.clientId,
  };
}
