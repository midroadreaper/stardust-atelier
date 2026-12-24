# AI Studio — 六大模型家族候选选型调查报告

> **文档性质**：阶段 0 模型选型与合规/安全预审清单（纯只读调研，**尚未下载任何大模型权重，尚未消耗任何 GPU 算力**）  
> **核查日期**：2026-12-18  
> **数据来源**：Hugging Face Hub 公开 API 与官方 Model Card 实盘核查 + `comfy-colab-kit v0.6.0` 实测 Profile 校验 + Civitai 公开目录交叉核对  
> **安全与格式规范**：全部候选权重严格限定为 `.safetensors` 安全格式（拒绝 `.ckpt` / `.pkl` 任意代码反序列化风险及来源不明的安装脚本）；区分“普通量化、步数蒸馏、画质微调与内容审查差异”，不唯名称论。

---

## 总览对比与分阶段接入顺序

> **严格边界**：仅限以下 6 个模型家族（明确排除 `MiniMax H3-Image`、`NoobAI`、`Pony`、`Z-Image`、`Wan`、`LTX`）。**不提前批量下载全部 6 个模型**，须经用户确认后按阶段逐个在 Colab 云端直下 → SHA-256 校验 → 归档至 Google Drive 5TB → 实机验收。

| 接入阶段 | 模型家族 | 主力质量/无审查首选 | 极速 / 低显存备选 | 共享组件复用提示 | 推荐 GPU |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **阶段 1–2（MVP）** | **1. Anima** | `anima-aesthetic-v1.1`（官方无审查） | `anima-turbo-v1.2b`（8–12 步） | `qwen_image_vae` (`0.24 GB`) **与 Krea 2 共享** | L4 / A100 |
| **阶段 3** | **2. Illustrious XL** | `RouWei-0.8 (epsilon)` 或 `WAI-NSFW-illustrious-SDXL` | `Illustrious-XL-v2.0`（官方基准） | 标准 SDXL 内置 VAE / 双 CLIP | L4 / A100 |
| **阶段 3** | **3. MOSS-Image** | `moss_image_sft_bf16` + DeBand LoRA（禁 Enhancer） | `MOSS-Image-SFT-DeBand-int8`（L4） | `flux2-vae` (`0.31 GB`) | A100 / L4 |
| **阶段 3–4** | **4. Krea 2** | `krea2_raw_bf16`（二采/写实主力） | `krea2_turbo_bf16` / `turbo_int8_convrot` | `qwen_image_vae` (`0.24 GB`) **与 Anima 共享** | A100 / L4 |
| **阶段 3–4** | **5. Qwen-Image-2.1** | `chatrlabs/Qwen-Image-2.1-Uncensored-Omni` (BF16) | `chatrlabs` INT8-ConvRot + 4 步 Turbo LoRA；官方 `Comfy-Org` 作对照 | 独立 `qwen3vl_8b` + `qwen_image_2.1_vae` | A100 / L4 |
| **阶段 5** | **6. MiniMax H3 Video** | `Sulphur-3` (`s3`) / `TriPRISM-TurboFusion` (INT8/BF16) | `TriPRISM` W6A8；官方 `Ref2VA` 作参考图生视频对照 | `qwen3vl_32b_nvfp4` + Video/Audio VAE（仅视频，**不含 H3-Image**） | A100-80G High-RAM / G4 |

---

## 1. Anima（阶段 1 首发最小可用模型）

