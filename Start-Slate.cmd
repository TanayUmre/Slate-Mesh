@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  uv venv --python 3.12 || goto failed
)
.venv\Scripts\python.exe -c "import aiosqlite, uvicorn, fastapi, sqlalchemy, jwt, redis, argon2, websockets, email_validator" 2>nul
if errorlevel 1 (
  uv pip install --python .venv\Scripts\python.exe -r backend\requirements-local.txt || goto failed
)
.venv\Scripts\python.exe scripts\local.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. See the message above.
pause
exit /b 1
