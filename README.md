# 星尘画室 · Stardust Atelier (`stardust-atelier`)

星尘画室用 Google Colab 运行 ComfyUI，在浏览器里编辑提示词、管理 LoRA 和生成图片。纯 Python 控制面负责启动、查询和释放 Colab 实例，可在原生 Windows 11 或 Linux 上运行。依赖为 `uv`、Python 3.12 和系统 OpenSSH，无需 WSL2、Docker、常驻 VPS 或付费域名。

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![ComfyUI Native](https://img.shields.io/badge/ComfyUI-0_Third--Party_Nodes-7c6cff.svg)](https://github.com/comfyanonymous/ComfyUI)
[![Tests](https://img.shields.io/badge/Unit_Tests-66%20Passed-brightgreen.svg)](tests/)

## 使用前须知

- 本地可以预览 Studio v4.6。实际生成需要自备 Google Colab 算力，晚高峰部分 GPU 可能返回 HTTP 503。
- 首次试跑可以跳过 Google Drive，停机前请下载需要保留的文件。跨会话归档需要自建 Google Cloud OAuth 应用。
- 五个图像模型有 Colab 实测记录。MiniMax H3 Video 目前仅完成代码和单元测试，需要高显存 GPU，尚无实机性能数据。

## 生成示例

以下示例均由 Google Colab 实机生成，未经后期修图，已剥离图片元数据。每个模型均包含原生能力及不同 LoRA 风格实拍。

### 1. Krea 2（写实人像摄影 + 油画 / 水彩 / 剧场版动画）

| 白西装百叶窗超模（`realism_pro`） | 镰仓海岸逆光人像（`nicegirls + ultrareal`） | 暗黑厚涂黑羽女王（`darkbrush`） | 西西里柠檬水彩（`watercolor`） |
| :---: | :---: | :---: | :---: |
| <img src="docs/examples/krea2_muse.webp" width="200" alt="Krea 2 白西装超模" /> | <img src="docs/examples/krea2_seaside_portrait.webp" width="200" alt="Krea 2 镰仓海岸人像" /> | <img src="docs/examples/krea2_raven.webp" width="200" alt="Krea 2 暗黑油画" /> | <img src="docs/examples/krea2_lemon.webp" width="200" alt="Krea 2 湿画法水彩" /> |

| 天文台彗星剧场版（`luminous_film`） | 东京雨夜人像（Turbo 8 步） | 京都逆光胶片（Raw 28 步 + Hires） | 跨模型像素空间二采（Raw 28 步） |
| :---: | :---: | :---: | :---: |
| <img src="docs/examples/krea2_orbit.webp" width="200" alt="Krea 2 剧场版天文台" /> | <img src="docs/examples/krea2_turbo_photo.webp" width="200" alt="Krea 2 东京雨夜人像" /> | <img src="docs/examples/krea2_raw_kyoto_photo.webp" width="200" alt="Krea 2 京都逆光胶片" /> | <img src="docs/examples/krea2_raw_resample.webp" width="200" alt="Krea 2 Raw 像素二采" /> |

### 2. MOSS-Image（原生中文长句 + 中英文写字 + 写实 / 水粉 / 3D 动画）

| 星尘书局中英文招牌（无 LoRA） | 天青旗袍东方美人（`beauty + nicegirls`） | 橘林水粉「山间茶事」（`gouache`） | 云海鲸鱼邮局（`animated` 3D 电影） |
| :---: | :---: | :---: | :---: |
| <img src="docs/examples/moss_books.webp" width="200" alt="MOSS 星尘书局" /> | <img src="docs/examples/moss_jade.webp" width="200" alt="MOSS 天青旗袍美人" /> | <img src="docs/examples/moss_tea.webp" width="200" alt="MOSS 水粉山间茶事" /> | <img src="docs/examples/moss_whale.webp" width="200" alt="MOSS 3D 云海鲸鱼邮局" /> |

<details>
<summary>展开查看 MOSS-Image 更多中文写字示例（木牌写字 / 雨夜「深夜食堂」）</summary>

| 窗台手绘木牌（DeBand 25 步） | 雨夜「深夜食堂」霓虹招牌（10 步） |
| :---: | :---: |
| <img src="docs/examples/moss_deband_quality.webp" width="260" alt="MOSS 中文木牌" /> | <img src="docs/examples/moss_fast_neon_zh.webp" width="260" alt="MOSS 深夜食堂汉字招牌" /> |

</details>

### 3. Qwen-Image-2.1（二次元转真人 / 下一幕续写 / 多视角 / 跨次元融合）

| 动漫转真人 Cosplay（`anything2real`） | 夕阳电车下一幕续写（`next_scene`） | 左侧 90° 视角旋转（`multi_angles`） | Krea 2 真人转动漫融合神社（`hf_anime`） |
| :---: | :---: | :---: | :---: |
| <img src="docs/examples/qwen21_cosplay.webp" width="200" alt="Qwen-2.1 二次元转真人" /> | <img src="docs/examples/qwen21_dawn.webp" width="200" alt="Qwen-2.1 下一幕续写" /> | <img src="docs/examples/qwen21_reverse.webp" width="200" alt="Qwen-2.1 左侧90度多视角" /> | <img src="docs/examples/qwen21_fusion.webp" width="200" alt="Qwen-2.1 真人转动漫融合神社" /> |

| 原图（Illustrious XL） | 4 步指令换夕阳车站（单图改图） | 8 步雨夜咖啡馆实景（文生图） | 双图破次元壁融合（角色 + 实景） |
| :---: | :---: | :---: | :---: |
| <img src="docs/examples/stage4_original_illustrious.webp" width="200" alt="Illustrious 原图" /> | <img src="docs/examples/qwen21_edit_sunset_station.webp" width="200" alt="Qwen-2.1 4步改图" /> | <img src="docs/examples/qwen21_omni_8step.webp" width="200" alt="Qwen-2.1 咖啡馆实景" /> | <img src="docs/examples/qwen21_break_dimension.webp" width="200" alt="Qwen-2.1 破次元壁融合" /> |

### 4. Anima（史诗厚涂 / PC-98 复古像素 / 卡牌立绘 / 潮酷街头）

| 巨神遗骸史诗油画（`epic_oil`） | 90 年代 PC-98 街机厅（`pc98_gal`） | 占星师金框卡牌（`genshin_tcg`） | 绝区零鱼眼滑板（`zzz_style`） |
| :---: | :---: | :---: | :---: |
| <img src="docs/examples/anima_titan.webp" width="200" alt="Anima 巨神史诗油画" /> | <img src="docs/examples/anima_arcade.webp" width="200" alt="Anima PC-98 街机厅" /> | <img src="docs/examples/anima_tarot.webp" width="200" alt="Anima 占星师卡牌" /> | <img src="docs/examples/anima_skate.webp" width="200" alt="Anima 绝区零滑板" /> |

<details>
<summary>展开查看 Anima 无 LoRA 基础示例（Aesthetic 30 步 / Turbo 10 步）</summary>

| Anima · Aesthetic 30 步 | Anima · Turbo 10 步 |
| :---: | :---: |
| <img src="docs/examples/anima_aesthetic.webp" width="260" alt="Anima Aesthetic 30步" /> | <img src="docs/examples/anima_turbo.webp" width="260" alt="Anima Turbo 10步" /> |

</details>

### 5. Illustrious XL（三视图设定 / 油画厚涂 / 极地骑士 / 复古胶片 / 零 LoRA 画师串）

| 角色五视图设定图（`char_sheet`） | 朱红罂粟与白鹿（`niji_oil`） | 极地钛甲骑士（`coldarsenal`） | 90 年代午后电话亭（`90s_melancholy`） |
| :---: | :---: | :---: | :---: |
| <img src="docs/examples/il_sheet.webp" width="200" alt="Illustrious 角色三视图" /> | <img src="docs/examples/il_poppy.webp" width="200" alt="Illustrious 朱红罂粟白鹿" /> | <img src="docs/examples/il_frost.webp" width="200" alt="Illustrious 极地钛甲骑士" /> | <img src="docs/examples/il_phone.webp" width="200" alt="Illustrious 90年代电话亭" /> |

| 星夜花海 | 夕阳电车（供 Qwen 续写原图） | 废墟大教堂 | 水下波光 |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/showcase_starry_keyvisual.webp" width="200" alt="星夜花海" /> | <img src="src/ai_studio/studio_web/previews/showcase_sunset_train.webp" width="200" alt="夕阳电车" /> | <img src="src/ai_studio/studio_web/previews/showcase_cathedral_ruins.webp" width="200" alt="废墟大教堂" /> | <img src="src/ai_studio/studio_web/previews/showcase_underwater_caustics.webp" width="200" alt="水下波光" /> |

#### 基础设置 vs 精致模式 & 零 LoRA 画师标签切换

| 基础设置直出 | 画风 + 精致模式（Hires） | 零 LoRA：`ciloranko × wlop` | 零 LoRA：`rella × mika pikazo` |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/compare_before_plain.webp" width="200" alt="基础设置直出" /> | <img src="src/ai_studio/studio_web/previews/compare_after_master.webp" width="200" alt="开启精致模式后" /> | <img src="src/ai_studio/studio_web/previews/artist_mix_ciloranko_wlop.webp" width="200" alt="ciloranko wlop" /> | <img src="src/ai_studio/studio_web/previews/artist_mix_rella_mika.webp" width="200" alt="rella mika" /> |

<details>
<summary>展开查看更多 Illustrious XL 内置风格与场景示例（水墨 / 赛博 / 水彩 / 复古赛璐璐 / 哥特油画 / 1.4× 高清等）</summary>

| 烟雨竹林 | 赛博雨夜天台 | 花房水彩下午茶 | 雪夜神社 |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/showcase_ink_bamboo.webp" width="200" alt="烟雨竹林" /> | <img src="src/ai_studio/studio_web/previews/showcase_cyber_rooftop.webp" width="200" alt="赛博雨夜天台" /> | <img src="src/ai_studio/studio_web/previews/showcase_watercolor_tea.webp" width="200" alt="花房水彩下午茶" /> | <img src="src/ai_studio/studio_web/previews/showcase_snow_shrine.webp" width="200" alt="雪夜神社" /> |

| 90 年代复古赛璐璐 | 哥特暗金油画 | 丝绒人像光影 | Krea 2 · 1.4× 单图高清精修 |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/style_retro_90s_cel.webp" width="200" alt="90年代复古赛璐璐" /> | <img src="src/ai_studio/studio_web/previews/style_moriimee_gothic_oil.webp" width="200" alt="哥特暗金油画" /> | <img src="src/ai_studio/studio_web/previews/style_velvet_skin_glamour.webp" width="200" alt="丝绒人像光影" /> | <img src="docs/examples/krea2_upscale_1_4x.webp" width="200" alt="1.4x 单图高清精修" /> |

| 雾气温泉 | 晨光白衬衫 | 暗红丝绒沙发 | 雨夜霓虹街景 |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/showcase_onsen_steam.webp" width="200" alt="雾气温泉" /> | <img src="src/ai_studio/studio_web/previews/showcase_morning_shirt.webp" width="200" alt="晨光白衬衫" /> | <img src="src/ai_studio/studio_web/previews/showcase_velvet_boudoir.webp" width="200" alt="暗红丝绒沙发" /> | <img src="src/ai_studio/studio_web/previews/showcase_rainy_neon.webp" width="200" alt="雨夜霓虹街景" /> |

</details>

## 工作流与工作台

### ComfyUI 节点与前端

六个模型及其组合工作流都使用 ComfyUI `0.46.0` 原生节点，不依赖第三方自定义节点仓库。项目锁定 ComfyUI commit 和前端包版本，仅挂载单文件同源扩展 `ai_studio_kit`，无需额外端口或跨域反向代理。右上角可切换到原生节点画布或 App Mode，继续使用同一套工作流。

工作流用到的原生节点包括多模态 `CLIPLoader`、支持 10 图 Autogrow 的 `TextEncodeQwenImage21`、`SkipLayerGuidanceDiTSimple`、局部重绘用的 `SetLatentNoiseMask` 和音视频合流用的 `MiniMaxH3ImageToVideo`。前端直接加载原生 ES Modules 和 CSS，修改后无需用 Node.js、Webpack 或 Vite 构建。

### 提示词编译与切换模型

`prompt_studio` 用统一中间表示 `PromptIR` 保存草稿，由六套模型专属编译器生成对应的提示词。专家模式下可展开「实时编译透视」查看最终文本。

- Illustrious XL 使用 Clip Skip -2，移除 Pony / Anima 的 `score_7` 标签和画师名的 `@` 前缀。Anima 保留 `@artist`，将分级标签放在开头。
- MOSS-Image、Krea 2 和 Qwen-Image-2.1 保留完整的中英文自然语言长句。加速档 `CFG ≤ 1.05` 时跳过负面词，并在界面提示。
- 切换模型时，若目标模型不支持参考图、区域画框或视频运镜等字段，界面会提示，原稿仍保留这些字段。
- 正向描述优先。例如，要求夜景或暗调、景深虚化、黑白线稿、复古胶片或无审查内容时，编译器会移除冲突的负面词（如 `dark / blurry / monochrome / nsfw`），并逐项说明原因。
- 内容尺度（`safe / sensitive / nsfw / explicit`）和穿着状态（保持原穿搭、轻透微露、泳装比基尼、蕾丝内衣、半脱微撩、无衣）分别设置。「无码 / 无修正」只指去除马赛克，不改变穿着。
- 动态选词使用 `{a|b|c}` 语法，例如 `{银发|蓝发|黑发}`，选择结果可复现。

### Studio v4.6

默认的「新手极简」模式按「画什么」「什么感觉」「画幅与隐私」三步设置。顶栏切换到「专家全控」后，可调整 Steps、CFG、Seed 和负面提示词，查看编译结果，使用像素二采和蒙版画笔。

- **词库与角色**　合并 `tagcomplete` 和 `prompt-workbench`（MIT）后共 38,199 条，含 18,199 条中英双语词条、5,492 位画师和 4,109 条分类双语 18+ 词条。406 位动漫角色的外貌和服装分开保存，默认只添加外貌。换角色保留画风，换画风保留手写词。支持 10 步撤销和重做（`Ctrl+Z` / `Ctrl+Shift+Z`）。
- **示例与组合**　可载入 16 套实机示例，涵盖私密人像、电影氛围和幻想古风。积木工坊提供 6 个维度，各项可多选或跳过，支持追加、替换和搜索约 38K 条词库记录。
- **画师与场景**　8 组画师权重串只使用提示词，无需加载 LoRA，不额外占用显存。可锁定角色随机组合，也可从镜头、光影、互动、肌理四组中文选项中选择。
- **从图片提取提示词**　拖入图片后，在内存中解析 A1111、Civitai、ComfyUI 或 NovelAI 元数据。若压缩后元数据已丢失，可按需用 ONNX 在 CPU 上运行 WD14 v3（`SmilingWolf/wd-swinv2-tagger-v3`）反推标签。Colab 热态实测 3.95 秒，GPU 显存占用 0 MB，推理后立即卸载。可以只勾选构图和光影等标签追加到原稿，跳过原角色。

### 图像处理

- **B · 跨模型二次采样**　不同模型的潜空间可能不兼容。先用原模型的 VAE 解码到像素空间，再由 `Krea 2 Raw` 重新编码和采样。同一素材的测试中，`Krea 2 Raw 28 步 / denoise=0.30` 保留了面部特征和异色瞳，发丝和光影细节更清晰。拖动画布滑块可对照原图和二采结果。
- **C · 多图融合与改图**　Qwen-Image-2.1 支持拖入最多 10 张参考图并排序，也可将成品「设为参考图」。混合插画与实景时，可用中文指定要保留的特征，例如「保留图1的二维线条和五官，让角色坐在图2咖啡馆窗边，在桌面生成接触阴影，避免真人或塑料手办质感」。
- **D · 局部重绘**　HTML5 蒙版画笔支持调整大小和逐笔撤销。工作流使用 `ImageToMask → GrowMask → SetLatentNoiseMask`，保留未涂区域的原图像素。
- **F · 高清处理**　将成品设为底图可做 1.4× 单图高清精修，也可开启 1.5× Hires.fix。单边尺寸上限为 1920 px，以降低显存不足的风险。

### LoRA 搜索、下载与恢复

内置中文图鉴收录 117 款经免登录下载核验的 LoRA，均采用安全权重格式 `.safetensors`。其中 Illustrious 36 款、Anima 19 款、MiniMax H3 18 款、Krea 2 17 款、MOSS 15 款、Qwen-2.1 12 款。图鉴提供中文说明、推荐权重、触发词插入和 18+ 预览图模糊开关。

下载后自动计算 SHA-256。**预先锁定 SHA-256 校验值（64 位十六进制）的范围是新增的 80 款 LoRA 和主模型权重。**

- **搜索**　内置词库将中文关键词翻译后查询 Civitai 和 Hugging Face（HF）。Civitai 按底模版本过滤，HF 用当前底模关键词辅助筛选。结果包含来源站预览图、下载量和触发词。需要登录时可提供免费的 Civitai API Key，仅保存在内存中。下载器会拦截返回的 HTML 登录页。
- **安装**　可从结果列表选择，也可粘贴 `.safetensors` 直链。为限制 SSRF 风险，直链白名单仅含 `https://huggingface.co`、`https://hf.co` 和 `https://civitai.com`。Colab 直接下载文件，按架构存入 `models/loras/<arch>/`，无需本机中转。
- **使用与恢复**　8 个槽位可串联同架构 LoRA，每个槽位的权重范围为 `-1.5 ~ +1.5`。在画布下方选择「设为 LoRA 预览图」可用成片作为封面。启用 Google Drive 归档后，后续会话会合并恢复 LoRA 和自定义封面，保留已有条目。

### 手机访问与助理调度

ChatGPT Dot、Muse 等带 Linux 云电脑的手机 AI 助理可以运行控制面，本地电脑关机后仍可调度。以下是一次启停示例。

```mermaid
sequenceDiagram
    actor User as 手机用户
    participant Agent as AI 助理（ChatGPT Dot / Muse 云电脑）
    participant Colab as Google Colab GPU
    participant Drive as Google Drive

    User->>Agent: 「查下余额，帮我开个 T4 画二次元」
    Agent->>Colab: ai-studio status --json & clean-orphans --json
    Agent->>Colab: ai-studio start --profile illustrious-xl --gpu T4 --no-tunnel --mobile --json
    Colab->>Drive: 如已配置，校验并读取权重、LoRA 和封面
    Colab-->>Agent: 返回 JSON 中的 mobile_entry_url（含 192 位会话口令）
    Agent-->>User: 返回临时 HTTPS 链接
    User->>Colab: 用手机 Safari 打开 Studio v4.6，浏览 LoRA 并生成图片
    Colab->>Drive: 仅在启用归档时上传成片与新装 LoRA
    User->>Agent: 「画完了，停机」
    Agent->>Colab: ai-studio stop --json
    Colab-->>Agent: burn_rate_zero_confirmed: true, cu_after
    Agent-->>User: 已确认 GPU 释放，消耗速率为 0.00/hr，剩余 XX CU
```

`--mobile` 默认使用无需注册隧道账号的临时 HTTPS 链接，不占用 iOS VPN 槽位，可与 Shadowrocket 等代理配合使用。也可用 `--mobile-mode tailscale` 接入 Tailscale 私有网络。

服务端在所有路由前校验 192 位会话强口令，未认证请求返回 `401`，按 IP 限制失败频率。首次验证通过后写入签名 Cookie（`HttpOnly; Secure; SameSite=Lax`），通过 302 重定向清除地址栏中的 `token=`。停机时销毁隧道。

`status`、`clean-orphans`、`start` 和 `stop` 均支持 `--json`。默认调度流程不通过语言模型改写或审查提示词。仅在用户要求转写时参考 [docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md](docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md)。部署和命令说明见 [ASSISTANT_README.md](ASSISTANT_README.md) 与 [docs/CLOUD_ASSISTANT_GUIDE.md](docs/CLOUD_ASSISTANT_GUIDE.md)。

### 资源管理与隐私

Colab 用 8 个线程从 Hugging Face 直接下载权重，不经过本地代理。一次实测下载 4.18 GB 约用 32 秒。Drive 归档支持 32 MiB 分块断点续传和 SHA-256 去重。例如 Anima 与 Krea 2 共享 `qwen_image_vae`，已有归档时无需重复上传。

长期 `refresh_token` 仅保存在控制端的 `secrets/`。Colab VM 只接收有效期 1 小时的 `access_token`，注入内存后立即用 `pop` 从环境变量移除。默认只查找或创建当前账号自有的 `AI-Studio/` 目录，跳过他人共享的同名目录。

1. 启动前按本地账本检查每日和每月 CU 预算，自动检测并释放浏览器遗留的 `[?]` 孤儿实例，减少 HTTP 412 错误。
2. `ai-studio desktop` 保活期间支持 OpenSSH 断线重连。可按 `Ctrl+C` 或使用网页按钮停机。`stop` 和 `status` 核查会话查询结果，查询失败时不报告消耗速率归零，账本避免重复记入 CU。
3. VM 内的独立 Watchdog 默认在空闲 15 分钟或单次运行满 2 小时时触发，等待进行中的归档完成后调用 `google.colab.runtime.unassign()` 释放 GPU。

**隐私模式**可通过 `--no-archive` 或网页开关启用。关闭归档后，作品、工作流、模型、LoRA 和封面均不上传到 Drive。程序用纯 Python 剥离 PNG 中的提示词和工作流元数据，保留图像像素。可在网页上手动清空云端输入、临时和输出缓存。

## 模型与 Colab 实测记录

仓库不含模型权重，运行时由 Colab 按需下载。下表记录测试时的配置、耗时和算力消耗，单轮消耗可能包含首次归档。实际用时和费率以当前会话为准。

| 模型 | 用途与架构 | 推荐 GPU | 生成耗时 | 单轮消耗 |
| :--- | :--- | :--- | :--- | :--- |
| **Illustrious XL** (`WAI v17.0`) | 二次元角色与社区 LoRA，Clip Skip -2 + 多 LoRA + Hires | **`T4`**（`1.07 CU/hr`） | 18 步热态 ~`18s`；28 步 ~`47s`；3 LoRA+Hires 1.4× ~`70s` | **`0.14 CU`**（含首次 6.46 GB 归档） |
| **Anima** | 2B 二次元模型（Turbo 10 步 / Aesthetic 30 步），与 Krea 2 共享 VAE | **`L4`**（`1.54 CU/hr`） | 10 步热态 **`6.0s`**；30 步 `28.6s` | **`0.05 CU`**（已有归档时冷启动 81s） |
| **MOSS-Image** (`DeBand INT8`) | Apache-2.0，支持中文长句与中英文招牌文字生成 | **`T4 High-RAM`**（`1.27 CU/hr`）/ `L4` | 10 步热态 ~`61s`；25 步精画 ~`141s` | **`0.48 CU`**（含首次 20.9 GB 归档） |
| **Krea 2** (`Turbo / Raw INT8`) | 12B DiT 写实摄影与跨模型像素空间二采 | **`T4 High-RAM`**（`1.27 CU/hr`）/ `L4` | Turbo 8 步热态 ~`48s`；Raw 28 步二采 ~`365s` | **`0.62 CU`**（6 张二采/局绘/高清全测） |
| **Qwen-Image-2.1** (`Omni INT8`) | 社区版多图融合（最多 10 图）、指令改图与插画与实景合成 | **`T4 High-RAM`**（`1.27 CU/hr`）/ `L4` | 8 步 T2I ~`60s`；4 步改图 ~`71s`；双图融合 ~`189s` | **`0.35 CU`**（含首次 17.4 GB 归档） |
| **MiniMax H3 Video** *(实验性)* | 33B 单流音视频同步生成 + 32kHz 立体声（T2V / I2V / FL2V / Ref2V） | **`A100` / `G4`** / `L4` | 需高显存卡，仅代码与单测就绪 | 未实测 |

> 详细模型选型依据、权重哈希与许可证审计见 [MODEL_SELECTION_REPORT.md](MODEL_SELECTION_REPORT.md)。

---

## 安装与首次运行

准备 Windows 11 或 Linux 电脑和 Google Colab 账号。需要 `T4 High-RAM / L4` 或更多 Compute Units（CU）时可考虑 Colab Pro。

### 1. 安装

```bash
git clone https://github.com/midroadreaper/stardust-atelier.git
cd stardust-atelier
```

- **Windows 11**　双击 `scripts/install-windows.cmd`。脚本安装 `uv`、创建独立的 `.venv`、安装依赖并运行 66 项本地测试。无需在 PowerShell 中执行 `Activate.ps1`。
- **Linux / macOS / 云电脑**：
  ```bash
  bash scripts/dot_setup.sh
  ```

### 2. 本地预览

双击 **`scripts/AI-Studio.cmd`** 选 `[6]`，或终端运行：

```bash
# Windows（无需激活环境直接运行）
.venv\Scripts\ai-studio.exe preview-studio
# Linux
.venv/bin/ai-studio preview-studio
```

浏览器会自动打开 `http://127.0.0.1:8199/studio/`。无需登录或消耗 Colab 算力，即可查看词库、角色库、LoRA 图鉴与搜索界面、示例和实时编译结果。

### 3. 授权 Google Colab

首次查询余额时，按提示在 Google 官方页面完成 OAuth 授权。项目不接收账号密码。

```bash
# Windows
.venv\Scripts\colab.exe usage
# Linux / 无头云电脑
PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring .venv/bin/colab usage
```

输出 `Current balance: xxx compute units` 表示授权成功。

### 4. 选择是否启用 Google Drive

#### A. 不配置 Drive，直接试跑

双击 `scripts/AI-Studio.cmd` 选 `[1]`（Illustrious XL，T4），或在终端运行以下命令。

```bash
# Windows
.venv\Scripts\ai-studio.exe desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile
# Linux / macOS
.venv/bin/ai-studio desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile
```

未配置 Drive OAuth 时，程序自动使用 Colab 试跑模式。底模和选装的 LoRA 由 Colab 直接下载。停机前从网页下载需要保留的成品，再按 `Ctrl+C` 或点击右上角「安全停机」，确认 GPU 已释放。

#### B. 配置 Google Drive 持久化

归档需要在自己的 Google Cloud 项目中创建桌面 OAuth 客户端。创建客户端本身免费，无需绑定银行卡。完成以下五步后，用上面的启动命令进入画室。

1. **新建项目**：打开 [Google Cloud Console](https://console.cloud.google.com/) → 顶部点击新建项目（例如命名为 `AI-Studio`）。
2. **启用 Google Drive API**：左侧菜单进入 **APIs & Services → Library（库）** → 搜索 **`Google Drive API`** → 点击 **Enable（启用）**。
3. **配置 OAuth 同意屏幕并添加测试用户**。应用处于测试状态时，未列入测试用户的账号可能遇到 `403 access_denied`。
   - 进入 **Google Auth Platform（或 OAuth consent screen）** → User Type 选 **External（外部）** → 填应用名和你的邮箱保存。
   - 在 **Audience（受众）/ Test users（测试用户）** 点击 **+ ADD USERS**，添加用于授权的 Google 邮箱并保存。
4. **创建桌面端凭据并下载 JSON**：
   - 进入 **Clients（客户端）/ Credentials（凭据）** → 点击 **Create OAuth client ID** → Application type 选 **Desktop app（桌面应用）** → 创建后点击下载 JSON。
   - 将下载的文件重命名为 `gdrive_client.json` 并放到项目目录的 **`secrets/gdrive_client.json`**（`secrets/` 已被 `.gitignore` 忽略）。
5. **完成本机一次性授权与小文件验证**：
   ```bash
   # Windows（Linux 把 .venv\Scripts\ai-studio.exe 换成 .venv/bin/ai-studio）
   .venv\Scripts\ai-studio.exe drive-auth --client secrets/gdrive_client.json
   .venv\Scripts\ai-studio.exe drive-verify --cleanup
   ```
   - 如果浏览器提示应用未经 Google 验证，先核对项目和应用名。确认是自己创建的应用后，选择 **高级 → 前往 AI-Studio（不安全）**。
   - `drive-auth` 请求 `https://www.googleapis.com/auth/drive` 权限，用于查询容量配额和管理归档。这项授权覆盖整个 Drive。程序默认使用账号自有目录，也可通过 `AI_STUDIO_DRIVE_ROOT_ID` 指定目录 ID。
   - 验证通过后，程序默认在 Google Drive 根目录查找或创建 `AI-Studio/`，用于作品归档、模型去重及跨会话恢复 LoRA 和封面。

---

## 常见问题（FAQ）

<details>
<summary><strong>1. 国内网络运行 <code>colab.exe</code>、<code>drive-auth</code> 或 <code>uv</code> 报 TLS 超时 / 连不上怎么办？</strong></summary>

命令行程序默认不一定读取 Windows/Linux 图形界面的系统代理。请先在当前终端设置你的本地代理端口（以 `7890` 为例）再运行命令：
- **Windows PowerShell**：
  ```powershell
  $env:HTTP_PROXY="http://127.0.0.1:7890"
  $env:HTTPS_PROXY="http://127.0.0.1:7890"
  ```
- **Windows CMD**：
  ```cmd
  set HTTP_PROXY=http://127.0.0.1:7890
  set HTTPS_PROXY=http://127.0.0.1:7890
  ```
- **Linux / macOS**：
  ```bash
  export HTTP_PROXY="http://127.0.0.1:7890"
  export HTTPS_PROXY="http://127.0.0.1:7890"
  ```
</details>

<details>
<summary><strong>2. 晚高峰启动 <code>L4</code> / <code>A100</code> 报 <code>HTTP 503</code> 怎么办？</strong></summary>

- **Illustrious XL** 可用 `--gpu T4`（测试时 `1.07 CU/hr`）。
- **MOSS-Image / Krea 2 / Qwen-Image-2.1** 可用 `--gpu T4 --high-mem`（51 GB 系统内存、15.36 GB 显存，测试时 `1.27 CU/hr`）。三个模型在该配置的实测中均未出现显存不足。
- **MiniMax H3 Video**：建议在北京时间白天（欧美低谷期）使用 `A100` 或 `G4`（注意 `G4` 标配高内存，不要附加 `--high-mem`）。
</details>

<details>
<summary><strong>3. 之前在浏览器开过 Colab，现在启动报 <code>HTTP 412</code> 怎么办？</strong></summary>

可先运行以下命令清理孤儿实例。
```bash
.venv\Scripts\ai-studio.exe clean-orphans
```
`ai-studio start` 默认也会在开卡前自动执行一次孤儿清理。
</details>

<details>
<summary><strong>4. 如何确认停机后已停止消耗 Compute Units？</strong></summary>

点击网页右上角的「安全停机」，或在桌面保活终端按 `Ctrl+C`，也可运行 `ai-studio stop`。看到 `燃速已归零 (0.00/hr)` 才表示查询已确认。网络异常时请在恢复连接后重新查询。

即使控制端断网，VM 内的 Watchdog 仍会在默认空闲 15 分钟或运行满 2 小时后，等待在途归档完成并调用 `google.colab.runtime.unassign()` 释放 GPU。
</details>

---

## 项目目录

```text
stardust-atelier/
├── profiles/                  # 六个模型的独立 Profile（含精确 SHA-256 校验与显存自适应规则）
├── scripts/
│   ├── install-windows.cmd    # Windows 安装与自检脚本
│   ├── AI-Studio.cmd          # Windows 中文入口菜单（选模型/手机直连/查余额/停机）
│   ├── dot_setup.sh           # Linux / ChatGPT Dot / Muse 云电脑初始化脚本
│   └── start-*.cmd            # 各模型单点快捷启动脚本与停机脚本
├── src/ai_studio/
│   ├── cli.py                 # 统一 CLI（start/stop/status/desktop/preview-studio/drive-auth）
│   ├── controller.py          # Colab 调度、免 Drive 试跑、预算门禁、孤儿清理与手机安全隧道
│   ├── drive_api.py           # 纯标准库 Google Drive v3 PKCE OAuth 与短效访问令牌租约
│   ├── drive_sync.py          # 自有根目录自动解析、SHA-256 去重与断点续传归档
│   ├── vm_boot_script.py      # Colab VM 引导器（8 线程直下 + 跨会话恢复 + 独立 Watchdog）
│   ├── vm_kit_node.py         # ComfyUI 同源扩展（/studio/、强口令门禁、WD14 CPU 反推、LoRA 云端直装）
│   ├── *_workflow.py          # 六个模型的原生节点 API 与 App Mode 工作流生成器
│   ├── prompt_studio/         # 统一语义草稿 IR、6 模型编译器、117 款 LoRA 图鉴与 Civitai/HF 实时搜索
│   └── studio_web/            # 原生 ES Modules Studio v4.6 前端与 33 张真机预览图
├── workflows/                 # 导出的 ComfyUI App Mode JSON
├── docs/                      # 手机 AI 助理云电脑接入指南与提示词转写规范
├── tests/                     # 66 项本地纯 CPU 单元测试（无需 GPU）
└── THIRD_PARTY_NOTICES.md     # 上游开源项目与模型许可证致谢
```

---

## 安全与使用条款

- 长期 Google Drive `refresh_token` 仅保存在本地控制面 `secrets/` 目录，Colab VM 内仅接收内存级 1 小时短效 `access_token`。
- 手机入口链接含会话口令，请仅发送给使用者。服务端对单 IP 限速，停机后销毁隧道，不直接公开未受保护的 ComfyUI 端口。
- 请遵守 Google Colab 服务条款及各开源模型权重对应的许可证条款。

---

## 许可证

本项目源代码基于 **[MIT License](LICENSE)** 开源。上游参考项目、词库与运行时动态拉取模型的版权及许可证说明请见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
