@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import flask, waitress" >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" scripts\share_community.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Could not share the community. See README.md and instance\community-tunnel.log.
pause
exit /b 1