### 候选 A（主力质量版）与 候选 B（极速迭代版）
| 调查项 | 候选 A：Anima Aesthetic v1.1（主力质量） | 候选 B：Anima Turbo v1.2b（极速迭代） |
| :--- | :--- | :--- |
| **模型名称** | Anima Aesthetic | Anima Turbo |
| **具体版本** | `anima-aesthetic-v1.1.safetensors`（另备 `anima-base-v1.0` 作 LoRA 基底） | `anima-turbo-v1.2b.safetensors`（8–12 步蒸馏） |
| **发布作者** | CircleStone Labs × Comfy Org（官方合作） | CircleStone Labs × Comfy Org（官方合作） |
| **原始下载链接** | `https://huggingface.co/circlestone-labs/Anima/resolve/main/split_files/diffusion_models/anima-aesthetic-v1.1.safetensors` | `https://huggingface.co/circlestone-labs/Anima/resolve/main/split_files/diffusion_models/anima-turbo-v1.2b.safetensors` |
| **是否属于社区微调版本** | 否（官方美学全量微调版，2,766 Likes / 258 万次下载，`gated=False`） | 否（官方步数蒸馏加速版） |
| **内容审查情况及判断依据** | **原生无额外内容审查**。依据：① 官方 Model Card 明确由数百万二次元/Danbooru 图像从头在 Cosmos-Predict2-2B 上训练，不含在线过滤层；② 搭配的文本编码器 `qwen_3_06b_base` 是 **Base 预训练模型**而非对话对齐 Instruct 模型，无 RLHF 拒答倾向。**无需强行寻找不明第三方“Uncensored”打包版**。 | 同左（仅做步数蒸馏加速，未加入内容审查；风格一致性更强但多样性略低于 Aesthetic/Base）。 |
| **许可证** | `CircleStone Labs Non-Commercial License`（权重限非商用；生成图通常归用户所有，遵循个人非商使用完全合规） | 同左 |
| **权重大小** | 主权重 `3.90 GB` + 文本编码器 `1.11 GB` + VAE `0.24 GB` = **约 `5.25 GB`** | 主权重 `3.90 GB`（共享 TE 与 VAE，增量仅 `3.90 GB`） |
| **精度及量化格式** | 原生 BF16 `.safetensors`（体积极小，无需量化损失画质） | 原生 BF16 `.safetensors`（步数蒸馏，非低比特量化） |
| **所需文本编码器和 VAE** | TE：`split_files/text_encoders/qwen_3_06b_base.safetensors` (`1.11 GB`)<br>VAE：`split_files/vae/qwen_image_vae.safetensors` (`0.24 GB`，**可与 Krea 2 共享去重**) | 完全共享 |
| **推荐 GPU** | **L4（首选性价比）** 或 A100（阶段 1 闭环验证极快） | **L4 / T4 / A100** 均可秒出 |
| **预计显存占用** | 约 **8 – 12 GB VRAM**（系统 RAM 16 GB 绰绰有余） | 约 **8 – 10 GB VRAM** |
| **配套工作流** | 工作流 A（纯二次元文生图 + 角色 LoRA）、工作流 F（细节修复/高清放大）；ComfyUI 原生支持，**零额外第三方自定义节点即可运行** | 同左（CFG ≈ 1.0，8–12 步） |
| **LoRA 兼容性** | **仅兼容 Anima 架构专属 LoRA**（Civitai 生态已有 48K+ Anima LoRA），**严禁与 SDXL / Illustrious LoRA 混用**，存放于 `models/loras/anima/` | 兼容大多数 Anima LoRA（高强度角色 LoRA 建议优先在 Aesthetic/Base 上使用） |
| **推荐理由** | 体积仅 ~5.25 GB、原生无审查、画质顶尖、零自定义节点依赖，且官方作者明确建议结合 Turbo 快速迭代与 Aesthetic 精出，是阶段 1 跑通全链路闭环的最优首发模型。 | 8–12 步极速出图、画面更稳定，非常适合零基础用户快速试提示词与构图。 |
| **下载及运行成本** | Colab 云端 8 线程直下仅需 **~10–15 秒**；Drive 占用仅 ~5.25–9.15 GB；L4 运行 ~`1.54 CU/hr`，单次测试消耗 < `0.3 CU`。 | 同左，单张出图速度约为 Aesthetic 的 3–4 倍。 |
| **尚未验证的事项** | ① `aesthetic-v1.1` 与 `turbo-v1.2b` 在具体角色 LoRA 叠加时的还原度对比；② App Mode 下 LoRA 下拉与强度条的零基础易用度；③ 若极少数提示词在 `qwen_3_06b_base` 下表达受限，再评估是否引入社区 abliterated 文本编码器。 | 同左 |

---

## 2. Illustrious XL（阶段 3 接入）

