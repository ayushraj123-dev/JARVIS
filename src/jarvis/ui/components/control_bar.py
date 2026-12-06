"""Bottom control bar with push-to-talk, text command input, and voice meter."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QWidget,
)


class ControlBar(QFrame):
    """Persistent bottom bar for voice push-to-talk, text input, and TTS stop."""

    toggle_listen_requested = Signal()
    stop_speaking_requested = Signal()
    cancel_request_requested = Signal()
    text_submitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ControlBar")
        self.setFixedHeight(68)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(10)

        self._listen_btn = QPushButton("Listen (Ctrl+Space)")
        self._listen_btn.setObjectName("ListenButton")
        self._listen_btn.setMinimumWidth(148)
        self._listen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._listen_btn.clicked.connect(self.toggle_listen_requested.emit)
        layout.addWidget(self._listen_btn)

        self._stop_tts_btn = QPushButton("Stop Voice")
        self._stop_tts_btn.setObjectName("DangerButton")
        self._stop_tts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stop_tts_btn.clicked.connect(self.stop_speaking_requested.emit)
        layout.addWidget(self._stop_tts_btn)

        self._cancel_req_btn = QPushButton("Cancel Request")
        self._cancel_req_btn.setObjectName("DangerButton")
        self._cancel_req_btn.setEnabled(False)
        self._cancel_req_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_req_btn.clicked.connect(self.cancel_request_requested.emit)
        layout.addWidget(self._cancel_req_btn)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Ask J.A.R.V.I.S. anything or say 'Open Chrome'...")
        self._input.returnPressed.connect(self._submit)
        layout.addWidget(self._input, 1)

        self._send_btn = QPushButton("Send")
        self._send_btn.setObjectName("PrimaryButton")
        self._send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._send_btn.clicked.connect(self._submit)
        layout.addWidget(self._send_btn)

        self._level_bar = QProgressBar()
        self._level_bar.setRange(0, 100)
        self._level_bar.setValue(0)
        self._level_bar.setTextVisible(False)
        self._level_bar.setFixedWidth(72)
        self._level_bar.setToolTip("Microphone voice activity")
        layout.addWidget(self._level_bar)

        self._status_lbl = QLabel("IDLE")
        self._status_lbl.setMinimumWidth(88)
        self._status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_lbl.setStyleSheet(
            "color: #00E5FF; font-weight: 700; font-size: 11px; "
            "border: 1px solid rgba(0,229,255,80); border-radius: 6px; padding: 4px 8px;"
        )
        layout.addWidget(self._status_lbl)

    def _submit(self) -> None:
        text = self._input.text().strip()
        if text:
            self._input.clear()
            self.text_submitted.emit(text)

    def set_listening(self, listening: bool) -> None:
        self._listen_btn.setProperty("listening", listening)
        self._listen_btn.setText("Stop & Send" if listening else "Listen (Ctrl+Space)")
        self._listen_btn.style().unpolish(self._listen_btn)
        self._listen_btn.style().polish(self._listen_btn)

    def set_status(self, state_name: str) -> None:
        self._status_lbl.setText(state_name)

    def set_ai_processing(self, active: bool) -> None:
        self._cancel_req_btn.setEnabled(active)
        self._send_btn.setEnabled(not active)

    def set_audio_level(self, level: float) -> None:
        self._level_bar.setValue(int(max(0.0, min(1.0, level)) * 100))
