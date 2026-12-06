"""Application-wide constants and default settings."""

from __future__ import annotations

from enum import Enum

APP_DISPLAY_NAME = "J.A.R.V.I.S."
APP_FULL_TITLE = "J.A.R.V.I.S. — Just A Rather Very Intelligent System"
APP_VERSION = "1.0.0"

DEFAULT_AI_PROVIDER = "openai_compatible"
DEFAULT_AI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_AI_MODEL = "gpt-4o-mini"
DEFAULT_AI_TEMPERATURE = 0.4
DEFAULT_AI_MAX_TOKENS = 600
DEFAULT_AI_TIMEOUT_SECONDS = 30.0

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3"]
DEFAULT_WHISPER_MODEL = "base"
DEFAULT_WHISPER_LANGUAGE = "auto"  # Supports English, Hindi, and Hinglish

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
