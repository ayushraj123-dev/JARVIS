"""Right-side system telemetry and recent activity panel."""

from __future__ import annotations

from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)


class TelemetryPanel(QFrame):
    """Displays live AI provider, model, microphone, voice, and activity status."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TelemetryPanel")
        self.setFixedWidth(270)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(10)

        header = QLabel("SYSTEM TELEMETRY")
        header.setObjectName("SectionTitle")
        layout.addWidget(header)

        self._provider_lbl = self._add_metric(layout, "AI Provider", "Google Gemini")
        self._model_lbl = self._add_metric(layout, "Connected Model", "gemini-4-hydrogen")
        self._api_status_lbl = self._add_metric(layout, "API Status", "Not Configured")
        self._mic_status_lbl = self._add_metric(layout, "Microphone", "Checking...")
        self._voice_lbl = self._add_metric(layout, "Output Voice", "System Default")
        self._last_cmd_lbl = self._add_metric(layout, "Last Command", "None")

        act_label = QLabel("RECENT ACTIVITY")
        act_label.setObjectName("SectionTitle")
        act_label.setStyleSheet("margin-top: 8px; color: #00E5FF; font-size: 12px; font-weight: 700;")
        layout.addWidget(act_label)

        self._activity_list = QListWidget()
        self._activity_list.setWordWrap(True)
        layout.addWidget(self._activity_list, 1)

    def _add_metric(self, parent_layout: QVBoxLayout, title: str, initial: str) -> QLabel:
        card = QFrame()
        card.setObjectName("GlassPanel")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(10, 7, 10, 7)
        card_layout.setSpacing(2)

        t_lbl = QLabel(title.upper())
        t_lbl.setStyleSheet("color: #6E87A8; font-size: 10px; font-weight: 700; letter-spacing: 0.8px;")
        v_lbl = QLabel(initial)
        v_lbl.setWordWrap(True)
        v_lbl.setStyleSheet("color: #E2EEFF; font-size: 12px; font-weight: 600;")

        card_layout.addWidget(t_lbl)
        card_layout.addWidget(v_lbl)
        parent_layout.addWidget(card)
        return v_lbl

    def update_ai_info(self, provider: str, model: str, api_status: str) -> None:
        self._provider_lbl.setText(provider)
        self._model_lbl.setText(model)
        self._api_status_lbl.setText(api_status)

    def update_audio_info(self, mic_status: str, voice_name: str) -> None:
        self._mic_status_lbl.setText(mic_status)
        self._voice_lbl.setText(voice_name)

    def set_last_command(self, cmd: str) -> None:
        self._last_cmd_lbl.setText(cmd or "None")

    def add_activity(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        item = QListWidgetItem(f"[{ts}] {message}")
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        self._activity_list.insertItem(0, item)
        while self._activity_list.count() > 25:
            self._activity_list.takeItem(self._activity_list.count() - 1)
