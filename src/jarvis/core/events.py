"""Application-wide Qt event bus for decoupled subsystem communication."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class EventBus(QObject):
    """Central Qt signal hub connecting UI, Voice, AI, and Automation layers."""

    user_message_submitted = Signal(str)
    transcription_ready = Signal(str)
    assistant_response_chunk = Signal(str)
    assistant_response_complete = Signal(str)
    action_executed = Signal(str, bool, str)  # (target, success, message)
    status_message = Signal(str)
    error_occurred = Signal(str)
    model_download_progress = Signal(str)
    config_updated = Signal()
    last_command_updated = Signal(str)