### 候选 A（社区深度无审查微调首选）、候选 B（Civitai 顶级角色生态微调）与 候选 C（官方基准）
| 调查项 | 候选 A：RouWei v0.8（epsilon FP16，首选） | 候选 B：WAI-NSFW-illustrious-SDXL / Hassaku XL (Illustrious) | 候选 C：Illustrious-XL-v2.0（官方基准） |
| :--- | :--- | :--- | :--- |
| **模型名称** | RouWei（基于 Illustrious XL 深度重训） | WAI-NSFW-illustrious-SDXL（或 Hassaku XL Illustrious） | Illustrious XL v2.0 |
| **具体版本** | `rouwei_080_epsilon_fp16.safetensors`（优先 epsilon 保障 LoRA 通用兼容；另含 `vpred` 可选） | Civitai 最新稳定 `.safetensors` 版（WAI ID `827184` / Hassaku ID `140272`） | `Illustrious-XL-v2.0.safetensors` |
| **发布作者** | Minthy（Hugging Face 与 Civitai 实名原作者同步维护） | WAI0731 / Ikena（Civitai 头部二次元作者） | OnomaAI Research |
| **原始下载链接** | `https://huggingface.co/Minthy/RouWei-0.8/resolve/main/rouwei_080_epsilon_fp16.safetensors` | `https://civitai.com/models/827184`（WAI）<br>`https://civitai.com/models/140272`（Hassaku） | `https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/resolve/main/Illustrious-XL-v2.0.safetensors` |
| **是否属于社区微调版本** | **是**（基于 Illustrious 的百万级图库深度微调，1.55 万次 HF 下载，`gated=False`） | **是**（成熟社区无审查微调主力） | 否（官方基础版本） |
| **内容审查情况及判断依据** | **无额外内容审查**。依据：原作者在 Illustrious 基础上扩展了大量 Danbooru 概念与画师风格，未施加安全过滤；且明确区分画质微调（降低标签串色/过曝）与审查机制。 | **完全无审查**。依据：社区公认的 Illustrious 无审查标杆，原生覆盖广泛角色与成年向/艺术向标签体系（需遵守当地法律及 Colab 平台规范）。 | 官方 v2.0 相对克制，部分社区风格/细节表达不如微调版丰富，适合作为基准对照。 |
| **许可证** | 继承 Illustrious / Open RAIL-M 衍生条款（Model Card 未单独标注 SPDX，下载前核验 `Minthy/RouWei-0.8` 完整条款） | Civitai 模型页声明（多继承 Illustrious / FAIPL-1.0-SD 或 Open RAIL-M，个人非商创作可用） | `CreativeML Open RAIL-M`（明确许可） |
| **权重大小** | **`6.46 GB`**（单文件内置 UNet + CLIP + VAE） | 约 **`6.46 GB`**（单文件 SDXL Checkpoint） | **`6.46 GB`** |
| **精度及量化格式** | 原生 FP16 `.safetensors` | 原生 FP16 `.safetensors` | 原生 FP16 `.safetensors` |
| **所需文本编码器和 VAE** | 已打包在单文件 Checkpoint 内（使用标准 ComfyUI `CheckpointLoaderSimple`，无需单独下载 TE/VAE） | 同左 | 同左 |
| **推荐 GPU** | **L4（极高性价比）** 或 **A100**（配合 Krea 2 二采时选 A100） | 同左 | 同左 |
| **预计显存占用** | 约 **10 – 14 GB VRAM**（1024×1024 / 832×1216） | 同左 | 同左 |
| **配套工作流** | 工作流 A（纯二次元 + 角色 LoRA）、工作流 B（一阶段出图 → Krea 2 二采）、工作流 F（高清修复） | 同左 | 同左 |
| **LoRA 兼容性** | **高度兼容全网 Illustrious / SDXL 角色 LoRA**（`epsilon` 版本无需特殊采样器配置；严格存放于 `models/loras/sdxl_illustrious/`，严禁与 Anima LoRA 混用） | 社区角色 LoRA 兼容性最佳（大量 Civitai 角色 LoRA 默认以 WAI/Illustrious 训练测试） | 兼容全部 Illustrious LoRA |
| **推荐理由** | Hugging Face 原作者直链、`gated=False` 免额外令牌、云端直下极快、抗标签污染与色彩控制极佳。 | 若你更偏爱主流日系亮色二次元画风与最高角色 LoRA 契合度，建议与 RouWei 二选一或双备（仅需用户在 Civitai 获取只读 API Token 供云端直下）。 | 仅作为官方基线对照，不建议与多个社区版同时盲目全下。 |
| **下载及运行成本** | Colab 云端直下 ~15 秒；Drive 占用 `6.46 GB`；L4 单图约 3–6 秒。 | 云端直下 ~20–40 秒（Civitai 限速略低于 HF）；Drive 占用 `6.46 GB`。 | 同候选 A |
| **尚未验证的事项** | ① `RouWei-0.8 epsilon` 与 `WAI-NSFW-illustrious` 在你目标角色 LoRA 上的实际画风偏好对比；② Civitai 下载在 Colab 机房 IP 下是否需要你的免费 Civitai API Key；③ 接入工作流 B（Krea 2 二采）时的最佳 Denoise 区间。 | 同左 | 同左 |

---

## 3. MOSS-Image（阶段 3 接入）

