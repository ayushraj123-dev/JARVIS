# J.A.R.V.I.S. Architecture

## Layered Design
1. **UI Layer (`src/jarvis/ui/`)**: PySide6 widgets, custom QPainter reactor core (`JarvisCoreWidget`), onboarding dialog, dashboard, chat panel, command history, shortcuts manager, and settings panel. Communicates with core/workers strictly via Qt signals and slots.
2. **Core Layer (`src/jarvis/core/`)**: Configuration persistence (`platformdirs` JSON config), rotating logger with secret redaction, application state machine (`AssistantState`), Pydantic schemas (`IntentType`, `CommandDecision`), and `CommandRouter` (offline fast-path + AI-assisted structured intent classification).
3. **AI Layer (`src/jarvis/ai/`)**: `LLMProvider` abstract interface, `OpenAICompatibleProvider` (`httpx` sync/streaming), `ConversationManager` (bounded sliding window), and system prompts.
4. **Voice Layer (`src/jarvis/voice/`)**: `AudioCapture` (`sounddevice` stream), `SpeechRecognizer` (`faster-whisper` with persistent model cache in `platformdirs`), `SpeechSynthesizer` (`pyttsx3` SAPI on dedicated worker thread with queue/interrupt), and `AudioManager`.
5. **Automation Layer (`src/jarvis/automation/`)**: `AppRegistry` (built-in Windows apps + Start Menu discovery + user aliases), `FolderRegistry` (Windows Known Folders + user aliases), `ActionValidator`, `ActionExecutor`, and `windows_integration` (`os.startfile`, `subprocess.Popen` with `shell=False`).
6. **Utils (`src/jarvis/utils/`)**: Cross-environment paths (`platformdirs`, PyInstaller `_MEIPASS` asset resolution), `keyring` credential manager, and input validators.

## Security Boundaries
- API keys are stored in Windows Credential Manager (`keyring`), never in `config.json` or logs.
- `subprocess` is only invoked with explicit argument lists and `shell=False`.
- The LLM outputs structured JSON intents; `ActionValidator` independently verifies every target against local allowlists before `ActionExecutor` runs.
