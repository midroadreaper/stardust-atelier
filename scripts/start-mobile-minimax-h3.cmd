@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 手机端启动 MiniMax H3 Video (A100 High-RAM + 强口令直连)
echo ====================================================================
echo.
".venv\Scripts\ai-studio.exe" start --profile minimax-h3-video --gpu A100 --high-mem --session ai-studio-minimax-h3 --no-tunnel --mobile
pause