### 候选 A（A100 高精度主力版）与 候选 B（L4 省电/去条纹社区版）
| 调查项 | 候选 A：Comfy-Org 官方 SFT BF16 + DeBand LoRA（主力质量） | 候选 B：MATLOWAI MOSS-Image-SFT-DeBand INT8（低显存/极速） |
| :--- | :--- | :--- |
| **模型名称** | MOSS-Image SFT (BF16) + 社区去条纹修复 LoRA | MOSS-Image SFT DeBand INT8（含 4 步极速变体） |
| **具体版本** | `moss_image_sft_bf16.safetensors` + `moss_image_sft_banding_fix_L37-41_bf16.safetensors`（可选官方 `moss_image_edit_lora_rank_64_bf16.safetensors`） | `moss_image_sft_deband_int8_convrot.safetensors`（标准去条纹）与 `moss_image_sft_deband_fast_dmd035_int8_convrot.safetensors`（4–10 步极速） |
| **发布作者** | OpenMOSS 官方 / Comfy-Org 打包（782 Likes / 484 万下载） | MATLOWAI（已被 `comfy-colab-kit` 收录并固定 SHA-256 校验） |
| **原始下载链接** | `https://huggingface.co/Comfy-Org/MOSS-Image/resolve/main/diffusion_models/moss_image_sft_bf16.safetensors` | `https://huggingface.co/MATLOWAI/MOSS-Image-SFT-DeBand-int8/resolve/main/moss_image_sft_deband_int8_convrot.safetensors` |
| **是否属于社区微调版本** | 主权重为官方原版（搭配社区 L37-41 去条纹 LoRA） | **是**（社区针对官方 SFT 纯色天空/墙面竖向条纹缺陷做的定向修复 + ConvRot INT8 量化版） |
| **内容审查情况及判断依据** | **底层图像模型本身无额外内容过滤**。实证依据：多份社区评测确认 MOSS-Image DiT 训练数据未刻意阉割成人/敏感概念；实际使用中触发拒绝提示的根源是**可选的 Qwen3.5-9B Prompt Enhancer（提示词改写节点）**。因此**工作流默认关闭 Prompt Enhancer 直出提示词**即可规避误拒且符合不绑 LLM 原则；若实测仍需扩展自由度，再按需评估社区 `axiomofmind/Moss-image-nsfw-uncensored-lora`。 | 同左（DeBand 仅修复画质条纹，非内容审查修改；INT8 ConvRot 属于无损近等效量化，非审查改动）。 |
| **许可证** | **`Apache-2.0`**（最宽松商用友好协议） | **`Apache-2.0`** |
| **权重大小** | 主权重 `9.47 GB` + TE（`qwen3.5_9b_int8_convrot` `9.08 GB` 或 `bf16` `17.98 GB`）+ VAE `0.31 GB` = **约 `18.86 – 27.76 GB`** | 主权重 `5.04 GB` + TE `9.08 GB` + VAE `0.31 GB` = **约 `14.43 GB`** |
| **精度及量化格式** | DiT 原生 BF16；TE 可按 A100 显存选 BF16（80G）或 INT8 ConvRot（40G 稳妥） | DiT & TE 均为 INT8 ConvRot `.safetensors`（保留高精度同时显存减半） |
| **所需文本编码器和 VAE** | TE：`Comfy-Org/MOSS-Image/text_encoders/qwen3.5_9b_bf16.safetensors` (`17.98 GB`) 或 `qwen3.5_9b_int8_convrot.safetensors` (`9.08 GB`)<br>VAE：`Comfy-Org/MOSS-Image/vae/flux2-vae.safetensors` (`0.31 GB`) | 共用 `qwen3.5_9b_int8_convrot.safetensors` 与 `flux2-vae.safetensors` |
| **推荐 GPU** | **A100（40GB / 80GB，高精度首选）** | **L4（22.5 GB VRAM，性价比极高）** |
| **预计显存占用** | 全 BF16 约 **28 – 34 GB VRAM**；BF16 DiT + INT8 TE 约 **21 – 24 GB VRAM** | 约 **15 – 17 GB VRAM** |
| **配套工作流** | 复杂自然语言构图/多人物/中英文文字生图、工作流 B（MOSS 一阶段 → Krea 2 二采）、工作流 D（MOSS Edit LoRA）；`comfy-colab-kit` 已有现成 `moss-image` Profile 与官方工作流模板 | 同左 |
| **LoRA 兼容性** | 仅兼容 MOSS-Image 专属 LoRA（存放于 `models/loras/moss/`），支持官方 Edit LoRA、4 步/8 步加速 LoRA 与 DeBand LoRA | 兼容 MOSS-Image LoRA（注意 `deband_fast` 已内融加速权重，无需叠加速 LoRA） |
| **推荐理由** | Apache-2.0 协议、超强复杂长提示词（4K token）与多人物/写实混风构图能力，且原生 DiT 无审查、ComfyUI 0.42+ 原生零额外节点支持。 | 直接解决官方 SFT 条纹痛点，在 L4 上能把算力成本压到 A100 的 1/3 以下。 |
| **下载及运行成本** | Colab 云端直下约 35–55 秒；Drive 归档约 19–28 GB；A100 (~`5.30 CU/hr`) 50 步精出或配 8 步 LoRA 秒出。 | Colab 云端直下约 25 秒；Drive 归档约 14.4 GB；L4 (~`1.54 CU/hr`) 10 步极速出图。 |
| **尚未验证的事项** | ① A100 上 BF16 TE vs INT8 TE 的画质与提示词理解实测差距；② 关闭 Prompt Enhancer 后是否完全无拒答；③ MOSS 一阶段出图送入 Krea 2 二采时的构图保持与质感提升实测对照。 | ① DeBand INT8 相对官方 BF16 在复杂多人物与精细皮肤纹理上的画质折损度。 |

---

## 4. Krea 2（阶段 3–4 接入）

