"""Tests for configuration validation and persistence."""

from __future__ import annotations

from pathlib import Path
import pytest
from pydantic import ValidationError

from jarvis.core.config import AIConfig, AppConfig, ConfigManager


def test_config_persistence_roundtrip(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    mgr = ConfigManager(config_path=cfg_file)
    mgr.config.ai.model = "gpt-4.1-mini"
    mgr.config.voice.tts_rate = 210
    mgr.config.automation.custom_folders["projects"] = str(tmp_path)
    mgr.save()

    reloaded = ConfigManager(config_path=cfg_file)
    assert reloaded.config.ai.model == "gpt-4.1-mini"
    assert reloaded.config.voice.tts_rate == 210
    assert reloaded.config.automation.custom_folders["projects"] == str(tmp_path)
    # Ensure no API key field exists in persisted JSON
    raw = cfg_file.read_text(encoding="utf-8")
    assert "api_key" not in raw


def test_ai_config_rejects_invalid_url() -> None:
    with pytest.raises(ValidationError):
        AIConfig(base_url="ftp://invalid-scheme.local")
    with pytest.raises(ValidationError):
        AIConfig(base_url="not-a-url")


def test_corrupt_config_falls_back_to_defaults(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text("{corrupt json", encoding="utf-8")
    mgr = ConfigManager(config_path=cfg_file)
    assert isinstance(mgr.config, AppConfig)
    assert mgr.config.ai.provider_name == "google_gemini"
    assert mgr.config.ai.model == "gemini-4-hydrogen"
    assert mgr.config.ai.thinking_level == "LOW"


def test_thinking_level_validation() -> None:
    for level in ("low", "MEDIUM", "high", "XHIGH"):
        cfg = AIConfig(thinking_level=level)
        assert cfg.thinking_level == level.upper()
    with pytest.raises(ValidationError):
        AIConfig(thinking_level="INVALID_LEVEL")
