# 星尘画室（Stardust Atelier）云电脑接入指南

ChatGPT Dot、Muse 等手机 AI 助理可在 Linux 云电脑上运行与 Windows 端相同的纯 Python CLI `ai-studio`。本地电脑关机时，助理仍可通过 `--json` 查询余额、清理孤儿实例、启动 Studio v4.6 和核实停机结果。

启动后，用户通过带 192 位会话口令的临时 HTTPS 链接访问画室。需要跨会话保留作品和 LoRA 时，可启用 Google Drive 归档。

---

## 1. 初始化云电脑

安装无需 Docker 或付费域名。

```bash
git clone https://github.com/midroadreaper/stardust-atelier.git ~/AI-Studio
cd ~/AI-Studio
bash scripts/dot_setup.sh
```

完成 Colab 授权后，可按需配置 Drive。
1. **Colab 授权（在云电脑终端运行）**：运行 `PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring ~/AI-Studio/.venv/bin/colab usage`，在手机浏览器打开终端输出的 Google 授权链接，同意后将授权码粘贴回终端以保存凭据。
2. **Google Drive 归档（可选）**
   - `ai-studio drive-auth` 使用本地 `127.0.0.1` 浏览器回调，先在本地电脑（Windows/macOS）运行一次 `ai-studio drive-auth --client secrets/gdrive_client.json` 生成 `secrets/gdrive_main_oauth.json`，再把该文件安全传到云电脑的 `~/AI-Studio/secrets/gdrive_main_oauth.json` 并执行 `chmod 600`。
   - 未配置 Drive 时自动进入 Colab 试跑模式。Colab 从 Hugging Face 直接下载权重，文件不上传到云盘。请在停机前通过浏览器下载成品。

---

## 2. 调度命令与返回字段

| 场景 | 命令（前缀 `~/AI-Studio/.venv/bin/`） | 关键返回字段 |
| :--- | :--- | :--- |
| **查算力与运行状态** | `ai-studio status --json` | `active`、`cu_balance`、`estimated_burn_zero`、`orphans` |
| **清理孤儿实例（HTTP 412）** | `ai-studio clean-orphans --json` | `orphans_found`、`released`、`errors` |
| **启动 Illustrious XL（T4）** | `ai-studio start --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 MOSS-Image（T4 High-RAM）** | `ai-studio start --profile moss-image --gpu T4 --high-mem --session ai-studio-moss --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 Krea 2（T4 High-RAM）** | `ai-studio start --profile krea-2 --gpu T4 --high-mem --session ai-studio-krea2 --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 Qwen-Image-2.1（T4 High-RAM）** | `ai-studio start --profile qwen-image-2.1 --gpu T4 --high-mem --session ai-studio-qwen21 --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 Anima（L4）** | `ai-studio start --profile anima --gpu L4 --session ai-studio-anima --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **隐私模式（不传 Drive）** | 上述 `start` 命令末尾加 `--no-archive` | `auto_archive_drive: false`、`mobile_entry_url` |
| **安全停机并确认归零** | `ai-studio stop --json` | `burn_rate_zero_confirmed: true`、`cu_after`、`cu_spent_measured` |

---

## 3. 助理指令模板

```text
请使用 ~/AI-Studio/.venv/bin/ai-studio 管理我的画室，按以下步骤操作。
1. 启动前先执行 `ai-studio status --json` 检查余额（<5 CU 拒绝启动）与孤儿实例。
2. 启动时带上 `--no-tunnel --mobile --json`，未经我同意不得切换到 A100/G4/H100。
3. 启动成功后，将 JSON 中的 `mobile_entry_url` 发给我，用手机浏览器打开。
4. 保留我的提示词原文。仅在我要求转写时参考 `docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md`。
5. 我说「画完了」或「停机」，或会话结束时，立即执行 `ai-studio stop --json`，报告 `burn_rate_zero_confirmed` 和最新的 `cu_after`。
6. 只有查询确认消耗速率归零时才报告停机成功。查询失败时说明尚未确认。
```
