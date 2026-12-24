@echo off
chcp 65001 >nul
title AI Studio Mobile+Desktop (Anima · L4)
cd /d "%~dp0.."
".venv\Scripts\ai-studio.exe" desktop --profile anima --gpu L4 --session ai-studio-anima --mobile
pause