### 候选 A（A100 高精度/二采主力）与 候选 B（极速/低显存版）
| 调查项 | 候选 A：Krea 2 Raw (BF16，主力质量与二采) | 候选 B：Krea 2 Turbo (BF16 / INT8 ConvRot，极速版) |
| :--- | :--- | :--- |
| **模型名称** | Krea 2 Raw | Krea 2 Turbo |
| **具体版本** | `krea2_raw_bf16.safetensors`（另备 `krea2_raw_fp8_scaled.safetensors` `12.24 GB` 作低显存替代） | `krea2_turbo_bf16.safetensors` (`24.48 GB`) / `krea2_turbo_int8_convrot.safetensors` (`12.57 GB`) |
| **发布作者** | Krea AI 官方 / Comfy-Org 打包（957 Likes / 628 万下载） | Krea AI 官方 / Comfy-Org 打包 |
| **原始下载链接** | `https://huggingface.co/Comfy-Org/Krea-2/resolve/main/diffusion_models/krea2_raw_bf16.safetensors`（`gated=False`，免审批！官方原库 `krea/Krea-2-Raw` 为 `gated=auto`） | `https://huggingface.co/Comfy-Org/Krea-2/resolve/main/diffusion_models/krea2_turbo_int8_convrot.safetensors`（或 `krea2_turbo_bf16.safetensors`） |
| **是否属于社区微调版本** | 否（官方未蒸馏原版，最适合精细二采与 LoRA 挂载） | 否（官方 8 步蒸馏加速版） |
| **内容审查情况及判断依据** | **如实说明（不盲选不透明社区魔改包）**：① 截至 2026-12，Hugging Face 尚无类似 `chatrlabs` 或 `Sulphur-3` 级别、经过公开评测的高信誉 Krea 2 无审查 DiT 社区微调版（Civitai 虽有 *Ultra Krea2 Uncensored* 等融合包，但来源与二采光影保真度未经验证）；② Krea 2 偶发的保守输出主要源于其文本编码器 `Qwen3-VL-4B` 对齐偏好。**推荐策略**：主权重保持官方 `Raw` / `Turbo` 以确保顶级摄影光影与二采不崩构图，**如阶段 3 实测遇到文本编码器限制，仅替换经过核验的去拒绝 `Qwen3-VL-4B`（abliterated）`.safetensors` 文本编码器**；若用户需要，阶段 3 也可小范围对照测试 1 个可信 Civitai 社区无审查版。 | 同左（Turbo 是 8 步速度蒸馏，非审查改动）。 |
| **许可证** | `Krea 2 Community License`（个人及年营收 <\$100 万企业免费使用，满足个人创作完全合规） | 同左 |
| **权重大小** | 主权重 `24.48 GB` + TE `8.27 GB`（BF16）或 `4.52 GB`（INT8）+ VAE `0.24 GB` = **约 `29.2 – 33.0 GB`** | INT8 主权重 `12.57 GB` + INT8 TE `4.52 GB` + 共享 VAE `0.24 GB` = **约 `17.33 GB`** |
| **精度及量化格式** | 原生 BF16 `.safetensors`（另有 FP8 Scaled `12.24 GB`） | BF16 或 INT8 ConvRot `.safetensors`（8 步蒸馏） |
| **所需文本编码器和 VAE** | TE：`Comfy-Org/Krea-2/text_encoders/qwen3vl_4b_bf16.safetensors` (`8.27 GB`) 或 `qwen3vl_4b_int8_convrot.safetensors` (`4.52 GB`)<br>VAE：`Comfy-Org/Krea-2/vae/qwen_image_vae.safetensors` (`0.24 GB`，**与 Anima 共享同一文件**) | 完全共享 |
| **推荐 GPU** | **A100（40GB / 80GB，全 BF16 首选）** | **L4（22.5 GB VRAM 跑 INT8）** 或 A100（跑 BF16 8 步秒出） |
| **预计显存占用** | BF16 约 **32 – 36 GB VRAM**（A100 40GB 刚好直跑，80GB 极宽裕） | INT8 约 **18 – 20 GB VRAM** |
| **配套工作流** | 独立写实摄影生图、**工作流 B（Illustrious / MOSS → 原 VAE 解码至像素图 → Krea 2 重新编码二采精修）**、局部重绘/光影质感提升；ComfyUI 原生支持（需用 `UNETLoader` + `CLIPLoader(type=krea2)`） | 同左（8 步快速二采/出图） |
| **LoRA 兼容性** | 仅兼容 Krea 2 专属 LoRA（存放于 `models/loras/krea2/`），官方声明基于 Raw 训练的 LoRA 可通用 Turbo | 同左 |
| **推荐理由** | `Comfy-Org/Krea-2` 免申请直下；Raw 版保真度与光影层次最强，是验证跨模型二采的黄金基准；且与 Anima 共享 VAE 节省空间。 | 8 步极速出图，INT8 版可在 L4 上流畅运行，适合高频试错与低成本二采对比。 |
| **下载及运行成本** | Colab 云端直下约 50–65 秒；Drive 占用约 29–33 GB；A100 (~`5.30 CU/hr`) 推理 Raw ~50 步约 25–45 秒/张。 | Colab 云端直下约 30 秒；Drive 占用约 17.3 GB；L4 (~`1.54 CU/hr`) 8 步极速出图。 |
| **尚未验证的事项** | ① **核心实测项（工作流 B）**：Illustrious XL / MOSS 出图经像素空间送入 Krea 2 二采，在不同 `denoise` (0.20–0.45) 下是否真的提升材质与光影而不破坏二次元人物面容；② `Raw` vs `Turbo` 做二采谁更保构图；③ 默认 `Qwen3-VL-4B` 是否出现过度审查及替换 abliterated TE 后的兼容性。 | 同左 |

---

## 5. Qwen-Image-2.1（阶段 3–4 接入 · 社区无审查重点验证）

