@echo off
setlocal EnableExtensions
pushd "%~dp0" || exit /b 1

if not exist ".env" (
    echo Missing .env. Follow the manager dashboard quick start in README.md.
    goto :failed
)

set "step=checking Docker Compose"
call docker compose version >nul 2>&1
if errorlevel 1 goto :docker_required

set "step=connecting to Docker Desktop"
call docker info >nul 2>&1
if errorlevel 1 goto :docker_required

echo Starting PostgreSQL and Redis...
call powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\gen-secrets.ps1"
if errorlevel 1 goto :startup_failed
set "step=starting PostgreSQL and Redis"
call docker compose up -d --wait --wait-timeout 90 postgres redis
if errorlevel 1 goto :startup_failed

echo Building the API and website...
set "step=building the API and website"
call docker compose build api web
if errorlevel 1 goto :startup_failed

echo Applying database migrations...
set "step=applying database migrations"
call docker compose run --rm --no-deps api alembic upgrade head
if errorlevel 1 goto :startup_failed

echo Starting the API and website...
set "step=starting the API and website"
call docker compose up -d --no-deps --wait --wait-timeout 90 api web
if errorlevel 1 goto :startup_failed

echo.
echo Open http://localhost:3000 to sign in.
if exist "services\inference\.venv\Scripts\python.exe" start "Workplace inference" cmd /c call "%~dp0scripts\start-inference.bat"
popd
exit /b 0

:docker_required
echo Docker Compose is unavailable. Open Docker Desktop, wait for it to start, and run start.bat again.
goto :failed

:startup_failed
echo.
echo Startup failed while %step%. Check the Docker output above.

:failed
popd
pause
exit /b 1
