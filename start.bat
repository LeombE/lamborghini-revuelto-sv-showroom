@echo off
cd /d "%~dp0"
py -3 --version >nul 2>nul && (py -3 tools\serve.py & goto end)
python --version >nul 2>nul && (python tools\serve.py & goto end)
echo Python is needed to run this. Download it from https://www.python.org/downloads/ and tick "Add Python to PATH" in the installer, then double-click this file again.
:end
pause
