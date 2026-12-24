# 🎨 AI Studio Colab (`ai-studio-colab`)

> **零基础、零 WSL2、零 Docker、零付费域名与常驻 VPS 的个人云端多模型 AI 创作平台**  
> ComfyUI 原生零第三方节点架构 × Google Colab 按需 GPU 算力 × Google Drive 持久化资产仓库 × **手机 AI 助理（ChatGPT Dot / Muse）一句话远控** × **Studio v4.6 三步出大片工作台**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![ComfyUI Native](https://img.shields.io/badge/ComfyUI-Native_Nodes_Only-7c6cff.svg)](https://github.com/comfyanonymous/ComfyUI)
[![Tests](https://img.shields.io/badge/Unit_Tests-61%20Passed-brightgreen.svg)](tests/)

---

## ✨ 为什么做这个项目？

很多想在云端用 ComfyUI 跑最新开源模型的玩家，往往会卡在三道高墙上：
1. **环境太重**：动辄要求 WSL2 + Docker + 买域名配 Cloudflare + 租常驻 VPS，还要手动配几十个容易冲突的第三方 ComfyUI 节点。
2. **算力白烧**：忘关 Colab GPU 烧光 Compute Units，或者每次开机重新从本地传几十 GB 权重。
3. **提示词难写**：打开原生 ComfyUI 一堆连线和英文标签，新手上手极其劝退。

**`ai-studio-colab`** 用纯 Python 跨平台控制面（原生 Windows 11 & Linux 通用）把这些痛点一次性解决：

- **🪶 极简零侵入架构**：只需 `uv + Python 3.12 + 系统自带 OpenSSH`。不装 WSL2、不装 Docker、不买域名、不租常驻服务器。
- **🚀 8 线程机房直下 + Google Drive 持久化去重**：权重直接在 Colab 机房高速拉取、SHA-256 校验后自动归档至你的 Google Drive，共享 VAE 自动去重，后续开机秒连免重传。
- **📱 免账号 192 位强口令手机直连**：开启 `--mobile` 自动在 Colab 内启动免注册临时 HTTPS 隧道，并前置全站 192 位会话口令门禁（无口令返回 `401`、`HttpOnly; Secure` Cookie 自动洗掉 URL Token、停机隧道永久作废），与 iOS 代理工具零冲突；也可选 Tailscale 私有网模式（`--mobile-mode tailscale`）。
- **🤖 手机 AI 助理一句话操控（ChatGPT Dot / Muse 等云电脑 Agent）**：电脑完全关机、无需常驻 VPS！将纯 Python 控面部署到自带云电脑的手机 AI 助理后，躺在床上发一句“帮我开个 T4 二次元画室”，助理自动查余额、清孤儿、拉起 Colab GPU 并吐出 192 位强口令手机直达链接；画完说一句“停机”即刻释放显卡并回报燃速归零 `0.00/hr`。
- **🛡️ 防烧钱双保险护栏**：本地预算门禁（单日/单月 CU 上限、余额底线、`[?]` 孤儿实例自动清理防 HTTP 412）+ Colab VM 内部独立 Watchdog（默认空闲 15 分钟 / 单次 2 小时自动归档并释放 GPU 归零燃速）。
- **🔒 一键隐私模式**：关闭自动归档时做到**零上传 Drive + 下载自动剥离 PNG 提示词元数据 + 一键清空云端临时文件**。

---

## 🖼️ 实机效果对比（Studio v4.6 内置真机实拍）

所有预览图均由本平台在 Google Colab 实机直接渲染生成：

| 普通基础直出（无画风外挂） | Studio v4.6（审美外挂 + 精致模式 Hires） |
| :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/compare_before_plain.webp" width="320" alt="Before" /> | <img src="src/ai_studio/studio_web/previews/compare_after_master.webp" width="320" alt="After" /> |

| 顶级画师串混搭（零显存开销） | 电影氛围范例 | 幻想古风范例 | 丝绒质感立绘 |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/artist_mix_rella_mika.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/showcase_rainy_neon.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/showcase_snow_shrine.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/style_velvet_skin_glamour.webp" width="200" /> |

---

## 🧠 支持的六大模型家族（全系 ComfyUI 原生零第三方节点）

所有模型权重均在运行时由 Colab 按需从 Hugging Face / Civitai 云端直下，**本仓库不包含任何模型权重**，严格按架构隔离 LoRA 目录（`models/loras/<arch>/`）。

| 模型家族 | 定位与特点 | 推荐 Colab GPU | 工作流支持 |
| :--- | :--- | :--- | :--- |
| **Illustrious XL** (`WAI v17.0`) | 二次元角色与社区 LoRA 生态标杆，Clip Skip -2 + 多 LoRA + Hires | `T4` / `L4` | 文生图 / 二采 / 蒙版局绘 / 高清 |
| **Anima** | 2B 轻量高速二次元（Turbo 10 步 / Aesthetic 30 步），与 Krea 2 共享 VAE | `L4` / `A100` | 文生图 / 角色 LoRA / 高清 |
| **MOSS-Image** (`DeBand INT8`) | Apache-2.0，原生听懂流利中文长句与精准中英文招牌写字 | `T4 High-RAM` / `L4` | 中文自然语言文生图 / 二采 / 局绘 |
| **Krea 2** (`Turbo / Raw INT8`) | 12B DiT 电影级写实摄影光影 & 跨模型像素空间二采精修主力 | `T4 High-RAM` / `L4` | 写实摄影 / 像素二采 / 蒙版局绘 |
| **Qwen-Image-2.1** (`Omni INT8`) | 社区版多图融合（最多 10 图）、指令改图与二次元破次元壁融合 | `T4 High-RAM` / `L4` | 文生图 / 多图融合 / 指令改图 |
| **MiniMax H3 Video** *(实验/高阶卡)* | 33B 单流音视频同步生成 + 32kHz 立体声（T2V / I2V / FL2V / Ref2V） | `A100` / `G4` / `L4` | 视频生成（需错峰高显存卡） |

> 详细选型依据、权重哈希与许可证审计见 [MODEL_SELECTION_REPORT.md](MODEL_SELECTION_REPORT.md)。

---

## 🤖 核心亮点：用手机 AI 助理（ChatGPT Dot / Muse）一句话操控画室

不想为了手机随时生图而让家用电脑 24 小时开机，也不想花钱租常驻 VPS 维护服务器？  
本项目采用 **「控制面极简纯 Python + 算力按需在 Colab + 资产全落 Google Drive」** 的无状态设计，天然适配 **ChatGPT Dot、Muse** 等自带独立 Linux 云电脑的个人 AI 助理：

```mermaid
sequenceDiagram
    actor User as 📱 手机上的你（PC 已关机）
    participant Agent as 🤖 手机 AI 助理（ChatGPT Dot / Muse 云电脑）
    participant Colab as ⚡ Google Colab GPU（按需拉起）
    participant Drive as ☁️ Google Drive 持久化仓库

    User->>Agent: 「查下余额，帮我开个 T4 画二次元」
    Agent->>Colab: ai-studio status --json & clean-orphans --json
    Agent->>Colab: ai-studio start --profile illustrious-xl --gpu T4 --no-tunnel --mobile --json
    Colab->>Drive: 校验/拉取已归档权重、LoRA 与个人配方（免重复上传）
    Colab-->>Agent: 返回 JSON { mobile_entry_url（含 192 位强口令）}
    Agent-->>User: 发回一键直达 HTTPS 链接
    User->>Colab: 手机 Safari 直接打开 Studio v4.6 出图（与 iOS 代理零冲突）
    Colab->>Drive: 自动归档成片与自定义 LoRA 封面（隐私模式则零上传）
    User->>Agent: 「画完了，停机」
    Agent->>Colab: ai-studio stop --json
    Colab-->>Agent: burn_rate_zero_confirmed: true, cu_after
    Agent-->>User: 「已释放 GPU，燃速归零 0.00/hr，剩余 XX CU」
```

### 为什么这套「手机 AI 助理 + 云电脑控面」极其好用？
1. **真正零常驻成本**：电脑关机、不买 VPS、不买域名；AI 助理自带的云电脑仅作极轻量控制面，GPU 仅在你实际画图的那十几分钟开机计费。
2. **全系原生 `--json` 机器可读契约**：`status`、`clean-orphans`、`start`、`stop` 全部输出结构化 JSON（含 `cu_balance`、`mobile_entry_url`、`burn_rate_zero_confirmed`、`cu_spent_measured`），AI 助理不会解析错乱，也支持自动检测并清理 `[?]` 孤儿实例防 `HTTP 412`。
3. **无头 Linux 持久化授权**：通过 `scripts/dot_setup.sh` 自动配置 `keyrings.alt` 文件密钥环，Colab 只需在手机点一次浏览器授权码、Drive 只需放入 `secrets/gdrive_main_oauth.json`（`chmod 600`），以后永久记住登录态。
4. **职责边界清晰、绝不越权**：
   - **不强制经 LLM 润色或审查提示词**：日常由你在网页 `/studio/` 自由输入；只有当你主动丢一段中文脑洞让助理当“提示词导演”时，助理才按 [docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md](docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md) 输出带 `Positive:` / `Negative:` 的标准块，让你一键粘贴装填。
   - **严格防烧钱红线**：默认锁定 `T4 / T4 High-RAM / L4`，禁止助理未经确认擅自升档 `A100 / G4 / H100`；即使忘了喊停机，Colab VM 内部 15 分钟空闲 Watchdog 也会自动归档并自毁停机。

> 完整的一键入驻脚本与可以直接贴给 ChatGPT Dot / Muse 的指令模板，见 [ASSISTANT_README.md](ASSISTANT_README.md) 与 [docs/CLOUD_ASSISTANT_GUIDE.md](docs/CLOUD_ASSISTANT_GUIDE.md)。

---

## 🛠️ Studio v4.6 核心功能一览

- **新手极简 / 专家全控双模式**：默认三步出大片（① 画什么 → ② 什么感觉 → ③ 画幅与隐私），一键切换专家全控展开 Steps / CFG / Seed / 负面提示词 / 实时编译透视 / 像素二采与 HTML5 局部重绘蒙版画笔；同时保留右上角一键跳入原生 ComfyUI 节点画布。
- **38,199 条 MIT 双语词库 + 406 角色库**：自动合并 `tagcomplete` 与 `prompt-workbench`（MIT），角色外貌与服装解耦，换角色不破坏画风与光影，支持 10 步撤销/重做与 `{a|b|c}` 动态抽卡语法。
- **117 款中文 LoRA 图鉴 + Civitai/HF 全网实时中文搜 LoRA 商店**：内置中文自动翻译检索并按当前底模严格过滤防装错；支持一键云端直下归档、最多 **8 动态 LoRA 槽位**、触发词一键注入、自设成片封面，并通过 Google Drive `AI-Studio/prompt_packs/` 跨会话永久记忆。
- **拖图偷提示词 + 纯 CPU 零显存 WD14 v3 反推**：纯内存解析 A1111 / ComfyUI / NovelAI 原图元数据，无元数据图可按需启用纯 CPU ONNX `wd-swinv2-tagger-v3` 反推标签（0 MB GPU 显存占用，用完即卸）。
- **高级组合工作流**：原生零第三方节点实现 **像素空间跨模型二采**（含左右拖拽对比滑块）、**HTML5 蒙版局部重绘**、**1.4× 单图高清精修** 与 **多参考图破次元壁融合**。

---

## ⚡ 快速上手（Windows 11 / Linux）

### 1. 环境安装（仅需 Python 3.12+ 与 `uv`）

```bash
git clone https://github.com/midroadreaper/ai-studio-colab.git
cd ai-studio-colab
uv venv --python 3.12 .venv
```

- **Windows PowerShell**：
  ```powershell
  .\.venv\Scripts\Activate.ps1
  uv pip install -e ".[dev]"
  pytest -q
  ```
- **Linux / 云电脑**：
  ```bash
  bash scripts/dot_setup.sh
  ```

### 2. 零算力先逛一遍工作台界面（0 CU）

无需登录任何账号，立即在本地浏览器体验完整 **Studio v4.6** 交互界面：

```bash
ai-studio preview-studio
```

### 3. 一次性个人账号授权（全程浏览器 OAuth，绝不接触密码）

1. **Google Colab 授权**（需 Google Colab 账号，建议 Colab Pro）：
   ```bash
   # Windows
   .venv\Scripts\colab.exe usage
   # Linux
   PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring .venv/bin/colab usage
   ```
2. **Google Drive 持久化归档授权**：
   - 在 Google Cloud Console 创建一个自用的 Desktop App OAuth Client JSON，保存到 `secrets/gdrive_client.json`（该目录已被 `.gitignore` 严格排除）。
   - 运行本机 PKCE 授权流生成 `secrets/gdrive_main_oauth.json`：
     ```bash
     ai-studio drive-auth --client secrets/gdrive_client.json
     ```
   - 首次启动时会自动在你的 Google Drive 根目录查找或创建 `AI-Studio/` 目录结构（也可通过环境变量 `AI_STUDIO_DRIVE_ROOT_ID` 显式指定）。

### 4. 一键启动与安全停机

- **Windows 推荐**：直接双击 [scripts/AI-Studio.cmd](scripts/AI-Studio.cmd) 中文总入口菜单，按编号选择模型、电脑/手机访问方式、查余额或一键停机。
- **命令行方式**：
  ```bash
  # 启动 Illustrious XL (T4 省钱主力) + 本机隧道 + 手机 192 位强口令直连
  ai-studio desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile

  # 启动 Qwen-Image-2.1 多图破次元壁 (T4 High-RAM)
  ai-studio desktop --profile qwen-image-2.1 --gpu T4 --high-mem --session ai-studio-qwen21 --mobile

  # 查算力与运行状态
  ai-studio status --json

  # 随时安全停机并确认燃速归零 (0.00/hr)
  ai-studio stop --json
  ```

> 想在电脑关机后通过云端 AI 助理在手机聊天里一句话启停画室？请查看 [ASSISTANT_README.md](ASSISTANT_README.md) 与 [docs/CLOUD_ASSISTANT_GUIDE.md](docs/CLOUD_ASSISTANT_GUIDE.md)。

---

## 🏗️ 项目目录结构

```text
ai-studio-colab/
├── profiles/                  # 6 大模型独立 Profile（含精确 SHA-256 校验与显存自适应规则）
├── scripts/                   # Windows 一键总菜单 AI-Studio.cmd、各模型快捷脚本与 Linux dot_setup.sh
├── src/ai_studio/
│   ├── cli.py                 # 统一 CLI（start/stop/status/desktop/preview-studio/drive-auth）
│   ├── controller.py          # Colab 调度、预算门禁、孤儿清理、OpenSSH 保活与手机安全隧道
│   ├── drive_api.py           # 纯标准库 Google Drive v3 PKCE OAuth 与短效访问令牌租约
│   ├── drive_sync.py          # 自动根目录解析、SHA-256 去重与断点续传归档
│   ├── vm_boot_script.py      # Colab VM 引导器（8 线程直下 + 独立自毁 Watchdog）
│   ├── vm_kit_node.py         # ComfyUI 同源挂载扩展（/studio/、强口令门禁、WD14 CPU 反推、LoRA 商店）
│   ├── *_workflow.py          # 6 大模型原生零第三方节点 API 与 App Mode 工作流生成器
│   ├── prompt_studio/         # 统一语义草稿 IR、6 模型编译器、117+ LoRA 图鉴与 Civitai/HF 实时搜索
│   └── studio_web/            # 零构建链原生 ES Modules Studio v4.6 前端与 33 张真机预览图
├── workflows/                 # 导出的 ComfyUI App Mode JSON
├── docs/                      # 云电脑助理接入指南与提示词导演规范
├── tests/                     # 61 项本地纯 CPU 单元测试（无需 GPU 即可全量回归）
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
