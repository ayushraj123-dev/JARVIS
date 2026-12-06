"""Bounded conversation context manager."""

from __future__ import annotations

from collections import deque


class ConversationManager:
    """Maintains bounded chat history and remembers the last assistant utterance."""

    def __init__(self, max_messages: int = 20) -> None:
        self._max_messages = max(4, max_messages)
        self._history: deque[dict[str, str]] = deque(maxlen=self._max_messages)
        self._last_assistant_response: str = ""

    @property
    def last_assistant_response(self) -> str:
        return self._last_assistant_response

    def set_max_messages(self, max_messages: int) -> None:
        self._max_messages = max(4, max_messages)
        items = list(self._history)[-self._max_messages :]
        self._history = deque(items, maxlen=self._max_messages)

    def add_user_message(self, content: str) -> None:
        cleaned = content.strip()
        if cleaned:
            self._history.append({"role": "user", "content": cleaned})

    def add_assistant_message(self, content: str) -> None:
        cleaned = content.strip()
        if cleaned:
            self._last_assistant_response = cleaned
            self._history.append({"role": "assistant", "content": cleaned})

    def build_messages(self, system_prompt: str) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(self._history)
        return messages

    def clear(self) -> None:
        self._history.clear()
        self._last_assistant_response = ""
