# 🎨 AI Studio Colab (`ai-studio-colab`)

> **零基础、零 WSL2、零 Docker、零付费域名与常驻 VPS 的个人云端多模型 AI 创作平台**  
> ComfyUI 原生零第三方节点架构 × Google Colab 按需 GPU 算力 × Google Drive 持久化资产仓库 × **全网中文搜 LoRA 云端高速直下** × **手机 AI 助理（ChatGPT Dot / Muse）一句话远控** × **Studio v4.6 三步出大片工作台**

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![ComfyUI Native](https://img.shields.io/badge/ComfyUI-Native_Nodes_Only-7c6cff.svg)](https://github.com/comfyanonymous/ComfyUI)
[![Tests](https://img.shields.io/badge/Unit_Tests-66%20Passed-brightgreen.svg)](tests/)

---

## ✨ 为什么做这个项目？

很多想在云端用 ComfyUI 跑最新开源模型的玩家，往往会卡在四道高墙上：
1. **环境太重**：动辄要求 WSL2 + Docker + 买域名配 Cloudflare + 租常驻 VPS，还要手动配几十个极易版本冲突的第三方 ComfyUI 节点。
2. **模型和 LoRA 折腾死人**：每个模型动辄 15~35 GB，用本地代理下载再上传慢到怀疑人生；逛 Civitai / Hugging Face 想装个新 LoRA 还得手动下、手动找目录、手动配触发词和预览图，混放不同架构还会直接报错。
3. **算力白烧**：忘关 Colab GPU 烧光 Compute Units，或者每次开机重新传权重、重复配置环境。
4. **提示词难写 & 手机不方便用**：打开原生 ComfyUI 满屏连线和英文标签极其劝退；电脑一关机手机就没法随时画图。

**`ai-studio-colab`** 用纯 Python 跨平台控制面（原生 Windows 11 & Linux 通用）把这些痛点一次性彻底解决：

- **🪶 极简零侵入架构**：只需 `uv + Python 3.12 + 系统自带 OpenSSH`。不装 WSL2、不装 Docker、不买域名、不租常驻服务器；Windows 提供双击一键安装脚本，完全绕过 PowerShell 策略拦截。
- **🧩 一体化 LoRA 云端直下生态（核心亮点）**：内置 **117 款免登录核验中文 LoRA 图鉴** + **Civitai & Hugging Face 全网实时中文搜 LoRA 商店** + **粘贴任意 `.safetensors` 直链云端高速直下**；不走本机流量、自动按架构隔离、自动校验并永久归档 Google Drive，还能**一键把你画出的满意成片设为该 LoRA 的真实封面**，跨会话开机自动恢复！
- **🚀 8 线程机房直下 + 零配置试玩 / Google Drive 持久化双轨**：**无需配置 Google Cloud OAuth 也能 3 分钟先直接开卡试跑**（权重由 Colab 机房 8 线程直下 Hugging Face，~700 MB/s 不走本地代理流量）；接上 Google Drive 后更可自动 SHA-256 去重归档底模、LoRA、作品与个人封面，共享 VAE 零重复存储。
- **🤖 手机 AI 助理一句话操控（ChatGPT Dot / Muse 等云电脑 Agent）**：电脑彻底关机、无需常驻 VPS！躺在床上在手机聊天框发一句“开台 T4 画二次元”，助理自动查余额、清孤儿、拉起 Colab GPU 并吐出 192 位强口令 HTTPS 直达链接；画完说一句“停机”即刻释放显卡并回报燃速归零 `0.00/hr`。
- **📱 免账号 192 位强口令手机直连**：开启 `--mobile` 自动启动免注册临时 HTTPS 隧道，并前置全站 192 位会话强口令门禁（无口令返回 `401`、`HttpOnly; Secure` Cookie 自动洗掉 URL Token、停机隧道永久作废），与 iOS 代理工具（如 Shadowrocket）零 VPN 冲突；也支持 Tailscale 私有网模式（`--mobile-mode tailscale`）。
- **🛡️ 防烧钱双保险 + 一键隐私模式**：本地预算门禁（日/月 CU 上限、余额底线、`[?]` 孤儿实例自动释放防 `HTTP 412`）+ Colab VM 独立 Watchdog（默认空闲 15 分钟 / 单次 2 小时自动归档释放 GPU）；开启隐私模式时**零上传 Drive + 下载自动剥离 PNG 提示词元数据 + 一键清空云端缓存**。

---

## 🖼️ 实机效果对比（Studio v4.6 内置真机实拍）

以下 33 张内置示例图均由本平台在 Google Colab 实机直接渲染生成：

| 普通基础直出（无画风外挂） | Studio v4.6（审美外挂 + 精致模式 Hires） |
| :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/compare_before_plain.webp" width="320" alt="Before" /> | <img src="src/ai_studio/studio_web/previews/compare_after_master.webp" width="320" alt="After" /> |

| 顶级画师串混搭（零显存开销） | 电影氛围范例 | 幻想古风范例 | 丝绒质感立绘 |
| :---: | :---: | :---: | :---: |
| <img src="src/ai_studio/studio_web/previews/artist_mix_rella_mika.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/showcase_rainy_neon.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/showcase_snow_shrine.webp" width="200" /> | <img src="src/ai_studio/studio_web/previews/style_velvet_skin_glamour.webp" width="200" /> |

---

## 🧩 杀手级特色一：全网中文搜 LoRA + 云端高速直下 & 跨会话永久记忆

普通玩家玩 ComfyUI 最头疼的就是找 LoRA、下 LoRA、怕下错底模架构、以及下次换机全部丢光。Studio v4.6 直接在网页工作台里内置了一套完整的 **LoRA 云端商店与持久化流水线**：

1. **117 款免登录核验中文 LoRA 图鉴**：覆盖全部 6 大模型（Illustrious 36 / Anima 19 / MiniMax H3 18 / Krea 2 17 / MOSS 15 / Qwen-2.1 12），全部采用安全的 `.safetensors` 格式（其中扩充的 80 款与主底模权重均内置 64 位 SHA-256 哈希校验，下载后亦自动计算 SHA-256），自带中文说明、推荐权重、触发词一键注入胶囊以及 18+ 预览图毛玻璃保护开关。
2. **🔍 全网实时中文搜 LoRA 商店（Civitai + Hugging Face 双引擎）**：
   - 在工作台直接输**中文关键词**（如「丝袜」「水彩」「旗袍」「厚涂」「写实」「运镜」），内置词库自动翻译并发起实时搜索：Civitai 按底模版本精准过滤，Hugging Face 按当前底模关键词辅助筛选，尽量避免装错架构！
   - 返回官方实拍预览图、下载量、触发词与免登录直装标记；也支持填入个人免费 Civitai API Key（仅内存使用不落盘）解锁需登录的 Civitai 模型，底层下载器自动拦截 HTML 登录页防损坏文件。
3. **☁️ 一键云端高速直下（零本机流量）+ 粘贴安全白名单直链无限扩充**：
   - 点「一键云端安装」或粘贴 `https://huggingface.co` / `https://hf.co` / `https://civitai.com` 的 `.safetensors` 直链（出于安全防 SSRF，仅放行这 3 个可信域名），文件直接由 **Google Colab 机房高速拉取**进 `models/loras/<当前架构>/` 目录，无需经过你电脑本地下载再上传！
   - 若已连接 Google Drive 且未开启隐私模式，安装完成后自动断点续传归档到 `AI-Studio/models/loras/<arch>/`，下次任何设备开机自动从云盘同步回机房，**一装永逸**。
4. **8 动态 LoRA 槽位 + 自设真机实拍封面 + 跨会话记忆**：
   - 支持最多 **8 个同架构 LoRA 动态串联叠加**（滑块支持 `-1.5 ~ +1.5` 双向调节，超 4 个或双主画风温和提醒不拦截）。
   - 画出一张超级满意的成片？点画布下方 **「🖼️ 设为 LoRA 预览图」**，即可把这张真实成片绑定为对应 LoRA 的自定义封面，与卡片元数据（`user_lora_cards.json`）一起永久同步至 Google Drive `AI-Studio/prompt_packs/`！

---

## 🎨 杀手级特色二：Studio v4.6 新手三步出大片 & 高级工作流全家桶

无需懂 ComfyUI 节点连线（右上角仍保留「节点画布 ↗」随时切回专业原生画布）：

- **双模式渐进界面**：默认 **「✨ 新手极简」**（① 画什么 → ② 什么感觉 → ③ 画幅与隐私），顶栏一键切换 **「⚙️ 专家全控」** 展开 Steps / CFG / Seed / 负面提示词 / 实时编译透视 / 像素二采与蒙版局绘。
- **4 大零门槛起步入口**：
  - **✨ 抄大佬范例**：16 套真机实拍大片（私密纯欲 / 电影氛围 / 幻想古风）一键复刻；
  - **🍱 自由多选积木工坊**：6 维度任意多选、可跳过、支持追加/替换，内置直搜 38K 开源词库；
  - **🧲 拖图偷提示词 + 纯 CPU 0 显存 WD14 v3 反推**：纯内存解析 A1111 / Civitai / ComfyUI / NovelAI 原图元数据；对无元数据压缩图可按需拉起纯 CPU ONNX `wd-swinv2-tagger-v3` 智能反推（0 MB GPU 显存占用、推完即卸、支持勾选追加不覆盖原稿）；
  - **👤 406 动漫角色库**：角色外貌与服装默认解耦，换角色不破坏画风和场景，自带 10 步撤销/重做栈与 `{a|b|c}` 动态抽卡语法。
- **零显存顶级画师串混搭**：内置 8 组经典画师权重串，不占显存免 LoRA 即可瞬间换大师笔触，编译器自动适配 Anima（保留 `@`）与 Illustrious（去 `@`）。
- **原生零第三方节点高级工作流（A–F）**：
  - **工作流 B（像素空间跨模型二采）**：原架构 VAE 解码至像素空间 → `Krea 2 Raw (denoise=0.30)` 重编码精修，画布自带 **「↔️ 原图 vs 二采左右拖拽对比滑块」**；
  - **工作流 C（破次元壁多图融合）**：`Qwen-Image-2.1` 支持最多 **10 张参考图**拖拽排序，用中文写「保留图1二次元动漫角色画风，自然融入图2真实咖啡馆」即可出图；
  - **工作流 D（HTML5 蒙版局部重绘）**：网页自带画笔涂抹蒙版，底层调用原生 `SetLatentNoiseMask`，未涂区 100% 像素级保真；
  - **工作流 F（按需 1.4× 单图高清精修）**：成品一键设为底图做高清晰度细节精修。

---

## 🤖 杀手级特色三：用手机 AI 助理（ChatGPT Dot / Muse）一句话操控画室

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

- **全系原生 `--json` 机器可读契约**：`status` / `clean-orphans` / `start` / `stop` 全输出结构化 JSON，精准返回 `mobile_entry_url`、`burn_rate_zero_confirmed` 与 `cu_spent_measured`。
- **职责边界清晰**：平时不强制经 LLM 改写或审查你的提示词；只有当你主动把中文脑洞交给助理时，助理才按 [docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md](docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md) 充当“提示词导演”吐出标准块供你一键粘贴。
- **完整部署模板**：见 [ASSISTANT_README.md](ASSISTANT_README.md) 与 [docs/CLOUD_ASSISTANT_GUIDE.md](docs/CLOUD_ASSISTANT_GUIDE.md)。

---

## 🧠 支持的六大模型家族（全系 ComfyUI 原生零第三方节点）

所有权重均在运行时按需从 Hugging Face / Civitai 云端直下，**本仓库不包含任何模型权重**，LoRA 按 `models/loras/<arch>/` 严格隔离。

| 模型家族 | 定位与特点 | 推荐 Colab GPU | 实测耗时参考 |
| :--- | :--- | :--- | :--- |
| **Illustrious XL** (`WAI v17.0`) | 二次元角色与社区 LoRA 生态标杆，Clip Skip -2 + 多 LoRA + Hires | `T4`（最省钱 `1.07 CU/hr`） | 18 步热态 ~18s |
| **Anima** | 2B 轻量高速二次元（Turbo 10 步 / Aesthetic 30 步），与 Krea 2 共享 VAE | `L4` / `A100` | L4 10 步热态 ~6s |
| **MOSS-Image** (`DeBand INT8`) | Apache-2.0，原生听懂流利中文长句与精准中英文招牌写字 | `T4 High-RAM` / `L4` | T4 High-RAM 10 步 ~61s |
| **Krea 2** (`Turbo / Raw INT8`) | 12B DiT 电影级写实摄影光影 & 跨模型像素空间二采精修主力 | `T4 High-RAM` / `L4` | T4 High-RAM Turbo 8 步 ~48s |
| **Qwen-Image-2.1** (`Omni INT8`) | 社区版多图融合（最多 10 图）、指令改图与二次元破次元壁融合 | `T4 High-RAM` / `L4` | T4 High-RAM 8 步 ~60s |
| **MiniMax H3 Video** *(实验/高阶卡)* | 33B 单流音视频同步生成 + 32kHz 立体声（T2V / I2V / FL2V / Ref2V） | `A100` / `G4` / `L4` | 需错峰高显存卡 |

> 详细选型依据、权重哈希与许可证审计见 [MODEL_SELECTION_REPORT.md](MODEL_SELECTION_REPORT.md)。

---

## 🚀 保姆级复刻指南（普通玩家零卡壳上车）

> **前置准备**：一台 Windows 11 或 Linux 电脑 + 一个 **Google Colab** 账号（推荐 Colab Pro 以使用 `T4 High-RAM / L4` 与更高额 Compute Units）。

### 第一步：一键安装（无需配置 WSL2 / Docker）

```bash
git clone https://github.com/midroadreaper/ai-studio-colab.git
cd ai-studio-colab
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

浏览器自动打开 `http://127.0.0.1:8199/studio/`，你可以直接先免费体验 38K 词库、406 角色库、117 款中文 LoRA 图鉴和全网搜 LoRA 商店！

### 第三步：登录 Google Colab（只需做 1 次）

在终端运行一次余额查询，它会自动弹出 Google 官方浏览器登录页完成 OAuth 授权（绝不接触密码）：

```bash
# Windows
.venv\Scripts\colab.exe usage
# Linux / 无头云电脑
PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring .venv/bin/colab usage
```

看到输出 `Current balance: xxx compute units` 即表示 Colab 授权成功！

### 第四步（二选一）：3 分钟直接开画 vs 解锁 Google Drive 永久归档

#### 🟢 路径 A：3 分钟极速开画（先不配 Google Cloud 也能直接玩！）

直接双击 **`scripts/AI-Studio.cmd`** 选 `[1]`（Illustrious XL · 省钱 T4），或运行：

```bash
# Windows
.venv\Scripts\ai-studio.exe desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile
# Linux / macOS
.venv/bin/ai-studio desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile
```

- 系统检测到尚未配置 Drive OAuth 时，会**自动以「纯 Colab 零配置试玩模式」启动**：模型和你在商店点装的 LoRA 都会由 Colab 机房直下，画完直接从网页点下载保存，按 `Ctrl+C` 或点网页右上角「安全停机」立即释放 GPU 归零燃速！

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

有三重保障：① 在网页右上角点红色 **「安全停机」**；② 终端按 `Ctrl+C` 或运行 `ai-studio stop`（必须看到 `燃速已归零 (0.00/hr)`）；③ 即使断网忘关，Colab VM 内置独立 Watchdog 默认空闲 **15 分钟** 或满 **2 小时** 自动归档并调用 `google.colab.runtime.unassign()` 释放显卡。
</details>

---

## 🏗️ 项目目录结构

```text
ai-studio-colab/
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
│   ├── drive_sync.py          # 自动根目录解析、SHA-256 去重与断点续传归档
│   ├── vm_boot_script.py      # Colab VM 引导器（8 线程直下 + 独立自毁 Watchdog）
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
