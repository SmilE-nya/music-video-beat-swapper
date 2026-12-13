$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Host "First run: initializing..."
    & (Join-Path $PSScriptRoot "setup.ps1")
}

& $venvPython main.py
