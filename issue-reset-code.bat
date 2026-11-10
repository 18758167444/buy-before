@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Start the community once to prepare the Python environment.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" scripts\issue_reset_code.py
pause
