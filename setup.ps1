$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    $standardPython = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"

    if (Test-Path $standardPython) {
        Write-Host "Creating virtual environment with Windows Python 3.12..."
        & $standardPython -m venv .venv
    }
    elseif (Get-Command py -ErrorAction SilentlyContinue) {
        Write-Host "Creating virtual environment with Python launcher..."
        & py -3.12 -m venv .venv
    }
    else {
        throw "Windows Python 3.12 was not found. Install Python 3.12 from python.org and enable Add python.exe to PATH."
    }
}

if (-not (Test-Path $venvPython)) {
    throw "Virtual environment creation failed: $venvPython was not found."
}

Write-Host "Installing project dependencies..."
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements.txt

Write-Host ""
Write-Host "Setup complete. Run .\run.ps1 to start the application."
