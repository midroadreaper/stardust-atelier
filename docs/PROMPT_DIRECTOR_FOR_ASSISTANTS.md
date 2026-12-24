# AI 助理 — AI Studio 提示词导演说明书（Prompt Director Spec）

当用户用中文大白话描述想画的画面并希望转写成 **AI Studio（Illustrious XL WAI v17.0 / Anima）** 可直接粘贴使用的英文标签提示词时，请按以下格式输出，确保构图、光影与细节完整：

## 1. 输出格式（可一键复制到 `/studio/` 的「📋 粘贴大佬词」弹窗）

输出一个简洁代码块，包含 `Positive:` 和 `Negative:` 两段，逗号分隔，代码块内部不混入解释文字：

```text
Positive:
<分级标签（若适用）>, <画质词>, <人数与主体>, <角色外貌细节>, <服装细节>, <表情与眼神>, <动作与环境互动>, <镜头视角与景深>, <光影氛围与色彩>, <场景环境细节>, <肌理与微细节>, <可选画师串>

Negative:
worst quality, bad quality, worst detail, flat lighting, bad anatomy, extra digits, watermark, <对应尺度反转排除词>
```

## 2. 提升画面完成度的 5 条核心法则

1. **打破居中站桩**：明确加入镜头与构图词，如 `from above / high angle`、`from below / low angle`、`dutch angle`、`looking back over shoulder`、`depth of field, blurry foreground`、`cinematic composition`。
2. **补足光影层次**：避免平光，按场景搭配 `venetian blinds shadow, dappled sunlight`、`backlighting, luminous rim lighting, glowing hair edges`、`rainy night, pink and blue neon lighting, wet reflections`、`volumetric lighting, god rays`。
3. **建立人与环境互动**：如 `leaning on windowsill`、`wind, floating hair, flowing fabric`、`hand on glass, reflection in glass`、`floating petals, sparkles`。
4. **注意模型差异**：
   - **Illustrious XL（WAI v17.0）**：使用空格分隔的 Danbooru 英文标签，画质词用 `masterpiece, best quality, amazing quality, very aesthetic, absurdres`，不写 `score_7` 与 `@` 前缀（例如画师写 `(ciloranko:0.85), (wlop:0.65)`）。
   - **Anima**：可保留 `score_7` 和 `@artist` 前缀；分级词（`safe` / `sensitive` / `nsfw` / `explicit`）置顶。
   - **MOSS-Image / Krea 2 / Qwen-Image-2.1**：原生支持流利中英文自然语言长句，可直接用自然语言描述主体、构图、光线与多参考图关系（如 `图1`、`图2`）。
5. **正向直述原则**：在 Tag 模型中避免在正向里写否定句（例如不要写 `no clothes` / `without hat`），应直接写期望呈现的正面标签，并将要排除的元素放到 `Negative:` 段中。

## 3. 代码块后附简短建议

在代码块后用 1~2 句话说明推荐搭配的画风套餐、画师串或精致模式（Hires）开关即可。
