<#
.SYNOPSIS
    Starts the whole TrustDesk app: database, backend and frontend.

.DESCRIPTION
    1. Checks that uv, Node.js and Docker are installed.
    2. Creates .env with random secrets if it is missing.
    3. Installs backend and frontend packages if they are missing.
    4. Starts PostgreSQL, applies migrations and loads the demo data.
    5. Runs the backend (port 8000) and frontend (port 5173) together.
    Press Ctrl+C to stop both. The database keeps running; stop it with
    "docker compose down".

.EXAMPLE
    .\run.ps1              # normal start
    .\run.ps1 -Install     # reinstall packages first (after a git pull)
    .\run.ps1 -NoSeed      # skip loading demo data
    .\run.ps1 -NoBrowser   # don't open the browser
#>
param(
    [switch]$Install,
    [switch]$NoSeed,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'

function Write-Step([string]$Message) { Write-Host "==> $Message" -ForegroundColor Cyan }

function Invoke-Checked([string]$WorkDir, [string]$Command, [string[]]$Arguments) {
    Push-Location $WorkDir
    try {
        & $Command @Arguments
        if ($LASTEXITCODE -ne 0) { throw "'$Command $($Arguments -join ' ')' failed with exit code $LASTEXITCODE" }
    } finally { Pop-Location }
}

function Stop-Tree($Process) {
    if ($Process -and -not $Process.HasExited) {
        # fastapi dev and vite start child processes, so kill the whole tree.
        & taskkill /PID $Process.Id /T /F *> $null
    }
}

# 1. Tools
Write-Step 'Checking tools'
foreach ($tool in 'uv', 'npm', 'docker') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool was not found on PATH. See docs/9. Setup.md."
    }
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker is not running. Start Docker Desktop and try again.' }

# 2. Packages
if ($Install -or -not (Test-Path (Join-Path $Backend '.venv'))) {
    Write-Step 'Installing backend packages (uv sync)'
    Invoke-Checked $Backend 'uv' @('sync')
}
if ($Install -or -not (Test-Path (Join-Path $Frontend 'node_modules'))) {
    Write-Step 'Installing frontend packages (npm ci)'
    Invoke-Checked $Frontend 'npm' @('ci')
}

# 3. Settings
if (-not (Test-Path (Join-Path $Root '.env'))) {
    Write-Step 'Creating .env with random secrets'
    Invoke-Checked $Backend 'uv' @('run', 'python', '-m', 'app.cli', 'init-env')
}

# 4. Database
Write-Step 'Starting PostgreSQL'
Invoke-Checked $Root 'docker' @('compose', 'up', '-d', '--wait')
Write-Step 'Applying migrations'
Invoke-Checked $Backend 'uv' @('run', 'alembic', 'upgrade', 'head')
if (-not $NoSeed) {
    Write-Step 'Loading demo data'
    Invoke-Checked $Backend 'uv' @('run', 'python', '-m', 'app.cli', 'seed')
}

# 5. Backend and frontend
$backendProc = $null
$frontendProc = $null
try {
    Write-Step 'Starting backend on http://localhost:8000'
    $backendProc = Start-Process -FilePath 'uv' -ArgumentList 'run', 'fastapi', 'dev', 'app/main.py' `
        -WorkingDirectory $Backend -NoNewWindow -PassThru

    Write-Step 'Waiting for the backend to answer'
    $deadline = (Get-Date).AddSeconds(60)
    $ready = $false
    while ((Get-Date) -lt $deadline -and -not $backendProc.HasExited) {
        try {
            Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 2 | Out-Null
            $ready = $true
            break
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { throw 'The backend did not start. Check the output above.' }

    Write-Step 'Starting frontend on http://localhost:5173'
    $frontendProc = Start-Process -FilePath 'npm.cmd' -ArgumentList 'run', 'dev' `
        -WorkingDirectory $Frontend -NoNewWindow -PassThru

    if (-not $NoBrowser) {
        Start-Sleep -Seconds 2
        Start-Process 'http://localhost:5173'
    }

    Write-Host ''
    Write-Host 'TrustDesk is running.' -ForegroundColor Green
    Write-Host '  App:      http://localhost:5173'
    Write-Host '  API docs: http://localhost:8000/docs'
    Write-Host '  Sign in as agent.demo, manager.demo or admin.demo with DEMO_PASSWORD from .env'
    Write-Host '  Press Ctrl+C to stop.'
    Write-Host ''

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Milliseconds 500
    }
    if ($backendProc.HasExited) { Write-Host 'The backend stopped.' -ForegroundColor Yellow }
    if ($frontendProc.HasExited) { Write-Host 'The frontend stopped.' -ForegroundColor Yellow }
} finally {
    Write-Step 'Stopping backend and frontend'
    Stop-Tree $frontendProc
    Stop-Tree $backendProc
}