### 候选 A（社区无审查主力版）与 候选 B（官方基准对照版）
| 调查项 | 候选 A：ChatR Labs Qwen-Image-2.1-Uncensored-Omni（社区无审查主力） | 候选 B：Comfy-Org 官方 Qwen-Image-2.1（基准对照 & Turbo） |
| :--- | :--- | :--- |
| **模型名称** | ChatR Labs Qwen-Image-2.1 Uncensored Omni | Qwen-Image-2.1 Official（Base & Turbo） |
| **具体版本** | **A100 质量版**：`qwen-image-2.1-step90000-BF16/diffusion_pytorch_model.safetensors` (`13.25 GB`)<br>**L4 量化版**：`qwen-image-2.1-step90000-INT8-ConvRot-comfy.safetensors` (`6.76 GB`)<br>**可选极速 LoRA**：`chatrlabs-omni-turbo-4step-fp32.safetensors` (`0.63 GB`) | `qwen_image_2.1_bf16.safetensors` (`13.25 GB`) / `qwen_image_2.1_turbo_int8_convrot.safetensors` (`6.76 GB`) |
| **发布作者** | ChatR Labs（Hugging Face **1,897 Likes / 160 万次下载**，公开评测代码仓库 `github.com/chatrlabs/omni-eval`） | Alibaba Qwen 团队 / Comfy-Org 打包（1,391 Likes / 989 万次下载） |
| **原始下载链接** | `https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized`（`gated=False`，含 BF16 / INT8-ConvRot / FP8 / NVFP4 全套 `.safetensors`） | `https://huggingface.co/Comfy-Org/Qwen-Image-2.1`（`gated=False`） |
| **是否属于社区微调版本** | **是**（基于官方 `Qwen/Qwen-Image-2.1` 合并 Rank-128 Omni 去审查适配器，权重 1.0，明确保留文生图与图像编辑能力） | 否（官方原版，同时提供所需共享 TE 与 VAE） |
| **内容审查情况及判断依据** | **高信誉社区无审查版**。依据：作者公开说明针对官方版本的安全拒答与过度过滤进行了 Rank-128 定向微调训练（非简单改名），同时开源了评测标准 `omni-eval`；需注意文本编码器仍取自官方 `qwen3vl_8b`，实测时需核查是否需要关闭可选的 `PE` 提示词增强器以避免上游 VLM 拒答。 | 官方原版含标准安全对齐过滤，在部分创意编辑或角色服装调整提示下可能保守；作为阶段 3–4 的**画质与多图融合保真度基准对照**。 |
| **许可证** | `Qwen Research License`（衍生自官方研究许可，个人非商创作可用，商业部署需核验条款） | `Qwen Research License` |
| **权重大小** | BF16 主权重 `13.25 GB`（或 INT8 `6.76 GB`）+ TE `qwen3vl_8b` (`9.35 GB` INT8 / ~`17 GB` BF16) + VAE `0.68 GB` = **约 `16.8 – 31.0 GB`**（不含可选 9.47 GB PE 增强器） | 同左 |
| **精度及量化格式** | 原生 BF16 `.safetensors`（A100）与 INT8 ConvRot `.safetensors`（L4）；明确区分量化与无审查微调 | BF16 & INT8 ConvRot `.safetensors` |
| **所需文本编码器和 VAE** | 必须搭配官方共享组件（来自 `Comfy-Org/Qwen-Image-2.1`）：<br>TE：`text_encoders/qwen3vl_8b_int8_convrot.safetensors` (`9.35 GB`，或 BF16 版)<br>VAE：`vae/qwen_image_2.1_vae_bf16.safetensors` (`0.68 GB`)<br>*(可选 `pe_t2i` / `pe_i2i` 提示词增强器默认不加载，省 9.5 GB 显存且避免 LLM 审查干扰)* | 完全共享 |
| **推荐 GPU** | **A100（40/80GB 跑 BF16 首选）**；**L4（22.5 GB 跑 INT8 ConvRot）** | 同左 |
| **预计显存占用** | BF16 约 **28 – 34 GB VRAM**（多参考图 2K 编辑偏高，A100 最稳）；INT8 约 **17 – 20 GB VRAM** | 同左 |
| **配套工作流** | **工作流 C（破次元壁：动漫角色参考图 + 实拍摄影背景融合，最多支持 10 张参考图）**、**工作流 D（自然语言指令修图/换背景/局部重绘/原生 RGBA 透明抠图）**；`comfy-colab-kit` 已有 `qwen-image` 官方模板 | 同左 |
| **LoRA 兼容性** | 仅兼容 Qwen-Image-2.1 专属 LoRA（存放于 `models/loras/qwen21/`），支持自带 `chatrlabs-omni-turbo-4step` 4 步加速 LoRA | 兼容官方 5/6/8 步加速 LoRA 与 Qwen-Image-2.1 LoRA |
| **推荐理由** | 目前 Hugging Face 上信誉最高、下载量最大（160 万次）、格式最规范（纯 `.safetensors`）、且明确面向 **T2I + Image Edit 双任务**的 Qwen-Image-2.1 无审查社区版。 | 作为权威画质与多图融合对照组，确保社区去审查版没有损伤“破次元壁”核心编辑精度。 |
| **下载及运行成本** | Colab 云端直下约 35–50 秒；Drive 占用约 17–24 GB（不装 PE）；A100 (~`5.30 CU/hr`) 25 步或配 4 步 Turbo LoRA 极快。 | 同左 |
| **尚未验证的事项** | ① **核心实测项（工作流 C 破次元壁）**：验证社区无审查版在把 Anima/Illustrious 二次元人物融入真实摄影背景时，能否保持二维画风不真人化/不手办化，同时正确生成接触阴影、透视与环境反光；② 对比 `chatrlabs` 与官方版的多参考图一致性与编辑精度；③ 验证 `CFG=1.0` 最佳参数与 4 步 Turbo LoRA 对画质的影响。 | 同左 |

