@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  set "PYTHON=python"
) else (
  set "PYTHON=py -3"
)
if not exist ".venv\Scripts\python.exe" (
  %PYTHON% -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import fastapi,uvicorn" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements-workbench.txt
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" run_workbench.py
if errorlevel 1 goto failed
exit /b
:failed
echo Startup failed. Install Python 3.10+ or check network and disk space.
pause
