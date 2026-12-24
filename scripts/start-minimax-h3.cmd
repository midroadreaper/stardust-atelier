@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
echo ====================================================================
echo   AI Studio — 启动 MiniMax H3 Video (全模态视频 + 32kHz立体声 · A100)
echo ====================================================================
echo.
echo 提示：
echo   1. 支持文生视频 (T2V)、图生视频 (I2V)、首尾帧 (FL2V) 与多参考图生视频 (Ref2V) + 32kHz 立体声音频。
echo   2. 内置 TriPRISM TurboFusion 8步无审查融合权重，按实机显存自动匹配 INT8/FP16 (80G) 或 W6A8/INT8 (40G/24G)。
echo   3. A100 High-RAM 算力较高 (~6.77 CU/hr)，出片归档完毕请按 Ctrl+C 或点网页「安全停机」及时释放 GPU！
echo.
".venv\Scripts\ai-studio.exe" desktop --profile minimax-h3-video --gpu A100 --high-mem --session ai-studio-minimax-h3 --port 8188
pause
