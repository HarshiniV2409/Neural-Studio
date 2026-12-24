$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host ""
Write-Host "NEURAL STUDIO - LOCAL SETUP" -ForegroundColor Cyan

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
  throw "Python launcher not found. Install Python 3.11 (64-bit) first."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  throw "Node.js not found. Install Node.js LTS first."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw "npm was not found. Reinstall Node.js with npm."
}

$DataDir = "D:\NeuralStudioData"
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null

$Backend = Join-Path $Root "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
Push-Location $Backend
if (-not (Test-Path $Python)) {
  Write-Host "Creating Python 3.11 environment..." -ForegroundColor Yellow
  py -3.11 -m venv .venv
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Python)) {
    throw "Could not create the backend virtual environment. Check that Python 3.11 is installed."
  }
}
$RequirementsHash = (Get-FileHash "requirements.txt" -Algorithm SHA256).Hash
$RequirementsMarker = Join-Path ".venv" ".neural-studio-requirements.sha256"
$InstalledHash = if (Test-Path $RequirementsMarker) { (Get-Content $RequirementsMarker -Raw).Trim() } else { "" }
if ($InstalledHash -ne $RequirementsHash) {
  Write-Host "Installing or updating backend dependencies..." -ForegroundColor Yellow
  & $Python -m pip install --disable-pip-version-check -r requirements.txt
  if ($LASTEXITCODE -ne 0) { throw "Backend dependency installation failed." }
  Set-Content -Path $RequirementsMarker -Value $RequirementsHash -NoNewline
} else {
  Write-Host "Backend dependencies are unchanged; skipping installation." -ForegroundColor DarkGray
}
Pop-Location

$Frontend = Join-Path $Root "frontend"
Push-Location $Frontend
$PackageHash = (Get-FileHash "package.json" -Algorithm SHA256).Hash
$PackageMarker = Join-Path "node_modules" ".neural-studio-package.sha256"
$InstalledPackageHash = if (Test-Path $PackageMarker) { (Get-Content $PackageMarker -Raw).Trim() } else { "" }
if (-not (Test-Path "node_modules") -or $InstalledPackageHash -ne $PackageHash) {
  Write-Host "Installing or updating frontend dependencies..." -ForegroundColor Yellow
  npm install
  if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
  Set-Content -Path $PackageMarker -Value $PackageHash -NoNewline
} else {
  Write-Host "Frontend dependencies are unchanged; skipping installation." -ForegroundColor DarkGray
}
Pop-Location

$EnvFile = Join-Path $Backend ".env"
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
    Write-Host "FFmpeg is missing. Attempting installation through winget..." -ForegroundColor Yellow
    try {
      winget install --id Gyan.FFmpeg --exact --accept-source-agreements --accept-package-agreements --silent
      $InstallExitCode = $LASTEXITCODE
    } catch {
      $InstallExitCode = 1
    }
    if ($InstallExitCode -ne 0) {
      Write-Warning "FFmpeg could not be installed automatically. Multi-scene MP4 assembly will remain unavailable until FFmpeg is installed."
    } elseif (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
      Write-Warning "FFmpeg was installed but is not yet available in this terminal. Restart the terminal before using story assembly."
    }
  } else {
    Write-Warning "FFmpeg and winget were not found. Multi-scene MP4 assembly needs FFmpeg."
  }
} else {
  Write-Host "FFmpeg is ready." -ForegroundColor Green
}

Write-Host ""
Write-Host "Setup complete. No AI model weights were downloaded." -ForegroundColor Green
Write-Host "Project: $Root" -ForegroundColor DarkGray
Write-Host "Media:   $DataDir" -ForegroundColor DarkGray
