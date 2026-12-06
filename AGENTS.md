# AGENTS.md — J.A.R.V.I.S. Desktop Assistant

## Project Overview
J.A.R.V.I.S. (Just A Rather Very Intelligent System) is a standalone Windows 11 64-bit desktop AI assistant built with Python 3.12, PySide6, `faster-whisper`, `pyttsx3` (Windows SAPI), `httpx`, `pydantic`, `keyring`, and `PyInstaller`.

## Architecture & Layer Separation
Maintain strict separation between layers under `src/jarvis/`:
- `core/`: Application config, constants, logging (with secret redaction), event bus/signals, state machine (`IDLE`, `LISTENING`, `PROCESSING`, `SPEAKING`, `ERROR`), Pydantic schemas, and natural-language command router.
- `ai/`: Modular `LLMProvider` base class, `OpenAICompatibleProvider` (streaming + non-streaming), `ConversationManager` (bounded context), and system prompts.
- `voice/`: `AudioCapture` (`sounddevice`), `SpeechRecognizer` (`faster-whisper` with CPU default & optional CUDA), `SpeechSynthesizer` (`pyttsx3` Windows SAPI on dedicated worker), and `AudioManager`.
- `automation/`: Allowlisted `AppRegistry`, `FolderRegistry`, `ActionValidator`, `ActionExecutor`, and `windows_integration` (`os.startfile`, `subprocess.Popen` with `shell=False` and arg lists).
- `ui/`: PySide6 dark futuristic console (`MainWindow`, `Dashboard`, `ChatPanel`, `SettingsPanel`, animated `JarvisCoreWidget`, custom `styles/`, `components/`).
- `utils/`: `paths.py` (`platformdirs`), `security.py` (`keyring` + log redaction), `validators.py`.

## Mandatory Security Rules
1. NEVER use `shell=True` in `subprocess`.
2. NEVER execute arbitrary shell commands, PowerShell, Python `eval`/`exec`, file deletion, or registry edits.
3. NEVER store or log API keys in plaintext files, source code, or logs. Always use `keyring` via `utils/security.py`.
4. All automation actions must pass through `ActionValidator` against allowlisted `AppRegistry` and `FolderRegistry` entries.
5. Never block the Qt GUI thread with network I/O, audio recording, Whisper transcription, or TTS synthesis.

## Development & Verification Commands
- Activate venv: `.venv\Scripts\Activate.ps1`
- Run tests: `.venv\Scripts\pytest.exe -v`
- Run app: `.venv\Scripts\python.exe main.py`
- Build EXE: `.\scripts\build_windows.ps1`
