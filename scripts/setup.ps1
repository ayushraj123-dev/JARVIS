$ErrorActionPreference = "Stop"
Write-Host "Setting up J.A.R.V.I.S. Python 3.12 environment..." -ForegroundColor Cyan
if (-not (Test-Path ".venv")) {
    uv venv --python 3.12 .venv
}
uv pip install --python .venv\Scripts\python.exe -r requirements.txt -r requirements-dev.txt
Write-Host "Setup complete." -ForegroundColor Green
