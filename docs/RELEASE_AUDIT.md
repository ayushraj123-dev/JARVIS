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
- `pytest -p no:cacheprovider -v`: **59 passed** (unit + mocked provider + request lifecycle + dual-worker isolation + allowlisted `OPEN_WEBSITE` + `scipy` resampling/clipping + `VoiceCommandNormalizer` + `TranscriptValidator` repetition/hallucination + buffer isolation + `Last Command` telemetry + UI smoke tests).
- Audio & Repetition Safety: per-session `recording_id` buffer isolation, `MIN_SPEECH_RMS=0.008` quiet-input guard, single-pass Whisper segment aggregation with overlap deduplication, `validate_transcript()` rejection of repeated phrases/n-grams/silence hallucinations, and `MAX_LOCAL_ACTIONS_PER_REQUEST=3` deduplication.
- Benchmark & Diagnostic Tools: [VOICE_BENCHMARK.md](VOICE_BENCHMARK.md) and `scripts/test_audio_diagnostic.py`.
