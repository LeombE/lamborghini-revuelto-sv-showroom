@echo off
cd /d "%~dp0"
set PY=
py -3 --version >nul 2>nul && set PY=py -3
if not defined PY python --version >nul 2>nul && set PY=python
if defined PY goto run
echo Python is needed to run this. Download it from https://www.python.org/downloads/ and tick "Add Python to PATH" in the installer, then double-click this file again.
echo.
echo Press any key to close this window.
pause >nul
exit /b 1

:run
rem The showroom gets a window of its own. Pressing Ctrl+C there just stops it, without the question that Windows asks
rem about batch files, so all the text you see is in English in every version of Windows.
start "Revuelto SV Showroom" cmd /c "%PY% tools\serve.py & echo. & echo Press any key to close this window. & pause >nul"
