import {
  CLIENT_ID,
  api,
  connectComfyWS,
  previewUrlCache,
  readFileAsDataUrl,
  refPreviewUrl,
} from "./api.js";
import {
  buildIRPayload,
  createInitialState,
  getModelCaps,
  isModelExecutable,
  pushUndo,
  redoRecipe,
  snapshotRecipe,
  undoRecipe,
} from "./state.js";
import {
  applyArtistMixSafe,
  applyCharacterSafe,
  applyClothingState,
  applyShowcaseSafe,
  applyStyleCardSafe,
  rollControlledRandom,
  setLoraSlotStrength,
  toggleDirectorItem,
  toggleLoraCard,
  toggleNsfwQuickItem,
} from "./recipe.js";

const $ = (id) => document.getElementById(id);

const LORA_ARCH_PREFIX = {
  "anima": "anima/",
  "illustrious-xl": "sdxl_illustrious/",
  "moss-image": "moss/",
  "krea-2": "krea2/",
  "qwen-image-2.1": "qwen21/",
  "minimax-h3-video": "minimax_h3/",
};

function escHtml(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const RATINGS = [
  { id: "auto", label: "自动识别", nsfw: false },
  { id: "safe", label: "全年龄 safe", nsfw: false },
  { id: "sensitive", label: "微擦 sensitive", nsfw: false },
  { id: "nsfw", label: "成人 nsfw", nsfw: true },
  { id: "explicit", label: "无审查 explicit", nsfw: true },
];

const ui = {
  expertMode: localStorage.getItem("ai_studio_expert_mode") === "1",
  activeStep2Pane: "paneStyles",
  activeShowcaseGroup: "all",
  activeTagCat: "",
  activeLoraFilter: "all",
  loraSubView: "local",
  loraLocalQuery: "",
  revealNsfwPreviews: false,
  revealedPreviewIds: new Set(),
  onlineLoraResults: [],
  onlineLoraModel: "",
  onlineLoraLoading: false,
  activeNsfwLibCat: "外形",
  nsfwLibLimit: 48,
  nsfwLibTimer: null,
  activeGalleryIdx: 0,
  compareMode: false,
  compareSplit: 50,
  currentExecNode: "",
  compileTimer: null,
  acTimer: null,
  tagTimer: null,
  charTimer: null,
  acItems: [],
  acHi: 0,
  categories: [],
  menuSelection: {},
  menuExtraTags: [],
  menuSearchQuery: {},
  stealB64: "",
  stealMeta: null,
  wd14Res: null,
  wd14Checked: new Set(),
  lastCompiled: null,
};

let state = createInitialState({ clientId: CLIENT_ID });

function toast(msg) {
  const el = $("toast");
  if (!el) return;
  el.textContent = msg;
  el.style.display = "block";
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.style.display = "none"; }, 3200);
}

function showWarnings(warnings) {
  if (Array.isArray(warnings) && warnings.length) {
    toast(warnings[0]);
  }
}

function setExpertMode(enabled) {
  ui.expertMode = Boolean(enabled);
  localStorage.setItem("ai_studio_expert_mode", ui.expertMode ? "1" : "0");
  document.body.classList.toggle("mode-expert", ui.expertMode);
  $("modeBeginnerBtn")?.classList.toggle("active", !ui.expertMode);
  $("modeExpertBtn")?.classList.toggle("active", ui.expertMode);
}

function syncUndoButtons() {
  if ($("undoBtn")) $("undoBtn").disabled = !state.undoStack.length;
  if ($("redoBtn")) $("redoBtn").disabled = !state.redoStack.length;
}

function openModal(id) { $(id)?.classList.add("open"); }
function closeModal(id) { $(id)?.classList.remove("open"); }

function openLightbox(imgUrl, dlUrl, caption) {
  $("lightboxImg").src = imgUrl;
  $("lightboxDl").href = dlUrl || imgUrl;
  $("lightboxCaption").textContent = caption || "";
  $("lightbox").classList.add("open");
}

function isVideoItem(item) {
  return item?.media_type === "video" || /\.(mp4|webm|mov|mkv)$/i.test(item?.filename || "");
}

function syncInputsFromState() {
  $("posFree").value = state.posFree || "";
  $("negFree").value = state.negFree || "";
  $("widthInput").value = state.width;
  $("heightInput").value = state.height;
  $("batchInput").value = state.batchSize;
  $("seedInput").value = state.seed;
  const curModel = state.models.find(m => m.id === state.activeModel);
  const curPreset = curModel?.presets?.find(p => p.id === state.activePreset);
  $("stepsInput").value = state.steps ?? curPreset?.steps ?? 28;
  $("cfgInput").value = state.cfg ?? curPreset?.cfg ?? 6.0;
  $("hiresToggle").checked = Boolean(state.hiresFix);
  $("hiresScale").value = state.hiresScale;
  $("hiresScaleVal").textContent = `${Number(state.hiresScale).toFixed(2)}×`;
  $("hiresDenoise").value = state.hiresDenoise;
  $("hiresDenoiseVal").textContent = Number(state.hiresDenoise).toFixed(2);
  $("hiresOptsRow").style.display = state.hiresFix ? "grid" : "none";
  $("autoArchiveToggle").checked = Boolean(state.autoArchiveDrive);
  $("stripMetaToggle").checked = Boolean(state.stripPngMetadata);
  $("antiClothingCheck").checked = state.clothingState === "nude";
  if ($("img2imgDenoiseRange")) {
    $("img2imgDenoiseRange").value = state.img2imgDenoise;
    $("img2imgDenoiseVal").textContent = Number(state.img2imgDenoise).toFixed(2);
  }
  const v = state.video || {};
  const vmode = v.mode || "t2v";
  $("h3ModeRow")?.querySelectorAll("button[data-h3mode]").forEach(b => {
    b.classList.toggle("active-pill", b.getAttribute("data-h3mode") === vmode);
  });
  if ($("h3DurRange")) {
    $("h3DurRange").value = v.duration_s ?? 5.0;
    updateH3DurBadge();
  }
  if ($("h3AudioToggle")) $("h3AudioToggle").checked = v.enable_audio !== false;
  if ($("h3CamInput")) $("h3CamInput").value = v.camera_motion || "";
  if ($("h3AudioPromptInput")) $("h3AudioPromptInput").value = v.audio_prompt || "";
}

function updateH3DurBadge() {
  const dur = parseFloat($("h3DurRange")?.value || "5.0");
  let f = Math.max(5, Math.min(362, Math.round(dur * 24)));
  while (f % 17 !== 5) f++;
  if ($("h3DurVal")) $("h3DurVal").textContent = `${dur.toFixed(1)}s`;
  if ($("h3FramesBadge")) $("h3FramesBadge").textContent = `${dur.toFixed(1)}秒 · ${f}帧 · 24fps`;
}

function applyCapabilityVisibility() {
  const caps = getModelCaps(state);
  const executable = isModelExecutable(state);
  const loadedProfile = state.info.preview_mode ? null : (state.info.profile_id || "");

  // Model hint & non-executable guard notice
  const hint = $("modelHintBanner");
  if (hint) {
    hint.style.display = caps.beginner_hint ? "block" : "none";
    hint.textContent = caps.beginner_hint || "";
  }
  const notice = $("modelNotice");
  if (notice) {
    if (!executable) {
      const mObj = state.models.find(m => m.id === state.activeModel);
      notice.style.display = "block";
      notice.textContent = loadedProfile
        ? `⚠️ 当前云端 GPU 加载的是「${loadedProfile}」；你可以在此预览「${mObj?.title || state.activeModel}」的编译效果，如需实际出图请切回 ${loadedProfile} 或用对应桌面脚本启动。`
        : `⚠️ 模型「${mObj?.title || state.activeModel}」尚未就绪，暂不可提交生成。`;
    } else {
      notice.style.display = "none";
    }
  }
  $("generateBtn").disabled = state.generating || !executable;
  if ($("mNavGen")) $("mNavGen").disabled = state.generating || !executable;

  // Prompt input adaptation (tags vs natural language vs multimodal vs video)
  const isTagModel = (caps.prompt_mode || "tags") === "tags";
  $("tagInputWrap").style.display = isTagModel ? "block" : "none";
  $("posFree").placeholder = caps.prompt_placeholder || "写下你想画的画面...";
  $("posFreeLabel").textContent = isTagModel
    ? "自由补充描述（可直接写中文大白话或 {银发|蓝发} 抽卡；写「无码/无修正」只去打码绝不强行脱衣）"
    : "主描述脚本（直接写流利中文或英文长句即可，无需背英文标签！）";

  // Multi-ref & Video panels
  const vmode = state.video?.mode || "t2v";
  const showH3 = Boolean(caps.supports_video);
  const showRefs = (caps.max_refs || 0) > 0 && (!showH3 || vmode !== "t2v") || (state.references || []).length > 0;
  $("h3VideoCard").style.display = showH3 ? "block" : "none";
  $("qwenRefCard").style.display = showRefs ? "block" : "none";
  if ($("qwenTplRow")) $("qwenTplRow").style.display = state.activeModel === "qwen-image-2.1" ? "flex" : "none";

  // Step 2 capability-driven tabs
  if ($("artistMixSection")) $("artistMixSection").style.display = caps.supports_artist_mix === false ? "none" : "block";
  if ($("tabBtnDirector")) $("tabBtnDirector").style.display = caps.supports_director_blocks === false ? "none" : "inline-flex";
  if ($("clothingSection")) $("clothingSection").style.display = caps.supports_clothing_state === false ? "none" : "block";

  // Step 3 capability-driven toggles
  if ($("hiresToggleBox")) $("hiresToggleBox").style.display = caps.supports_hires === false ? "none" : "flex";
  if ($("pixelImg2ImgCard")) {
    $("pixelImg2ImgCard").style.display = (caps.supports_img2img === false && !state.initImage) ? "none" : "block";
  }

  // Negative prompt & low-CFG reminder
  const curPreset = state.models.find(m => m.id === state.activeModel)?.presets?.find(p => p.id === state.activePreset);
  const effCfg = state.cfg ?? curPreset?.cfg ?? 1.0;
  const negIgnored = caps.negative_mode === "none" || (caps.low_cfg_ignores_negative && effCfg <= 1.05);
  const negBanner = $("negIgnoredBanner");
  if (negBanner) {
    negBanner.style.display = negIgnored ? "block" : "none";
    negBanner.textContent = caps.negative_mode === "none"
      ? "ℹ️ 当前视频模型使用单正向引导，无需填写负面提示词。"
      : "ℹ️ 当前加速档 CFG ≤ 1.05，底层自动跳过负面提示词（想启用精细负面词请切到未蒸馏精画档）。";
  }
}

function renderModels() {
  const row = $("modelRow");
  row.innerHTML = "";
  const loadedProfile = state.info.preview_mode ? null : (state.info.profile_id || "");
  for (const m of state.models) {
    const isLoaded = !loadedProfile || m.id === loadedProfile;
    const btn = document.createElement("button");
    btn.className = "model-chip" + (m.id === state.activeModel ? " active" : "");
    btn.innerHTML = `
      <strong><span>${m.title}</span>${isLoaded && loadedProfile ? '<span class="gpu-tag">已加载</span>' : ""}</strong>
      <small>${m.stage}</small>
    `;
    btn.onclick = () => {
      if (state.activeModel === m.id) return;
      pushUndo(state);
      state.activeModel = m.id;
      const caps = getModelCaps(state, m.id);
      if (m.presets?.length) {
        state.activePreset = m.presets[0].id;
        state.steps = m.presets[0].steps;
        state.cfg = m.presets[0].cfg;
      }
      state.width = caps.default_width || 1024;
      state.height = caps.default_height || 1024;
      if (caps.supports_hires === false) state.hiresFix = false;
      ui.onlineLoraResults = [];
      ui.onlineLoraModel = "";
      renderAll();
      if (ui.loraSubView === "online") fetchAndRenderOnlineLoras();
      scheduleCompile();
    };
    row.appendChild(btn);
  }
}

function renderPresets() {
  const row = $("presetRow");
  row.innerHTML = "";
  const m = state.models.find(x => x.id === state.activeModel);
  for (const p of m?.presets || []) {
    const btn = document.createElement("button");
    btn.className = p.id === state.activePreset ? "active-pill" : "";
    btn.textContent = p.label;
    btn.onclick = () => {
      pushUndo(state);
      state.activePreset = p.id;
      state.steps = p.steps;
      state.cfg = p.cfg;
      syncInputsFromState();
      applyCapabilityVisibility();
      renderPresets();
      syncUndoButtons();
      scheduleCompile();
    };
    row.appendChild(btn);
  }
}

function renderAspects() {
  const row = $("aspectRow");
  row.innerHTML = "";
  const isVid = Boolean(getModelCaps(state).supports_video);
  const presets = isVid
    ? [
        { label: "⚡ 16:9 极速 (832×480)", width: 832, height: 480 },
        { label: "🎬 16:9 主力 (1216×672)", width: 1216, height: 672 },
        { label: "📱 9:16 竖屏 (672×1216)", width: 672, height: 1216 },
        { label: "⬛ 1:1 方形 (960×960)", width: 960, height: 960 },
      ]
    : (state.catalog.aspect_presets || []);
  for (const ap of presets) {
    const b = document.createElement("button");
    const active = state.width === ap.width && state.height === ap.height;
    b.className = active ? "active-pill" : "cat-btn";
    b.textContent = ap.label;
    b.onclick = () => {
      pushUndo(state);
      state.width = ap.width;
      state.height = ap.height;
      syncInputsFromState();
      renderAspects();
      syncUndoButtons();
      scheduleCompile();
    };
    row.appendChild(b);
  }
}

function renderCapsuleList(elId, list, isNeg) {
  const box = $(elId);
  if (!box) return;
  box.innerHTML = "";
  if (!list.length) {
    box.innerHTML = `<span class="sub" style="padding:3px;">${isNeg ? "留空将自动应用当前模型推荐负面词（含正向防冲突剔除）" : "暂无标签胶囊；可直接从下方选画风/角色/词库，或在下方直接写中文描述"}</span>`;
    return;
  }
  list.forEach((cap, idx) => {
    const span = document.createElement("span");
    const srcCls = cap.source ? ` src-${cap.source}` : "";
    span.className = "capsule" + (isNeg ? " neg" : srcCls) + (cap.enabled === false ? " disabled" : "");
    const wTxt = Math.abs((cap.weight ?? 1) - 1) >= 0.04 ? `:${Number(cap.weight).toFixed(1)}` : "";
    span.innerHTML = `
      <span>${escHtml(cap.zh || cap.en)}${wTxt}</span>
      ${cap.zh ? `<small>${escHtml(cap.en)}</small>` : ""}
      <button class="c-act" title="加重" data-act="up">+</button>
      <button class="c-act" title="减轻" data-act="down">-</button>
      <button class="c-act" title="删除" data-act="del">×</button>
    `;
    span.querySelector('[data-act="up"]').onclick = (e) => {
      e.stopPropagation();
      pushUndo(state);
      cap.weight = Math.min(1.8, Number(((cap.weight ?? 1) + 0.1).toFixed(2)));
      renderCapsules(); syncUndoButtons(); scheduleCompile();
    };
    span.querySelector('[data-act="down"]').onclick = (e) => {
      e.stopPropagation();
      pushUndo(state);
      cap.weight = Math.max(0.4, Number(((cap.weight ?? 1) - 0.1).toFixed(2)));
      renderCapsules(); syncUndoButtons(); scheduleCompile();
    };
    span.querySelector('[data-act="del"]').onclick = (e) => {
      e.stopPropagation();
      pushUndo(state);
      list.splice(idx, 1);
      renderCapsules(); renderDirectorBlocks(); renderNsfwQuickPacks(); syncUndoButtons(); scheduleCompile();
    };
    box.appendChild(span);
  });
}

function renderCapsules() {
  renderCapsuleList("posCapsules", state.posCapsules, false);
  renderCapsuleList("negCapsules", state.negCapsules, true);
}

