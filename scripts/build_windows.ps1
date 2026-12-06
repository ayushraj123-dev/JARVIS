$ErrorActionPreference = "Stop"
Write-Host "Building J.A.R.V.I.S. Windows Executable..." -ForegroundColor Cyan
if (-not (Test-Path ".venv\Scripts\pyinstaller.exe")) {
    Write-Error "PyInstaller not found in .venv. Run .\scripts\setup.ps1 first."
}
& .venv\Scripts\pytest.exe -p no:cacheprovider -q
if ($LASTEXITCODE -ne 0) {
    Write-Error "Tests failed. Aborting build."
}
& .venv\Scripts\pyinstaller.exe --noconfirm --clean jarvis.spec
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed."
}
Write-Host "Build complete: dist\JARVIS\JARVIS.exe" -ForegroundColor Green
