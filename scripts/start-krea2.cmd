@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 启动 Krea 2 (写实摄影 · Turbo 8步 / Raw 未蒸馏 · L4)
echo ====================================================================
echo.
echo 提示：
echo   1. 擅长真实胶片摄影、自然光影、皮肤肌理与浅景深，直接写中英文自然语言描述即可。
echo   2. 已默认关闭官方含审查指令的润色节点，原生提示词直送底层 DiT。
echo   3. 窗口保持打开即可保活；按 Ctrl+C 或点网页「安全停机」自动释放 GPU 归零燃速。
echo.
".venv\Scripts\ai-studio.exe" desktop --profile krea-2 --gpu L4 --session ai-studio-krea2 --port 8188
pause
