# ✨ 星尘画室 · Stardust Atelier (`stardust-atelier`)

> **零基础、零 WSL2、零 Docker、零付费域名与常驻 VPS 的个人云端多模型绘画工坊**  
> **ComfyUI 原生零第三方节点架构** × **统一语义 IR × 6 大模型专属编译器** × **全网中文搜 LoRA 云端直下** × **手机 AI 助理（ChatGPT Dot / Muse）一句话远控** × **防烧钱三重护栏与全链路隐私模式**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![ComfyUI Native](https://img.shields.io/badge/ComfyUI-0_Third--Party_Nodes-7c6cff.svg)](https://github.com/comfyanonymous/ComfyUI)
[![Tests](https://img.shields.io/badge/Unit_Tests-66%20Passed-brightgreen.svg)](tests/)

---

## 🌟 八大核心优势一览（为什么值得用它替代传统折腾方案？）

| 核心维度 | 传统云端 ComfyUI 痛点 | `Stardust Atelier`（星尘画室）的解决方案 |
| :--- | :--- | :--- |
| **1. 零侵入极简底座** | 动辄要求 WSL2 + Docker + 买域名 + 租常驻 VPS | **纯 Python 跨平台控面**（原生 Windows 11 + Linux 同源），仅需 `uv + Python 3.12 + 系统 OpenSSH`，Windows 双击一键装完 |
| **2. 零第三方节点地狱** | 装十几个自定义节点，升级一次全红报错 | **全部 6 大模型 + 二采 + 局绘 + 多图融合 + 视频合流 100% 采用 ComfyUI 原生节点**，锁定 commit，开机永不炸依赖 |
| **3. 统一 IR × 6 模型编译** | 换模型就得重背语法、手删冲突词、一不小心洗掉配方 | **一份统一语义草稿自动编译适配 6 大架构**，正向优先自动剔除冲突负面词、穿着与尺度解耦、10 步撤销重做 |
| **4. 零门槛出大片体验** | 打开满屏连线和英文标签，画出来全是平光站桩图 | **Studio v4.6 双模式工作台**：38K MIT 双语词库 + 406 服装解耦角色库 + 16 套真机范例 + 8 组零显存画师串 + 拖图偷词/0显存 WD14 反推 |
| **5. 全网 LoRA 云端直下** | 本地挂代理下再传慢到吐，不同底模混放直接报错 | **117 款中文 LoRA 图鉴 + Civitai/HF 全网中文搜商店 + Colab 机房直下归档**，8 动态槽位、架构严格隔离、自设成片封面跨会话记忆 |
| **6. 高阶工作流图形化** | 跨模型二采、局部重绘、10 图破次元壁接线极其繁琐 | 网页内置 **左右拖拽对比滑块（像素二采）**、**HTML5 蒙版画笔（局绘）**、**最多 10 图拖拽融合** 与 **1.4× 单图高清** |
| **7. 手机直连 & AI 助理远控** | 电脑一关机手机就玩不了；Tailscale 易与 iOS 代理冲突 | **免账号 192 位强口令 HTTPS 直连**（与 iOS 小火箭零冲突）+ **ChatGPT Dot / Muse 云电脑一句话启停画室** |
| **8. 防烧钱 & 隐私零残留** | 忘关 GPU 烧光算力；浏览器遗留实例报 412；云盘泄露隐私 | **三重停机保险 + 孤儿清理 + 3 分钟免 Drive 试玩** + **全链路隐私模式（零上传 + 无损剥离 PNG 元数据 + 清空云端缓存）** |

---

## 🖼️ 实机效果对比（Studio v4.6 内置 33 张真机实拍）

以下预览图均由本平台在 Google Colab 实机直接渲染生成（无后期 PS）：

| 普通基础直出（无画风外挂） | Studio v4.6（审美外挂 + 精致模式 Hires） |
| :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/compare_before_plain.webp" width="320" alt="Before" /> | <img src="src/ai_studio/studio_web/previews/compare_after_master.webp" width="320" alt="After" /> |

| 顶级画师串混搭（零显存开销） | 电影氛围范例 | 幻想古风范例 | 丝绒质感立绘 |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/artist_mix_rella_mika.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/showcase_rainy_neon.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/showcase_snow_shrine.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/style_velvet_skin_glamour.webp" width="200" /> |

---

## 🔬 深度特性拆解（每一项都直击真实痛点）

### 1. 🧱 ComfyUI 原生零第三方节点架构（告别「红色报错节点」）
- 全部 6 大获批模型家族及高级组合工作流（含 `CLIPLoader` 多模态类型、`TextEncodeQwenImage21` 10 图 Autogrow、`SkipLayerGuidanceDiTSimple`、`SetLatentNoiseMask` 局部重绘、`MiniMaxH3ImageToVideo` 音画合流等）均基于 **ComfyUI `0.46.0` 原生节点**构建，**零外部自定义节点仓库依赖**。
- 仅挂载本项目单文件同源扩展 `ai_studio_kit`（零额外端口、零跨域反代），并锁定 ComfyUI commit 与前端包版本；右上角随时可一键切换至原生 **ComfyUI 专业节点画布** 或 **App Mode**，新手与极客共用同一套工作流。
- 前端采用**零构建链原生 ES Modules + CSS**（无需 Node.js / Webpack / Vite 编译），改完即生效。

### 2. 🧠 一份统一语义草稿（IR）× 六大专属模型编译器
不同模型提示词语法天差地别，手切模型极易翻车。`prompt_studio` 将创作意图抽象为统一中间表示（`PromptIR`），交由 6 套模型专属编译器实时转译（专家模式可展开「🔍 实时编译透视」查看最终发给底模的完整词串）：
- **跨架构智能适配**：切到 **Illustrious XL** 自动启用 Clip Skip -2、剔除 Pony/Anima 专属的 `score_7` 并剥离画师 `@` 前缀；切到 **Anima** 自动保留 `@artist` 并将分级标签置顶；切到 **MOSS-Image / Krea 2 / Qwen-Image-2.1** 自动保留完整流利的中英文自然语言长句，绝不机械拆碎语义；切到 `CFG ≤ 1.05` 加速档自动跳过负面词并温和提示。
- **跨模型字段保护**：切换底模时，不支持的参考图、区域画框或视频运镜字段会完整保留原稿并弹出提示，**绝不静默丢弃**。
- **正向意图优先防冲突裁剪**：当正向明确要求夜景/暗调、景深虚化、黑白线稿、复古胶片或无审查内容时，编译器自动从负面词中剔除相互打架的 `dark / blurry / monochrome / nsfw` 等词，并在界面透明列出每条删词原因。
- **尺度分级与 6 档穿着状态彻底解耦**：单独控制内容开放度（`safe / sensitive / nsfw / explicit`）与穿着状态（保持原穿搭 / 轻透微露 / 泳装比基尼 / 蕾丝内衣 / 半脱微撩 / 无衣），精准区分「无码/无修正（仅去马赛克）」与「无衣」，避免误判强行脱衣；支持 `{银发|蓝发|黑发}` 确定性动态抽卡语法。

### 3. 🎨 Studio v4.6 新手三步出大片工作台 & 零编词工具箱
- **双模式渐进设计**：默认 **「✨ 新手极简」**（① 画什么 → ② 什么感觉 → ③ 画幅与隐私），顶栏一键切换 **「⚙️ 专家全控」** 展开 Steps / CFG / Seed / 负面提示词 / 实时编译透视 / 像素二采与蒙版画笔。
- **38,199 条 MIT 合并双语词库 + 406 角色外貌/服装解耦库**：融合 `tagcomplete` 与 `prompt-workbench`（MIT），含 18,199 条中英双语、5,492 位画师及 4,109 条分类双语 18+ 词库；406 位动漫角色默认只注入外貌不强行覆写服装，**换角色不毁画风、换画风不删手写词**，内置 **10 步撤销 / 重做（`Ctrl+Z` / `Ctrl+Shift+Z`）**。
- **四大零门槛起步神器**：
  - **✨ 抄大佬范例**：16 套真机实拍大片（私密纯欲 / 电影氛围 / 幻想古风）一键复刻；
  - **🍱 自由多选积木工坊**：6 维度任意多选、可跳过、支持追加/替换，内置直搜 38K 开源词库；
  - **🖌️ 零显存顶级画师串混搭 + 🎲 锁角色抽大片**：内置 8 组经典画师权重串（不占显存免 LoRA 秒换大师笔触）与 4 排中文「镜头 / 光影 / 互动 / 肌理」导演积木；
  - **🧲 拖图偷提示词 + 纯 CPU 0 显存 WD14 v3 智能反推**：拖入任意图纯内存秒拆 A1111 / Civitai / ComfyUI / NovelAI 原图元数据；对无元数据压缩图可按需拉起纯 CPU ONNX **`SmilingWolf/wd-swinv2-tagger-v3`**（Colab 实测热态 **3.95s、0 MB GPU 显存占用、推完立即卸载**），支持勾选追加（例如只偷构图与光影、跳过原角色）绝不覆盖原稿。

### 4. 🔁 全套高阶视觉工作流（A–F）网页图形化直出
- **工作流 B（跨模型像素空间二采 + 左右对比滑块）**：针对不同模型 Latent 空间不兼容的问题，采用原架构 VAE 解码至像素空间 → `Krea 2 Raw` 重编码精修（实机统一素材对照实证 **`Krea 2 Raw 28 步 / denoise=0.30`** 为保脸保异色瞳同时大幅锐化发丝与光影的黄金档），画布内置 **「↔️ 原图 vs 二采左右拖拽对比滑块」** 直观验收。
- **工作流 C（Qwen-Image-2.1 最多 10 图融合 / 改图 / 破次元壁）**：支持拖拽排序最多 10 张参考图及成品一键「📎 设为参考图」，直接用中文下指令（如「保留图1二维动漫线条与五官，自然坐在图2真实咖啡馆窗边并生成真实桌面接触阴影」），避免真人化或手办塑料感。
- **工作流 D（HTML5 蒙版画笔局部重绘）**：网页自带可调笔刷大小与逐笔撤销的涂抹弹窗，底层直通原生 `ImageToMask → GrowMask → SetLatentNoiseMask`，未涂区 100% 像素级保真不动。
- **工作流 F（按需 1.4× 单图高清精修 & 一键 Hires.fix 1.5×）**：内置单边 ≤1920px 自动钳位防止低显存卡 OOM，成品一键设为底图即可做高清晰度细节精修。

### 5. 🧩 全网中文搜 LoRA + 云端高速直下 & 跨会话永久记忆
1. **117 款免登录核验中文 LoRA 图鉴**：覆盖全部 6 大模型（Illustrious 36 / Anima 19 / MiniMax H3 18 / Krea 2 17 / MOSS 15 / Qwen-2.1 12），全部采用安全的 `.safetensors` 格式（其中扩充的 80 款与主底模权重均内置 64 位 SHA-256 哈希校验，下载后亦自动计算 SHA-256），自带中文说明、推荐权重、触发词一键注入胶囊以及 18+ 预览图毛玻璃保护开关。
2. **🔍 全网实时中文搜 LoRA 商店（Civitai + Hugging Face 双引擎）**：直接输中文关键词，内置词库自动翻译检索（Civitai 按底模版本精准过滤、HF 按当前底模关键词辅助筛选），返回官方预览图、下载量与触发词；支持可选内存级免费 Civitai API Key 解锁需登录模型，自动拦截 HTML 登录页防损坏文件。
3. **☁️ 机房直下零本机流量 + 8 动态槽位 + 自设成片封面**：支持点选直装或粘贴 `https://huggingface.co` / `https://hf.co` / `https://civitai.com` 的 `.safetensors` 白名单直链（防 SSRF），文件由 Colab 机房直拉至 `models/loras/<arch>/`；支持最多 **8 个同架构 LoRA 动态串联**（`-1.5 ~ +1.5` 双向滑块）；点画布下方 **「🖼️ 设为 LoRA 预览图」** 可把满意成片绑定为专属真实封面，并在连接 Google Drive 时自动跨会话合并恢复（绝不覆盖丢失旧卡）。

### 6. 🤖 手机 AI 助理（ChatGPT Dot / Muse）一句话远控 & 免账号强口令手机直连
电脑彻底关机、无需常驻 VPS！控制面纯 Python 跨平台、算力按需在 Colab、资产全落 Google Drive，天然适配 **ChatGPT Dot、Muse** 等自带 Linux 云电脑的手机 AI 助理：

```mermaid
sequenceDiagram
    actor User as 📱 手机上的你（PC 已关机）
    participant Agent as 🤖 手机 AI 助理（ChatGPT Dot / Muse 云电脑）
    participant Colab as ⚡ Google Colab GPU（按需拉起）
    participant Drive as ☁️ Google Drive 持久化仓库

    User->>Agent: 「查下余额，帮我开个 T4 画二次元」
    Agent->>Colab: ai-studio status --json & clean-orphans --json
    Agent->>Colab: ai-studio start --profile illustrious-xl --gpu T4 --no-tunnel --mobile --json
    Colab->>Drive: 校验/拉取已归档权重、LoRA 与个人封面（免重复上传）
    Colab-->>Agent: 返回 JSON { mobile_entry_url（含 192 位强口令）}
    Agent-->>User: 发回一键直达 HTTPS 链接
    User->>Colab: 手机 Safari 直接打开 Studio v4.6 逛商店/出图（与 iOS 代理零冲突）
    Colab->>Drive: 自动归档成片与新装 LoRA（隐私模式则零上传）
    User->>Agent: 「画完了，停机」
    Agent->>Colab: ai-studio stop --json
    Colab-->>Agent: burn_rate_zero_confirmed: true, cu_after
    Agent-->>User: 「已释放 GPU，燃速归零 0.00/hr，剩余 XX CU」
```

- **手机直连安全双路线**：默认 `--mobile` 启动免注册临时 HTTPS 隧道，并在服务端最前置挂载 **192 位会话强口令门禁**（无口令全站 `401`、`HttpOnly; Secure; SameSite=Lax` 签名 Cookie 自动 302 洗掉 URL 中 `token=`、单 IP 失败限速、停机隧道永久销毁），与 iOS 代理软件（如 Shadowrocket）零 VPN 槽位冲突；也可选 `--mobile-mode tailscale` 私有组网。
- **全系原生 `--json` 机器可读契约**：`status` / `clean-orphans` / `start` / `stop` 全输出结构化 JSON；平时绝不经 LLM 强行改写或审查你的提示词，仅在用户主动需要时按 [docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md](docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md) 充当“提示词导演”。完整云电脑入驻指南见 [ASSISTANT_README.md](ASSISTANT_README.md) 与 [docs/CLOUD_ASSISTANT_GUIDE.md](docs/CLOUD_ASSISTANT_GUIDE.md)。

### 7. ⚡ 高速云端数据流、防烧钱三重护栏与全链路零残留隐私模式
- **8 线程机房直下 + Drive 32 MiB 断点续传去重**：底模权重直接在 Colab 机房并发拉取 Hugging Face（实测 4.18 GB 仅 ~32 秒，不走本地代理流量）；接上 Google Drive 后按 SHA-256 自动去重归档（如 Anima 与 Krea 2 共享 `qwen_image_vae`，0 秒复用免重传），后续开机跳过上传极速进入。
- **短效令牌零信任隔离**：长期 Google Drive `refresh_token` 仅留本机 `secrets/`；Colab VM 内仅接收内存级 1 小时短效 `access_token` 且注入后立即从环境变量 `pop` 擦除；自动查找/创建个人自有 `AI-Studio/` 目录，绝不误写他人共享同名目录。
- **防烧钱三重护栏**：
  1. 本地日/月 CU 预算账本门禁 + 启动前自动检测并释放浏览器遗留 `[?]` 孤儿实例（根治 `HTTP 412`）；
  2. 桌面保活模式 `ai-studio desktop` 支持 OpenSSH 断线自动重连、`Ctrl+C` 或网页按钮一键安全停机，且 `stop` / `status` 严格核查会话查询结果（网络异常绝不误报燃速归零、不重复扣记 CU）；
  3. Colab VM 内置独立自毁 Watchdog（默认空闲 15 分钟 / 单次 2 小时，自动等待在途归档完成后调用 `google.colab.runtime.unassign()` 释放显卡）。
- **全链路一键隐私模式（`--no-archive` / 网页开关）**：关闭自动归档时做到**全链路禁止写入 Drive**（作品、工作流、模型、LoRA、封面全部零上传）+ **纯 Python 无损剥离 PNG 提示词/工作流元数据块** + **一键清空云端输入/临时/输出缓存**，停机后云端零残留。

---

## 📊 六大模型家族与 Google Colab 实机性能/算力基准

所有模型权重均在运行时由 Colab 按需云端直下，**本仓库不包含任何模型权重**，LoRA 按 `models/loras/<arch>/` 严格隔离。下表为真实 Colab 实机跑测数据：

| 模型家族 | 核心定位与架构特点 | 推荐 GPU（含晚高峰省钱方案） | 实机出图耗时参考 | 实测单轮验收消耗 |
| :--- | :--- | :--- | :--- | :--- |
| **Illustrious XL** (`WAI v17.0`) | 二次元角色与社区 LoRA 生态标杆，Clip Skip -2 + 多 LoRA + Hires | **`T4`**（最省钱 `1.07 CU/hr`） | 18 步热态 ~`18s`；28 步 ~`47s`；3 LoRA+Hires 1.4× ~`70s` | **`0.14 CU`**（含首次 6.46 GB 归档） |
| **Anima** | 2B 轻量高速二次元（Turbo 10 步 / Aesthetic 30 步），与 Krea 2 共享 VAE | **`L4`**（`1.54 CU/hr`） | 10 步热态 **`6.0s`**；30 步 `28.6s` | **`0.05 CU`**（热库冷启 81s） |
| **MOSS-Image** (`DeBand INT8`) | Apache-2.0，原生听懂流利中文长句与精准中英文招牌写字 | **`T4 High-RAM`**（`1.27 CU/hr`）/ `L4` | 10 步热态 ~`61s`；25 步精画 ~`141s` | **`0.48 CU`**（含首次 20.9 GB 归档） |
| **Krea 2** (`Turbo / Raw INT8`) | 12B DiT 电影级写实摄影光影 & 跨模型像素空间二采精修主力 | **`T4 High-RAM`**（`1.27 CU/hr`）/ `L4` | Turbo 8 步热态 ~`48s`；Raw 28 步二采 ~`365s` | **`0.62 CU`**（6 张二采/局绘/高清全测） |
| **Qwen-Image-2.1** (`Omni INT8`) | 社区版多图融合（最多 10 图）、指令改图与二次元破次元壁融合 | **`T4 High-RAM`**（`1.27 CU/hr`）/ `L4` | 8 步 T2I ~`60s`；4 步改图 ~`71s`；双图破次元壁 ~`189s` | **`0.35 CU`**（含首次 17.4 GB 归档） |
| **MiniMax H3 Video** *(实验/高阶卡)* | 33B 单流音视频同步生成 + 32kHz 立体声（T2V / I2V / FL2V / Ref2V） | **`A100` / `G4`** / `L4` | 需白天错峰高显存卡（代码与单测已就绪） | 按需高阶卡 |

> 详细模型选型依据、权重哈希与许可证审计见 [MODEL_SELECTION_REPORT.md](MODEL_SELECTION_REPORT.md)。

---

## 🚀 保姆级复刻指南（普通玩家零卡壳上车）

> **前置准备**：一台 Windows 11 或 Linux 电脑 + 一个 **Google Colab** 账号（推荐 Colab Pro 以使用 `T4 High-RAM / L4` 与更高额 Compute Units）。

### 第一步：一键安装（无需配置 WSL2 / Docker）

```bash
git clone https://github.com/midroadreaper/stardust-atelier.git
cd stardust-atelier
```

- **Windows 11（最推荐 · 零红字）**：直接双击运行 **`scripts/install-windows.cmd`**！它会自动安装 `uv`、创建独立 `.venv`、装完所有依赖并自动跑通 66 项本地测试（完全绕开 Windows PowerShell 禁止 `Activate.ps1` 的红字错误）。
- **Linux / macOS / 云电脑**：
  ```bash
  bash scripts/dot_setup.sh
  ```

### 第二步：0 算力先逛一遍工作台（无需登录任何账号）

双击 **`scripts/AI-Studio.cmd`** 选 `[6]`，或终端运行：

```bash
# Windows（无需激活环境直接运行）
.venv\Scripts\ai-studio.exe preview-studio
# Linux
.venv/bin/ai-studio preview-studio
```

浏览器自动打开 `http://127.0.0.1:8199/studio/`，你可以先零算力免费体验 38K 词库、406 角色库、117 款中文 LoRA 图鉴、全网搜 LoRA 商店、范例与实时编译器！

### 第三步：登录 Google Colab（只需做 1 次）

在终端运行一次余额查询，自动弹出 Google 官方浏览器登录页完成 OAuth 授权（绝不接触密码）：

```bash
# Windows
.venv\Scripts\colab.exe usage
# Linux / 无头云电脑
PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring .venv/bin/colab usage
```

看到输出 `Current balance: xxx compute units` 即表示 Colab 授权成功！

### 第四步（二选一）：3 分钟免配置开画 vs 解锁 Google Drive 永久归档

#### 🟢 路径 A：3 分钟极速开画（先不配 Google Cloud 也能直接玩！）

直接双击 **`scripts/AI-Studio.cmd`** 选 `[1]`（Illustrious XL · 省钱 T4），或运行：

```bash
# Windows
.venv\Scripts\ai-studio.exe desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile
# Linux / macOS
.venv/bin/ai-studio desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile
```

- 系统检测到尚未配置 Drive OAuth 时，会**自动以「纯 Colab 零配置试玩模式」启动**：底模和你在商店点装的 LoRA 都会由 Colab 机房高速直下，画完直接从网页点下载保存，按 `Ctrl+C` 或点网页右上角「安全停机」立即释放 GPU 归零燃速！

#### 🔵 路径 B：5 步零失误配置 Google Drive 持久化（推荐，解锁永久归档 + LoRA/封面跨会话记忆）

Google Drive 持久化需要你在自己的 Google Cloud 免费创建一个私人 Desktop OAuth 客户端（**全程免费，不绑卡**，请严格按以下 5 步操作，**特别注意第 3 步防 403**）：

1. **新建项目**：打开 [Google Cloud Console](https://console.cloud.google.com/) → 顶部点击新建项目（例如命名为 `AI-Studio`）。
2. **启用 Google Drive API**：左侧菜单进入 **APIs & Services → Library（库）** → 搜索 **`Google Drive API`** → 点击 **Enable（启用）**。
3. **配置 OAuth 同意屏幕并添加测试用户（⚠️ 漏这步必报 `403 access_denied`！）**：
   - 进入 **Google Auth Platform（或 OAuth consent screen）** → User Type 选 **External（外部）** → 填应用名和你的邮箱保存；
   - 进入 **Audience（受众）/ Test users（测试用户）** → 点击 **+ ADD USERS** → **把你自己的 Google 邮箱加进去并保存**！
4. **创建桌面端凭据并下载 JSON**：
   - 进入 **Clients（客户端）/ Credentials（凭据）** → 点击 **Create OAuth client ID** → Application type 选 **Desktop app（桌面应用）** → 创建后点击下载 JSON；
   - 将下载的文件重命名为 `gdrive_client.json` 并放到项目目录的 **`secrets/gdrive_client.json`**（`secrets/` 已被 `.gitignore` 严格忽略）。
5. **完成本机一次性授权与小文件验证**：
   ```bash
   # Windows（Linux 把 .venv\Scripts\ai-studio.exe 换成 .venv/bin/ai-studio）
   .venv\Scripts\ai-studio.exe drive-auth --client secrets/gdrive_client.json
   .venv\Scripts\ai-studio.exe drive-verify --cleanup
   ```
   - 浏览器会弹出授权页（若提示“此应用未经 Google 验证”，点左下角 **高级 → 前往 AI-Studio（不安全）** 即可，因为这是你自己建的私人应用）。
   - **权限透明说明**：`drive-auth` 请求你自建私人 OAuth 应用的 `https://www.googleapis.com/auth/drive` 权限，以便在 Google Drive 查找/自动创建你的私有 `AI-Studio/` 目录并查询容量配额；长期 `refresh_token` **仅留在你本机的 `secrets/` 目录**，Colab 运行时仅接收内存级 1 小时短效令牌，且默认绝不会写入他人共享的同名文件夹（如需复用自定义目录 ID 可显式设置环境变量 `AI_STUDIO_DRIVE_ROOT_ID`）。
   - 验证通过后会自动在你的 Google Drive 根目录创建 `AI-Studio/` 文件夹，从此全自动归档作品、模型去重与 LoRA 跨会话记忆全部解锁！

---

## ❓ 常见问题与排障锦囊（FAQ）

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
<summary><strong>2. 晚高峰启动 <code>L4</code> / <code>A100</code> 报 <code>HTTP 503</code> 抢不到卡怎么办？</strong></summary>

- **Illustrious XL**：直接用 `--gpu T4`（几乎随时秒出，仅 `1.07 CU/hr`）；
- **MOSS-Image / Krea 2 / Qwen-Image-2.1**：用 `--gpu T4 --high-mem`（51 GB 系统内存 + 15.36 GB 显存，三者均已实机验证零 OOM 稳跑，仅 `1.27 CU/hr`）；
- **MiniMax H3 Video**：建议在北京时间白天（欧美低谷期）使用 `A100` 或 `G4`（注意 `G4` 标配高内存，不要附加 `--high-mem`）。
</details>

<details>
<summary><strong>3. 之前在浏览器开过 Colab，现在启动报 <code>HTTP 412</code> 怎么办？</strong></summary>

运行一次内置的孤儿实例精准清理即可：
```bash
.venv\Scripts\ai-studio.exe clean-orphans
```
`ai-studio start` 默认也会在开卡前自动执行一次孤儿清理。
</details>

<details>
<summary><strong>4. 如何确保我下线后绝对不会继续扣 Compute Units？</strong></summary>

有三重保障：① 在网页右上角点红色 **「安全停机」**；② 终端按 `Ctrl+C` 或运行 `ai-studio stop`（必须看到 `燃速已归零 (0.00/hr)`；若遇网络异常查询失败会明确报错，绝不误报归零）；③ 即使断网忘关，Colab VM 内置独立 Watchdog 默认空闲 **15 分钟** 或满 **2 小时** 自动归档并调用 `google.colab.runtime.unassign()` 释放显卡。
</details>

---

## 🏗️ 项目目录结构

```text
stardust-atelier/
├── profiles/                  # 6 大模型独立 Profile（含精确 SHA-256 校验与显存自适应规则）
├── scripts/
│   ├── install-windows.cmd    # Windows 小白双击一键安装与自检脚本
│   ├── AI-Studio.cmd          # Windows 中文一键总入口菜单（选模型/手机直连/查余额/停机）
│   ├── dot_setup.sh           # Linux / ChatGPT Dot / Muse 云电脑一键初始化脚本
│   └── start-*.cmd            # 各模型单点快捷启动脚本与停机脚本
├── src/ai_studio/
│   ├── cli.py                 # 统一 CLI（start/stop/status/desktop/preview-studio/drive-auth）
│   ├── controller.py          # Colab 调度、免 Drive 降级试跑、预算门禁、孤儿清理与手机安全隧道
│   ├── drive_api.py           # 纯标准库 Google Drive v3 PKCE OAuth 与短效访问令牌租约
│   ├── drive_sync.py          # 自有根目录自动解析、SHA-256 去重与断点续传归档
│   ├── vm_boot_script.py      # Colab VM 引导器（8 线程直下 + 跨会话恢复 + 独立自毁 Watchdog）
│   ├── vm_kit_node.py         # ComfyUI 同源扩展（/studio/、强口令门禁、WD14 CPU 反推、LoRA 云端直装）
│   ├── *_workflow.py          # 6 大模型原生零第三方节点 API 与 App Mode 工作流生成器
│   ├── prompt_studio/         # 统一语义草稿 IR、6 模型编译器、117+ LoRA 图鉴与 Civitai/HF 实时搜索
│   └── studio_web/            # 零构建链原生 ES Modules Studio v4.6 前端与 33 张真机预览图
├── workflows/                 # 导出的 ComfyUI App Mode JSON
├── docs/                      # 手机 AI 助理云电脑接入指南与提示词导演规范
├── tests/                     # 66 项本地纯 CPU 单元测试（无需 GPU 即可全量回归）
└── THIRD_PARTY_NOTICES.md     # 上游开源项目与模型许可证致谢
```

---

## 🔐 安全与合规说明

- 长期 Google Drive `refresh_token` 仅保存在本地控制面 `secrets/` 目录，Colab VM 内仅接收内存级 1 小时短效 `access_token`。
- 手机直连模式在服务端最前置挂载 192 位强口令门禁与单 IP 防爆破限速，停机自动销毁隧道，不暴露无保护的 ComfyUI 端口。
- 请严格遵守 Google Colab 服务条款及各开源模型权重对应的许可证条款。

---

## 📄 License

本项目源代码基于 **[MIT License](LICENSE)** 开源。上游参考项目、词库与运行时动态拉取模型的版权及许可证说明请见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