function renderStyles() {
  const grid = $("styleGrid");
  grid.innerHTML = "";
  for (const sc of state.catalog.style_cards || []) {
    const card = document.createElement("div");
    card.className = "vcard" + (state.selectedStyleId === sc.id ? " active" : "");
    card.innerHTML = `
      <div class="vcard-thumb">
        ${sc.preview ? `<img src="${escHtml(sc.preview)}" alt="${escHtml(sc.title)}" loading="lazy" />` : ""}
        ${sc.badge ? `<span class="vcard-badge">${escHtml(sc.badge)}</span>` : ""}
      </div>
      <div class="vcard-body">
        <div class="vcard-title">${escHtml(sc.title)}</div>
        <div class="vcard-sub">${escHtml(sc.subtitle || "")}</div>
      </div>
    `;
    card.onclick = () => {
      const syncLoras = $("styleSyncLoraCheck")?.checked !== false;
      const res = applyStyleCardSafe(state, sc, { applyRecommendedLoras: syncLoras });
      if (typeof sc.recommended_hires === "boolean" && getModelCaps(state).supports_hires !== false) {
        state.hiresFix = sc.recommended_hires;
      }
      renderAll();
      scheduleCompile();
      if (res.warnings.length) toast(`已换画风「${sc.title}」（${res.warnings[0]}）`);
      else toast(`已安全切换画风「${sc.title}」，角色与穿搭原样保留！`);
    };
    grid.appendChild(card);
  }
}

function renderArtistMixes() {
  const grid = $("artistMixGrid");
  grid.innerHTML = "";
  for (const mix of state.catalog.artist_mixes || []) {
    const card = document.createElement("div");
    card.className = "vcard" + (state.selectedArtistMixId === mix.id ? " active" : "");
    card.innerHTML = `
      <div class="vcard-thumb">
        ${mix.preview ? `<img src="${escHtml(mix.preview)}" alt="${escHtml(mix.title)}" loading="lazy" />` : ""}
        ${mix.badge ? `<span class="vcard-badge">${escHtml(mix.badge)}</span>` : ""}
      </div>
      <div class="vcard-body">
        <div class="vcard-title">${escHtml(mix.title)}</div>
        <div class="vcard-sub">${escHtml(mix.subtitle || "")}</div>
      </div>
    `;
    card.onclick = () => {
      const res = applyArtistMixSafe(state, mix);
      showWarnings(res.warnings);
      if (res.changed) {
        renderAll();
        scheduleCompile();
        toast(`已应用零显存画师串「${mix.title}」`);
      }
    };
    grid.appendChild(card);
  }
}

function renderRatingsAndClothing() {
  const rRow = $("ratingRow");
  rRow.innerHTML = "";
  for (const r of RATINGS) {
    const b = document.createElement("button");
    if (state.rating === r.id) b.className = r.nsfw ? "nsfw-active" : "active-pill";
    b.textContent = r.label;
    b.onclick = () => {
      pushUndo(state);
      state.rating = r.id;
      if (r.id === "safe" && state.clothingState === "nude") state.clothingState = "keep";
      syncInputsFromState();
      renderRatingsAndClothing();
      syncUndoButtons();
      scheduleCompile();
    };
    rRow.appendChild(b);
  }

  const cGrid = $("clothingGrid");
  cGrid.innerHTML = "";
  for (const cs of state.catalog.clothing_states || []) {
    const b = document.createElement("button");
    b.className = "clothing-btn" + (state.clothingState === cs.id ? " active" : "");
    b.innerHTML = `<strong>${cs.label}</strong><small>${cs.desc}</small>`;
    b.onclick = () => {
      const res = applyClothingState(state, cs.id);
      showWarnings(res.warnings);
      syncInputsFromState();
      renderRatingsAndClothing();
      syncUndoButtons();
      scheduleCompile();
      if (res.changed) toast(`穿着状态已切换：${cs.short}`);
    };
    cGrid.appendChild(b);
  }
}

function renderNsfwQuickPacks() {
  const wrap = $("nsfwQuickContainer");
  wrap.innerHTML = "";
  for (const pack of state.catalog.nsfw_quick_packs || []) {
    const sec = document.createElement("div");
    sec.style.marginBottom = "10px";
    sec.innerHTML = `<div class="sub" style="margin-bottom:5px;"><strong>${pack.title}</strong></div>`;
    const row = document.createElement("div");
    row.className = "chip-row";
    for (const item of pack.items || []) {
      const active = state.posCapsules.some(c => c.source === "nsfw" && c.en === item.en);
      const btn = document.createElement("button");
      btn.className = active ? "nsfw-active" : "cat-btn";
      btn.textContent = item.zh;
      btn.title = `${item.tip} (${item.en})`;
      btn.onclick = () => {
        const res = toggleNsfwQuickItem(state, item, item.id);
        showWarnings(res.warnings);
        renderCapsules();
        renderNsfwQuickPacks();
        syncUndoButtons();
        scheduleCompile();
      };
      row.appendChild(btn);
    }
    sec.appendChild(row);
    wrap.appendChild(sec);
  }
}

function buildEffectiveLoraCards() {
  const catalogCards = (state.catalog.lora_cards || []).filter(c => c.arch === state.activeModel);
  const knownFiles = new Set(catalogCards.map(c => c.file));
  const installed = Array.isArray(state.loras) ? state.loras : [];
  const archPrefix = LORA_ARCH_PREFIX[state.activeModel] || "";
  const isLoadedSameModel = state.info.preview_mode || !state.info.profile_id || state.info.profile_id === state.activeModel;
  const customCards = installed
    .filter(f => {
      if (!f || knownFiles.has(f)) return false;
      const norm = String(f).replace(/\\/g, "/");
      if (archPrefix && norm.includes("/")) return norm.startsWith(archPrefix);
      return isLoadedSameModel;
    })
    .map(f => ({
      id: "custom_" + f,
      file: f,
      arch: state.activeModel,
      zh_name: f.split("/").pop().replace(/\.safetensors$/i, ""),
      role: "custom",
      role_zh: "自定义 LoRA",
      badge: "Drive 同步",
      summary: "来自你 5TB 云盘模型库里的自定义 LoRA 文件（默认采用安全正向强度区间）。",
      effect_pos: "0.4 ~ 1.0 之间微调生效强度",
      effect_neg: "",
      bidirectional: false,
      min: 0.0,
      max: 1.2,
      step: 0.05,
      default: 0.75,
      recommended_range: "0.50 ~ 0.90",
      best_for: "个人收藏角色或风格",
      conflicts: [],
      preview: "",
      preview_type: "none",
      preview_note: "",
    }));
  return [...catalogCards, ...customCards];
}

function renderLoraGallery() {
  const box = $("loraGallery");
  box.innerHTML = "";
  const allCards = buildEffectiveLoraCards();
  const maxLoras = getModelCaps(state).max_loras ?? 8;
  const activeCount = state.loraSlots.filter(s => s.name).length;
  if ($("activeLoraCountBadge")) {
    $("activeLoraCountBadge").textContent = activeCount ? `(${activeCount}/${maxLoras} 已启用)` : `(${allCards.length}款)`;
  }
  if ($("loraLocalCountHint")) {
    $("loraLocalCountHint").textContent = `(${allCards.length}款)`;
  }

  // Update filter pill counts dynamically
  const installedSet = new Set(Array.isArray(state.loras) ? state.loras : []);
  const filterCounts = {
    all: allCards.length,
    nsfw: allCards.filter(c => Boolean(c.nsfw || c.role === "nsfw")).length,
    style: allCards.filter(c => c.role === "style").length,
    enhancer: allCards.filter(c => c.role === "enhancer").length,
    slider: allCards.filter(c => c.role === "slider").length,
    installed: allCards.filter(c => installedSet.has(c.file)).length,
  };
  const filterLabels = {
    all: "全部",
    nsfw: "🔥 成年向专精",
    style: "🎨 画风核心",
    enhancer: "✨ 画质与功能",
    slider: "⚖️ 双向滑块",
    installed: "✅ 已安装",
  };
  $("loraFilterRow")?.querySelectorAll("button[data-lfilter]").forEach(btn => {
    const k = btn.getAttribute("data-lfilter");
    if (k && filterLabels[k]) btn.textContent = `${filterLabels[k]} (${filterCounts[k] ?? 0})`;
  });

  // Filter cards by active filter pill + local Chinese/English keyword search
  const lq = (ui.loraLocalQuery || "").trim().toLowerCase();
  const cards = allCards.filter(c => {
    const f = ui.activeLoraFilter || "all";
    if (f === "nsfw" && !Boolean(c.nsfw || c.role === "nsfw")) return false;
    if (f === "installed" && !installedSet.has(c.file)) return false;
    if (!["all", "nsfw", "installed"].includes(f) && c.role !== f) return false;
    if (lq) {
      const hay = `${c.zh_name || ""} ${c.summary || ""} ${c.best_for || ""} ${c.file || ""} ${(c.trigger_words || []).join(" ")} ${c.badge || ""}`.toLowerCase();
      if (!hay.includes(lq)) return false;
    }
    return true;
  });

  // Conflict / gentle stacking banner check (advisory only, never blocks)
  const activeStyleCards = state.loraSlots
    .filter(s => s.name && s.strength > 0)
    .map(s => allCards.find(c => c.file === s.name))
    .filter(c => c && c.role === "style");
  const conflictEl = $("loraConflictBanner");
  if (conflictEl) {
    const tips = [];
    if (activeStyleCards.length > 1) {
      tips.push(`当前同时启用了 ${activeStyleCards.length} 个主画风 LoRA（${activeStyleCards.map(c => c.zh_name).join(" + ")}），容易互相抢画风，建议主画风只留 1 个。`);
    }
    if (activeCount > 4) {
      tips.push(`当前已叠加 ${activeCount}/${maxLoras} 个 LoRA，出图若偏过曝或杂乱，把辅助/装饰类强度调到 0.4~0.6 即可（不拦截，可放心自由组合）。`);
    }
    if (tips.length) {
      conflictEl.style.display = "block";
      conflictEl.textContent = "💡 提醒：" + tips.join(" ");
    } else {
      conflictEl.style.display = "none";
    }
  }

  if (!cards.length) {
    box.innerHTML = `<div class="sub" style="grid-column:1/-1;padding:12px;">当前筛选下暂无匹配的内置 LoRA（该模型内置 ${allCards.length} 款）。你可以点上方 <strong>「🔍 全网搜 LoRA 商店」</strong> 用中文实时搜 Civitai / HuggingFace 成千上万个权重！</div>`;
    return;
  }

  for (const card of cards) {
    const slotIdx = state.loraSlots.findIndex(s => s.name === card.file);
    const isEnabled = slotIdx >= 0;
    const slotObj = isEnabled ? state.loraSlots[slotIdx] : null;
    const curVal = isEnabled ? Number(slotObj.strength) : Number(card.default);
    const isInstalled = !Array.isArray(state.loras) || state.loras.includes(card.file);
    const canInstall = !isInstalled && Boolean(card.download_url);
    const sizeTxt = card.size_mb ? `${Math.round(card.size_mb)}MB` : "";
    const shouldBlur = Boolean(card.nsfw && card.preview && !ui.revealNsfwPreviews && !ui.revealedPreviewIds.has(card.id));
    const twords = Array.isArray(card.trigger_words) ? card.trigger_words.filter(Boolean) : [];

    const el = document.createElement("div");
    el.className = "lora-card" + (isEnabled ? " enabled" : "");
    el.innerHTML = `
      <div class="lora-top">
        ${card.preview ? `
          <div class="lora-thumb ${shouldBlur ? "nsfw-blur" : ""}" title="${escHtml(card.preview_note || card.zh_name)}">
            <img src="${escHtml(card.preview)}" alt="${escHtml(card.zh_name)}" loading="lazy" />
            ${shouldBlur ? `<div class="nsfw-veil"><span>🔞 18+</span><span>点一下查看</span></div>` : `<div class="lora-thumb-tag">${card.preview_type === "custom_user" ? "我的实拍" : (card.preview_type === "remote_official" ? "官方实拍" : (card.preview_type === "combo_showcase" ? "套餐参考" : "效果参考"))}</div>`}
          </div>` : `
          <div class="lora-thumb" style="display:flex;flex-direction:column;align-items:center;justify-content:center;padding:6px;text-align:center;color:var(--muted);font-size:10px;cursor:default;">
            <span style="font-size:18px;">${card.nsfw ? "🔥" : "🧩"}</span>
            <span>出图后可一键设封面</span>
          </div>`}
        <div class="lora-info">
          <div class="lora-head">
            <span class="lora-name">${escHtml(card.zh_name)}</span>
            <span class="lora-role role-${escHtml(card.role)}">${escHtml(card.role_zh || card.role)}</span>
          </div>
          <div class="lora-summary">${escHtml(card.summary)}</div>
          <div class="lora-meta">🎯 适合：${escHtml(card.best_for)}</div>
          <div class="lora-meta">💡 推荐：<strong>${escHtml(card.recommended_range)}</strong>${sizeTxt ? ` · 约 ${sizeTxt}` : ""}${card.badge ? ` · ${escHtml(card.badge)}` : ""}</div>
          ${twords.length ? `
            <div class="lora-trigger-row">
              <span class="sub" style="font-size:10.5px;">🏷️ 触发词：</span>
              ${twords.map(tw => `<button class="lora-trigger-btn" data-tw="${escHtml(tw)}" title="点击把触发词加入提示词胶囊">+ ${escHtml(tw)}</button>`).join("")}
            </div>` : ""}
        </div>
      </div>
      <div class="lora-ctrl">
        <div class="lora-ctrl-row">
          ${canInstall ? `
            <button class="primary" data-act="install" style="padding:5px 10px;font-size:12px;">☁️ 一键云端安装 ${sizeTxt ? `(${sizeTxt})` : ""}</button>
          ` : `
            <button class="${isEnabled ? "active-pill" : ""}" data-act="toggle" ${!isInstalled && !isEnabled ? "disabled" : ""}>
              ${isEnabled ? `✅ 已启用 (槽${slotIdx + 1})` : (isInstalled ? "+ 启用此 LoRA" : "未安装")}
            </button>
          `}
          <span class="sub">强度：<strong data-role="val" style="color:var(--accent-2);">${curVal.toFixed(2)}</strong></span>
          <div style="display:flex;gap:4px;">
            ${isEnabled ? `<button class="ghost" data-act="rec" title="恢复为推荐强度 ${card.default}">推荐值</button>` : ""}
            ${isEnabled ? `<button class="ghost" data-act="lock" title="锁住槽位，换画风时不被覆盖">${slotObj.locked ? "🔒 已锁" : "🔓 锁槽"}</button>` : ""}
          </div>
        </div>
        ${isEnabled ? `
          <input type="range" data-act="range" min="${card.bidirectional ? card.min : Math.max(0, card.min)}" max="${card.max}" step="${card.step}" value="${curVal}" ${slotObj.locked ? "disabled" : ""} />
          ${card.bidirectional ? `
            <div class="slider-ends">
              <span>◀ ${escHtml(card.effect_neg.slice(0, 26))}</span>
              <span>0</span>
              <span>${escHtml(card.effect_pos.slice(0, 26))} ▶</span>
            </div>` : `<div class="lora-meta">${escHtml(card.effect_pos)}</div>`}
        ` : ""}
      </div>
    `;

    if (card.preview) {
      el.querySelector(".lora-thumb")?.addEventListener("click", () => {
        if (shouldBlur) {
          ui.revealedPreviewIds.add(card.id);
          renderLoraGallery();
          return;
        }
        openLightbox(card.preview, card.preview, `${card.zh_name} — ${card.preview_note || card.summary}`);
      });
    }
    el.querySelectorAll(".lora-trigger-btn").forEach(tb => {
      tb.onclick = () => {
        const tw = tb.getAttribute("data-tw") || "";
        if (!tw) return;
        const exists = state.posCapsules.some(c => String(c.en || "").toLowerCase() === tw.toLowerCase());
        if (exists) { toast(`触发词「${tw}」已在提示词里`); return; }
        pushUndo(state);
        state.posCapsules.push({ en: tw, zh: `触发:${tw}`, weight: 1.0, category: "lora", enabled: true, source: "lora" });
        renderCapsules(); syncUndoButtons(); scheduleCompile();
        toast(`已注入 LoRA 触发词：${tw}`);
      };
    });
    const instBtn = el.querySelector('[data-act="install"]');
    if (instBtn) {
      instBtn.onclick = async () => {
        instBtn.disabled = true;
        instBtn.textContent = "云端直下校验中...";
        try {
          const archDir = (LORA_ARCH_PREFIX[card.arch] || "").replace(/\/$/, "");
          const res = await api("/ai_studio/install_lora", {
            method: "POST",
            body: JSON.stringify({
              download_url: card.download_url,
              filename: card.file.split("/").pop(),
              sha256: card.sha256 || "",
              arch_dir: archDir,
              civitai_token: $("civitaiApiKeyInput")?.value.trim() || "",
              card_meta: card,
            }),
          });
          if (Array.isArray(res.loras)) state.loras = res.loras;
          else if (!state.loras.includes(card.file)) state.loras.push(card.file);
          toggleLoraCard(state, card, card.default);
          renderLoraGallery(); syncUndoButtons(); scheduleCompile();
          toast(res.preview_simulated
            ? `预览模式已模拟安装并启用「${card.zh_name}」（上云端后将真实高速直下归档 5TB Drive）`
            : `✅ 已云端直下并永久存入 5TB Drive：「${card.zh_name}」（耗时 ${res.download_s}s）`);
        } catch (err) {
          instBtn.disabled = false;
          instBtn.textContent = `重试安装`;
          toast("安装失败：" + err.message);
        }
      };
    }
    const togBtn = el.querySelector('[data-act="toggle"]');
    if (togBtn) {
      togBtn.onclick = () => {
        if (!state.catalog.lora_cards?.some(c => c.file === card.file)) {
          state.catalog.lora_cards = [...(state.catalog.lora_cards || []), card];
        }
        const res = toggleLoraCard(state, card, card.default);
        showWarnings(res.warnings);
        renderLoraGallery();
        syncUndoButtons();
        scheduleCompile();
      };
    }
    const rangeEl = el.querySelector('[data-act="range"]');
    const valEl = el.querySelector('[data-role="val"]');
    if (rangeEl) {
      // Smooth continuous drag: only update label live; commit single undo snapshot on release (`change`)
      rangeEl.oninput = (e) => {
        const val = parseFloat(e.target.value);
        if (valEl) valEl.textContent = val.toFixed(2);
      };
      rangeEl.onchange = (e) => {
        const val = parseFloat(e.target.value);
        const res = setLoraSlotStrength(state, slotIdx, val);
        showWarnings(res.warnings);
        renderLoraGallery();
        syncUndoButtons();
        scheduleCompile();
      };
    }
    const recBtn = el.querySelector('[data-act="rec"]');
    if (recBtn) {
      recBtn.onclick = () => {
        setLoraSlotStrength(state, slotIdx, card.default);
        renderLoraGallery(); syncUndoButtons(); scheduleCompile();
        toast(`已恢复「${card.zh_name}」推荐强度 ${card.default}`);
      };
    }
    const lockBtn = el.querySelector('[data-act="lock"]');
    if (lockBtn) {
      lockBtn.onclick = () => {
        slotObj.locked = !slotObj.locked;
        renderLoraGallery();
        toast(slotObj.locked ? `已锁定槽${slotIdx + 1}，换画风时不会被替换` : `已解锁槽${slotIdx + 1}`);
      };
    }
    box.appendChild(el);
  }
}

