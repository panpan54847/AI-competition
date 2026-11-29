# One-click launcher for the Dual-Agent Interview Simulator (Windows / PowerShell 5.1+)
#
# Why this file exists:
#   The project depends on a conda env called "agent" (fastapi / uvicorn / google-genai).
#   Running `python main.py` from the wrong environment fails with ModuleNotFoundError,
#   which looks like "the app does not work". This script finds a Python that actually
#   has the dependencies, starts the server, and opens the browser.
#
# Notes:
#   * The script is deliberately ASCII-only: PowerShell 5.1 mis-reads UTF-8-no-BOM
#     files as GBK, and this project lives under a path containing CJK characters.
#   * It never hardcodes the project path: $PSScriptRoot is used instead.
#
# Usage:  right-click -> "Run with PowerShell",  or  powershell -ExecutionPolicy Bypass -File .\run.ps1

$ErrorActionPreference = 'Stop'

Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$port = if ($env:PORT) { $env:PORT } else { '8000' }
$url = "http://127.0.0.1:$port/"

function Test-EnvPython([string]$exe) {
    if ([string]::IsNullOrWhiteSpace($exe)) { return $false }
    if (-not (Test-Path -LiteralPath $exe)) { return $false }
    $out = & $exe -c "import fastapi, uvicorn, google.genai, dotenv; print('ok')" 2>&1
    return ($LASTEXITCODE -eq 0)
}

$candidates = @(
    (Join-Path $env:USERPROFILE 'anaconda3\envs\agent\python.exe'),
    (Join-Path $env:USERPROFILE 'miniconda3\envs\agent\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'anaconda3\envs\agent\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'miniconda3\envs\agent\python.exe'),
    'C:\ProgramData\anaconda3\envs\agent\python.exe',
    (Join-Path $env:USERPROFILE 'anaconda3\python.exe'),
    (Join-Path $env:USERPROFILE 'miniconda3\python.exe')
)
if ($env:CONDA_PREFIX) { $candidates = @((Join-Path $env:CONDA_PREFIX 'python.exe')) + $candidates }
$onPath = Get-Command python -ErrorAction SilentlyContinue
if ($onPath) { $candidates += $onPath.Source }

$python = $null
foreach ($c in $candidates) {
    if (Test-EnvPython $c) { $python = $c; break }
}

if (-not $python) {
    Write-Host ''
    Write-Host '  [ERROR] No Python found that has fastapi / uvicorn / google-genai installed.' -ForegroundColor Red
    Write-Host '  Create the environment once, then re-run this script:' -ForegroundColor Yellow
    Write-Host '      conda create -n agent python=3.12 -y' -ForegroundColor Yellow
    Write-Host '      conda activate agent' -ForegroundColor Yellow
    Write-Host '      pip install -r requirements.txt' -ForegroundColor Yellow
    Write-Host ''
    Read-Host '  Press Enter to exit'
    exit 1
}

$busy = Get-NetTCPConnection -LocalPort ([int]$port) -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    Write-Host ''
    Write-Host "  [WARN] Port $port is already in use (probably an older server instance)." -ForegroundColor Yellow
    Write-Host '         Close that window first, or stop it with:  Get-Process python | Stop-Process' -ForegroundColor Yellow
    Write-Host ''
    Read-Host '  Press Enter to exit'
    exit 1
}

Write-Host ''
Write-Host "  Python : $python" -ForegroundColor Green
Write-Host "  URL    : $url" -ForegroundColor Green
Write-Host "  Health : ${url}api/health" -ForegroundColor Green
Write-Host '  Keep this window open. Press Ctrl+C to stop the server.' -ForegroundColor DarkGray
Write-Host ''

if ($env:NO_BROWSER -ne '1') {
    # Open the browser a few seconds later, once uvicorn is actually listening.
    Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @(
        '-NoProfile', '-WindowStyle', 'Hidden', '-Command',
        "Start-Sleep -Seconds 4; Start-Process '$url'"
    ) | Out-Null
}

& $python main.py
