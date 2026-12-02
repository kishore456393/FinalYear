@echo off
setlocal
cd /d "%~dp0..\services\inference" || exit /b 1
".venv\Scripts\python.exe" -m uvicorn worker.main:create_app --factory --host 0.0.0.0 --port 8001 --no-access-log
if errorlevel 1 pause