let _onlineLoraSearchSeq = 0;

async function fetchAndRenderOnlineLoras() {
  const statusEl = $("onlineLoraStatus");
  const box = $("onlineLoraGallery");
  if (!statusEl || !box) return;
  const seq = ++_onlineLoraSearchSeq;
  const q = $("onlineLoraQuery")?.value.trim() || "";
  const source = $("onlineLoraSource")?.value || "all";
  const sort = $("onlineLoraSort")?.value || "downloads";
  const nsfwOnly = Boolean($("onlineLoraNsfwOnly")?.checked);
  const fam = state.activeModel;

  ui.onlineLoraLoading = true;
  statusEl.textContent = `⏳ 正在实时检索 ${fam} 底模全网 LoRA（Civitai + HuggingFace）...`;
  box.innerHTML = `<div class="sub" style="grid-column:1/-1;padding:14px;">正在联网拉取官方预览图、触发词与免登录直链状态，请稍等 2~4 秒...</div>`;
  try {
    const qs = new URLSearchParams({
      q,
      model_family: fam,
      source,
      sort,
      nsfw: "1",
      nsfw_only: nsfwOnly ? "1" : "0",
      limit: "20",
    });
    const res = await api(`/ai_studio/search_loras?${qs.toString()}`);
    if (seq !== _onlineLoraSearchSeq) return;
    ui.onlineLoraModel = fam;
    ui.onlineLoraResults = res.items || [];
    const notes = (res.translation_notes || []).length ? `（已自动翻译：${res.translation_notes.join(" / ")}）` : "";
    statusEl.textContent = `✅ 找到 ${ui.onlineLoraResults.length} 款适配 ${fam} 的全网 LoRA（Civitai ${res.counts?.civitai ?? 0} + HF ${res.counts?.huggingface ?? 0}）${notes} · 优先展示免登录秒装权重`;
    renderOnlineLoraCards();
  } catch (err) {
    if (seq !== _onlineLoraSearchSeq) return;
    statusEl.textContent = `⚠️ 全网搜索暂时不可用：${err.message}`;
    box.innerHTML = `<div class="sub" style="grid-column:1/-1;padding:12px;">请检查网络后重试，或切回「📚 精选中文图鉴」使用内置 117 款免登录精选权重。</div>`;
  } finally {
    if (seq === _onlineLoraSearchSeq) ui.onlineLoraLoading = false;
  }
}

function renderOnlineLoraCards() {
  const box = $("onlineLoraGallery");
  if (!box) return;
  box.innerHTML = "";
  const items = ui.onlineLoraResults || [];
  if (!items.length) {
    box.innerHTML = `<div class="sub" style="grid-column:1/-1;padding:12px;">暂未搜到适配当前模型的结果，可换更简短的中文词（如「丝袜」「水彩」「姿势」「厚涂」）或清空搜索框看当前底模全网最热门排行。</div>`;
    return;
  }

  const installedSet = new Set(Array.isArray(state.loras) ? state.loras : []);
  for (const item of items) {
    const isInstalled = installedSet.has(item.file);
    const sizeTxt = item.size_mb ? `${Math.round(item.size_mb)}MB` : "";
    const dlTxt = item.downloads ? `${Number(item.downloads).toLocaleString()}下载` : "";
    const shouldBlur = Boolean(item.nsfw && item.preview && !ui.revealNsfwPreviews && !ui.revealedPreviewIds.has(item.id));
    const twords = Array.isArray(item.trigger_words) ? item.trigger_words.filter(Boolean) : [];

    const el = document.createElement("div");
    el.className = "lora-card" + (isInstalled ? " enabled" : "");
    el.innerHTML = `
      <div class="lora-top">
        ${item.preview ? `
          <div class="lora-thumb ${shouldBlur ? "nsfw-blur" : ""}" title="${escHtml(item.zh_name)}">
            <img src="${escHtml(item.preview)}" alt="${escHtml(item.zh_name)}" loading="lazy" />
            ${shouldBlur ? `<div class="nsfw-veil"><span>🔞 18+</span><span>点一下查看</span></div>` : `<div class="lora-thumb-tag">${item.source === "civitai" ? "Civitai实拍" : "HF官方图"}</div>`}
          </div>` : `
          <div class="lora-thumb" style="display:flex;flex-direction:column;align-items:center;justify-content:center;padding:6px;text-align:center;color:var(--muted);font-size:10px;cursor:default;">
            <span style="font-size:18px;">${item.nsfw ? "🔥" : "🌐"}</span>
            <span>${item.source === "civitai" ? "Civitai" : "HuggingFace"}</span>
          </div>`}
        <div class="lora-info">
          <div class="lora-head">
            <span class="lora-name">${escHtml(item.zh_name)}</span>
            <span class="${item.no_auth ? "online-badge-instant" : "online-badge-key"}">${escHtml(item.badge || (item.no_auth ? "⚡ 免登录直装" : "🔑 需 Civitai Key"))}</span>
          </div>
          <div class="lora-summary">${escHtml(item.summary)}</div>
          <div class="lora-meta">📦 ${sizeTxt || "未知大小"}${dlTxt ? ` · ${dlTxt}` : ""}${item.source_url ? ` · <a href="${escHtml(item.source_url)}" target="_blank" rel="noopener" style="color:#93c5fd;">原页 ↗</a>` : ""}</div>
          ${twords.length ? `
            <div class="lora-trigger-row">
              <span class="sub" style="font-size:10.5px;">🏷️ 触发词：</span>
              ${twords.map(tw => `<button class="lora-trigger-btn" data-tw="${escHtml(tw)}" title="点击加入提示词胶囊">+ ${escHtml(tw)}</button>`).join("")}
            </div>` : ""}
        </div>
      </div>
      <div class="lora-ctrl">
        <div class="lora-ctrl-row">
          <button class="${isInstalled ? "active-pill" : "primary"}" data-act="online-install" style="padding:5px 10px;font-size:12px;">
            ${isInstalled ? "✅ 已入库 · 点此启用" : `☁️ 一键云端安装并永久记住 ${sizeTxt ? `(${sizeTxt})` : ""}`}
          </button>
        </div>
      </div>
    `;

    if (item.preview) {
      el.querySelector(".lora-thumb")?.addEventListener("click", () => {
        if (shouldBlur) {
          ui.revealedPreviewIds.add(item.id);
          renderOnlineLoraCards();
          return;
        }
        openLightbox(item.preview, item.preview, `${item.zh_name} (${item.source})`);
      });
    }
    el.querySelectorAll(".lora-trigger-btn").forEach(tb => {
      tb.onclick = () => {
        const tw = tb.getAttribute("data-tw") || "";
        if (!tw) return;
        const exists = state.posCapsules.some(c => String(c.en || "").toLowerCase() === tw.toLowerCase());
        if (exists) { toast(`触发词「${tw}」已在提示词里`); return; }
        pushUndo(state);
        state.posCapsules.push({ en: tw, zh: `触发:${tw}`, weight: 1.0, category: "lora", enabled: true, source: "lora" });
        renderCapsules(); syncUndoButtons(); scheduleCompile();
        toast(`已注入触发词：${tw}`);
      };
    });
    const instBtn = el.querySelector('[data-act="online-install"]');
    if (instBtn) {
      instBtn.onclick = async () => {
        const cardObj = {
          id: item.id,
          file: item.file,
          arch: state.activeModel,
          zh_name: item.zh_name,
          role: item.role || (item.nsfw ? "nsfw" : "style"),
          role_zh: item.role_zh || (item.nsfw ? "成年向" : "商店安装"),
          badge: "已入库 5TB",
          nsfw: Boolean(item.nsfw),
          summary: item.summary,
          effect_pos: "0.50 ~ 0.90 调节生效强度",
          effect_neg: "",
          bidirectional: false,
          min: 0.0, max: 1.2, step: 0.05, default: item.default || 0.75,
          recommended_range: item.recommended_range || "0.55 ~ 0.90",
          best_for: item.best_for || "全网商店安装",
          conflicts: [],
          trigger_words: twords,
          preview: item.preview || "",
          preview_type: item.preview ? "remote_official" : "none",
          preview_note: item.preview ? "来自全网商店官方实拍图" : "出图后可一键设为封面",
          download_url: item.download_url,
          sha256: item.sha256 || "",
          size_mb: item.size_mb || 0,
        };
        if (isInstalled) {
          if (!state.catalog.lora_cards?.some(c => c.file === cardObj.file)) {
            state.catalog.lora_cards = [cardObj, ...(state.catalog.lora_cards || [])];
          }
          toggleLoraCard(state, cardObj, cardObj.default);
          renderLoraGallery(); syncUndoButtons(); scheduleCompile();
          toast(`已启用「${cardObj.zh_name}」`);
          return;
        }
        instBtn.disabled = true;
        instBtn.textContent = "云端直下并归档 5TB 中...";
        try {
          const res = await api("/ai_studio/install_lora", {
            method: "POST",
            body: JSON.stringify({
              download_url: item.download_url,
              filename: item.filename,
              sha256: item.sha256 || "",
              arch_dir: item.arch_dir || (LORA_ARCH_PREFIX[state.activeModel] || "sdxl_illustrious/").replace(/\/$/, ""),
              civitai_token: $("civitaiApiKeyInput")?.value.trim() || "",
              card_meta: cardObj,
            }),
          });
          cardObj.file = res.file;
          if (Array.isArray(res.loras)) state.loras = res.loras;
          else if (!state.loras.includes(res.file)) state.loras.push(res.file);
          const idx = (state.catalog.lora_cards || []).findIndex(c => c.id === cardObj.id || c.file === cardObj.file);
          if (idx >= 0) state.catalog.lora_cards[idx] = { ...state.catalog.lora_cards[idx], ...cardObj };
          else state.catalog.lora_cards = [cardObj, ...(state.catalog.lora_cards || [])];
          toggleLoraCard(state, cardObj, cardObj.default);
          renderLoraGallery(); renderOnlineLoraCards(); syncUndoButtons(); scheduleCompile();
          toast(res.preview_simulated
            ? `预览模式已模拟安装并加入你的图鉴：「${cardObj.zh_name}」`
            : `✅ 已云端直装并永久存入 5TB Drive：「${cardObj.zh_name}」（耗时 ${res.download_s}s）`);
        } catch (err) {
          instBtn.disabled = false;
          instBtn.textContent = "重试安装";
          toast("安装失败：" + err.message);
        }
      };
    }
    box.appendChild(el);
  }
}

function renderDirectorBlocks() {
  const wrap = $("directorContainer");
  wrap.innerHTML = "";
  for (const blk of state.catalog.director_blocks || []) {
    const div = document.createElement("div");
    div.style.marginBottom = "10px";
    div.innerHTML = `<div class="sub" style="margin-bottom:5px;"><strong style="color:${blk.color || "#fff"};">${blk.title}</strong></div>`;
    const row = document.createElement("div");
    row.className = "chip-row";
    for (const item of blk.items || []) {
      const active = state.posCapsules.some(c => c.source === "director" && c.en === item.en);
      const b = document.createElement("button");
      b.className = active ? "active-pill" : "cat-btn";
      b.textContent = item.zh;
      b.title = `${item.tip} (${item.en})`;
      b.onclick = () => {
        const res = toggleDirectorItem(state, item, item.id);
        showWarnings(res.warnings);
        renderCapsules();
        renderDirectorBlocks();
        syncUndoButtons();
        scheduleCompile();
      };
      row.appendChild(b);
    }
    div.appendChild(row);
    wrap.appendChild(div);
  }
}

