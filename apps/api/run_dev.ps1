# Run from repo root: pwsh apps/api/run_dev.ps1
# Resolves "No module named 'app'" when uvicorn was started from the wrong directory.
Set-Location $PSScriptRoot
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
