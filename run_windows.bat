@echo off
setlocal
cd /d "%~dp0"
title Neural Studio Launcher

echo.
echo  ============================================
echo       NEURAL STUDIO - LOCAL VIDEO WORKSPACE
echo  ============================================
echo.
echo  Checking and preparing the local application...

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
if errorlevel 1 (
  echo.
  echo Setup failed. The error is shown above.
  pause
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo Backend environment was not created.
  pause
  exit /b 1
)
if not exist "frontend\node_modules" (
  echo Frontend dependencies were not installed.
  pause
  exit /b 1
)

echo.
echo Starting Neural Studio backend and frontend...
start "Neural Studio Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000"
timeout /t 3 >nul
start "Neural Studio Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"
timeout /t 4 >nul
start "" "http://localhost:5173"
echo.
echo Neural Studio is open. Keep both server windows running.
endlocal