function renderReferences() {
  const grid = $("refGrid");
  grid.innerHTML = "";
  const isVid = Boolean(getModelCaps(state).supports_video);
  (state.references || []).forEach((ref, idx) => {
    const url = refPreviewUrl(ref.filename);
    const label = isVid ? `<Picture ${idx + 1}>` : `图${idx + 1}`;
    const card = document.createElement("div");
    card.className = "ref-item";
    card.innerHTML = `
      <img src="${escHtml(url)}" alt="${escHtml(label)}" />
      <div class="ref-item-bar">
        <strong>${escHtml(label)}</strong>
        <button class="ghost" style="padding:1px 5px;color:#fda4af;">×</button>
      </div>
    `;
    card.querySelector("button").onclick = () => {
      pushUndo(state);
      state.references.splice(idx, 1);
      renderReferences(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile();
    };
    grid.appendChild(card);
  });
}

function renderInitImageCard() {
  const hasInit = Boolean(state.initImage?.filename);
  $("initEmptyHint").style.display = hasInit ? "none" : "block";
  $("initActiveBox").style.display = hasInit ? "block" : "none";
  $("clearInitBtn").style.display = hasInit ? "inline-flex" : "none";
  if (hasInit) {
    $("initThumbImg").src = refPreviewUrl(state.initImage.filename);
    const w = state.initImage.width || 0;
    const h = state.initImage.height || 0;
    $("initMetaLabel").textContent = w && h ? `当前底图：${w}×${h}` : "已加载底图";
    const hasMask = Boolean(state.maskImage?.filename);
    $("maskStatusPill").style.display = hasMask ? "inline-flex" : "none";
    $("clearMaskBtn").style.display = hasMask ? "inline-flex" : "none";
  }
}

function renderGallery() {
  const stage = $("mainStage");
  const meta = $("activeMeta");
  const stripEl = $("filmstrip");
  stripEl.innerHTML = "";
  if (!state.gallery.length) {
    meta.style.display = "none";
    return;
  }
  const item = state.gallery[ui.activeGalleryIdx] || state.gallery[0];
  const isVid = isVideoItem(item);
  const strip = state.stripPngMetadata ? "1" : "0";
  const dlUrl = `/ai_studio/download?filename=${encodeURIComponent(item.filename)}&subfolder=${encodeURIComponent(item.subfolder || "")}&type=${encodeURIComponent(item.type || "output")}&strip=${strip}`;
  const streamUrl = item.preview_url || `/ai_studio/download?filename=${encodeURIComponent(item.filename)}&subfolder=${encodeURIComponent(item.subfolder || "")}&type=${encodeURIComponent(item.type || "output")}&inline=1`;
  const viewUrl = item.preview_url || `/view?filename=${encodeURIComponent(item.filename)}&subfolder=${encodeURIComponent(item.subfolder || "")}&type=${encodeURIComponent(item.type || "output")}`;

  const beforeUrl = isVid ? "" : (state.initImage?.filename
    ? refPreviewUrl(state.initImage.filename)
    : (state.gallery.length > 1
        ? (() => {
            const prev = state.gallery[(ui.activeGalleryIdx + 1) % state.gallery.length];
            if (isVideoItem(prev)) return "";
            return prev.preview_url || `/view?filename=${encodeURIComponent(prev.filename)}&subfolder=${encodeURIComponent(prev.subfolder || "")}&type=${encodeURIComponent(prev.type || "output")}`;
          })()
        : ""));

  const cmpBtn = $("activeCompareBtn");
  cmpBtn.style.display = beforeUrl ? "inline-flex" : "none";
  cmpBtn.textContent = ui.compareMode ? "退出对比" : "↔️ 对比原图";
  cmpBtn.onclick = () => { ui.compareMode = !ui.compareMode; renderGallery(); };

  if (isVid) {
    stage.innerHTML = `<video id="activeVideo" src="${escHtml(streamUrl)}" controls autoplay loop playsinline style="max-width:100%;max-height:66vh;border-radius:10px;background:#000;"></video>`;
  } else if (ui.compareMode && beforeUrl) {
    stage.innerHTML = `
      <div class="compare-slider-wrap">
        <img src="${escHtml(beforeUrl)}" alt="before" />
        <div class="compare-after-layer" id="cmpAfterLayer" style="clip-path:inset(0 0 0 ${ui.compareSplit}%);">
          <img src="${escHtml(viewUrl)}" alt="after" />
        </div>
        <div class="compare-divider" id="cmpDiv" style="left:${ui.compareSplit}%;"></div>
        <span class="compare-tag" style="left:8px;">原图 / 上一张</span>
        <span class="compare-tag" style="right:8px;">当前成片</span>
        <input type="range" id="cmpSlider" min="0" max="100" value="${ui.compareSplit}" style="position:absolute;left:12px;right:12px;bottom:10px;width:calc(100% - 24px);z-index:4;" />
      </div>
    `;
    $("cmpSlider").oninput = (e) => {
      ui.compareSplit = parseInt(e.target.value, 10);
      $("cmpAfterLayer").style.clipPath = `inset(0 0 0 ${ui.compareSplit}%)`;
      $("cmpDiv").style.left = `${ui.compareSplit}%`;
    };
  } else {
    stage.innerHTML = `<img id="activeImg" src="${escHtml(viewUrl)}" alt="${escHtml(item.filename)}" />`;
    $("activeImg").onclick = () => openLightbox(viewUrl, dlUrl, `${item.preset} · ${item.width}×${item.height} · Seed ${item.seed}`);
  }

  meta.style.display = "block";
  $("activeInfoLine").textContent = `${isVid ? "🎬 MP4 · " : ""}${item.preset} · ${item.width}×${item.height} · ${item.gen_seconds || "-"}s · Seed ${item.seed}`;
  $("activeArchBadge").innerHTML = item.drive_archive?.ok
    ? `<span class="pill" style="border-color:rgba(52,211,153,0.5);color:#a7f3d0;">已归档 5TB Drive ✓</span>`
    : `<span class="pill" style="border-color:rgba(251,191,36,0.5);color:#fde68a;">仅会话本地</span>`;
  $("activeDlBtn").href = dlUrl;
  $("activeDlBtn").download = item.filename;
  $("activeDlBtn").textContent = isVid ? "⬇ 下载 MP4" : (strip === "1" ? "⬇ 隐私下载(去元数据)" : "⬇ 下载原图");
  $("activeZoomBtn").style.display = isVid ? "none" : "inline-flex";
  $("activeUseInitBtn").style.display = isVid ? "none" : "inline-flex";
  $("activeUseRefBtn").style.display = isVid ? "none" : "inline-flex";
  if ($("activeSetLoraPreviewBtn")) {
    $("activeSetLoraPreviewBtn").style.display = isVid ? "none" : "inline-flex";
    $("activeSetLoraPreviewBtn").onclick = () => openLoraPreviewBindModal(item);
  }
  $("activeZoomBtn").onclick = () => openLightbox(viewUrl, dlUrl, `${item.preset} · ${item.width}×${item.height} · Seed ${item.seed}`);
  $("activeSeedBtn").onclick = () => {
    state.seed = item.seed;
    $("seedInput").value = item.seed;
    toast(`已填入 Seed: ${item.seed}`);
  };
  $("activeRerollBtn").onclick = () => {
    state.seed = -1;
    $("seedInput").value = -1;
    guardedGenerate();
  };
  $("activeUseInitBtn").onclick = async () => {
    try {
      const res = await api("/ai_studio/promote_output_to_ref", {
        method: "POST",
        body: JSON.stringify({ filename: item.filename, subfolder: item.subfolder || "", type: item.type || "output" }),
      });
      previewUrlCache.set(res.filename, res.preview_url || viewUrl);
      pushUndo(state);
      state.initImage = { filename: res.filename, width: res.width || item.width, height: res.height || item.height };
      state.maskImage = null;
      setExpertMode(true);
      renderInitImageCard();
      syncUndoButtons();
      scheduleCompile();
      $("pixelImg2ImgCard")?.scrollIntoView({ behavior: "smooth", block: "center" });
      toast("已设为底图！可调二采幅度、点「涂抹局部蒙版」或点「1.4× 单图高清」");
    } catch (err) {
      toast("设为底图失败：" + err.message);
    }
  };
  $("activeUseRefBtn").onclick = async () => {
    try {
      const res = await api("/ai_studio/promote_output_to_ref", {
        method: "POST",
        body: JSON.stringify({ filename: item.filename, subfolder: item.subfolder || "", type: item.type || "output" }),
      });
      previewUrlCache.set(res.filename, res.preview_url || viewUrl);
      pushUndo(state);
      state.references.push({ filename: res.filename, width: res.width || item.width, height: res.height || item.height });
      renderReferences(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile();
      toast(`已加入参考图（共 ${state.references.length} 张）`);
    } catch (err) {
      toast("设为参考图失败：" + err.message);
    }
  };

  const ab = $("activeArchBtn");
  if (!item.drive_archive?.ok) {
    ab.style.display = "inline-flex";
    ab.disabled = false; ab.textContent = "☁️ 手动归档";
    ab.onclick = async () => {
      ab.disabled = true; ab.textContent = "归档中...";
      try {
        item.drive_archive = await api("/ai_studio/archive", {
          method: "POST",
          body: JSON.stringify({ filename: item.filename, subfolder: item.subfolder || "", type: item.type || "output", metadata: item.metadata || {} }),
        });
        renderGallery();
        toast("已归档至主账号 5TB Drive ✓");
      } catch (err) {
        ab.disabled = false; ab.textContent = "重试归档";
        toast("归档失败：" + err.message);
      }
    };
  } else {
    ab.style.display = "none";
  }

  state.gallery.forEach((g, idx) => {
    const t = document.createElement("div");
    t.className = "thumb" + (idx === ui.activeGalleryIdx ? " active" : "");
    if (isVideoItem(g)) {
      t.innerHTML = `<div style="width:100%;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;color:#c4b5fd;font-size:11px;font-weight:700;">🎬<span>MP4</span></div>`;
    } else {
      const u = g.preview_url || `/view?filename=${encodeURIComponent(g.filename)}&subfolder=${encodeURIComponent(g.subfolder || "")}&type=${encodeURIComponent(g.type || "output")}`;
      t.innerHTML = `<img src="${escHtml(u)}" alt="${escHtml(g.filename)}" />`;
    }
    t.onclick = () => { ui.activeGalleryIdx = idx; renderGallery(); };
    stripEl.appendChild(t);
  });
}

function renderAll() {
  syncInputsFromState();
  applyCapabilityVisibility();
  renderModels();
  renderPresets();
  renderAspects();
  renderCapsules();
  renderStyles();
  renderArtistMixes();
  renderRatingsAndClothing();
  renderNsfwQuickPacks();
  renderLoraGallery();
  renderDirectorBlocks();
  renderReferences();
  renderInitImageCard();
  syncUndoButtons();
}

function scheduleCompile() {
  clearTimeout(ui.compileTimer);
  ui.compileTimer = setTimeout(runCompilePreview, 180);
}

async function runCompilePreview() {
  try {
    const res = await api("/ai_studio/compile", {
      method: "POST",
      body: JSON.stringify(buildIRPayload(state)),
    });
    ui.lastCompiled = res;
    $("compiledPosBox").textContent = res.positive || "(空)";
    $("compiledNegBox").textContent = res.negative_ignored
      ? "(当前加速档/视频模式底层自动忽略负面提示词)"
      : (res.negative || "(空)");

    const rw = $("rewriteBanner");
    if (res.rewrites?.length) {
      rw.style.display = "block";
      rw.textContent = "✨ 智能语义处理：" + res.rewrites.map(x => `${x.from} → ${x.to}（${x.reason}）`).join("；");
    } else {
      rw.style.display = "none";
    }

    const cc = $("clothingConflictBanner");
    if (res.clothing_conflicts?.length) {
      cc.style.display = "block";
      cc.textContent = `👗 服装冲突检测（${res.clothing_state_applied}）：${res.clothing_conflicts.join(", ")} 已自动规避，防止穿帮。`;
    } else {
      cc.style.display = "none";
    }

    const pb = $("pruneBanner");
    if (res.removed_negatives?.length) {
      pb.style.display = "block";
      pb.textContent = "🧹 正向意图优先，已自动剔除冲突负面词：" + res.removed_negatives.map(x => `${x.token}（${x.reason}）`).join("；");
    } else {
      pb.style.display = "none";
    }

    const wb = $("compileWarnBanner");
    if (wb) {
      if (res.warnings?.length) {
        wb.style.display = "block";
        wb.textContent = res.warnings.join(" | ");
      } else {
        wb.style.display = "none";
      }
    }
  } catch (_) {}
}

// Unified guarded generation entrypoint (prevents P0 bypass from shortcuts or mobile dock)
async function guardedGenerate() {
  if (state.generating) return;
  if (!isModelExecutable(state)) {
    const loaded = state.info.profile_id || "未知";
    toast(`当前云端 GPU 加载的是「${loaded}」，不可直接生成「${state.activeModel}」；请切回已加载模型或换脚本启动。`);
    return;
  }
  state.generating = true;
  $("generateBtn").disabled = true;
  if ($("mNavGen")) $("mNavGen").disabled = true;
  $("generateBtn").textContent = "生成中...";
  $("interruptBtn").style.display = "inline-flex";
  $("progressBar").style.width = "8%";
  $("statusText").textContent = `正在编译 ${state.activeModel} 配方并提交至 GPU...`;
  const t0 = Date.now();
  const ticker = setInterval(() => {
    $("genTimer").textContent = `已耗时 ${((Date.now() - t0) / 1000).toFixed(1)}s`;
  }, 300);

  try {
    const res = await api("/ai_studio/generate", {
      method: "POST",
      body: JSON.stringify(buildIRPayload(state)),
    });
    $("progressBar").style.width = "100%";
    const imgs = res.images || [];
    for (const img of [...imgs].reverse()) {
      state.gallery.unshift({
        ...img,
        preset: res.compiled.preset,
        rating: res.compiled.rating_applied,
        width: res.compiled.width,
        height: res.compiled.height,
        seed: res.compiled.resolved_seed,
        gen_seconds: res.gen_seconds,
        metadata: {
          preset: res.compiled.preset,
          rating: res.compiled.rating_applied,
          clothing_state: res.compiled.clothing_state_applied,
          prompt: res.compiled.positive,
          negative_prompt: res.compiled.negative,
          seed: res.compiled.resolved_seed,
          steps: res.compiled.steps,
          cfg: res.compiled.cfg,
          width: res.compiled.width,
          height: res.compiled.height,
          lora: res.compiled.active_lora,
          gen_seconds: res.gen_seconds,
        },
      });
    }
    ui.activeGalleryIdx = 0;
    renderGallery();
    $("statusText").textContent = res.auto_archived
      ? `✅ 完成！耗时 ${res.gen_seconds}s，已自动归档至主账号 5TB Drive。`
      : `✅ 完成！耗时 ${res.gen_seconds}s（隐私模式：未上传 Drive）。`;
    toast("出片完成！");
  } catch (err) {
    $("statusText").textContent = "生成失败或中止：" + err.message;
    toast("生成失败：" + err.message);
  } finally {
    clearInterval(ticker);
    state.generating = false;
    $("generateBtn").textContent = "🚀 开始生成 (Ctrl+Enter)";
    $("interruptBtn").style.display = "none";
    applyCapabilityVisibility();
    setTimeout(() => { $("progressBar").style.width = "0%"; }, 1200);
  }
}

/* ---------- Modal: Showcase Recipes ---------- */
function renderShowcaseModal() {
  const cmpWrap = $("compareBoxWrap");
  const cmp = state.catalog.comparison_showcase;
  cmpWrap.innerHTML = "";
  if (cmp) {
    const box = document.createElement("div");
    box.className = "step-card";
    box.style.padding = "11px";
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
        <div><strong>${escHtml(cmp.title)}</strong><div class="sub">${escHtml(cmp.subtitle)}</div></div>
        <button class="primary" id="applyCompareAfterBtn" style="padding:5px 10px;">✨ 复刻右图大师效果</button>
      </div>
      <div class="grid-2">
        <div><img src="${escHtml(cmp.before_image)}" style="width:100%;border-radius:9px;" /><div class="sub" style="margin-top:3px;">${escHtml(cmp.before_caption)}</div></div>
        <div><img src="${escHtml(cmp.after_image)}" style="width:100%;border-radius:9px;" /><div class="sub" style="margin-top:3px;color:#a7f3d0;">${escHtml(cmp.after_caption)}</div></div>
      </div>
    `;
    cmpWrap.appendChild(box);
    box.querySelector("#applyCompareAfterBtn").onclick = () => {
      const rec = (state.catalog.showcase_recipes || []).find(r => r.id === cmp.apply_showcase_id) || (state.catalog.showcase_recipes || [])[0];
      if (rec) {
        applyShowcaseSafe(state, rec, { applyRecommendedLoras: true });
        renderAll(); scheduleCompile(); closeModal("showcaseModal");
        toast(`已套用「${rec.title}」（随时可点顶栏撤销）`);
      }
    };
  }

  const grid = $("showcaseGrid");
  grid.innerHTML = "";
  const list = (state.catalog.showcase_recipes || []).filter(r =>
    ui.activeShowcaseGroup === "all" || (r.group || "cinema") === ui.activeShowcaseGroup
  );
  for (const rec of list) {
    const card = document.createElement("div");
    card.className = "vcard";
    card.innerHTML = `
      <div class="vcard-thumb">
        ${rec.preview ? `<img src="${escHtml(rec.preview)}" alt="${escHtml(rec.title)}" loading="lazy" />` : ""}
        ${rec.badge ? `<span class="vcard-badge">${escHtml(rec.badge)}</span>` : ""}
      </div>
      <div class="vcard-body">
        <div class="vcard-title">${escHtml(rec.title)}</div>
        <div class="vcard-sub">${escHtml(rec.subtitle || "")}</div>
      </div>
    `;
    card.onclick = () => {
      const res = applyShowcaseSafe(state, rec, { applyRecommendedLoras: true });
      showWarnings(res.warnings);
      renderAll(); scheduleCompile(); closeModal("showcaseModal");
      toast(`已一键套用「${rec.title}」！直接点生成或去第 2 步微调`);
    };
    grid.appendChild(card);
  }
}

/* ---------- Modal: 406 Character Library ---------- */
async function fetchAndRenderChars() {
  const q = $("charSearch")?.value.trim() || "";
  const grid = $("charGrid");
  grid.innerHTML = `<div class="sub">搜索中...</div>`;
  try {
    const res = await api(`/ai_studio/characters/search?q=${encodeURIComponent(q)}&limit=36`);
    grid.innerHTML = "";
    for (const c of res.items || []) {
      const card = document.createElement("div");
      card.className = "vcard" + (state.selectedCharacterId === (c.id || c.en) ? " active" : "");
      card.innerHTML = `
        <div class="vcard-body">
          <div class="vcard-title">${escHtml(c.zh || c.en)} <span class="sub">(${escHtml(c.en)})</span></div>
          <div class="vcard-sub">${escHtml(c.hair_zh || "")}${c.outfit_zh ? ` · 默认服装：${escHtml(c.outfit_zh)}` : ""}</div>
        </div>
      `;
      card.onclick = () => {
        const incOutfit = Boolean($("charIncludeOutfitCheck")?.checked);
        applyCharacterSafe(state, c, { includeOutfit: incOutfit });
        renderAll(); scheduleCompile(); closeModal("charModal");
        toast(`已切换角色「${c.zh || c.en}」，画风与尺度原样保留！`);
      };
      grid.appendChild(card);
    }
  } catch (err) {
    grid.innerHTML = `<div class="sub">加载角色失败：${escHtml(err.message)}</div>`;
  }
}

/* ---------- Modal: Bind Current Output as Custom LoRA Preview ---------- */
function openLoraPreviewBindModal(item) {
  const list = $("loraPreviewTargetList");
  list.innerHTML = "";
  const cards = buildEffectiveLoraCards();
  if (!cards.length) {
    list.innerHTML = `<div class="sub">当前模型暂无可绑定的 LoRA 卡片。</div>`;
  }
  for (const card of cards) {
    const row = document.createElement("div");
    row.className = "toggle-row";
    row.innerHTML = `
      <div><strong>${escHtml(card.zh_name)}</strong><span>${escHtml(card.role_zh || card.role)} · ${escHtml(card.summary.slice(0, 42))}</span></div>
      <button class="primary" style="padding:5px 10px;">设为它的封面</button>
    `;
    row.querySelector("button").onclick = async () => {
      try {
        const res = await api("/ai_studio/set_lora_preview", {
          method: "POST",
          body: JSON.stringify({
            lora_id: card.id,
            filename: item.filename,
            subfolder: item.subfolder || "",
            type: item.type || "output",
          }),
        });
        card.preview = res.preview_url;
        card.preview_type = "custom_user";
        card.preview_note = "你亲手实拍验收的自定义真实封面";
        renderLoraGallery();
        closeModal("loraPreviewModal");
        toast(`🖼️ 已设为「${card.zh_name}」的真实预览封面！`);
      } catch (err) {
        toast("设置封面失败：" + err.message);
      }
    };
    list.appendChild(row);
  }
  openModal("loraPreviewModal");
}

/* ---------- Open-Source 4,109 Bilingual 18+ Tag Picker ---------- */
async function fetchAndRenderNsfwLib() {
  const grid = $("nsfwLibGrid");
  if (!grid) return;
  const q = $("nsfwLibSearch")?.value.trim() || "";
  const cat = ui.activeNsfwLibCat || "外形";
  try {
    const res = await api(
      `/ai_studio/tags/search?q=${encodeURIComponent(q)}&cat=${encodeURIComponent(cat)}&nsfw=1&nsfw_only=1&zh_only=1&limit=${ui.nsfwLibLimit}`
    );
    grid.innerHTML = "";
    const items = res.items || [];
    if (!items.length) {
      grid.innerHTML = `<span class="sub">当前分类下没有匹配词条，试试换一个分类或清掉搜索词。</span>`;
      return;
    }
    const activeEnSet = new Set(state.posCapsules.map(c => c.en.trim().toLowerCase()));
    for (const t of items) {
      const isOn = activeEnSet.has(String(t.en || "").trim().toLowerCase());
      const b = document.createElement("button");
      b.className = isOn ? "nsfw-active" : "cat-btn";
      b.innerHTML = `<strong>${escHtml(t.zh)}</strong> <span style="color:var(--muted);font-size:11px;">${escHtml(t.en)}</span>`;
      b.onclick = () => {
        pushUndo(state);
        const low = String(t.en || "").trim().toLowerCase();
        const idx = state.posCapsules.findIndex(c => c.en.trim().toLowerCase() === low);
        if (idx >= 0) {
          state.posCapsules.splice(idx, 1);
        } else {
          state.posCapsules.push({
            en: t.en, zh: t.zh || "", weight: 1.0,
            category: t.cat || "general", enabled: true, source: "nsfw", group: "nsfw_lib", locked: false,
          });
        }
        renderCapsules(); fetchAndRenderNsfwLib(); syncUndoButtons(); scheduleCompile();
      };
      grid.appendChild(b);
    }
  } catch (_) {}
}

/* ---------- Modal: Free Multi-Select Builder (Upgraded 6-Slot Workshop) ---------- */
function getMenuSteps() {
  const mb = state.catalog.menu_builder;
  if (Array.isArray(mb)) return mb;
  if (mb && Array.isArray(mb.steps)) return mb.steps;
  return [];
}

function getMenuSelectedSet(stepId) {
  if (!ui.menuSelection[stepId] || !(ui.menuSelection[stepId] instanceof Set)) {
    ui.menuSelection[stepId] = new Set();
  }
  return ui.menuSelection[stepId];
}

function updateMenuSummary() {
  let count = ui.menuExtraTags.length;
  for (const s of Object.values(ui.menuSelection)) {
    if (s instanceof Set) count += s.size;
  }
  if ($("menuSelectedSummary")) {
    $("menuSelectedSummary").textContent = `已自由勾选 ${count} 项积木（任意格子不选即跳过，支持多选混搭）`;
  }
}

function renderMenuBuilder() {
  const body = $("menuBuilderBody");
  body.innerHTML = "";
  const steps = getMenuSteps();
  const stepCatMap = {
    archetype: "外形",
    outfit: "服装",
    expression: "动作",
    pose: "动作",
    scene: "场景",
    style: "",
  };
  for (const grp of steps) {
    const items = grp.items || grp.options || [];
    const selSet = getMenuSelectedSet(grp.id);
    const sec = document.createElement("div");
    sec.style.marginBottom = "14px";
    sec.style.paddingBottom = "10px";
    sec.style.borderBottom = "1px solid rgba(38,49,80,0.55)";
    sec.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
        <span style="font-size:13px;font-weight:700;">${escHtml(grp.title)} <span class="sub">(${selSet.size ? `已选 ${selSet.size} 项` : "未选=跳过"})</span></span>
        ${stepCatMap[grp.id] ? `<input type="text" data-msearch="${escHtml(grp.id)}" value="${escHtml(ui.menuSearchQuery[grp.id] || "")}" placeholder="🔍 搜更多开源双语词(含18+)..." style="width:220px;padding:4px 8px;font-size:11.5px;" />` : ""}
      </div>
    `;
    const row = document.createElement("div");
    row.className = "chip-row";
    for (const opt of items) {
      const sel = selSet.has(opt.id);
      const b = document.createElement("button");
      b.className = sel ? "active-pill" : "cat-btn";
      b.textContent = opt.zh || opt.label || opt.id;
      b.onclick = () => {
        if (selSet.has(opt.id)) selSet.delete(opt.id);
        else selSet.add(opt.id);
        renderMenuBuilder();
      };
      row.appendChild(b);
    }
    sec.appendChild(row);

    const searchResRow = document.createElement("div");
    searchResRow.className = "chip-row";
    searchResRow.style.marginTop = "6px";
    sec.appendChild(searchResRow);

    const sInput = sec.querySelector(`[data-msearch="${grp.id}"]`);
    if (sInput) {
      const runStepSearch = async () => {
        const q = sInput.value.trim();
        ui.menuSearchQuery[grp.id] = q;
        if (!q) { searchResRow.innerHTML = ""; return; }
        try {
          const r = await api(`/ai_studio/tags/search?q=${encodeURIComponent(q)}&nsfw=1&zh_only=1&limit=16`);
          searchResRow.innerHTML = "";
          for (const t of r.items || []) {
            const on = ui.menuExtraTags.some(x => x.en.toLowerCase() === t.en.toLowerCase());
            const b = document.createElement("button");
            b.className = on ? "nsfw-active" : "cat-btn";
            b.innerHTML = `+ <strong>${escHtml(t.zh)}</strong> <span style="color:var(--muted);font-size:10.5px;">${escHtml(t.en)}</span>`;
            b.onclick = () => {
              const i = ui.menuExtraTags.findIndex(x => x.en.toLowerCase() === t.en.toLowerCase());
              if (i >= 0) ui.menuExtraTags.splice(i, 1);
              else ui.menuExtraTags.push({ en: t.en, zh: t.zh || "", cat: t.cat || "general" });
              runStepSearch();
              updateMenuSummary();
            };
            searchResRow.appendChild(b);
          }
        } catch (_) {}
      };
      sInput.oninput = () => { clearTimeout(sInput._t); sInput._t = setTimeout(runStepSearch, 160); };
      if (ui.menuSearchQuery[grp.id]) runStepSearch();
    }
    body.appendChild(sec);
  }

  if (ui.menuExtraTags.length) {
    const ex = document.createElement("div");
    ex.innerHTML = `<div class="sub" style="margin-bottom:5px;"><strong>已自由搜索追加的开源词条 (${ui.menuExtraTags.length})：</strong></div>`;
    const row = document.createElement("div");
    row.className = "chip-row";
    ui.menuExtraTags.forEach((t, idx) => {
      const b = document.createElement("button");
      b.className = "nsfw-active";
      b.textContent = `${t.zh || t.en} ×`;
      b.onclick = () => { ui.menuExtraTags.splice(idx, 1); renderMenuBuilder(); };
      row.appendChild(b);
    });
    ex.appendChild(row);
    body.appendChild(ex);
  }
  updateMenuSummary();
}

function applyMenuBuilderSelection() {
  const steps = getMenuSteps();
  const appendMode = Boolean($("menuAppendModeCheck")?.checked);
  const beforeSnap = snapshotRecipe(state);
  let targetStyle = null;
  let targetArtist = null;
  let nextRating = null;
  let nextClothing = null;
  const newMenuCaps = [];

  for (const grp of steps) {
    const items = grp.items || grp.options || [];
    const selSet = getMenuSelectedSet(grp.id);
    for (const chosenId of selSet) {
      const opt = items.find(o => o.id === chosenId);
      if (!opt) continue;
      if (opt.style_id) targetStyle = (state.catalog.style_cards || []).find(s => s.id === opt.style_id) || targetStyle;
      if (opt.artist_mix_id) targetArtist = (state.catalog.artist_mixes || []).find(a => a.id === opt.artist_mix_id) || targetArtist;
      if (opt.rating) nextRating = opt.rating;
      if (opt.clothing_state) nextClothing = opt.clothing_state;
      else if (opt.anti_clothing) nextClothing = "nude";
      else if (grp.id === "outfit" && nextClothing === null) nextClothing = "keep";
      const cat = opt.cat || "general";
      for (const tag of opt.tags || []) {
        const en = typeof tag === "string" ? tag : (tag.en || "");
        const zh = typeof tag === "string" ? "" : (tag.zh || "");
        if (en) {
          newMenuCaps.push({
            en, zh, weight: 1.0,
            category: (typeof tag === "object" && tag.category) ? tag.category : cat,
            enabled: true, source: "menu", group: grp.id, locked: false,
          });
        }
      }
    }
  }
  for (const t of ui.menuExtraTags) {
    newMenuCaps.push({
      en: t.en, zh: t.zh || "", weight: 1.0, category: t.cat || "general",
      enabled: true, source: "menu", group: "extra", locked: false,
    });
  }

  if (!newMenuCaps.length && !targetStyle && !targetArtist && !nextClothing) {
    toast("你还没有勾选任何积木，先点几个想组合的词条吧！");
    return;
  }

  const savedUndo = [...state.undoStack];
  if (targetStyle) applyStyleCardSafe(state, targetStyle, { applyRecommendedLoras: $("styleSyncLoraCheck")?.checked !== false });
  if (targetArtist) applyArtistMixSafe(state, targetArtist);
  state.undoStack = savedUndo;
  state.undoStack.push(beforeSnap);
  if (state.undoStack.length > 10) state.undoStack.shift();
  state.redoStack.length = 0;

  const kept = appendMode
    ? [...state.posCapsules]
    : state.posCapsules.filter(c => c.locked || !["menu", "showcase", "random"].includes(c.source));
  const seen = new Set(kept.map(c => c.en.trim().toLowerCase()));
  for (const cap of newMenuCaps) {
    const k = cap.en.trim().toLowerCase();
    if (!seen.has(k)) { kept.push(cap); seen.add(k); }
  }
  state.posCapsules = kept;
  if (nextClothing !== null) state.clothingState = nextClothing;
  if (nextRating) state.rating = nextRating;

  renderAll(); scheduleCompile(); closeModal("menuModal");
  toast(`✅ 已自由装填 ${newMenuCaps.length} 个积木词条！（随时可点顶栏撤销）`);
}

/* ---------- 38K Bilingual Tag Search ---------- */
async function fetchAndRenderTags() {
  const q = $("tagSearch")?.value.trim() || "";
  const incNsfw = $("showNsfwCheck")?.checked ? "1" : "0";
  const onlyNsfw = $("onlyNsfwCheck")?.checked ? "1" : "0";
  const onlyZh = $("onlyZhCheck")?.checked ? "1" : "0";
  const grid = $("tagResultGrid");
  try {
    const res = await api(`/ai_studio/tags/search?q=${encodeURIComponent(q)}&cat=${encodeURIComponent(ui.activeTagCat)}&nsfw=${incNsfw}&nsfw_only=${onlyNsfw}&zh_only=${onlyZh}&limit=70`);
    grid.innerHTML = "";
    for (const t of res.items || []) {
      const b = document.createElement("button");
      b.className = "cat-btn";
      b.innerHTML = `${t.zh ? `<strong>${escHtml(t.zh)}</strong> ` : ""}<span style="color:var(--muted);">${escHtml(t.en)}</span>`;
      b.onclick = () => {
        pushUndo(state);
        if (!state.posCapsules.some(c => c.en.toLowerCase() === t.en.toLowerCase())) {
          state.posCapsules.push({ en: t.en, zh: t.zh || "", weight: 1.0, category: t.cat || "general", enabled: true, source: "user", group: "", locked: false });
        }
        renderCapsules(); syncUndoButtons(); scheduleCompile();
        toast(`已添加：${t.zh || t.en}`);
      };
      grid.appendChild(b);
    }
  } catch (_) {}
}

function renderTagCategories() {
  const row = $("tagCatRow");
  row.innerHTML = "";
  const allBtn = document.createElement("button");
  allBtn.className = "cat-btn" + (ui.activeTagCat === "" ? " active" : "");
  allBtn.textContent = "全部";
  allBtn.onclick = () => { ui.activeTagCat = ""; renderTagCategories(); fetchAndRenderTags(); };
  row.appendChild(allBtn);
  for (const c of ui.categories.slice(0, 12)) {
    const b = document.createElement("button");
    b.className = "cat-btn" + (ui.activeTagCat === c.id ? " active" : "");
    b.textContent = `${c.label} (${c.count})`;
    b.onclick = () => { ui.activeTagCat = c.id; renderTagCategories(); fetchAndRenderTags(); };
    row.appendChild(b);
  }
}

/* ---------- Quick Autocomplete ---------- */
async function updateQuickAC() {
  const q = $("quickAddPos").value.trim();
  const menu = $("acMenuPos");
  if (!q) { menu.style.display = "none"; ui.acItems = []; return; }
  try {
    const res = await api(`/ai_studio/tags/search?q=${encodeURIComponent(q)}&nsfw=1&limit=10`);
    ui.acItems = res.items || [];
    ui.acHi = 0;
    if (!ui.acItems.length) { menu.style.display = "none"; return; }
    menu.innerHTML = "";
    ui.acItems.forEach((t, i) => {
      const div = document.createElement("div");
      div.className = "ac-item" + (i === 0 ? " hi" : "");
      div.innerHTML = `<span><strong>${escHtml(t.zh || t.en)}</strong> <span class="sub">${t.zh ? escHtml(t.en) : ""}</span></span><span class="sub">${escHtml(t.cat || "")}</span>`;
      div.onmousedown = (e) => {
        e.preventDefault();
        pushUndo(state);
        state.posCapsules.push({ en: t.en, zh: t.zh || "", weight: 1.0, category: t.cat || "general", enabled: true, source: "user", group: "", locked: false });
        $("quickAddPos").value = "";
        menu.style.display = "none";
        renderCapsules(); syncUndoButtons(); scheduleCompile();
      };
      menu.appendChild(div);
    });
    menu.style.display = "block";
  } catch (_) {}
}

/* ---------- File Upload Helpers (Ref & Init) ---------- */
async function uploadRefFiles(files) {
  const maxRefs = getModelCaps(state).max_refs || 10;
  for (const f of files) {
    if (!f.type?.startsWith("image/")) continue;
    if (state.references.length >= maxRefs) { toast(`最多支持 ${maxRefs} 张参考图`); break; }
    try {
      const b64 = await readFileAsDataUrl(f);
      const res = await api("/ai_studio/upload_ref", {
        method: "POST",
        body: JSON.stringify({ image_b64: b64, filename: f.name || "ref.png" }),
      });
      previewUrlCache.set(res.filename, res.preview_url || b64);
      pushUndo(state);
      state.references.push({ filename: res.filename, width: res.width || 0, height: res.height || 0 });
    } catch (err) {
      toast("上传参考图失败：" + err.message);
    }
  }
  renderReferences(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile();
}

async function uploadInitFile(file) {
  if (!file?.type?.startsWith("image/")) return;
  try {
    const b64 = await readFileAsDataUrl(file);
    const res = await api("/ai_studio/upload_ref", {
      method: "POST",
      body: JSON.stringify({ image_b64: b64, filename: file.name || "init.png" }),
    });
    previewUrlCache.set(res.filename, res.preview_url || b64);
    pushUndo(state);
    state.initImage = { filename: res.filename, width: res.width || 1024, height: res.height || 1024 };
    state.maskImage = null;
    renderInitImageCard(); syncUndoButtons(); scheduleCompile();
    toast("已载入底图，可以开始像素二采或涂抹局部蒙版！");
  } catch (err) {
    toast("上传底图失败：" + err.message);
  }
}

/* ---------- Modal: Steal Image Prompt & WD14 ---------- */
async function handleStealFile(file) {
  if (!file?.type?.startsWith("image/")) return;
  ui.stealB64 = await readFileAsDataUrl(file);
  $("stealResultArea").style.display = "block";
  $("stealStatusBanner").textContent = "正在解析原图元数据...";
  $("applyStealMetaBtn").style.display = "none";
  $("applyWd14SelectedBtn").style.display = "none";
  $("wd14GenChips").innerHTML = "";
  try {
    const res = await api("/ai_studio/inspect_image", {
      method: "POST",
      body: JSON.stringify({ image_b64: ui.stealB64 }),
    });
    ui.stealMeta = res;
    if (res.metadata?.found) {
      $("stealStatusBanner").textContent = `🎉 拆出原图 ${res.metadata.format} 提示词！共 ${res.positive_capsules.length} 个正向标签。`;
      $("applyStealMetaBtn").style.display = "inline-flex";
    } else {
      $("stealStatusBanner").textContent = "该图不含原图元数据（可能经过微信/网页压缩），请点下方「启动 WD14 v3 智能反推」秒识构图与服装！";
    }
  } catch (err) {
    $("stealStatusBanner").textContent = "解析失败：" + err.message;
  }
}

/* ---------- Modal: Native HTML5 Mask Painter ---------- */
const maskState = { img: null, strokes: [], curStroke: null, drawing: false };

function redrawMaskCanvas() {
  const cv = $("maskCanvas");
  if (!cv || !maskState.img) return;
  const ctx = cv.getContext("2d");
  ctx.clearRect(0, 0, cv.width, cv.height);
  ctx.drawImage(maskState.img, 0, 0, cv.width, cv.height);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const st of [...maskState.strokes, ...(maskState.curStroke ? [maskState.curStroke] : [])]) {
    if (!st.pts.length) continue;
    ctx.strokeStyle = "rgba(244, 63, 94, 0.58)";
    ctx.lineWidth = st.size;
    ctx.beginPath();
    ctx.moveTo(st.pts[0][0], st.pts[0][1]);
    for (let i = 1; i < st.pts.length; i++) ctx.lineTo(st.pts[i][0], st.pts[i][1]);
    ctx.stroke();
  }
}

function openMaskPainter() {
  if (!state.initImage?.filename) { toast("请先选择底图"); return; }
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.onload = () => {
    maskState.img = img;
    maskState.strokes = [];
    maskState.curStroke = null;
    const cv = $("maskCanvas");
    const scale = Math.min(1, 760 / Math.max(img.width, img.height));
    cv.width = Math.round(img.width * scale);
    cv.height = Math.round(img.height * scale);
    redrawMaskCanvas();
    openModal("maskModal");
  };
  img.src = refPreviewUrl(state.initImage.filename);
}

/* ---------- Modal: Favorites ---------- */
function renderFavorites() {
  const box = $("favList");
  const favs = JSON.parse(localStorage.getItem("ai_studio_favs_v4") || "[]");
  box.innerHTML = "";
  if (!favs.length) {
    box.innerHTML = `<div class="sub">暂无收藏配方。调出满意的风格与 LoRA 组合后，点右上角「+ 收藏当前配方」永久保存。</div>`;
    return;
  }
  favs.forEach((f, idx) => {
    const row = document.createElement("div");
    row.className = "toggle-row";
    row.innerHTML = `
      <div><strong>${escHtml(f.name)}</strong><span>${escHtml(f.recipe.activeModel)} · ${escHtml(f.recipe.activePreset)} · ${f.recipe.posCapsules.length} 胶囊</span></div>
      <div style="display:flex;gap:6px;">
        <button class="primary" data-act="load">载入</button>
        <button class="ghost" data-act="del" style="color:#fda4af;">删除</button>
      </div>
    `;
    row.querySelector('[data-act="load"]').onclick = () => {
      pushUndo(state);
      Object.assign(state, JSON.parse(JSON.stringify(f.recipe)));
      renderAll(); scheduleCompile(); closeModal("favModal");
      toast(`已载入收藏配方：${f.name}`);
    };
    row.querySelector('[data-act="del"]').onclick = () => {
      favs.splice(idx, 1);
      localStorage.setItem("ai_studio_favs_v4", JSON.stringify(favs));
      renderFavorites();
    };
    box.appendChild(row);
  });
}

/* ---------- Wire All Events ---------- */
function bindEvents() {
  $("modeBeginnerBtn").onclick = () => setExpertMode(false);
  $("modeExpertBtn").onclick = () => setExpertMode(true);

  $("undoBtn").onclick = () => {
    if (undoRecipe(state)) { renderAll(); scheduleCompile(); toast("已撤销上一步修改"); }
  };
  $("redoBtn").onclick = () => {
    if (redoRecipe(state)) { renderAll(); scheduleCompile(); toast("已重做"); }
  };

  // Close modal buttons
  document.querySelectorAll("[data-close]").forEach(btn => {
    btn.onclick = () => closeModal(btn.getAttribute("data-close"));
  });
  document.querySelectorAll(".modal-mask").forEach(m => {
    m.onclick = (e) => { if (e.target === m) m.classList.remove("open"); };
  });
  $("lightboxClose").onclick = () => $("lightbox").classList.remove("open");
  $("lightbox").onclick = (e) => { if (e.target === $("lightbox")) $("lightbox").classList.remove("open"); };

  // Step 2 sub-tabs
  $("step2Tabs").querySelectorAll("button[data-pane]").forEach(btn => {
    btn.onclick = () => {
      const target = btn.getAttribute("data-pane");
      ui.activeStep2Pane = target;
      $("step2Tabs").querySelectorAll("button[data-pane]").forEach(b => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".subtab-pane").forEach(p => p.classList.toggle("active", p.id === target));
    };
  });

  // 4 Starters + Favorites
  $("openShowcaseModalBtn").onclick = () => { renderShowcaseModal(); openModal("showcaseModal"); };
  $("openMenuModalBtn").onclick = () => { renderMenuBuilder(); openModal("menuModal"); };
  $("openStealModalBtn").onclick = () => openModal("imgStealModal");
  $("openCharModalBtn").onclick = () => { openModal("charModal"); fetchAndRenderChars(); };
  $("openFavModalBtn").onclick = () => { renderFavorites(); openModal("favModal"); };

  $("showcaseGroupRow").querySelectorAll("button[data-sgroup]").forEach(b => {
    b.onclick = () => {
      ui.activeShowcaseGroup = b.getAttribute("data-sgroup");
      $("showcaseGroupRow").querySelectorAll("button[data-sgroup]").forEach(x => x.classList.toggle("active", x === b));
      renderShowcaseModal();
    };
  });
  $("charSearch").oninput = () => { clearTimeout(ui.charTimer); ui.charTimer = setTimeout(fetchAndRenderChars, 150); };
  $("applyMenuBuilderBtn").onclick = applyMenuBuilderSelection;
  $("menuClearSelBtn")?.addEventListener("click", () => {
    ui.menuSelection = {};
    ui.menuExtraTags = [];
    ui.menuSearchQuery = {};
    renderMenuBuilder();
  });

  // LoRA sub-view switcher (Curated Guide vs Live Online Store) + filters + custom URL install
  function switchLoraSubView(mode) {
    ui.loraSubView = mode;
    $("loraTabLocalBtn")?.classList.toggle("active", mode === "local");
    $("loraTabOnlineBtn")?.classList.toggle("active", mode === "online");
    if ($("loraLocalPane")) $("loraLocalPane").style.display = mode === "local" ? "block" : "none";
    if ($("loraOnlinePane")) $("loraOnlinePane").style.display = mode === "online" ? "block" : "none";
    if (mode === "online" && (ui.onlineLoraModel !== state.activeModel || !ui.onlineLoraResults.length)) {
      fetchAndRenderOnlineLoras();
    }
  }
  $("loraTabLocalBtn")?.addEventListener("click", () => switchLoraSubView("local"));
  $("loraTabOnlineBtn")?.addEventListener("click", () => switchLoraSubView("online"));

  $("toggleNsfwPreviewBtn")?.addEventListener("click", () => {
    ui.revealNsfwPreviews = !ui.revealNsfwPreviews;
    $("toggleNsfwPreviewBtn").textContent = ui.revealNsfwPreviews ? "👁️ 18+预览已全显" : "🙈 18+预览已模糊";
    renderLoraGallery();
    renderOnlineLoraCards();
  });

  $("loraLocalSearch")?.addEventListener("input", () => {
    ui.loraLocalQuery = $("loraLocalSearch").value || "";
    renderLoraGallery();
  });

  $("onlineLoraSearchBtn")?.addEventListener("click", () => fetchAndRenderOnlineLoras());
  $("onlineLoraQuery")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); fetchAndRenderOnlineLoras(); }
  });
  $("onlineLoraSource")?.addEventListener("change", () => fetchAndRenderOnlineLoras());
  $("onlineLoraSort")?.addEventListener("change", () => fetchAndRenderOnlineLoras());
  $("onlineLoraNsfwOnly")?.addEventListener("change", () => fetchAndRenderOnlineLoras());
  $("onlineLoraQuickRow")?.querySelectorAll("button[data-oq]").forEach(btn => {
    btn.onclick = () => {
      if ($("onlineLoraQuery")) $("onlineLoraQuery").value = btn.getAttribute("data-oq") || "";
      fetchAndRenderOnlineLoras();
    };
  });

  $("loraFilterRow")?.querySelectorAll("button[data-lfilter]").forEach(btn => {
    btn.onclick = () => {
      ui.activeLoraFilter = btn.getAttribute("data-lfilter") || "all";
      $("loraFilterRow").querySelectorAll("button[data-lfilter]").forEach(b => b.classList.toggle("active", b === btn));
      renderLoraGallery();
    };
  });
  $("toggleCustomLoraFormBtn")?.addEventListener("click", () => {
    const f = $("customLoraForm");
    if (f) f.style.display = f.style.display === "none" ? "block" : "none";
  });
  $("installCustomLoraBtn")?.addEventListener("click", async () => {
    const url = $("customLoraUrl")?.value.trim() || "";
    const zhName = $("customLoraZhName")?.value.trim() || "";
    const desc = $("customLoraDesc")?.value.trim() || "";
    const triggersRaw = $("customLoraTriggers")?.value.trim() || "";
    const triggerWords = triggersRaw ? triggersRaw.split(/[,，]/).map(s => s.trim()).filter(Boolean) : [];
    if (!url) { toast("请先粘贴 .safetensors 直链"); return; }
    const btn = $("installCustomLoraBtn");
    btn.disabled = true; btn.textContent = "安装中...";
    try {
      const archDir = (LORA_ARCH_PREFIX[state.activeModel] || "anima/").replace(/\/$/, "");
      const guessName = url.split("?")[0].split("/").pop() || "custom_lora.safetensors";
      const newCard = {
        id: "user_" + Date.now(),
        file: `${archDir}/${guessName}`,
        arch: state.activeModel,
        zh_name: zhName || guessName.replace(/\.safetensors$/i, ""),
        role: "custom",
        role_zh: "自定义 LoRA",
        badge: "已入库 5TB",
        summary: desc || "用户粘贴直链云端安装的个人 LoRA",
        effect_pos: "0.45 ~ 0.95 微调生效强度",
        effect_neg: "",
        bidirectional: false,
        min: 0.0, max: 1.2, step: 0.05, default: 0.75,
        recommended_range: "0.50 ~ 0.90",
        best_for: "个人定制风格 / 角色 / 专精概念",
        conflicts: [],
        trigger_words: triggerWords,
        preview: "", preview_type: "none", preview_note: "出图后可一键设为封面",
      };
      const res = await api("/ai_studio/install_lora", {
        method: "POST",
        body: JSON.stringify({
          download_url: url,
          arch_dir: archDir,
          civitai_token: $("civitaiApiKeyInput")?.value.trim() || "",
          card_meta: newCard,
        }),
      });
      newCard.file = res.file;
      if (Array.isArray(res.loras)) state.loras = res.loras;
      state.catalog.lora_cards = [newCard, ...(state.catalog.lora_cards || [])];
      toggleLoraCard(state, newCard, newCard.default);
      $("customLoraUrl").value = ""; $("customLoraZhName").value = ""; $("customLoraDesc").value = "";
      if ($("customLoraTriggers")) $("customLoraTriggers").value = "";
      $("customLoraForm").style.display = "none";
      renderLoraGallery(); syncUndoButtons(); scheduleCompile();
      toast(`✅ 已安装并永久保存自定义 LoRA「${newCard.zh_name}」！`);
    } catch (err) {
      toast("安装失败：" + err.message);
    } finally {
      btn.disabled = false; btn.textContent = "☁️ 立即云端安装";
    }
  });

  // Open-source 4,109 Bilingual 18+ Tag Picker events
  $("nsfwLibCatRow")?.querySelectorAll("button[data-ncat]").forEach(btn => {
    btn.onclick = () => {
      ui.activeNsfwLibCat = btn.getAttribute("data-ncat") || "外形";
      ui.nsfwLibLimit = 48;
      $("nsfwLibCatRow").querySelectorAll("button[data-ncat]").forEach(b => b.classList.toggle("active", b === btn));
      fetchAndRenderNsfwLib();
    };
  });
  $("nsfwLibSearch")?.addEventListener("input", () => {
    clearTimeout(ui.nsfwLibTimer);
    ui.nsfwLibLimit = 48;
    ui.nsfwLibTimer = setTimeout(fetchAndRenderNsfwLib, 150);
  });
  $("nsfwLibMoreBtn")?.addEventListener("click", () => {
    ui.nsfwLibLimit = Math.min(150, ui.nsfwLibLimit + 48);
    fetchAndRenderNsfwLib();
  });

  // Controlled Random Master Scene (locks character + clothing by default)
  $("randomMasterBtn").onclick = () => {
    const res = rollControlledRandom(state, {
      lockCharacter: true,
      lockClothing: true,
      lockStyle: false,
      applyRecommendedLoras: $("styleSyncLoraCheck")?.checked !== false,
    });
    showWarnings(res.warnings);
    if (res.changed) {
      renderAll(); scheduleCompile();
      toast("🎲 已锁定你的角色和穿着，随机换了一套全新电影镜头+光影+画风！（不满意点顶栏撤销）");
    }
  };

  // Freeform text & expert controls (record undo checkpoints on committed changes)
  $("posFree").onfocus = () => { $("posFree").dataset.prev = state.posFree || ""; };
  $("posFree").oninput = () => { state.posFree = $("posFree").value; scheduleCompile(); };
  $("posFree").onchange = () => {
    const prev = $("posFree").dataset.prev ?? "";
    if (prev !== $("posFree").value) {
      const cur = $("posFree").value;
      state.posFree = prev;
      pushUndo(state);
      state.posFree = cur;
      syncUndoButtons();
    }
  };
  $("negFree").onfocus = () => { $("negFree").dataset.prev = state.negFree || ""; };
  $("negFree").oninput = () => { state.negFree = $("negFree").value; scheduleCompile(); };
  $("negFree").onchange = () => {
    const prev = $("negFree").dataset.prev ?? "";
    if (prev !== $("negFree").value) {
      const cur = $("negFree").value;
      state.negFree = prev;
      pushUndo(state);
      state.negFree = cur;
      syncUndoButtons();
    }
  };
  $("widthInput").onchange = () => { pushUndo(state); state.width = parseInt($("widthInput").value || "1024", 10); renderAspects(); syncUndoButtons(); scheduleCompile(); };
  $("heightInput").onchange = () => { pushUndo(state); state.height = parseInt($("heightInput").value || "1024", 10); renderAspects(); syncUndoButtons(); scheduleCompile(); };
  $("batchInput").onchange = () => { pushUndo(state); state.batchSize = parseInt($("batchInput").value || "1", 10); syncUndoButtons(); scheduleCompile(); };
  $("seedInput").onchange = () => { pushUndo(state); state.seed = parseInt($("seedInput").value || "-1", 10); syncUndoButtons(); scheduleCompile(); };
  $("stepsInput").onchange = () => { pushUndo(state); state.steps = parseInt($("stepsInput").value || "28", 10); syncUndoButtons(); scheduleCompile(); };
  $("cfgInput").onchange = () => { pushUndo(state); state.cfg = parseFloat($("cfgInput").value || "6.0"); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile(); };
  $("hiresToggle").onchange = () => {
    pushUndo(state);
    state.hiresFix = $("hiresToggle").checked;
    $("hiresOptsRow").style.display = state.hiresFix ? "grid" : "none";
    syncUndoButtons();
    scheduleCompile();
  };
  $("hiresScale").oninput = () => {
    $("hiresScaleVal").textContent = `${parseFloat($("hiresScale").value).toFixed(2)}×`;
  };
  $("hiresScale").onchange = () => {
    pushUndo(state);
    state.hiresScale = parseFloat($("hiresScale").value);
    $("hiresScaleVal").textContent = `${state.hiresScale.toFixed(2)}×`;
    syncUndoButtons();
    scheduleCompile();
  };
  $("hiresDenoise").oninput = () => {
    $("hiresDenoiseVal").textContent = parseFloat($("hiresDenoise").value).toFixed(2);
  };
  $("hiresDenoise").onchange = () => {
    pushUndo(state);
    state.hiresDenoise = parseFloat($("hiresDenoise").value);
    $("hiresDenoiseVal").textContent = state.hiresDenoise.toFixed(2);
    syncUndoButtons();
    scheduleCompile();
  };
  $("antiClothingCheck").onchange = () => {
    applyClothingState(state, $("antiClothingCheck").checked ? "nude" : "keep");
    renderRatingsAndClothing(); syncUndoButtons(); scheduleCompile();
  };

  // Clear buttons
  $("clearPosBtn").onclick = () => { pushUndo(state); state.posCapsules = []; renderAll(); scheduleCompile(); };
  $("clearDirectorBtn").onclick = () => {
    pushUndo(state);
    state.posCapsules = state.posCapsules.filter(c => c.source !== "director");
    renderCapsules(); renderDirectorBlocks(); syncUndoButtons(); scheduleCompile();
  };
  $("clearArtistMixBtn").onclick = () => {
    pushUndo(state);
    state.selectedArtistMixId = "";
    state.posCapsules = state.posCapsules.filter(c => c.source !== "artist");
    renderCapsules(); renderArtistMixes(); syncUndoButtons(); scheduleCompile();
  };
  $("clearLorasBtn").onclick = () => {
    pushUndo(state);
    state.loraSlots = state.loraSlots.map(s => s.locked ? s : { name: "", strength: 0.5, locked: false });
    renderLoraGallery(); syncUndoButtons(); scheduleCompile();
  };

  // Quick add autocomplete
  $("quickAddPos").oninput = () => { clearTimeout(ui.acTimer); ui.acTimer = setTimeout(updateQuickAC, 130); };
  $("quickAddPos").onkeydown = (e) => {
    const menu = $("acMenuPos");
    if (e.key === "ArrowDown" && ui.acItems.length) {
      e.preventDefault(); ui.acHi = (ui.acHi + 1) % ui.acItems.length;
      [...menu.children].forEach((c, i) => c.classList.toggle("hi", i === ui.acHi));
    } else if (e.key === "ArrowUp" && ui.acItems.length) {
      e.preventDefault(); ui.acHi = (ui.acHi - 1 + ui.acItems.length) % ui.acItems.length;
      [...menu.children].forEach((c, i) => c.classList.toggle("hi", i === ui.acHi));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const raw = $("quickAddPos").value.trim();
      if (!raw) return;
      pushUndo(state);
      const pick = ui.acItems.length && menu.style.display !== "none" ? (ui.acItems[ui.acHi] || ui.acItems[0]) : { en: raw, zh: "", cat: "general" };
      state.posCapsules.push({ en: pick.en, zh: pick.zh || "", weight: 1.0, category: pick.cat || "general", enabled: true, source: "user", group: "", locked: false });
      $("quickAddPos").value = "";
      menu.style.display = "none";
      renderCapsules(); syncUndoButtons(); scheduleCompile();
    }
  };
  $("quickAddPos").onblur = () => setTimeout(() => { $("acMenuPos").style.display = "none"; }, 180);

  // 38K tag search filters
  $("tagSearch").oninput = () => { clearTimeout(ui.tagTimer); ui.tagTimer = setTimeout(fetchAndRenderTags, 150); };
  $("showNsfwCheck").onchange = fetchAndRenderTags;
  $("onlyNsfwCheck").onchange = () => { if ($("onlyNsfwCheck").checked) $("showNsfwCheck").checked = true; fetchAndRenderTags(); };
  $("onlyZhCheck").onchange = fetchAndRenderTags;

  // Paste prompt modal
  $("pasteSplitBtn").onclick = () => openModal("pasteModal");
  $("pasteModalConfirmBtn").onclick = async () => {
    const txt = $("pasteModalTextarea").value.trim();
    if (!txt) return;
    try {
      const res = await api("/ai_studio/parse_prompt", { method: "POST", body: JSON.stringify({ text: txt }) });
      pushUndo(state);
      const replace = $("pasteReplaceCheck").checked;
      const pCaps = (res.positive_capsules || []).map(c => ({ ...c, source: "user", group: "", locked: false }));
      const nCaps = (res.negative_capsules || []).map(c => ({ ...c, source: "user", group: "", locked: false }));
      state.posCapsules = replace ? pCaps : [...state.posCapsules, ...pCaps];
      if (nCaps.length) state.negCapsules = replace ? nCaps : [...state.negCapsules, ...nCaps];
      renderAll(); scheduleCompile(); closeModal("pasteModal");
      toast(`已拆分装填 ${pCaps.length} 个正向胶囊`);
    } catch (err) {
      toast("解析失败：" + err.message);
    }
  };

  // Multi-ref uploads & Qwen templates
  $("uploadRefBtn").onclick = () => $("refFileInput").click();
  $("refDropzone").onclick = () => $("refFileInput").click();
  $("refDropzone").ondragover = (e) => { e.preventDefault(); $("refDropzone").classList.add("over"); };
  $("refDropzone").ondragleave = () => $("refDropzone").classList.remove("over");
  $("refDropzone").ondrop = (e) => { e.preventDefault(); $("refDropzone").classList.remove("over"); uploadRefFiles([...e.dataTransfer.files]); };
  $("refFileInput").onchange = (e) => { uploadRefFiles([...e.target.files]); e.target.value = ""; };
  $("clearRefsBtn").onclick = () => { pushUndo(state); state.references = []; renderReferences(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile(); };
  $("tplBreakDimBtn").onclick = () => {
    pushUndo(state);
    state.posFree = "破次元壁融合实拍：保留图1二次元动漫角色的清晰线条、五官与原画色彩（不要真人化或手办化），让她自然融入图2的真实摄影场景中，桌面与地面有真实接触阴影和环境光反光。";
    syncInputsFromState(); syncUndoButtons(); scheduleCompile(); toast("已填入破次元壁指令，请上传图1角色与图2实拍背景");
  };
  $("tplEditImgBtn").onclick = () => {
    pushUndo(state);
    state.posFree = "基于图1进行精细改图：完整保留人物五官、发色与瞳色，将背景切换为夕阳金光洒满的海边电车站，微风吹动发丝。";
    syncInputsFromState(); syncUndoButtons(); scheduleCompile(); toast("已填入指令改图模板");
  };
  $("tplMultiFuseBtn").onclick = () => {
    pushUndo(state);
    state.posFree = "让图1中的角色换上图2中的优雅服装，站在温暖电影光影的室内窗边自然微笑。";
    syncInputsFromState(); syncUndoButtons(); scheduleCompile(); toast("已填入多图融合模板");
  };

  // MiniMax H3 Video controls
  $("h3ModeRow").querySelectorAll("button[data-h3mode]").forEach(btn => {
    btn.onclick = () => {
      pushUndo(state);
      state.video = { ...(state.video || {}), mode: btn.getAttribute("data-h3mode") || "t2v" };
      syncInputsFromState(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile();
    };
  });
  $("h3DurRange").oninput = () => { updateH3DurBadge(); };
  $("h3DurRange").onchange = () => {
    pushUndo(state);
    state.video = { ...(state.video || {}), duration_s: parseFloat($("h3DurRange").value) };
    updateH3DurBadge(); syncUndoButtons(); scheduleCompile();
  };
  $("h3AudioToggle").onchange = () => { pushUndo(state); state.video = { ...(state.video || {}), enable_audio: $("h3AudioToggle").checked }; syncUndoButtons(); scheduleCompile(); };
  $("h3CamInput").onfocus = () => { $("h3CamInput").dataset.prev = state.video?.camera_motion || ""; };
  $("h3CamInput").oninput = () => { state.video = { ...(state.video || {}), camera_motion: $("h3CamInput").value.trim() }; scheduleCompile(); };
  $("h3CamInput").onchange = () => {
    const prev = $("h3CamInput").dataset.prev ?? "";
    const cur = $("h3CamInput").value.trim();
    if (prev !== cur) {
      state.video = { ...(state.video || {}), camera_motion: prev };
      pushUndo(state);
      state.video = { ...(state.video || {}), camera_motion: cur };
      syncUndoButtons();
    }
  };
  $("h3AudioPromptInput").onfocus = () => { $("h3AudioPromptInput").dataset.prev = state.video?.audio_prompt || ""; };
  $("h3AudioPromptInput").oninput = () => { state.video = { ...(state.video || {}), audio_prompt: $("h3AudioPromptInput").value.trim() }; scheduleCompile(); };
  $("h3AudioPromptInput").onchange = () => {
    const prev = $("h3AudioPromptInput").dataset.prev ?? "";
    const cur = $("h3AudioPromptInput").value.trim();
    if (prev !== cur) {
      state.video = { ...(state.video || {}), audio_prompt: prev };
      pushUndo(state);
      state.video = { ...(state.video || {}), audio_prompt: cur };
      syncUndoButtons();
    }
  };
  $("h3TplCafe").onclick = () => {
    pushUndo(state);
    state.video = { ...(state.video || {}), mode: "t2v", camera_motion: "缓慢推近镜头，35mm电影浅景深", audio_prompt: "窗外细雨轻打玻璃声与室内温暖爵士钢琴声" };
    state.posFree = "东京雨夜街角一家温暖的咖啡馆落地窗外，细雨滑落水痕，窗内黑发少女轻抿热咖啡并微笑望向霓虹倒影。";
    syncInputsFromState(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile();
  };
  $("h3TplAnimeI2v").onclick = () => {
    pushUndo(state);
    state.video = { ...(state.video || {}), mode: "i2v", camera_motion: "极缓慢柔和推进，构图稳定", audio_prompt: "午后微风轻拂纱帘声与柔和八音盒氛围" };
    state.posFree = "保持首帧二次元插画线条与人物五官完全不变，微风轻轻吹动长发与衣摆，她自然眨眼并露出温柔微笑。";
    syncInputsFromState(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile();
    toast("已切至 I2V 模式，请在上方上传首帧图片");
  };
  $("h3TplRef2v").onclick = () => {
    pushUndo(state);
    state.video = { ...(state.video || {}), mode: "r2v", camera_motion: "平滑侧移跟拍镜头", audio_prompt: "真实脚步声与自然环境立体声" };
    state.posFree = "让 <Picture 1> 中的角色自然走进 <Picture 2> 的场景中，微微转身看向镜头微笑。";
    syncInputsFromState(); applyCapabilityVisibility(); syncUndoButtons(); scheduleCompile();
    toast("已切至 Ref2V 模式，请依次上传 <Picture 1> 与 <Picture 2>");
  };

  // Init image / img2img / mask
  $("uploadInitBtn").onclick = () => $("initFileInput").click();
  $("initEmptyHint").onclick = () => $("initFileInput").click();
  $("initFileInput").onchange = (e) => { if (e.target.files[0]) uploadInitFile(e.target.files[0]); e.target.value = ""; };
  $("clearInitBtn").onclick = () => { pushUndo(state); state.initImage = null; state.maskImage = null; ui.compareMode = false; renderInitImageCard(); renderGallery(); syncUndoButtons(); scheduleCompile(); };
  $("img2imgDenoiseRange").oninput = () => { $("img2imgDenoiseVal").textContent = parseFloat($("img2imgDenoiseRange").value).toFixed(2); };
  $("img2imgDenoiseRange").onchange = () => { pushUndo(state); state.img2imgDenoise = parseFloat($("img2imgDenoiseRange").value); $("img2imgDenoiseVal").textContent = state.img2imgDenoise.toFixed(2); syncUndoButtons(); scheduleCompile(); };
  $("dnPresetBal").onclick = () => { pushUndo(state); state.img2imgDenoise = 0.30; syncInputsFromState(); syncUndoButtons(); scheduleCompile(); toast("已设为 Krea Raw 黄金二采幅度 0.30"); };
  $("dnPresetUpscale").onclick = () => {
    pushUndo(state);
    if (state.initImage?.width && state.initImage?.height) {
      const sc = Math.min(1.4, 1792 / Math.max(state.initImage.width, state.initImage.height));
      state.width = Math.max(512, Math.round((state.initImage.width * sc) / 16) * 16);
      state.height = Math.max(512, Math.round((state.initImage.height * sc) / 16) * 16);
    }
    state.img2imgDenoise = 0.28;
    syncInputsFromState(); renderAspects(); syncUndoButtons(); scheduleCompile();
    toast("已设为 1.4× 单图高清精修 (Denoise 0.28)");
  };
  $("openMaskModalBtn").onclick = openMaskPainter;
  $("clearMaskBtn").onclick = () => { pushUndo(state); state.maskImage = null; renderInitImageCard(); syncUndoButtons(); scheduleCompile(); };

  // Mask canvas painting
  const cv = $("maskCanvas");
  const ptOf = (ev) => {
    const r = cv.getBoundingClientRect();
    const cx = ev.touches ? ev.touches[0].clientX : ev.clientX;
    const cy = ev.touches ? ev.touches[0].clientY : ev.clientY;
    return [((cx - r.left) * cv.width) / r.width, ((cy - r.top) * cv.height) / r.height];
  };
  const startDraw = (ev) => {
    ev.preventDefault();
    maskState.drawing = true;
    maskState.curStroke = { size: parseInt($("maskBrushSize").value || "36", 10), pts: [ptOf(ev)] };
    redrawMaskCanvas();
  };
  const moveDraw = (ev) => {
    if (!maskState.drawing || !maskState.curStroke) return;
    ev.preventDefault();
    maskState.curStroke.pts.push(ptOf(ev));
    redrawMaskCanvas();
  };
  const endDraw = () => {
    if (!maskState.drawing) return;
    maskState.drawing = false;
    if (maskState.curStroke) maskState.strokes.push(maskState.curStroke);
    maskState.curStroke = null;
    redrawMaskCanvas();
  };
  cv.addEventListener("mousedown", startDraw);
  cv.addEventListener("mousemove", moveDraw);
  window.addEventListener("mouseup", endDraw);
  cv.addEventListener("touchstart", startDraw, { passive: false });
  cv.addEventListener("touchmove", moveDraw, { passive: false });
  window.addEventListener("touchend", endDraw);
  $("maskBrushSize").oninput = () => { $("maskBrushVal").textContent = $("maskBrushSize").value; };
  $("maskUndoBtn").onclick = () => { maskState.strokes.pop(); redrawMaskCanvas(); };
  $("maskResetBtn").onclick = () => { maskState.strokes = []; redrawMaskCanvas(); };
  $("maskSaveBtn").onclick = async () => {
    if (!maskState.strokes.length) { toast("请先用画笔涂抹需要重绘的区域"); return; }
    const off = document.createElement("canvas");
    off.width = cv.width; off.height = cv.height;
    const octx = off.getContext("2d");
    octx.fillStyle = "#000000";
    octx.fillRect(0, 0, off.width, off.height);
    octx.lineCap = "round"; octx.lineJoin = "round";
    octx.strokeStyle = "#ffffff";
    for (const st of maskState.strokes) {
      if (!st.pts.length) continue;
      octx.lineWidth = st.size;
      octx.beginPath();
      octx.moveTo(st.pts[0][0], st.pts[0][1]);
      for (let i = 1; i < st.pts.length; i++) octx.lineTo(st.pts[i][0], st.pts[i][1]);
      octx.stroke();
    }
    try {
      const b64 = off.toDataURL("image/png");
      const res = await api("/ai_studio/upload_ref", {
        method: "POST",
        body: JSON.stringify({ image_b64: b64, filename: "inpaint_mask.png" }),
      });
      pushUndo(state);
      state.maskImage = { filename: res.filename, width: off.width, height: off.height };
      renderInitImageCard(); syncUndoButtons(); scheduleCompile(); closeModal("maskModal");
      toast("局部重绘蒙版已保存！");
    } catch (err) {
      toast("保存蒙版失败：" + err.message);
    }
  };

  // Steal prompt & WD14
  $("stealDropzone").onclick = () => $("stealFileInput").click();
  $("stealDropzone").ondragover = (e) => { e.preventDefault(); $("stealDropzone").classList.add("over"); };
  $("stealDropzone").ondragleave = () => $("stealDropzone").classList.remove("over");
  $("stealDropzone").ondrop = (e) => { e.preventDefault(); $("stealDropzone").classList.remove("over"); if (e.dataTransfer.files[0]) handleStealFile(e.dataTransfer.files[0]); };
  $("stealFileInput").onchange = (e) => { if (e.target.files[0]) handleStealFile(e.target.files[0]); e.target.value = ""; };
  $("applyStealMetaBtn").onclick = () => {
    if (!ui.stealMeta) return;
    pushUndo(state);
    state.posCapsules = (ui.stealMeta.positive_capsules || []).map(c => ({ ...c, source: "user", group: "", locked: false }));
    if (ui.stealMeta.negative_capsules?.length) {
      state.negCapsules = ui.stealMeta.negative_capsules.map(c => ({ ...c, source: "user", group: "", locked: false }));
    }
    renderAll(); scheduleCompile(); closeModal("imgStealModal");
    toast("已装填原图提示词！");
  };
  $("runWd14Btn").onclick = async () => {
    if (!ui.stealB64) return;
    $("runWd14Btn").disabled = true; $("runWd14Btn").textContent = "WD14 反推中...";
    try {
      const res = await api("/ai_studio/wd14_tag", { method: "POST", body: JSON.stringify({ image_b64: ui.stealB64 }) });
      ui.wd14Res = res;
      ui.wd14Checked = new Set((res.general_tags || []).map(t => t.en));
      const box = $("wd14GenChips");
      box.innerHTML = "";
      for (const t of res.general_tags || []) {
        const b = document.createElement("button");
        b.className = "active-pill";
        b.textContent = `${t.zh || t.en} (${Math.round((t.score || 0) * 100)}%)`;
        b.onclick = () => {
          if (ui.wd14Checked.has(t.en)) { ui.wd14Checked.delete(t.en); b.className = "cat-btn"; }
          else { ui.wd14Checked.add(t.en); b.className = "active-pill"; }
        };
        box.appendChild(b);
      }
      $("applyWd14SelectedBtn").style.display = "inline-flex";
      $("stealStatusBanner").textContent = `✅ WD14 v3 识别完成（纯 CPU 零显存，已自动卸载）！共识别 ${(res.general_tags || []).length} 个标签。`;
    } catch (err) {
      $("stealStatusBanner").textContent = "反推提示：" + err.message;
    } finally {
      $("runWd14Btn").disabled = false; $("runWd14Btn").textContent = "🤖 启动 WD14 v3 智能反推 (0显存)";
    }
  };
  $("applyWd14SelectedBtn").onclick = () => {
    const tags = (ui.wd14Res?.general_tags || []).filter(t => ui.wd14Checked.has(t.en));
    pushUndo(state);
    for (const t of tags) {
      if (!state.posCapsules.some(c => c.en.toLowerCase() === t.en.toLowerCase())) {
        state.posCapsules.push({ en: t.en, zh: t.zh || "", weight: 1.0, category: t.cat || "general", enabled: true, source: "user", group: "", locked: false });
      }
    }
    renderCapsules(); syncUndoButtons(); scheduleCompile(); closeModal("imgStealModal");
    toast(`已追加 ${tags.length} 个反推标签（未覆盖原稿）`);
  };

  // Privacy & Settings & Cloud Stop
  $("autoArchiveToggle").onchange = async () => {
    state.autoArchiveDrive = $("autoArchiveToggle").checked;
    try { await api("/ai_studio/settings", { method: "POST", body: JSON.stringify({ auto_archive_drive: state.autoArchiveDrive }) }); } catch (_) {}
  };
  $("stripMetaToggle").onchange = () => { state.stripPngMetadata = $("stripMetaToggle").checked; renderGallery(); };
  $("clearCloudBtn").onclick = async () => {
    try {
      const r = await api("/ai_studio/privacy/clear", { method: "POST", body: "{}" });
      state.gallery = [];
      state.references = [];
      state.initImage = null;
      state.maskImage = null;
      state.undoStack.length = 0;
      state.redoStack.length = 0;
      previewUrlCache.clear();
      ui.compareMode = false;
      renderAll();
      renderGallery();
      scheduleCompile();
      $("mainStage").innerHTML = `<div style="padding:28px;color:var(--muted);font-size:13px;">已清空云端缓存、参考图与历史（删除 ${r.removed_files || 0} 个文件）。</div>`;
      toast(`已清空云端 ${r.removed_files || 0} 个临时文件`);
    } catch (err) { toast("清空失败：" + err.message); }
  };
  $("copyCompiledBtn").onclick = () => {
    const txt = ui.lastCompiled?.positive || "";
    if (txt && navigator.clipboard) { navigator.clipboard.writeText(txt); toast("已复制最终正向提示词"); }
  };
  $("saveFavBtn").onclick = () => {
    const name = prompt("给这套满意配方起个名字：", `${state.activeModel} 配方 ${new Date().toLocaleTimeString()}`);
    if (!name?.trim()) return;
    const favs = JSON.parse(localStorage.getItem("ai_studio_favs_v4") || "[]");
    favs.unshift({ name: name.trim(), savedAt: Date.now(), recipe: snapshotRecipe(state) });
    localStorage.setItem("ai_studio_favs_v4", JSON.stringify(favs.slice(0, 30)));
    renderFavorites();
    toast(`已收藏配方：${name.trim()}`);
  };

  // Generate, Interrupt & Safe Stop (all routed through guardedGenerate!)
  $("generateBtn").onclick = guardedGenerate;
  $("interruptBtn").onclick = async () => { try { await api("/ai_studio/interrupt", { method: "POST", body: "{}" }); toast("已发送中断请求"); } catch (_) {} };
  $("stopGpuBtn").onclick = async () => {
    if (!confirm("确认安全停机并释放云端 GPU？（会自动等待归档完成再停机，使燃速归零）")) return;
    try {
      const r = await api("/ai_studio/stop_runtime", { method: "POST", body: "{}" });
      toast(r.message || "已发送安全停机指令");
    } catch (err) { toast("停机失败：" + err.message); }
  };

  // Mobile Dock (mNavGen strictly uses guardedGenerate and scrolls to stage for live progress!)
  $("mNavStep1").onclick = () => $("step1Card").scrollIntoView({ behavior: "smooth" });
  $("mNavStep2").onclick = () => $("step2Card").scrollIntoView({ behavior: "smooth" });
  $("mNavStage").onclick = () => $("stageCol").scrollIntoView({ behavior: "smooth" });
  $("mNavGen").onclick = () => {
    $("stageCol").scrollIntoView({ behavior: "smooth" });
    guardedGenerate();
  };

  // Global keyboard shortcuts (Ctrl+Enter guarded, Ctrl+Z / Ctrl+Shift+Z undo/redo, Esc close)
  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      guardedGenerate();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      if (e.shiftKey) { if (redoRecipe(state)) { renderAll(); scheduleCompile(); toast("已重做"); } }
      else { if (undoRecipe(state)) { renderAll(); scheduleCompile(); toast("已撤销"); } }
    } else if (e.key === "Escape") {
      $("lightbox").classList.remove("open");
      document.querySelectorAll(".modal-mask.open").forEach(m => m.classList.remove("open"));
    }
  });
}

