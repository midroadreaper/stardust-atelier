#!/usr/bin/env bash
# AI Studio — Portable Linux / Cloud Computer Setup Script
# Pure Python + uv (zero WSL2, zero Docker, zero paid domain)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${1:-$(cd "$SCRIPT_DIR/.." && pwd)}"
echo "[AI Studio Cloud Setup] Target directory: $REPO_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 (>=3.12) is required." >&2
  exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "[AI Studio Cloud Setup] Installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

cd "$REPO_DIR"
uv venv --python 3.12 .venv || uv venv .venv
source .venv/bin/activate
uv pip install -e ".[dev]" keyrings.alt

# Ensure headless Linux keyring persistence directory exists with strict permissions
mkdir -p "$HOME/.local/share/python_keyring" "$REPO_DIR/secrets"
chmod 700 "$HOME/.local/share/python_keyring" "$REPO_DIR/secrets" 2>/dev/null || true

# Build 38k bilingual tag library if not already present
if [ ! -f "$REPO_DIR/data/prompt_packs/merged_tags_v2.json" ]; then
  echo "[AI Studio Cloud Setup] Building 38k MIT bilingual tag library..."
  python scripts/build_tag_library.py
fi

echo "[AI Studio Cloud Setup] Verifying installation (full test suite)..."
ai-studio --version
pytest -q

echo ""
echo "========================================================================="
echo "  AI Studio (Studio v4.6) 安装完成！"
echo "========================================================================="
echo "接下来仅需一次性完成两项授权："
echo "  1. Colab 授权："
echo "     PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring .venv/bin/colab usage"
echo "  2. Google Drive 归档授权（可选；先在本机运行 ai-studio drive-auth --client secrets/gdrive_client.json，再把 secrets/gdrive_main_oauth.json 放到 $REPO_DIR/secrets/ 并 chmod 600）"
echo "  3. 查状态：.venv/bin/ai-studio status --json"
echo "  4. 启动画室（带 192 位强口令手机直达链接 mobile_entry_url）："
echo "     .venv/bin/ai-studio start --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --no-tunnel --mobile --json"
echo "  5. 停止画室（释放 GPU 并确认燃速归零）："
echo "     .venv/bin/ai-studio stop --json"
