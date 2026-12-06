"""Abstract base class and exceptions for modular LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterator


class AIProviderError(Exception):
    """Sanitized error raised by AI providers (never includes API keys)."""


class LLMProvider(ABC):
    """Modular interface for AI chat and structured command classification."""

    @abstractmethod
    def test_connection(self) -> tuple[bool, str]:
        """Verify API connectivity and authentication."""

    @abstractmethod
    def chat(self, messages: list[dict[str, str]]) -> str:
        """Send conversation messages and return complete assistant text."""

    @abstractmethod
    def stream_chat(self, messages: list[dict[str, str]]) -> Iterator[str]:
        """Stream assistant response tokens/chunks."""
