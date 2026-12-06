"""Tests for Pydantic command schemas, JSON parsing, and AI provider error handling."""

from __future__ import annotations

import httpx
from unittest.mock import MagicMock, patch

from jarvis.ai.openai_compatible import OpenAICompatibleProvider
from jarvis.ai.provider_base import AIProviderError
from jarvis.core.command_router import parse_decision_json
from jarvis.core.schemas import IntentType
from jarvis.utils.security import redact_secrets


def test_parse_valid_decision_json() -> None:
    raw = '{"intent": "OPEN_APP", "target": "visual_studio_code", "display_response": "Opening VS Code."}'
    decision = parse_decision_json(raw)
    assert decision is not None
    assert decision.intent == IntentType.OPEN_APP
    assert decision.target == "visual_studio_code"


def test_parse_fenced_decision_json() -> None:
    raw = '```json\n{"intent": "OPEN_FOLDER", "target": "downloads"}\n```'
    decision = parse_decision_json(raw)
    assert decision is not None
    assert decision.intent == IntentType.OPEN_FOLDER
    assert decision.target == "downloads"


def test_parse_invalid_json_returns_none() -> None:
    assert parse_decision_json("not json at all") is None
    assert parse_decision_json('{"intent": "INVALID_INTENT"}') is None


def test_secret_redaction_strips_keys() -> None:
    text = "Authorization: Bearer sk-1234567890abcdef failed for api_key=my_secret_token_99"
    redacted = redact_secrets(text, extra_secrets=["my_secret_token_99"])
    assert "sk-1234567890abcdef" not in redacted
    assert "my_secret_token_99" not in redacted
    assert "[REDACTED]" in redacted


def test_provider_handles_invalid_key_401() -> None:
    provider = OpenAICompatibleProvider("https://api.example.com/v1", "sk-secret12345", "gpt-4o-mini")
    mock_resp = MagicMock()
    mock_resp.status_code = 401
    mock_resp.text = "Unauthorized"

    with patch("httpx.Client.post", return_value=mock_resp):
        try:
            provider.chat([{"role": "user", "content": "hi"}])
            assert False, "Expected AIProviderError"
        except AIProviderError as exc:
            assert "Authentication failed" in str(exc)
            assert "sk-secret12345" not in str(exc)


def test_provider_handles_timeout() -> None:
    provider = OpenAICompatibleProvider("https://api.example.com/v1", "sk-secret12345", "gpt-4o-mini")
    with patch("httpx.Client.post", side_effect=httpx.TimeoutException("timed out")):
        try:
            provider.chat([{"role": "user", "content": "hi"}])
            assert False, "Expected AIProviderError"
        except AIProviderError as exc:
            assert "timed out" in str(exc).lower()
