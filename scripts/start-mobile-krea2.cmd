@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 手机端启动 Krea 2 (写实摄影 · L4 + 强口令直连)
echo ====================================================================
echo.
".venv\Scripts\ai-studio.exe" start --profile krea-2 --gpu L4 --session ai-studio-krea2 --no-tunnel --mobile
pause
