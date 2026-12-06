# J.A.R.V.I.S. Release Audit

## Build & Dependency Verification
- **Python**: 3.12.14 (`.venv`)
- **Official Gemini SDK**: `google-genai==3.7.0` (`google-generativeai` not installed — zero conflict)
- **GUI Framework**: `PySide6==6.8.3`
- **Voice STT/TTS**: `faster-whisper==1.1.1` (with `requests==2.34.2`), `sounddevice==0.5.6`, `pyttsx3==2.98`

## Security & Credential Posture
- Gemini (`ai_key_google_gemini`) and OpenAI-compatible (`ai_key_openai_compatible`) API keys are stored separately in Windows Credential Manager via `keyring`.
- Diagnostic logging (`jarvis.ai.gemini`) logs `google-genai` version, model ID, endpoint, parameter names, HTTP status, Google error code/message, and `x-goog-request-id` while redacting API keys and tokens.
- No `shell=True` or arbitrary command execution.

## Test Verification
- `pytest -p no:cacheprovider -v`: **39 passed** (unit + mocked provider + request lifecycle + dual-worker isolation + UI smoke tests).
- Request lifecycle: unique `request_id` tracking, bounded `HttpRetryOptions` (`attempts=2` with exponential backoff + jitter), finite 45s watchdog timeout, `Cancel Request`, and independent `_LocalCommandWorker` so local commands (`Open Downloads`, `Open Chrome`) never wait on or get blocked by pending Gemini requests.
