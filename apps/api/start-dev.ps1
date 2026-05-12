$ErrorActionPreference = "Stop"

Set-Location -LiteralPath $PSScriptRoot

Write-Host "Starting Digital Health Assistant API on http://0.0.0.0:8000 ..." -ForegroundColor Cyan
Write-Host "Phone/emulator on the same Wi-Fi can reach the API via this machine's LAN IP." -ForegroundColor DarkGray

python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
