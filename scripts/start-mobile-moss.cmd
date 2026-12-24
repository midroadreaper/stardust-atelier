@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 手机端启动 MOSS-Image (原生中文长句 · L4 + 强口令直连)
echo ====================================================================
echo.
".venv\Scripts\ai-studio.exe" start --profile moss-image --gpu L4 --session ai-studio-moss --no-tunnel --mobile
pause
