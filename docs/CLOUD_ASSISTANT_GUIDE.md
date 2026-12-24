# 手机 AI 助理（ChatGPT Dot / Muse 等云电脑）远程接入指南

> **定位**：当本地电脑关机时，由你在云端 Linux 环境中的手机个人 AI 助理（如 **ChatGPT Dot**、**Muse** 等）直接调用与 Windows 端完全同源的纯 Python CLI `ai-studio`（全系支持 `--json` 输出），按需完成**查余额、清孤儿、唤起 Studio v4.6、返回 192 位强口令 HTTPS 手机直达链接、自动归档 Google Drive 并确认释放 GPU 燃速归零**。

---

## 1. 云电脑一次性初始化（纯 Python，零 Docker / 零付费域名）

```bash
git clone https://github.com/midroadreaper/ai-studio-colab.git ~/AI-Studio
cd ~/AI-Studio
bash scripts/dot_setup.sh
```

随后由用户本人完成两项一次性授权：
1. **Colab 授权**：运行 `PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring ~/AI-Studio/.venv/bin/colab usage`，按终端提示完成浏览器授权码登录。
2. **Google Drive 归档授权**：运行 `~/AI-Studio/.venv/bin/ai-studio drive-auth --client <你的 Desktop OAuth client.json> --no-browser`（或安全拷贝本机签好的 `secrets/gdrive_main_oauth.json` 并 `chmod 600`）。

---

## 2. 机器可读调度命令表

| 场景 | 命令（前缀 `~/AI-Studio/.venv/bin/`） | 关键返回字段 |
| :--- | :--- | :--- |
| **查算力与运行状态** | `ai-studio status --json` | `active`、`cu_balance`、`estimated_burn_zero`、`orphans` |
| **清理孤儿实例防 412** | `ai-studio clean-orphans --json` | `orphans_found`、`released`、`errors` |
| **启动 Illustrious XL（T4 省钱）** | `ai-studio start --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 MOSS-Image（T4 High-RAM）** | `ai-studio start --profile moss-image --gpu T4 --high-mem --session ai-studio-moss --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 Krea 2（T4 High-RAM）** | `ai-studio start --profile krea-2 --gpu T4 --high-mem --session ai-studio-krea2 --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 Qwen-Image-2.1（T4 High-RAM）** | `ai-studio start --profile qwen-image-2.1 --gpu T4 --high-mem --session ai-studio-qwen21 --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **启动 Anima（L4）** | `ai-studio start --profile anima --gpu L4 --session ai-studio-anima --no-tunnel --mobile --json` | `ok`、`mobile_entry_url`、`hardware` |
| **隐私模式（不传 Drive）** | 上述 `start` 命令末尾加 `--no-archive` | `auto_archive_drive: false`、`mobile_entry_url` |
| **安全停机并确认归零** | `ai-studio stop --json` | `burn_rate_zero_confirmed: true`、`cu_after`、`cu_spent_measured` |

---

## 3. 建议给个人 AI 助理的系统指令模板

```text
你是我的个人 AI Studio 画室运维助手。调用 ~/AI-Studio/.venv/bin/ai-studio 时必须遵守：
1. 启动前先执行 `ai-studio status --json` 检查余额（<5 CU 拒绝启动）与孤儿实例。
2. 启动一律带 `--no-tunnel --mobile --json`，严禁未经同意升档至 A100/G4/H100。
3. 启动成功后，把 JSON 中的 `mobile_entry_url` 发给我用手机浏览器打开。
4. 平时不擅自修改提示词；仅在我主动要求转写提示词时参照 `docs/PROMPT_DIRECTOR_FOR_ASSISTANTS.md` 协助。
5. 我说「画完了/停机」或会话结束时，立即执行 `ai-studio stop --json`，并回报 `burn_rate_zero_confirmed` 与最新 `cu_after`。
```
