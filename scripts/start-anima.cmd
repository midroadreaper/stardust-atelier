@echo off
chcp 65001 >nul
title AI Studio Desktop v2.5 (Anima L4)
cd /d "%~dp0.."
".venv\Scripts\ai-studio.exe" desktop --profile anima --gpu L4
pause
