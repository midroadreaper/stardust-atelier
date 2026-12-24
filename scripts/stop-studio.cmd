@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo [AI Studio] 正在安全停机、释放 Colab GPU 并核验燃速归零...
".venv\Scripts\ai-studio.exe" stop
pause
