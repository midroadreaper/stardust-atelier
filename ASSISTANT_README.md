# ✨ 星尘画室（Stardust Atelier）— 手机个人 AI 助理（ChatGPT Dot / Muse 等）一键入驻与调度说明书

> **适用对象**：支持在 Linux 云电脑中执行 shell 命令的手机个人 AI 助理（如 **ChatGPT Dot**、**Muse**、OpenClaw 或其他个人云端 Agent）。  
> 按下面 3 步完成一次部署后，即可在手机聊天中用自然语言随时启停云端 AI 画室（电脑完全关机、无需常驻 VPS）。

---

## 第一步：全自动安装

将本仓库克隆或解压至持久化目录（例如 `~/AI-Studio`）并运行初始化脚本：

```bash
cd ~/AI-Studio
bash scripts/dot_setup.sh
```

脚本会自动通过 `uv` 创建 Python 3.12 环境、安装无头密钥环 `keyrings.alt`，并运行全套本地单元测试验证环境完好。

---

## 第二步：一次性个人授权（严禁索要或记录密码）

1. **Google Colab 授权（无头复制粘贴授权码）**：
   运行以下命令打印 Google 官方授权链接，由用户在浏览器同意后粘贴授权码回终端即可持久化保存：
   ```bash
   PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring ~/AI-Studio/.venv/bin/colab usage
   ```
2. **Google Drive 归档授权（可选）**：
   将用户本机通过 `ai-studio drive-auth --client secrets/gdrive_client.json` 生成的 `gdrive_main_oauth.json` 放置于：
   `~/AI-Studio/secrets/gdrive_main_oauth.json`（并执行 `chmod 600`）。
   - 若暂不配置该文件，系统会自动降级为纯 Colab 零配置试玩模式（权重走 HF 直下，不上传云盘）。
   - 配置后，系统会自动在已授权账号的 Google Drive 根目录查找或新建自有 `AI-Studio/` 文件夹（也支持通过环境变量 `AI_STUDIO_DRIVE_ROOT_ID` 显式指定）。
3. **验证就绪（零算力消耗）**：
   ```bash
   ~/AI-Studio/.venv/bin/ai-studio status --json
   ```

---

## 第三步：日常一句话调度命令（全系支持 `--json`）

### 1. 查余额与运行状态（每次启动前必查）
```bash
~/AI-Studio/.venv/bin/ai-studio status --json
```
- 确认 `cu_balance >= 5.0`；若发现未登记 `[?]` 孤儿实例，先执行 `~/AI-Studio/.venv/bin/ai-studio clean-orphans --json` 释放防 412。

### 2. 启动画室并返回手机强口令直达链接
- **Illustrious XL（WAI v17.0 二次元主力 · `T4` 省钱秒连）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --no-tunnel --mobile --json
  ```
- **MOSS-Image（原生流利中文长句与精准写字 · `T4 High-RAM` 或 `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile moss-image --gpu T4 --high-mem --session ai-studio-moss --no-tunnel --mobile --json
  ```
- **Krea 2（写实摄影光影 & 像素空间二采 · `T4 High-RAM` 或 `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile krea-2 --gpu T4 --high-mem --session ai-studio-krea2 --no-tunnel --mobile --json
  ```
- **Qwen-Image-2.1 社区版（多图融合 / 改图 / 破次元壁 · `T4 High-RAM` 或 `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile qwen-image-2.1 --gpu T4 --high-mem --session ai-studio-qwen21 --no-tunnel --mobile --json
  ```
- **Anima（轻量二次元主力 · `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile anima --gpu L4 --session ai-studio-anima --no-tunnel --mobile --json
  ```
- **隐私模式（不上传至 Google Drive）**：命令末尾附加 `--no-archive`。
- 启动成功后，直接把返回 JSON 中的 **`mobile_entry_url`** 发给用户手机浏览器打开（内置 192 位强口令锁，进页后自动写入 `HttpOnly; Secure` Cookie 并清除地址栏 Token）。

### 3. 安全停机并确认燃速归零
```bash
~/AI-Studio/.venv/bin/ai-studio stop --json
```
向用户汇报 `burn_rate_zero_confirmed`（确认为 `true`）、`cu_spent_measured` 和 `cu_after`。

---

## 安全红线
1. 未经用户明确同意，严禁擅自升档至 `A100 / G4 / H100` 等高消耗 GPU。
2. 禁止在任何日志或聊天回复中打印 `gdrive_main_oauth.json` 内容或 OAuth Token。
3. 严禁多账号自动轮换规避平台限制，严禁自动购买算力。
