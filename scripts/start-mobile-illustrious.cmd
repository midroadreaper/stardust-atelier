@echo off
chcp 65001 >nul
title AI Studio Mobile+Desktop (Illustrious WAI v17.0 · T4)
cd /d "%~dp0.."
".venv\Scripts\ai-studio.exe" desktop --profile illustrious-xl --gpu T4 --session ai-studio-illustrious --mobile
pause
