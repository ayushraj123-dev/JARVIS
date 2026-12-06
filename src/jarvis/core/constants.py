"""Application-wide constants and default settings."""

from __future__ import annotations

from enum import Enum

APP_DISPLAY_NAME = "J.A.R.V.I.S."
APP_FULL_TITLE = "J.A.R.V.I.S. — Just A Rather Very Intelligent System"
APP_VERSION = "1.0.0"

PROVIDER_GEMINI = "google_gemini"
PROVIDER_OPENAI = "openai_compatible"
AI_PROVIDERS = [PROVIDER_GEMINI, PROVIDER_OPENAI]
PROVIDER_LABELS = {
    PROVIDER_GEMINI: "Google Gemini (Native API)",
    PROVIDER_OPENAI: "OpenAI Compatible API (Optional)",
}
PROVIDER_SHORT_NAMES = {
    PROVIDER_GEMINI: "Google Gemini",
    PROVIDER_OPENAI: "OpenAI Compatible",
}

DEFAULT_AI_PROVIDER = PROVIDER_GEMINI
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_AI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_AI_MODEL = DEFAULT_GEMINI_MODEL
THINKING_LEVELS = ["LOW", "MEDIUM", "HIGH", "XHIGH"]
DEFAULT_THINKING_LEVEL = "LOW"
DEFAULT_AI_TEMPERATURE = 0.4
DEFAULT_AI_MAX_TOKENS = 800
DEFAULT_AI_TIMEOUT_SECONDS = 45.0

WHISPER_MODELS = ["tiny", "base", "small.en", "small", "medium", "large-v3"]
DEFAULT_WHISPER_MODEL = "small.en"
DEFAULT_WHISPER_LANGUAGE = "en"  # 'en', 'hi', 'auto', 'hinglish'
RECOGNITION_LANGUAGES = [
    ("en", "English"),
    ("hi", "Hindi"),
    ("auto", "Automatic Detection"),
    ("hinglish", "Multilingual / Hinglish"),
]
DEFAULT_STT_VOCABULARY = (
    "JARVIS, Google Chrome, Chrome, Microsoft Edge, Visual Studio Code, "
    "VS Code, V S Code, YouTube, You Tube, Downloads, Documents, "
    "Calculator, Spotify, Discord, GitHub, Google, ChatGPT, Gemini"
)

DEFAULT_TTS_RATE = 175
DEFAULT_TTS_VOLUME = 0.9

DEFAULT_MAX_HISTORY_MESSAGES = 20

SAMPLE_RATE_HZ = 16000
AUDIO_CHANNELS = 1


class AssistantState(str, Enum):
    """Operational states reflected in the GUI and reactor core animation."""

    IDLE = "IDLE"
    LISTENING = "LISTENING"
    PROCESSING = "PROCESSING"
    SPEAKING = "SPEAKING"
    ERROR = "ERROR"
