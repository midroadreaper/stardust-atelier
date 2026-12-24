@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 启动 MOSS-Image (DeBand INT8 · 原生中文长句 · L4)
echo ====================================================================
echo.
echo 提示：
echo   1. 支持直接写流利中文长句子描述画面、构图与中英文文字，无需死磕标签。
echo   2. 窗口保持打开即可保活；按 Ctrl+C 或点网页「安全停机」自动释放 GPU 归零燃速。
echo.
".venv\Scripts\ai-studio.exe" desktop --profile moss-image --gpu L4 --session ai-studio-moss --port 8188
pause
