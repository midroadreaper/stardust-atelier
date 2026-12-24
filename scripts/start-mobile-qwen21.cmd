@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 手机端启动 Qwen-Image-2.1 (多图融合/破次元壁 · L4 + 强口令直连)
echo ====================================================================
echo.
".venv\Scripts\ai-studio.exe" start --profile qwen-image-2.1 --gpu L4 --session ai-studio-qwen21 --no-tunnel --mobile
pause
