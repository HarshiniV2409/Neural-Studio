$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "Neural Studio setup (local-only)" -ForegroundColor Cyan
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "Install Python 3.11 (64-bit) first." }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw "Install Node.js LTS first." }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "npm was not found. Reinstall Node.js with npm." }

$DataDir = "D:\NeuralStudioData"
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
Push-Location (Join-Path $Root "backend")
if (-not (Test-Path ".venv")) { py -3.11 -m venv .venv }
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
Pop-Location
Push-Location (Join-Path $Root "frontend")
if (-not (Test-Path "node_modules")) {
  npm install
} else {
  Write-Host "Frontend dependencies already exist; skipping npm install." -ForegroundColor DarkGray
}
Pop-Location

$EnvFile = Join-Path $Root "backend\.env"
if (-not (Test-Path $EnvFile)) {
  @"
COMFYUI_URL=http://127.0.0.1:8188
COMFYUI_TIMEOUT_SECONDS=1800
NEURAL_STUDIO_DATA_DIR=$DataDir
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
"@ | Set-Content -Encoding UTF8 $EnvFile
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
  $Winget = Get-Command winget -ErrorAction SilentlyContinue
  if ($Winget) {
    Write-Host "Installing FFmpeg for multi-scene MP4 assembly..." -ForegroundColor Yellow
    try {
      winget install --id Gyan.FFmpeg --exact --accept-source-agreements --accept-package-agreements --silent
    } catch {
      Write-Warning "FFmpeg could not be installed automatically. Story assembly will remain unavailable until it is installed."
    }
  } else {
    Write-Warning "FFmpeg is not installed and winget is unavailable. Story assembly needs FFmpeg."
  }
}
Write-Host "Setup complete. No AI model weights were downloaded." -ForegroundColor Green
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Write-Warning "FFmpeg is required for multi-scene MP4 assembly. Install it separately (winget install Gyan.FFmpeg), then reopen the terminal." }
Write-Host "Start ComfyUI separately, then run run_windows.bat." -ForegroundColor Yellow
