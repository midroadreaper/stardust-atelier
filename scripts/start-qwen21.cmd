@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 启动 Qwen-Image-2.1 (无审查多图融合 / 改图 / 破次元壁 · L4)
echo ====================================================================
echo.
echo 提示：
echo   1. 支持最多 10 张参考图融合、自然语言指令改图与「破次元壁」（二次元人物融入实拍背景）。
echo   2. 内置 8步 / 4步 Turbo 极速 LoRA (CFG 1.0) 与 35步未蒸馏精画 (CFG 5.0)，已关闭 PE 避免上游拒答。
echo   3. 窗口保持打开即可保活；按 Ctrl+C 或点网页「安全停机」自动释放 GPU 归零燃速。
echo.
".venv\Scripts\ai-studio.exe" desktop --profile qwen-image-2.1 --gpu L4 --session ai-studio-qwen21 --port 8188
pause