---

## 6. MiniMax H3 Video（阶段 5 接入 · 仅视频模型，严禁接入 H3-Image）

> **硬性边界确认**：本节仅评估视频与音视频模型（`FL2VA` 文/图/首尾帧生视频、`Ref2VA` 多参考图生视频），**绝不纳入任何 MiniMax H3-Image 生图权重**。

### 候选 A（社区无审查视频融合主力）、候选 B（纯粹无审查微调源）与 候选 C（官方 Ref2VA 对照）
| 调查项 | 候选 A：TriPRISM-TurboFusion（基于 Sulphur-3，8 步主力） | 候选 B：Sulphur-3 原版（纯社区无审查微调） | 候选 C：Comfy-Org 官方 MiniMax-H3（Ref2VA / FL2VA 基准） |
| :--- | :--- | :--- | :--- |
| **模型名称** | MiniMax-H3 Sulphur3 TriPRISM TurboFusion | Sulphur 3 (MiniMax H3 Uncensored) | MiniMax H3 Official Pruned (Ref2VA & FL2VA) |
| **具体版本** | **A100/G4 主力**：`...TriPRISM_TurboFusion_realism_int8_convrot.safetensors` (`19.61 GB`) 或 `...bf16.safetensors` (`37.54 GB`)<br>**低显存备选**：`...pruned_w6a8_g32.safetensors` (`14.97 GB`) | `s3.safetensors`（原版主力）或 `quantized/s3_w4a8.safetensors` (`10.65 GB`) | `minimax_h3_ref2va_pruned_int8_convrot.safetensors` (`19.53 GB`) / `pruned_w6a8` (`14.89 GB`)；`fl2va` 同规 |
| **发布作者** | OliviaRossi（基于 SulphurAI/Sulphur-3 等三路融合，284 Likes，**已获 `comfy-colab-kit` 实测并固定 SHA-256**） | SulphurAI（FusionCow11，**1,646 Likes / 159 万次下载**） | MiniMax 官方 / Comfy-Org 剪枝打包（2,855 Likes / 3,500 万次下载） |
| **原始下载链接** | `https://huggingface.co/OliviaRossi/Minimax-H3-Sulphur3-10Erosmax-SingularityV2-TriPrism-TurboFusion` (`gated=False`) | `https://huggingface.co/SulphurAI/Sulphur-3` (`gated=False`) | `https://huggingface.co/Comfy-Org/MiniMax-H3` (`gated=False`) |
| **是否属于社区微调版本** | **是**（基于 Sulphur-3 去审查微调 + TurboFusion 8 步加速与写实融合 + 无用分支剪枝） | **是**（MiniMax H3 社区核心无审查视频微调源头） | 否（官方剪枝量化版） |
| **内容审查情况及判断依据** | **无审查社区视频融合版**。依据：底层融合了 `Sulphur-3` 无审查权重，同时通过 AdaLN 剪枝与 8 步融合降低推理步数；注意其主打 Realism 融合，对纯二次元图转视频的画风保持度需在阶段 5 实测验证。 | **纯粹无审查微调版**。依据：Model Card 明确声明为 MiniMax H3 去审查视频微调；**关键实查细节**：原作者在 README 明确提醒 `s3_ref2va.safetensors` **未经过训练**，因此 **Sulphur-3 主要适用于文生视频/图生视频（FL2VA），参考图生视频（Ref2VA）需配合候选 A 或候选 C 实测**。 | 官方原版含安全对齐，但 `Ref2VA`（多参考图生视频）与 32kHz 立体声唇形同步最稳定，适合作为参考图生视频基准。 |
| **许可证** | `MiniMax H3 Community License`（注意条款中的年营收上限及地域限制，个人非商创作前核对最新条款） | `MiniMax H3 Community License` | `MiniMax H3 Community License` |
| **权重大小** | INT8 主权重 `19.61 GB`（或 W6A8 `14.97 GB` / BF16 `37.54 GB`）+ TE `14.61 GB` + Video VAE `4.85 GB` + Audio VAE `0.56 GB` = **约 `39.6 GB`（INT8 套件）** | 完整 `s3.safetensors` 偏大，W4A8 量化版 `10.65 GB`（共享 TE 与双 VAE） | INT8 剪枝版 `19.53 GB`（共享 TE 与双 VAE，总计 ~`39.5 GB`） |
| **精度及量化格式** | 剪枝 INT8 ConvRot / W6A8 / BF16 `.safetensors`（**明确区分**：剪枝去除未使用的 AdaLN 分支、INT8/W6A8 降显存、TurboFusion 降步数至 8 步） | 原生 BF16 / W4A8 `.safetensors` | 剪枝 BF16 / FP8 / INT8 ConvRot / W6A8 `.safetensors` |
| **所需文本编码器和 VAE** | 全部取自 `Comfy-Org/MiniMax-H3`：<br>TE：`text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (`14.61 GB`)<br>Video VAE：`vae/minimax_h3_video_vae_fp16.safetensors` (`4.85 GB`，L4 用 `int8_convrot` `2.62 GB`)<br>Audio VAE：`vae/minimax_h3_audio_vae_fp32.safetensors` (`0.56 GB`，32kHz 立体声同步) | 完全共享 | 完全共享 |
| **推荐 GPU** | **A100 80GB (High-RAM 167GB) 首选**；**G4 (RTX PRO 6000) 备选**；若 Colab 分配到 A100-40GB 需配合 INT8/W6A8 + 分块卸载；L4 仅限 W6A8 应急 | 同左 | 同左 |
| **预计显存占用** | 33B 级巨型模型：全 BF16 单卡装不下；**剪枝 INT8 + NVFP4 TE 约需 36 – 48 GB VRAM（配合 80–167 GB 系统 RAM 卸载）**；W6A8 约 22 – 28 GB | 同左 | 同左 |
| **配套工作流** | **工作流 E（文生视频 / 图生视频 I2V / 多参考图生视频 Ref2V + 同步立体声音频）**；`comfy-colab-kit` 已内置 `minimax-h3-video` Profile、官方模板及经审计的 `ComfyUI_MiniMax_H3_Extender`（Apache-2.0） | 同左（可选 `S3_ComfyUI.zip` 仅在实测需要时审计后再装，默认不装） | 同左 |
| **LoRA 兼容性** | 兼容 MiniMax H3 专属 LoRA（如官方 4 步加速 LoRA `minimax_h3_ref2v_turbo_4step` `1.82 GB`，存放于 `models/loras/minimax_h3/`） | 同左 | 同左 |
| **推荐理由** | 集成了 Sulphur-3 无审查能力 + 8 步极速 + 立体声音频同步，且已在 `comfy-colab-kit` 中经过 Colab A100/G4/L4 多档适配验证。 | 社区最纯粹的无审查微调基座，若 TriPRISM 过度偏向写实影响二次元图转视频，优先切回 Sulphur-3。 | `Ref2VA` 参考图生视频与原生音视频同步的官方黄金对照。 |
| **下载及运行成本** | 套件约 39.6 GB，Colab 机房 8 线程直下约 **60–90 秒**；Drive 持久化约 40 GB；**A100 High-RAM ~`6.77 CU/hr`**（或 G4 ~`8.90 CU/hr`），成本最高，严格按需加载、出片归档即停机。 | 同左 | 同左 |
| **尚未验证的事项** | ① 你的 Colab Pro 账号实际分配到 **A100 40GB 还是 80GB**（决定能否跑 INT8 还是降 W6A8）；② 二次元插画（Anima/Illustrious 产出）作为首帧送入 TriPRISM vs Sulphur-3 的画风保真度；③ 32kHz 立体声音频（中/日/英语音口型、BGM/音效）实际同步质量与单条 5 秒视频生成耗时/CU 消耗。 | 同左 | 同左 |

---

## 候选清单确认建议（用户仅需做极简拍板）

遵循**“不盲目全下、按阶段逐个验证”**原则，建议按以下顺序确认本清单：

1. **阶段 1（立即执行）**：仅确认 **Anima**（下载 `anima-aesthetic-v1.1` + `anima-turbo-v1.2b` + 共享 TE/VAE，共约 `9.15 GB`，先跑通全链路闭环与 App Mode）。
2. **阶段 3（逐个扩充，届时按实测再微调）**：
   - **Illustrious XL**：首选 `RouWei-0.8 (epsilon)`（HF 免令牌直下）；若你习惯 Civitai 体系，可同时或改为选 `WAI-NSFW-illustrious-SDXL`。
   - **MOSS-Image**：A100 选官方 `SFT BF16 + DeBand LoRA`（关 Prompt Enhancer），L4 备 `MATLOWAI DeBand INT8`。
   - **Krea 2**：选官方 `Comfy-Org/Krea-2`（`Raw BF16` + `Turbo INT8`，共享 Anima VAE），实测遇编码器保守再换 abliterated `Qwen3-VL-4B`。
   - **Qwen-Image-2.1**：首选 `chatrlabs/Qwen-Image-2.1-Uncensored-Omni`（BF16 + INT8），辅以官方版做破次元壁精度对照。
3. **阶段 5（视频专项）**：优先实测 `TriPRISM-TurboFusion`（INT8 / W6A8）与 `Sulphur-3`，参考图生视频以官方 `Ref2VA` 对照，严格排除 `H3-Image`。
