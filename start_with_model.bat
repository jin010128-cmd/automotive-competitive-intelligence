@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run start_workbench.bat once to install the application first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" model_launcher.py
if errorlevel 1 pause
