# J.A.R.V.I.S. Build Guide

## Prerequisites
- Windows 11 (64-bit)
- `uv` (or Python 3.12 64-bit)

## Setup
```powershell
.\scripts\setup.ps1
```

## Run Tests
```powershell
.venv\Scripts\pytest.exe -v
```

## Build Standalone Executable
```powershell
.\scripts\build_windows.ps1
```
PyInstaller builds a one-folder distribution at `dist\JARVIS\JARVIS.exe` using `jarvis.spec`.
User configuration, logs, and downloaded Whisper models are stored outside the bundle in `%LOCALAPPDATA%\JARVIS\`.
