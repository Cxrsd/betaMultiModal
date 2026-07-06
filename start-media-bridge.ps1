param(
    [int]$Port = 8765,
    [string]$HostAddress = "127.0.0.1",
    [string]$OutputDir = "captures"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Bridge = Join-Path $ProjectRoot ".venv\Scripts\media-combiner-bridge.exe"

Set-Location $ProjectRoot

if (-not (Test-Path $Python)) {
    Write-Host "Virtual environment was not found: $Python" -ForegroundColor Red
    Write-Host "Create it first:" -ForegroundColor Yellow
    Write-Host '  python -m venv .venv'
    Write-Host '  .\.venv\Scripts\python.exe -m pip install -e ".[capture,dev]"'
    exit 1
}

if (-not (Test-Path $Bridge)) {
    Write-Host "Bridge entry point was not found, installing package in editable mode..." -ForegroundColor Yellow
    & $Python -m pip install -e ".[capture,dev]"
}

Write-Host "Media Combiner bridge" -ForegroundColor Cyan
Write-Host "Project: $ProjectRoot"
Write-Host "URL:     http://$HostAddress`:$Port"
Write-Host "Output:  $(Join-Path $ProjectRoot $OutputDir)"
Write-Host ""
Write-Host "Keep this window open while using Probe FLAC / Start FLAC / Stop FLAC." -ForegroundColor Yellow
Write-Host "Press Ctrl+C to stop."
Write-Host ""

& $Bridge --host $HostAddress --port $Port --output-dir $OutputDir
