# J.A.R.V.I.S. — Just A Rather Very Intelligent System

A native, AI-powered futuristic Windows 11 desktop assistant built with Python 3.12, PySide6, `faster-whisper`, Windows SAPI (`pyttsx3`), and an OpenAI-compatible LLM provider layer.

## Features
- **Futuristic AI Console UI**: Dark charcoal & electric cyan/violet PySide6 interface with a custom-painted animated AI reactor core (`IDLE`, `LISTENING`, `PROCESSING`, `SPEAKING`, `ERROR`), real-time conversation feed, system telemetry sidebar, and onboarding wizard.
- **Local Voice Input (STT)**: Push-to-talk microphone capture (`sounddevice`) and local speech-to-text transcription (`faster-whisper`) supporting English, Hindi, and Hinglish, with automatic CPU fallback and optional CUDA acceleration.
- **Natural Voice Output (TTS)**: Non-blocking Windows SAPI speech synthesis (`pyttsx3`) with selectable voices, speed, volume, and immediate interrupt/stop.
- **AI Engine & Command Router**: Primary **Google Gemini** (`gemini-4-hydrogen`) integration via the official `google-genai` Interactions API (with `LOW`/`MEDIUM`/`HIGH`/`XHIGH` thinking levels, streaming, and native structured outputs), plus an optional OpenAI-compatible provider, bounded conversation context, and Pydantic-validated intent routing (`CHAT`, `OPEN_APP`, `OPEN_FOLDER`, `MULTI_ACTION`, `GET_TIME`, `CLARIFY`).
- **Secure Windows Automation**: Strict allowlist-based application and folder launcher (`os.startfile` and `subprocess.Popen(..., shell=False)`). No arbitrary shell execution. API keys are stored exclusively in Windows Credential Manager via `keyring`.
- **Offline Windows Control Pack**: Local volume/mute (`comtypes` Core Audio), WMI screen brightness, battery & uptime queries, session lock (with confirmation), media playback keys, window management, safe read-only file search (restricted to configured folders), and multi-item Workspace Profiles — all available via the **Desktop Control** panel or natural-language commands without requiring an API key.

## Quick Start (Development)
1. Run setup:
   ```powershell
   .\scripts\setup.ps1
   ```
2. Launch J.A.R.V.I.S.:
   ```powershell
   .\scripts\run.ps1
   ```
3. Run automated tests:
   ```powershell
   .venv\Scripts\pytest.exe -v
   ```

## Packaging (Windows EXE)
```powershell
.\scripts\build_windows.ps1
```
Output executable: `dist\JARVIS\JARVIS.exe`

## Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [User Guide](docs/USER_GUIDE.md)
- [Build Guide](docs/BUILD_GUIDE.md)
- [Development Status](DEVELOPMENT_STATUS.md)
