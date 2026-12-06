# J.A.R.V.I.S. Manual Testing Checklist

1. **First Launch & Onboarding**
   - Launch `JARVIS.exe` (or `.venv\Scripts\python.exe main.py`).
   - Verify onboarding wizard displays configuration, microphone, and speech model status.
   - Click **Test Microphone** and confirm peak level feedback.
   - Click **Skip / Offline Mode** (or enter API key and click **Save & Launch**).

2. **Futuristic GUI & Reactor Core**
   - Confirm dark charcoal/cyan/violet console renders cleanly without clipping.
   - Verify `IDLE` breathing animation runs smoothly without high CPU usage.
   - Switch between Dashboard, AI Conversation, Command History, App & Folder Shortcuts, Settings, and About.

3. **Offline Desktop Control Pack**
   - Type `"Open Notepad"`, `"Open Downloads"`, `"Open YouTube"`, `"Set my volume to 40 percent"`, `"Battery status"`, `"System uptime"`, `"Find my Python files"`, and `"Open my coding workspace"`.
   - Confirm each executes locally without calling Gemini, updates **Recent Result** in **Desktop Control**, and `"Lock my computer"` prompts for confirmation before locking.

4. **Voice Input (STT), Calibration & Output (TTS)**
   - In **Settings**, click **Record & Transcribe (2.5s)** to verify your active microphone's hardware sample rate, RMS/peak levels, clipping status, raw transcript, and detected language.
   - Click **Listen (Ctrl+Space)**, speak phrases from `docs/VOICE_BENCHMARK.md` (e.g., `"Open VS Code"`, `"Open YouTube"`, `"Open Chrome"`), and click **Stop & Send**.
   - Verify `HEARD` shows the raw Whisper transcript, `INTERPRETED` shows the normalized local command when matched, `Last Command` updates only on successful execution, and `SPEAKING` animates during SAPI TTS playback.
   - Optional diagnostic: run `.venv\Scripts\python.exe scripts\test_audio_diagnostic.py --playback` to inspect per-segment Whisper metrics and `validate_transcript` output on a real recording.

5. **AI Provider (Gemini 4 Hydrogen) & Security**
   - In **Settings**, confirm `google_gemini` and `gemini-4-hydrogen` are selected by default, with Thinking Level options (`LOW`, `MEDIUM`, `HIGH`, `XHIGH`).
   - Enter your Google Gemini API key and click **Save Settings** (stored separately from any OpenAI-compatible key in Windows Credential Manager).
   - Restart the app and verify the API key is NOT displayed in Settings, `config.json`, or `jarvis.log`, and Telemetry shows `Key Configured (Unverified)` until tested or used.
   - Click **Test API Connection** to run a live `gemini-4-hydrogen` Interactions API check and confirm Telemetry updates to `Connected` (or an accurate status such as `Service Unavailable` / `Invalid API Key` / `Rate Limited`).
   - Test a conversational query, verify **Retry Last** recovers cleanly from any transient API error, and verify switching to `openai_compatible` retains separate credentials.
