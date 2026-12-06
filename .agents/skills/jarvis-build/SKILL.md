---
name: jarvis-build
description: Build, test, and package the J.A.R.V.I.S. Windows desktop application using Python 3.12, pytest, and PyInstaller.
---

# J.A.R.V.I.S. Build & Verification Skill

## Environment Setup
1. Ensure Python 3.12 virtual environment exists at `.venv`:
   ```powershell
   uv venv --python 3.12 .venv
   uv pip install --python .venv\Scripts\python.exe -r requirements.txt -r requirements-dev.txt
   ```

## Running Tests
Always run the full automated test suite before packaging:
```powershell
.venv\Scripts\pytest.exe -v
```
Tests mock Windows launching (`os.startfile`, `subprocess.Popen`) and external network calls so they are safe to run on any machine.

## Running the Application
```powershell
.venv\Scripts\python.exe main.py
```

## Packaging Windows Executable
Run the reproducible build script:
```powershell
.\scripts\build_windows.ps1
```
This invokes PyInstaller with `jarvis.spec` to produce `dist/JARVIS/JARVIS.exe` (one-folder distribution, windowed mode, bundled assets and hidden imports).
