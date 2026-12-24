# 星尘画室（Stardust Atelier）手机 AI 助理操作说明

适用于能在 Linux 云电脑中执行 shell 命令的助理，如 ChatGPT Dot、Muse 和 OpenClaw。完成部署后，用户可在手机聊天中请求启动或停止画室。
控制面运行在云电脑上，本地电脑可以关机，无需常驻 VPS。

---

## 1. 安装

将本仓库克隆或解压至持久化目录（例如 `~/AI-Studio`）并运行初始化脚本：

```bash
cd ~/AI-Studio
bash scripts/dot_setup.sh
```

脚本使用 `uv` 创建 Python 3.12 环境，安装无头环境使用的密钥环 `keyrings.alt`，并运行全部本地单元测试。

---

## 2. 首次授权

由用户在 Google 页面完成授权。不得索要或记录密码。

1. **Google Colab**
   在云电脑终端运行以下命令。用户在浏览器打开输出的 Google 授权链接，同意后将授权码粘贴回终端，凭据保存在云电脑上。
   ```bash
   PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring ~/AI-Studio/.venv/bin/colab usage
   ```
2. **Google Drive 归档授权（可选）**：
   将用户本机通过 `ai-studio drive-auth --client secrets/gdrive_client.json` 生成的 `gdrive_main_oauth.json` 放置于：
   `~/AI-Studio/secrets/gdrive_main_oauth.json`（并执行 `chmod 600`）。
   - 未配置时自动进入 Colab 试跑模式。权重从 Hugging Face 直接下载，文件不上传到 Drive。
   - 配置后，系统会自动在已授权账号的 Google Drive 根目录查找或新建自有 `AI-Studio/` 文件夹（也支持通过环境变量 `AI_STUDIO_DRIVE_ROOT_ID` 显式指定）。
3. **检查状态**（不消耗算力）
   ```bash
   ~/AI-Studio/.venv/bin/ai-studio status --json
   ```

---

## 3. 日常调度（`--json`）

### 1. 查余额与运行状态（每次启动前必查）
```bash
~/AI-Studio/.venv/bin/ai-studio status --json
```
- 确认 `cu_balance >= 5.0` 后再启动。如果有未登记的 `[?]` 孤儿实例，先执行 `~/AI-Studio/.venv/bin/ai-studio clean-orphans --json` 释放实例，减少 HTTP 412 错误。

### 2. 选择模型并启动
- **Illustrious XL（WAI v17.0 二次元 · `T4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --no-tunnel --mobile --json
  ```
- **MOSS-Image（中文长句与文字生成 · `T4 High-RAM` 或 `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile moss-image --gpu T4 --high-mem --session ai-studio-moss --no-tunnel --mobile --json
  ```
- **Krea 2（写实摄影与 像素空间二采 · `T4 High-RAM` 或 `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile krea-2 --gpu T4 --high-mem --session ai-studio-krea2 --no-tunnel --mobile --json
  ```
- **Qwen-Image-2.1 社区版（多图融合 / 改图 / 插画与实景合成 · `T4 High-RAM` 或 `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile qwen-image-2.1 --gpu T4 --high-mem --session ai-studio-qwen21 --no-tunnel --mobile --json
  ```
- **Anima（轻量二次元 · `L4`）**：
  ```bash
  ~/AI-Studio/.venv/bin/ai-studio start --profile anima --gpu L4 --session ai-studio-anima --no-tunnel --mobile --json
  ```
- **隐私模式（不上传至 Google Drive）**：命令末尾附加 `--no-archive`。
- 启动成功后，将 JSON 中的 `mobile_entry_url` 仅发给用户本人。手机浏览器首次访问时，服务端验证链接中的 192 位会话口令，写入 `HttpOnly; Secure` Cookie，再通过重定向清除地址栏中的 Token。

### 3. 安全停机并确认燃速归零
```bash
~/AI-Studio/.venv/bin/ai-studio stop --json
```
向用户报告 `burn_rate_zero_confirmed`、`cu_spent_measured` 和 `cu_after`。只有第一项为 `true` 时才能确认消耗速率已归零。

---

## 操作限制
1. 未经用户明确同意，不得升档至 `A100 / G4 / H100` 等高消耗 GPU。
2. 禁止在任何日志或聊天回复中打印 `gdrive_main_oauth.json` 内容或 OAuth Token。
3. 不得通过自动轮换账号规避平台限制，也不得自动购买算力。
