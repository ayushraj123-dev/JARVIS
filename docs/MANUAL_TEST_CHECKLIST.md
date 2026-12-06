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

3. **Offline Automation Commands**
   - Type `"Open Notepad"` -> confirms Notepad opens and action status is logged.
   - Type `"Open Downloads"` -> confirms Downloads folder opens in Explorer.
   - Type `"Open Notepad and Downloads"` -> confirms sequential multi-action execution.
   - Type `"Open NonExistentApp"` -> confirms graceful refusal without crash.

4. **Voice Input (STT) & Output (TTS)**
   - Click **Listen (Ctrl+Space)**, speak a phrase, click **Stop & Send**.
   - Verify `LISTENING` waveform reacts to voice, `PROCESSING` animates during Whisper transcription, and transcribed text appears in chat.
   - Verify `SPEAKING` state animates during SAPI TTS playback and **Stop Voice** interrupts immediately.

5. **AI Provider & Security**
   - Enter API Base URL, Model, and API Key in Settings and save.
   - Restart the app and verify the API key is NOT displayed in Settings or `config.json` or `jarvis.log`.
   - Click **Test API Connection** and verify live status.
