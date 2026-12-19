@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Slate Mesh is not set up here.
  exit /b 0
)
".venv\Scripts\python.exe" scripts\local.py --stop
if errorlevel 1 (
  pause
  exit /b 1
)
exit /b 0
