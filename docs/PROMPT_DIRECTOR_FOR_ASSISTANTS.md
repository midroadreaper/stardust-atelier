# AI Studio 提示词转写指南（Prompt Director Spec）

用户要求将中文描述转成 Illustrious XL（WAI v17.0）或 Anima 的英文标签时，按下方模板整理。保留用户指定的主体、构图、光线和细节。

## 1. 输出格式

用一个代码块输出 `Positive:` 和 `Negative:` 两段，标签之间用逗号分隔。解释写在代码块外，方便用户将内容粘贴到 `/studio/` 的提示词导入弹窗。

```text
Positive:
<分级标签（若适用）>, <画质词>, <人数与主体>, <角色外貌细节>, <服装细节>, <表情与眼神>, <动作与环境互动>, <镜头视角与景深>, <光影氛围与色彩>, <场景环境细节>, <肌理与微细节>, <可选画师串>

Negative:
worst quality, bad quality, worst detail, flat lighting, bad anatomy, extra digits, watermark, <对应尺度反转排除词>
```

## 2. 标签选择与模型差异

1. **镜头与构图**　按场景选择视角和景深，避免无意中让人物始终居中站立。例如 `from above / high angle`、`from below / low angle`、`dutch angle`、`looking back over shoulder`、`depth of field, blurry foreground`、`cinematic composition`。
2. **光影**　需要表现明暗层次时，可按场景选用 `venetian blinds shadow, dappled sunlight`、`backlighting, luminous rim lighting, glowing hair edges`、`rainy night, pink and blue neon lighting, wet reflections`、`volumetric lighting, god rays`。
3. **人物与环境**　用动作和环境细节描述两者的关系，例如 `leaning on windowsill`、`wind, floating hair, flowing fabric`、`hand on glass, reflection in glass`、`floating petals, sparkles`。
4. **注意模型差异**：
   - **Illustrious XL（WAI v17.0）**：使用空格分隔的 Danbooru 英文标签，画质词用 `masterpiece, best quality, amazing quality, very aesthetic, absurdres`，不写 `score_7` 与 `@` 前缀（例如画师写 `(ciloranko:0.85), (wlop:0.65)`）。
   - **Anima**：可保留 `score_7` 和 `@artist` 前缀。分级词（`safe` / `sensitive` / `nsfw` / `explicit`）置顶。
   - **MOSS-Image / Krea 2 / Qwen-Image-2.1**：支持中英文自然语言长句，可直接用自然语言描述主体、构图、光线与多参考图关系（如 `图1`、`图2`）。
5. **正向与负面标签**　标签模型的正向提示词应避免否定句（例如不要写 `no clothes` / `without hat`），应直接写期望呈现的正面标签，并将要排除的元素放到 `Negative:` 段中。

## 3. 代码块后附简短建议

在代码块后用一两句话建议可搭配的画风预设、画师串，或说明是否开启精致模式（Hires）。
