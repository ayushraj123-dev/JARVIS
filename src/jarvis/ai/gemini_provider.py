"""Google Gemini provider using the official google-genai Interactions API."""

from __future__ import annotations

import logging
from typing import Any, Iterator, Optional

import google.genai as genai_pkg
import httpx
from google import genai
from google.genai import _interactions_errors as ie
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from jarvis.ai.provider_base import AIProviderError, LLMProvider
from jarvis.core.constants import DEFAULT_GEMINI_MODEL, DEFAULT_THINKING_LEVEL
from jarvis.utils.security import redact_secrets

logger = logging.getLogger("jarvis.ai.gemini")

# Flat JSON Schema subset for CommandDecision (avoids $defs/$ref/anyOf edge cases)
COMMAND_DECISION_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {
            "type": "string",
            "enum": ["CHAT", "OPEN_APP", "OPEN_FOLDER", "OPEN_WEBSITE", "MULTI_ACTION", "GET_TIME", "CLARIFY"],
        },
        "target": {"type": ["string", "null"]},
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "intent": {
                        "type": "string",
                        "enum": ["OPEN_APP", "OPEN_FOLDER", "OPEN_WEBSITE", "GET_TIME"],
                    },
                    "target": {"type": ["string", "null"]},
                },
                "required": ["intent"],
            },
        },
        "display_response": {"type": "string"},
        "requires_confirmation": {"type": "boolean"},
        "clarification_question": {"type": ["string", "null"]},
    },
    "required": ["intent"],
}


