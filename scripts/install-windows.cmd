@echo off
chcp 65001 >nul
title AI Studio — Windows 一键初始化安装
cd /d "%~dp0.."

echo ====================================================================
echo   AI Studio Colab (Studio v4.6) — Windows 一键初始化安装
echo   (免 WSL2 / 免 Docker / 自动绕过 PowerShell Activate.ps1 策略限制)
echo ====================================================================
echo.

where uv >nul 2>nul
if errorlevel 1 (
  echo [1/4] 未检测到 uv，正在通过官方脚本自动安装 uv...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
) else (
  echo [1/4] 已检测到 uv。
)

echo [2/4] 正在创建独立 Python 3.12 虚拟环境 (.venv)...
uv venv --python 3.12 .venv
if errorlevel 1 (
  echo [提示] Python 3.12 未就绪，尝试使用默认 Python 创建 .venv...
  uv venv .venv
)

echo [3/4] 正在安装 AI Studio 依赖...
uv pip install --python ".venv\Scripts\python.exe" -e ".[dev]"
if errorlevel 1 (
  echo [错误] 依赖安装失败！若在国内网络环境，请先配置 HTTP_PROXY / HTTPS_PROXY 后重试。
  pause
  exit /b 1
)

echo [4/4] 正在运行本地单元测试验证环境...
".venv\Scripts\pytest.exe" -q
if errorlevel 1 (
  echo [警告] 部分测试未通过，请查看上方日志。
  pause
  exit /b 1
)

echo.
echo ====================================================================
echo   安装成功！接下来你可以：
echo   1. 先零算力预览界面：双击 scripts\AI-Studio.cmd 选 [6]
echo   2. 首次登录 Colab：  运行 .venv\Scripts\colab.exe usage
echo   3. 开始出图：        双击 scripts\AI-Studio.cmd 选任意模型！
echo   (Google Drive 授权为可选项：不配也能直接用纯 Colab 模式试跑出图)
echo ====================================================================
pause
