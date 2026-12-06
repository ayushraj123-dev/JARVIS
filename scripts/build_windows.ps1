$ErrorActionPreference = "Stop"
Write-Host "Building J.A.R.V.I.S. Windows Executable..." -ForegroundColor Cyan
if (-not (Test-Path ".venv\Scripts\pyinstaller.exe")) {
    Write-Error "PyInstaller not found in .venv. Run .\scripts\setup.ps1 first."
}
& .venv\Scripts\pytest.exe -p no:cacheprovider -q
if ($LASTEXITCODE -ne 0) {
    Write-Error "Tests failed. Aborting build."
}
Stop-Process -Name "JARVIS" -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 400
$workDir = Join-Path $env:TEMP "jarvis_pyinstaller_build"
$tempDist = Join-Path $env:TEMP "jarvis_pyinstaller_dist"
if (Test-Path $tempDist) {
    Remove-Item -Recurse -Force $tempDist
}
& .venv\Scripts\pyinstaller.exe --noconfirm --clean --workpath $workDir --distpath $tempDist jarvis.spec
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed."
}
New-Item -ItemType Directory -Force -Path "dist\JARVIS" | Out-Null
robocopy "$tempDist\JARVIS" "dist\JARVIS" /MIR /R:1 /W:1 | Out-Null
if ($LASTEXITCODE -ge 8) {
    Write-Error "Failed to mirror built executable into dist\JARVIS (robocopy exit $LASTEXITCODE)."
}
Write-Host "Build complete: dist\JARVIS\JARVIS.exe" -ForegroundColor Green
