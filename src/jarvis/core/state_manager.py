"""Thread-safe application state manager with Qt signal notifications."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from jarvis.core.constants import AssistantState


class StateManager(QObject):
    """Tracks J.A.R.V.I.S. operational state and broadcasts transitions."""

    state_changed = Signal(str, str)  # (state_value, status_detail)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._state: AssistantState = AssistantState.IDLE
        self._detail: str = "System ready"

    @property
    def state(self) -> AssistantState:
        return self._state

    @property
    def detail(self) -> str:
        return self._detail

    def set_state(self, new_state: AssistantState, detail: str = "") -> None:
        self._state = new_state
        self._detail = detail or new_state.value.title()
        self.state_changed.emit(self._state.value, self._detail)
