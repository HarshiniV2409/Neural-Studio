@echo off
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Run setup_windows.ps1 first.
  pause
  exit /b 1
)
start "Neural Studio Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000"
timeout /t 3 >nul
start "Neural Studio Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"
timeout /t 4 >nul
start "" "http://localhost:5173"
