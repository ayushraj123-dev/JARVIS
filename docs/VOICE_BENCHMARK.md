# J.A.R.V.I.S. Voice Command Transcription Benchmark

Use this repeatable manual benchmark to evaluate real microphone capture and Whisper transcription accuracy across models (`base` vs `small.en` / `small`).

## English Benchmark Phrases

| # | Reference Phrase | Expected Intent & Target | Raw Transcript | Correct Intent? | Latency (s) |
|---|---|---|---|---|---|
| 1 | Open Chrome. | `OPEN_APP -> google_chrome` | | | |
| 2 | Open YouTube. | `OPEN_WEBSITE -> youtube` | | | |
| 3 | Open VS Code. | `OPEN_APP -> visual_studio_code` | | | |
| 4 | Open Downloads. | `OPEN_FOLDER -> downloads` | | | |
| 5 | Open Documents. | `OPEN_FOLDER -> documents` | | | |
| 6 | What time is it? | `GET_TIME -> clock` | | | |
| 7 | Open Spotify. | `OPEN_APP -> spotify` | | | |
| 8 | Open GitHub. | `OPEN_WEBSITE -> github` | | | |
| 9 | Stop speaking. | Local TTS stop | | | |
| 10 | Hey JARVIS. | Conversational greeting | | | |

## Multilingual / Hinglish Benchmark Phrases

Select **Multilingual / Hinglish** (or **Hindi**) in **Settings -> Recognition Language**:

| # | Reference Phrase | Expected Intent & Target | Raw Transcript | Correct Intent? | Latency (s) |
|---|---|---|---|---|---|
| 11 | JARVIS, Chrome kholo. | `OPEN_APP -> google_chrome` | | | |
| 12 | Downloads folder kholo. | `OPEN_FOLDER -> downloads` | | | |
| 13 | YouTube open karo. | `OPEN_WEBSITE -> youtube` | | | |
| 14 | VS Code launch karo. | `OPEN_APP -> visual_studio_code` | | | |
