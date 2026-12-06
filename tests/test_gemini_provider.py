"""Tests for GeminiProvider using the official google-genai Interactions API."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from google.genai import errors as genai_errors

from jarvis.ai.gemini_provider import GeminiProvider
from jarvis.ai.provider_base import AIProviderError
from jarvis.core.schemas import CommandDecision
from jarvis.utils.security import _account_name


def test_separate_keyring_accounts_for_gemini_and_openai() -> None:
    assert _account_name("google_gemini") != _account_name("openai_compatible")
    assert _account_name("google_gemini") == "ai_key_google_gemini"


def test_gemini_chat_uses_interactions_api_and_thinking_level() -> None:
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        id="int_123",
        output_text="All systems nominal, sir.",
    )

    provider = GeminiProvider(
        api_key="AIzaSyFakeTestKey123456",
        model="gemini-4-hydrogen",
        thinking_level="MEDIUM",
    )
    with patch.object(provider, "_client", return_value=mock_client):
        reply = provider.chat(
            [
                {"role": "system", "content": "You are JARVIS."},
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": "Good evening."},
                {"role": "user", "content": "Status?"},
            ]
        )

    assert reply == "All systems nominal, sir."
    kwargs = mock_client.interactions.create.call_args.kwargs
    assert kwargs["model"] == "gemini-4-hydrogen"
    assert kwargs["system_instruction"] == "You are JARVIS."
    assert kwargs["generation_config"]["thinking_level"] == "medium"
    assert kwargs["input"] == [
        {"role": "user", "content": "Hello"},
        {"role": "model", "content": "Good evening."},
        {"role": "user", "content": "Status?"},
    ]


def test_gemini_stream_chat_yields_text_deltas() -> None:
    events = [
        SimpleNamespace(event_type="interaction.created"),
        SimpleNamespace(
            event_type="step.delta",
            delta=SimpleNamespace(type="text", text="Hello "),
        ),
        SimpleNamespace(
            event_type="step.delta",
            delta=SimpleNamespace(type="text", text="world."),
        ),
        SimpleNamespace(event_type="interaction.completed"),
    ]
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = iter(events)

    provider = GeminiProvider(api_key="AIzaSyFakeTestKey123456", thinking_level="LOW")
    with patch.object(provider, "_client", return_value=mock_client):
        chunks = list(provider.stream_chat([{"role": "user", "content": "Hi"}]))

    assert chunks == ["Hello ", "world."]
    assert mock_client.interactions.create.call_args.kwargs["stream"] is True


def test_gemini_structured_classification_prefers_low_thinking() -> None:
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text='{"intent": "CHAT", "display_response": "Hi"}'
    )

    provider = GeminiProvider(
        api_key="AIzaSyFakeTestKey123456",
        model="gemini-4-hydrogen",
        thinking_level="XHIGH",
    )
    with patch.object(provider, "_client", return_value=mock_client):
        raw = provider.classify_structured(
            "Route command",
            "Explain quantum computing",
            CommandDecision.model_json_schema(),
        )

    assert '"intent": "CHAT"' in raw
    kwargs = mock_client.interactions.create.call_args.kwargs
    assert "response_mime_type" not in kwargs
    assert "response_format" in kwargs
    assert kwargs["generation_config"]["thinking_level"] == "low"


def test_gemini_interactions_bad_request_and_503_mapping() -> None:
    from google.genai import _interactions_errors as ie

    secret = "AIzaSySecretKey999999"
    provider = GeminiProvider(api_key=secret)
    mock_client = MagicMock()

    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1/interactions")
    resp_400 = httpx.Response(400, request=req)
    bad_req = ie.BadRequestError(
        "Error code: 400",
        response=resp_400,
        body={"error": {"message": "Invalid field", "code": "invalid_request"}},
    )
    mock_client.interactions.create.side_effect = bad_req
    with patch.object(provider, "_client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc_400:
            provider.chat([{"role": "user", "content": "Hi"}])
    assert "Invalid Request (HTTP 400)" in str(exc_400.value)
    assert secret not in str(exc_400.value)

    resp_503 = httpx.Response(503, request=req)
    srv_503 = ie.InternalServerError(
        "Error code: 503",
        response=resp_503,
        body={"error": {"message": "High demand", "code": "service_unavailable"}},
    )
    mock_client.interactions.create.side_effect = srv_503
    with patch.object(provider, "_client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc_503:
            provider.chat([{"role": "user", "content": "Hi"}])
    assert "Service Unavailable (HTTP 503)" in str(exc_503.value)


def test_gemini_connection_test_requires_live_request() -> None:
    provider_no_key = GeminiProvider(api_key="")
    ok, msg = provider_no_key.test_connection()
    assert ok is False
    assert "No Gemini API key" in msg

    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(id="int_ok", output_text="OK")
    provider = GeminiProvider(api_key="AIzaSyFakeTestKey123456")
    with patch.object(provider, "_client", return_value=mock_client):
        ok, msg = provider.test_connection()
    assert ok is True
    assert "gemini-4-hydrogen" in msg


def test_gemini_error_mapping_429_and_timeout_redacts_key() -> None:
    secret = "AIzaSySecretKey999999"
    provider = GeminiProvider(api_key=secret)
    mock_client = MagicMock()

    api_err = genai_errors.APIError(
        code=429,
        response_json={"error": {"message": f"Quota exceeded for {secret}", "status": "RESOURCE_EXHAUSTED"}},
    )
    mock_client.interactions.create.side_effect = api_err
    with patch.object(provider, "_client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc_info:
            provider.chat([{"role": "user", "content": "Hi"}])
    assert "429" in str(exc_info.value)
    assert secret not in str(exc_info.value)

    mock_client.interactions.create.side_effect = httpx.TimeoutException("timed out")
    with patch.object(provider, "_client", return_value=mock_client):
        with pytest.raises(AIProviderError) as exc_info2:
            provider.chat([{"role": "user", "content": "Hi"}])
    assert "timed out" in str(exc_info2.value).lower()
