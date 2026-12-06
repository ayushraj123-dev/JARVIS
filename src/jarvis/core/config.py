"""Persistent application configuration backed by Pydantic and platformdirs."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from jarvis.core.constants import (
    DEFAULT_AI_BASE_URL,
    DEFAULT_AI_MAX_TOKENS,
    DEFAULT_AI_MODEL,
    DEFAULT_AI_PROVIDER,
    DEFAULT_AI_TEMPERATURE,
    DEFAULT_AI_TIMEOUT_SECONDS,
    DEFAULT_MAX_HISTORY_MESSAGES,
    DEFAULT_STT_VOCABULARY,
    DEFAULT_THINKING_LEVEL,
    DEFAULT_TTS_RATE,
    DEFAULT_TTS_VOLUME,
    DEFAULT_WHISPER_LANGUAGE,
    DEFAULT_WHISPER_MODEL,
    THINKING_LEVELS,
)
from jarvis.utils.paths import get_config_file
from jarvis.utils.validators import is_valid_http_url

logger = logging.getLogger("jarvis.config")


class AIConfig(BaseModel):
    """AI provider settings (API key is never stored here; it lives in keyring)."""

    provider_name: str = DEFAULT_AI_PROVIDER
    base_url: str = DEFAULT_AI_BASE_URL
    model: str = DEFAULT_AI_MODEL
    thinking_level: str = DEFAULT_THINKING_LEVEL
    temperature: float = Field(default=DEFAULT_AI_TEMPERATURE, ge=0.0, le=2.0)
    max_tokens: int = Field(default=DEFAULT_AI_MAX_TOKENS, ge=64, le=16384)
    timeout_seconds: float = Field(default=DEFAULT_AI_TIMEOUT_SECONDS, ge=5.0, le=120.0)
    stream_responses: bool = True

    @field_validator("thinking_level")
    @classmethod
    def validate_thinking_level(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned not in THINKING_LEVELS:
            raise ValueError(f"thinking_level must be one of {THINKING_LEVELS}.")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not is_valid_http_url(cleaned):
            raise ValueError("AI base_url must be a valid http:// or https:// URL.")
        return cleaned


class VoiceConfig(BaseModel):
    """Speech-to-text and text-to-speech configuration."""

    input_device_index: Optional[int] = None
    input_device_name: str = "System Default"
    whisper_model: str = DEFAULT_WHISPER_MODEL
    whisper_language: str = DEFAULT_WHISPER_LANGUAGE
    stt_vocabulary: str = DEFAULT_STT_VOCABULARY
    beam_size: int = Field(default=5, ge=1, le=10)
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    save_test_recordings: bool = False
    prefer_gpu: bool = False
    tts_voice_id: Optional[str] = None
    tts_voice_name: str = "System Default"
    tts_rate: int = Field(default=DEFAULT_TTS_RATE, ge=80, le=350)
    tts_volume: float = Field(default=DEFAULT_TTS_VOLUME, ge=0.0, le=1.0)
    auto_speak_responses: bool = True


class UIConfig(BaseModel):
    """Theme, animation, and startup preferences."""

    accent_color: str = "#00E5FF"
    secondary_accent: str = "#7C4DFF"
    animations_enabled: bool = True
    animation_fps: int = Field(default=30, ge=15, le=60)
    show_onboarding_on_startup: bool = True
    persist_chat_history: bool = False
    max_history_messages: int = Field(default=DEFAULT_MAX_HISTORY_MESSAGES, ge=4, le=100)


class WorkspaceProfileConfig(BaseModel):
    """A user-configurable workspace profile of apps, folders, and websites."""

    apps: list[str] = Field(default_factory=list)
    folders: list[str] = Field(default_factory=list)
    websites: list[str] = Field(default_factory=list)


class AutomationConfig(BaseModel):
    """User-configured application, folder, website, and workspace aliases."""

    custom_apps: dict[str, str] = Field(default_factory=dict)
    custom_folders: dict[str, str] = Field(default_factory=dict)
    custom_websites: dict[str, str] = Field(default_factory=dict)
    workspaces: dict[str, WorkspaceProfileConfig] = Field(
        default_factory=lambda: {
            "coding": WorkspaceProfileConfig(
                apps=["visual_studio_code", "google_chrome"],
                folders=["documents"],
                websites=[],
            )
        }
    )


class AppConfig(BaseModel):
    """Root application configuration."""

    ai: AIConfig = Field(default_factory=AIConfig)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    ui: UIConfig = Field(default_factory=UIConfig)
    automation: AutomationConfig = Field(default_factory=AutomationConfig)
    onboarding_completed: bool = False
    gemini_migration_prompted: bool = False


class ConfigManager:
    """Loads, validates, and persists AppConfig to JSON outside the executable."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self.config_path = config_path or get_config_file()
        self.config: AppConfig = self.load()

    def load(self) -> AppConfig:
        """Load configuration from disk or return defaults if missing/corrupt."""
        if not self.config_path.exists():
            cfg = AppConfig(gemini_migration_prompted=True)
            self.save(cfg)
            return cfg
        try:
            raw = self.config_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            return AppConfig.model_validate(data)
        except Exception as exc:
            logger.warning("Failed to load config (%s); using defaults.", type(exc).__name__)
            return AppConfig()

    def save(self, config: Optional[AppConfig] = None) -> None:
        """Persist configuration atomically to disk."""
        target = config or self.config
        self.config = target
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.config_path.with_suffix(".tmp")
        tmp_path.write_text(
            target.model_dump_json(indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(self.config_path)
