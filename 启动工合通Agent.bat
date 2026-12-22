@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please follow the Python setup in README.md first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" tools\run_agent.py --open
if errorlevel 1 pause