class GeminiProvider(LLMProvider):
    """Client for Google Gemini models via the official Interactions API."""

    def __init__(
        self,
        api_key: Optional[str],
        model: str = DEFAULT_GEMINI_MODEL,
        thinking_level: str = DEFAULT_THINKING_LEVEL,
        max_tokens: int = 800,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self.model = (model or DEFAULT_GEMINI_MODEL).strip()
        self.thinking_level = (thinking_level or DEFAULT_THINKING_LEVEL).upper()
        self.max_tokens = max_tokens
        self.timeout_seconds = timeout_seconds

    def _client(self, max_attempts: int = 2) -> genai.Client:
        if not self._api_key:
            raise self._safe_error("Gemini API key is not configured.")
        retry_opts = genai_types.HttpRetryOptions(
            attempts=max(1, max_attempts),
            initial_delay=1.0,
            max_delay=4.0,
            exp_base=2.0,
            jitter=0.5,
            http_status_codes=[429, 500, 503, 504],
        )
        http_opts = genai_types.HttpOptions(retry_options=retry_opts)
        return genai.Client(api_key=self._api_key, http_options=http_opts)

    def _safe_error(self, message: str) -> AIProviderError:
        extra = [self._api_key] if self._api_key else None
        return AIProviderError(redact_secrets(message, extra_secrets=extra))

    def _log_diagnostic(
        self,
        exc: Exception,
        request_params: list[str],
        http_status: Any = "N/A",
        api_code: Any = "N/A",
        api_status: str = "N/A",
        api_message: str = "",
        body_text: str = "N/A",
        request_id: str = "N/A",
    ) -> None:
        extra = [self._api_key] if self._api_key else None
        sdk_ver = getattr(genai_pkg, "__version__", "unknown")
        logger.error(
            "Gemini API failure | sdk=google-genai/%s | model=%s | endpoint=generativelanguage.googleapis.com/v1/interactions | "
            "params=%s | http_status=%s | api_code=%s | api_status=%s | request_id=%s | message=%s | body=%s",
            sdk_ver,
            self.model,
            request_params,
            http_status,
            api_code,
            api_status,
            request_id,
            redact_secrets(api_message or str(exc), extra_secrets=extra),
            redact_secrets(body_text[:400], extra_secrets=extra),
        )

    def _map_api_error(
        self,
        exc: Exception,
        request_params: Optional[list[str]] = None,
    ) -> AIProviderError:
        params = request_params or []

        # 1. Interactions client errors (google.genai._interactions_errors)
        if isinstance(exc, ie.APITimeoutError):
            self._log_diagnostic(exc, params, api_status="TIMEOUT")
            return self._safe_error("Network Error: Gemini API request timed out.")

        if isinstance(exc, ie.APIConnectionError):
            self._log_diagnostic(exc, params, api_status="CONNECTION_ERROR")
            return self._safe_error(f"Network Error: Unable to reach Gemini API ({type(exc).__name__}).")

        if isinstance(exc, ie.APIStatusError):
            http_status = getattr(exc, "status_code", None)
            resp = getattr(exc, "response", None)
            headers = getattr(resp, "headers", {}) if resp is not None else {}
            request_id = headers.get("x-goog-request-id") or headers.get("x-request-id") or "N/A"
            body = getattr(exc, "body", None)
            err_obj = body.get("error", body) if isinstance(body, dict) else {}
            api_code = err_obj.get("code", "N/A") if isinstance(err_obj, dict) else "N/A"
            api_msg = err_obj.get("message", "") if isinstance(err_obj, dict) else str(exc)
            api_status = str(err_obj.get("status", api_code) if isinstance(err_obj, dict) else "").upper()

            self._log_diagnostic(
                exc,
                params,
                http_status=http_status,
                api_code=api_code,
                api_status=api_status,
                api_message=api_msg,
                body_text=repr(body) if body is not None else str(exc),
                request_id=request_id,
            )

            detail = api_msg or str(exc)
            if http_status == 400 or isinstance(exc, ie.BadRequestError):
                return self._safe_error(f"Invalid Request (HTTP 400): {detail}")
            if http_status == 401 or isinstance(exc, ie.AuthenticationError):
                return self._safe_error(f"Authentication Error (HTTP 401): {detail}")
            if http_status == 403 or isinstance(exc, ie.PermissionDeniedError):
                return self._safe_error(f"Permission or API Access Error (HTTP 403): {detail}")
            if http_status == 404 or isinstance(exc, ie.NotFoundError):
                return self._safe_error(f"Model or Endpoint Not Found (HTTP 404): {detail}")
            if http_status == 429 or isinstance(exc, ie.RateLimitError):
                return self._safe_error(f"Rate Limit / Quota Exhausted (HTTP 429): {detail}")
            if http_status == 503 or str(api_code).lower() == "service_unavailable":
                return self._safe_error(f"Service Unavailable (HTTP 503): {detail}")
            if http_status and http_status >= 500 or isinstance(exc, ie.InternalServerError):
                return self._safe_error(f"Internal Provider Error (HTTP {http_status or 500}): {detail}")
            return self._safe_error(f"Gemini API Error (HTTP {http_status or 'unknown'}): {detail}")

        # 2. Standard google.genai.errors.APIError
        if isinstance(exc, genai_errors.APIError):
            code = getattr(exc, "code", None)
            status = str(getattr(exc, "status", "") or "").upper()
            msg = str(exc)
            self._log_diagnostic(exc, params, http_status=code, api_code=code, api_status=status, api_message=msg)
            if code == 400:
                return self._safe_error(f"Invalid Request (HTTP 400): {msg}")
            if code == 401 or "UNAUTHENTICATED" in status:
                return self._safe_error(f"Authentication Error (HTTP 401): {msg}")
            if code == 403 or "PERMISSION_DENIED" in status:
                return self._safe_error(f"Permission or API Access Error (HTTP 403): {msg}")
            if code == 404 or "NOT_FOUND" in status:
                return self._safe_error(f"Model or Endpoint Not Found (HTTP 404): {msg}")
            if code == 429 or "RESOURCE_EXHAUSTED" in status or "QUOTA" in msg.upper():
                return self._safe_error(f"Rate Limit / Quota Exhausted (HTTP 429): {msg}")
            if code == 503 or "UNAVAILABLE" in status:
                return self._safe_error(f"Service Unavailable (HTTP 503): {msg}")
            if code and code >= 500:
                return self._safe_error(f"Internal Provider Error (HTTP {code}): {msg}")
            return self._safe_error(f"Gemini API Error ({code or 'unknown'}): {msg}")

        # 3. Network / Transport errors
        if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
            self._log_diagnostic(exc, params, api_status="TIMEOUT")
            return self._safe_error("Network Error: Gemini API request timed out.")
        if isinstance(exc, (httpx.RequestError, ConnectionError, OSError)):
            self._log_diagnostic(exc, params, api_status="NETWORK_ERROR")
            return self._safe_error(f"Network Error contacting Gemini API: {type(exc).__name__}")

        self._log_diagnostic(exc, params, api_status="UNEXPECTED")
        return self._safe_error(f"Unexpected Gemini error: {type(exc).__name__}: {exc}")

    def _generation_config(self, thinking_override: Optional[str] = None) -> dict[str, Any]:
        level = (thinking_override or self.thinking_level or DEFAULT_THINKING_LEVEL).lower()
        if level not in {"low", "medium", "high", "xhigh"}:
            level = "low"
        return {
            "thinking_level": level,
            "max_output_tokens": self.max_tokens,
        }

    @staticmethod
    def _split_messages(messages: list[dict[str, str]]) -> tuple[Optional[str], Any]:
        system_parts: list[str] = []
        turns: list[dict[str, str]] = []
        for msg in messages:
            role = msg.get("role", "user")
            content = (msg.get("content") or "").strip()
            if not content:
                continue
            if role == "system":
                system_parts.append(content)
            elif role == "assistant":
                turns.append({"role": "model", "content": content})
            else:
                turns.append({"role": "user", "content": content})

        system_instruction = "\n\n".join(system_parts) if system_parts else None
        if len(turns) == 1 and turns[0]["role"] == "user":
            return system_instruction, turns[0]["content"]
        return system_instruction, turns

    def test_connection(self) -> tuple[bool, str]:
        """Perform a genuine API request to verify gemini-4-hydrogen connectivity."""
        if not self._api_key:
            return False, "No Gemini API key configured. Enter an API key or use offline mode."
        try:
            client = self._client(max_attempts=1)
            interaction = client.interactions.create(
                model=self.model,
                input="Reply with OK.",
                generation_config={"thinking_level": "low", "max_output_tokens": 16},
                store=False,
                timeout=min(self.timeout_seconds, 15.0),
            )
            text = (getattr(interaction, "output_text", None) or "").strip()
            if text or getattr(interaction, "id", None):
                return True, f"Connected to Google Gemini ({self.model})."
            return False, f"Received empty response from {self.model}."
        except Exception as exc:
            return False, str(self._map_api_error(exc, ["model", "input", "generation_config", "store"]))

    def chat(self, messages: list[dict[str, str]]) -> str:
        client = self._client()
        system_instruction, input_payload = self._split_messages(messages)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "input": input_payload,
            "generation_config": self._generation_config(),
            "store": False,
            "timeout": self.timeout_seconds,
        }
        if system_instruction:
            kwargs["system_instruction"] = system_instruction

        try:
            interaction = client.interactions.create(**kwargs)
            text = (getattr(interaction, "output_text", None) or "").strip()
            if not text:
                raise self._safe_error("Gemini returned an empty response.")
            return text
        except AIProviderError:
            raise
        except Exception as exc:
            raise self._map_api_error(exc, list(kwargs.keys())) from exc

    def stream_chat(self, messages: list[dict[str, str]]) -> Iterator[str]:
        client = self._client()
        system_instruction, input_payload = self._split_messages(messages)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "input": input_payload,
            "generation_config": self._generation_config(),
            "stream": True,
            "store": False,
            "timeout": self.timeout_seconds,
        }
        if system_instruction:
            kwargs["system_instruction"] = system_instruction

        try:
            stream = client.interactions.create(**kwargs)
            for event in stream:
                if getattr(event, "event_type", None) == "step.delta":
                    delta = getattr(event, "delta", None)
                    if delta is not None and getattr(delta, "type", None) == "text":
                        chunk = getattr(delta, "text", None)
                        if chunk:
                            yield str(chunk)
        except AIProviderError:
            raise
        except Exception as exc:
            raise self._map_api_error(exc, list(kwargs.keys())) from exc

    def classify_structured(
        self,
        system_instruction: str,
        user_text: str,
        json_schema: Optional[dict[str, Any]] = None,
    ) -> str:
        """Use Gemini v1 Interactions structured output with LOW/MEDIUM thinking."""
        client = self._client()
        thinking = self.thinking_level.lower()
        if thinking not in {"low", "medium"}:
            thinking = "low"

        schema = json_schema or COMMAND_DECISION_JSON_SCHEMA
        kwargs: dict[str, Any] = {
            "model": self.model,
            "input": user_text,
            "system_instruction": system_instruction,
            "generation_config": {
                "thinking_level": thinking,
                "max_output_tokens": 512,
            },
            "response_format": schema,
            "store": False,
            "timeout": self.timeout_seconds,
        }
        try:
            interaction = client.interactions.create(**kwargs)
            return (getattr(interaction, "output_text", None) or "").strip()
        except AIProviderError:
            raise
        except Exception as exc:
            raise self._map_api_error(exc, list(kwargs.keys())) from exc
