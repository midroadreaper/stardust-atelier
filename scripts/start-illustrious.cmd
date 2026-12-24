@echo off
chcp 65001 >nul
title AI Studio Desktop v2.5 (Illustrious XL · WAI v17.0)
cd /d "%~dp0.."
".venv\Scripts\ai-studio.exe" desktop --profile illustrious-xl --gpu L4 --session ai-studio-illustrious
pause
