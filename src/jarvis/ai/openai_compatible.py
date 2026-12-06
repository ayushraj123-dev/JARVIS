"""OpenAI-compatible chat completions provider using httpx."""

from __future__ import annotations

import json
import logging
from typing import Iterator, Optional

import httpx

from jarvis.ai.provider_base import AIProviderError, LLMProvider
from jarvis.utils.security import redact_secrets

logger = logging.getLogger("jarvis.ai.openai")


class OpenAICompatibleProvider(LLMProvider):
    """Client for OpenAI-compatible /v1/chat/completions endpoints."""

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str],
        model: str,
        temperature: float = 0.4,
        max_tokens: int = 600,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.base_url = base_url.strip().rstrip("/")
        self._api_key = (api_key or "").strip()
        self.model = model.strip()
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_seconds = timeout_seconds

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _safe_error(self, message: str) -> AIProviderError:
        extra = [self._api_key] if self._api_key else None
        return AIProviderError(redact_secrets(message, extra_secrets=extra))

    def _handle_http_error(self, status_code: int, body: str = "") -> AIProviderError:
        if status_code in (401, 403):
            return self._safe_error("Authentication failed: invalid or unauthorized API key.")
        if status_code == 429:
            return self._safe_error("Rate limit exceeded by AI provider. Please wait and retry.")
        if status_code == 404:
            return self._safe_error(
                f"Endpoint or model '{self.model}' not found (HTTP 404). Check Base URL and model name."
            )
        snippet = body[:180].strip() if body else ""
        return self._safe_error(f"AI provider returned HTTP {status_code}: {snippet}")

    def test_connection(self) -> tuple[bool, str]:
        if not self._api_key:
            return False, "No API key configured. Enter an API key or use offline mode."
        url = f"{self.base_url}/models"
        try:
            with httpx.Client(timeout=min(self.timeout_seconds, 15.0)) as client:
                resp = client.get(url, headers=self._headers())
            if resp.status_code == 200:
                return True, f"Connected to {self.base_url} (model: {self.model})."
            if resp.status_code in (401, 403):
                return False, "Invalid or unauthorized API key (HTTP 401/403)."
            # Some OpenAI-compatible providers don't expose /models; try minimal chat probe
            if resp.status_code == 404:
                self.chat([{"role": "user", "content": "ping"}])
                return True, f"Connected to {self.base_url} (model: {self.model})."
            return False, f"Provider returned HTTP {resp.status_code}."
        except httpx.TimeoutException:
            return False, "Connection timed out while contacting AI provider."
        except httpx.RequestError as exc:
            return False, redact_secrets(f"Network error: {type(exc).__name__}", [self._api_key])
        except AIProviderError as exc:
            return False, str(exc)

    def chat(self, messages: list[dict[str, str]]) -> str:
        if not self._api_key:
            raise self._safe_error("API key is not configured.")
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": False,
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, headers=self._headers(), json=payload)
            if resp.status_code >= 400:
                raise self._handle_http_error(resp.status_code, resp.text)
            data = resp.json()
            choices = data.get("choices") or []
            if not choices:
                raise self._safe_error("AI provider returned an empty response.")
            content = choices[0].get("message", {}).get("content", "")
            return str(content).strip()
        except AIProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise self._safe_error("AI request timed out.") from exc
        except httpx.RequestError as exc:
            raise self._safe_error(f"Network interruption: {type(exc).__name__}") from exc
        except Exception as exc:
            raise self._safe_error(f"Unexpected AI error: {type(exc).__name__}") from exc

    def stream_chat(self, messages: list[dict[str, str]]) -> Iterator[str]:
        if not self._api_key:
            raise self._safe_error("API key is not configured.")
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                with client.stream("POST", url, headers=self._headers(), json=payload) as resp:
                    if resp.status_code >= 400:
                        body = resp.read().decode("utf-8", errors="replace")
                        raise self._handle_http_error(resp.status_code, body)
                    for line in resp.iter_lines():
                        if not line:
                            continue
                        if not line.startswith("data:"):
                            continue
                        data_str = line[len("data:"):].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                            delta = chunk["choices"][0].get("delta", {}).get("content")
                            if delta:
                                yield str(delta)
                        except (ValueError, KeyError, IndexError):
                            continue
        except AIProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise self._safe_error("AI streaming request timed out.") from exc
        except httpx.RequestError as exc:
            raise self._safe_error(f"Network interruption during stream: {type(exc).__name__}") from exc
