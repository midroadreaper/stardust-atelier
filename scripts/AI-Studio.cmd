@echo off
chcp 65001 >nul
title AI Studio v4.6 一键启动台
cd /d "%~dp0.."

:MENU
cls
echo ====================================================================
echo   AI Studio (Studio v4.6) — 个人云端 AI 画室一键总入口
echo ====================================================================
echo.
echo   [1] Illustrious XL (WAI v17.0 二次元主力 · 省钱 T4 秒出)
echo   [2] MOSS-Image     (原生中文长句/写字 · T4 High-RAM 稳跑)
echo   [3] Krea 2         (电影级写实摄影/二采 · T4 High-RAM 稳跑)
echo   [4] Qwen-Image-2.1 (多图融合/改图/破次元壁 · T4 High-RAM 稳跑)
echo   [5] Anima          (官方无审查二次元 · L4)
echo   ------------------------------------------------------------------
echo   [6] 本地零算力预览 Studio v4.6 (0 CU · 逛 117 款 LoRA 与 38K 词库)
echo   [7] 查看当前 Colab 算力余额与活跃状态
echo   [8] 一键安全停机并确认燃速归零 (0.00/hr)
echo   [0] 退出
echo.
set "choice="
set /p "choice=请输入编号并按回车: "

if "%choice%"=="1" goto RUN_IL
if "%choice%"=="2" goto RUN_MOSS
if "%choice%"=="3" goto RUN_KREA
if "%choice%"=="4" goto RUN_QWEN
if "%choice%"=="5" goto RUN_ANIMA
if "%choice%"=="6" goto RUN_PREVIEW
if "%choice%"=="7" goto RUN_STATUS
if "%choice%"=="8" goto RUN_STOP
if "%choice%"=="0" goto END
goto MENU

:ASK_MODE
set "mob_flag="
echo.
echo   [1] 仅本机浏览器打开 (127.0.0.1:8188/studio/)
echo   [2] 本机 + 同时生成手机强口令直达链接 (--mobile，兼容 iOS 小火箭)
set "mchoice="
set /p "mchoice=请选择访问方式 (默认 1): "
if "%mchoice%"=="2" set "mob_flag=--mobile"
exit /b 0

:RUN_IL
call :ASK_MODE
".venv\Scripts\ai-studio.exe" desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious %mob_flag%
pause
goto MENU

:RUN_MOSS
call :ASK_MODE
".venv\Scripts\ai-studio.exe" desktop --profile moss-image --gpu T4 --high-mem --session ai-studio-moss %mob_flag%
pause
goto MENU

:RUN_KREA
call :ASK_MODE
".venv\Scripts\ai-studio.exe" desktop --profile krea-2 --gpu T4 --high-mem --session ai-studio-krea2 %mob_flag%
pause
goto MENU

:RUN_QWEN
call :ASK_MODE
".venv\Scripts\ai-studio.exe" desktop --profile qwen-image-2.1 --gpu T4 --high-mem --session ai-studio-qwen21 %mob_flag%
pause
goto MENU

:RUN_ANIMA
call :ASK_MODE
".venv\Scripts\ai-studio.exe" desktop --profile anima --gpu L4 --session ai-studio-anima %mob_flag%
pause
goto MENU

:RUN_PREVIEW
".venv\Scripts\ai-studio.exe" preview-studio
pause
goto MENU

:RUN_STATUS
".venv\Scripts\ai-studio.exe" status
pause
goto MENU

:RUN_STOP
echo [AI Studio] 正在安全停机、释放 Colab GPU 并核验燃速归零...
".venv\Scripts\ai-studio.exe" stop
pause
goto MENU

:END
exit /b 0