async function init() {
  setExpertMode(ui.expertMode);
  bindEvents();
  try {
    const [info, cat, loras, cats] = await Promise.all([
      api("/ai_studio/info"),
      api("/ai_studio/catalog"),
      api("/ai_studio/loras"),
      api("/ai_studio/tags/categories"),
    ]);
    const initialModel = info.profile_id || (info.preview_mode ? "illustrious-xl" : "anima");
    state = createInitialState({
      info: info || {},
      catalog: cat.catalog || {},
      models: cat.models || [],
      loras: loras.loras || [],
      activeModel: initialModel,
      clientId: CLIENT_ID,
    });
    ui.categories = cats.categories || [];
    const st = cats.stats || {};
    const hw = info.hardware || {};
    $("gpuLabel").textContent = hw.gpu_name
      ? `${hw.gpu_name} · ${Math.round((hw.vram_total_mb || 0) / 1024)}GB`
      : (info.preview_mode ? "本地零 GPU 预览" : "Colab 已就绪");
    if (info.preview_mode) $("statusDot").classList.add("warn");
    $("tagStatsPill").textContent = `${(st.total_tags || 0).toLocaleString()} 双语标签 · ${st.characters || 0} 角色`;

    // Seed an inviting, ready-to-generate starter recipe per loaded model
    const caps = getModelCaps(state);
    if (caps.prompt_mode === "tags") {
      const firstRec = (state.catalog.showcase_recipes || [])[0];
      if (firstRec) {
        applyShowcaseSafe(state, firstRec, { applyRecommendedLoras: true });
        state.undoStack.length = 0;
      }
    } else if (state.activeModel === "moss-image") {
      state.posFree = "电影感日系精致插画：蓝紫色长卷发、粉金异色瞳的猫耳少女穿着宽松露肩白衬衫靠在午后阳光洒满的木质窗台边回眸微笑，百叶窗的斑驳斜影落在她的肩颈与发丝上。";
    } else if (state.activeModel === "krea-2") {
      state.posFree = "Candid 35mm film photograph shot on Leica M11 with 50mm f/1.4 lens: a young East Asian woman sitting by a rain-streaked Tokyo cafe window at blue hour, warm tungsten interior light, natural skin texture, shallow depth of field.";
    } else if (state.activeModel === "qwen-image-2.1") {
      state.posFree = "破次元壁融合实拍：保留图1二次元动漫角色的清晰线条与原画色彩，让她自然坐在图2真实东京雨夜咖啡馆窗边微笑，桌面有真实接触阴影与暖光反光。";
    } else if (state.activeModel === "minimax-h3-video") {
      state.posFree = "电影级实拍镜头，缓慢推进。东京雨夜街角一家温暖的咖啡馆落地窗外，细雨滑落水痕，窗内一位黑发少女轻抿热咖啡并微笑望向窗外霓虹倒影。";
      state.video = { mode: "t2v", duration_s: 5.0, enable_audio: true, camera_motion: "缓慢推进镜头", audio_prompt: "窗外细雨声与室内温暖爵士钢琴" };
    }

    renderTagCategories();
    renderAll();
    await Promise.all([fetchAndRenderTags(), fetchAndRenderNsfwLib(), runCompilePreview()]);
    connectComfyWS({
      previewMode: Boolean(info.preview_mode),
      onProgress: (val, max) => {
        const pct = Math.min(99, Math.round((val / max) * 100));
        $("progressBar").style.width = pct + "%";
        const phase = ui.currentExecNode === "22" ? "✨ 精致模式二段重绘" : "实时采样";
        $("statusText").textContent = `${phase}进度：第 ${val} / ${max} 步 (${pct}%)`;
      },
      onExecuting: (nodeId) => {
        ui.currentExecNode = nodeId;
        $("statusText").textContent = nodeId === "22" ? "✨ 正在执行精致模式高清重绘..." : `正在执行推理节点 #${nodeId}...`;
      },
    });
  } catch (err) {
    $("gpuLabel").textContent = "后端初始化异常";
    toast(err.message);
  }
}

init();
