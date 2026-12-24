@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Neural Studio Launcher

echo.
echo  ============================================
echo       NEURAL STUDIO - LOCAL VIDEO WORKSPACE
echo  ============================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
if errorlevel 1 (
  echo.
  echo Setup failed. Read the error above.
  pause
  exit /b 1
)

echo.
echo Checking existing Neural Studio servers...
curl.exe -fsS http://127.0.0.1:8000/api/health >nul 2>&1
if errorlevel 1 (
  echo Starting backend...
  start "Neural Studio Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000"
) else (
  echo Backend is already running.
)

set "BACKEND_READY="
for /l %%i in (1,1,30) do (
  curl.exe -fsS http://127.0.0.1:8000/api/health >nul 2>&1
  if not errorlevel 1 set "BACKEND_READY=1"
  if defined BACKEND_READY goto backend_ready
  timeout /t 1 >nul
)
:backend_ready
if not defined BACKEND_READY (
  echo Backend did not become ready. Check the Neural Studio Backend window.
  pause
  exit /b 1
)

curl.exe -fsS http://127.0.0.1:5173 >nul 2>&1
if errorlevel 1 (
  echo Starting frontend...
  start "Neural Studio Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"
) else (
  echo Frontend is already running.
)

set "FRONTEND_READY="
for /l %%i in (1,1,30) do (
  curl.exe -fsS http://127.0.0.1:5173 >nul 2>&1
  if not errorlevel 1 set "FRONTEND_READY=1"
  if defined FRONTEND_READY goto frontend_ready
  timeout /t 1 >nul
)
:frontend_ready
if not defined FRONTEND_READY (
  echo Frontend did not become ready. Check the Neural Studio Frontend window.
  pause
  exit /b 1
)

start "" "http://localhost:5173"
echo.
echo Neural Studio is ready at http://localhost:5173
echo Keep both server windows running.
endlocal
