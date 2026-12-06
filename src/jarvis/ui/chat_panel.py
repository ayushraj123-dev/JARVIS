"""Conversation panel displaying user transcriptions, AI responses, and action badges."""

from __future__ import annotations

from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class ChatPanel(QWidget):
    """Rich conversation view with streaming support and local controls."""

    message_submitted = Signal(str)
    retry_requested = Signal()
    clear_requested = Signal()
    new_conversation_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._streaming_active = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        header_row = QHBoxLayout()
        title = QLabel("AI CONVERSATION CONSOLE")
        title.setObjectName("SectionTitle")
        header_row.addWidget(title)
        header_row.addStretch(1)

        retry_btn = QPushButton("Retry Last")
        retry_btn.clicked.connect(self.retry_requested.emit)
        new_btn = QPushButton("New Conversation")
        new_btn.clicked.connect(self.new_conversation_requested.emit)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self._clear_view)
        header_row.addWidget(retry_btn)
        header_row.addWidget(new_btn)
        header_row.addWidget(clear_btn)
        layout.addLayout(header_row)

        self._transcript = QTextEdit()
        self._transcript.setReadOnly(True)
        self._transcript.setStyleSheet(
            "background-color: rgba(10, 17, 29, 230); "
            "border: 1px solid rgba(0, 229, 255, 55); border-radius: 10px; padding: 12px;"
        )
        layout.addWidget(self._transcript, 1)

        input_row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a message or command...")
        self._input.returnPressed.connect(self._on_send)
        self._send_btn = QPushButton("Send")
        self._send_btn.setObjectName("PrimaryButton")
        self._send_btn.clicked.connect(self._on_send)
        input_row.addWidget(self._input, 1)
        input_row.addWidget(self._send_btn)
        layout.addLayout(input_row)

    def _on_send(self) -> None:
        text = self._input.text().strip()
        if text:
            self._input.clear()
            self.message_submitted.emit(text)

    def _clear_view(self) -> None:
        self._transcript.clear()
        self._streaming_active = False
        self.clear_requested.emit()

    def clear_messages(self) -> None:
        self._transcript.clear()
        self._streaming_active = False

    def append_user_message(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M")
        safe = self._escape(text)
        self._transcript.append(
            f'<div style="margin: 8px 0;">'
            f'<span style="color:#7C4DFF; font-weight:700;">YOU</span> '
            f'<span style="color:#5B708F; font-size:11px;">[{ts}]</span><br>'
            f'<span style="color:#E8F1FF;">{safe}</span>'
            f'</div>'
        )
        self._scroll_to_bottom()

    def start_assistant_stream(self) -> None:
        ts = datetime.now().strftime("%H:%M")
        self._streaming_active = True
        self._transcript.append(
            f'<div style="margin: 8px 0;">'
            f'<span style="color:#00E5FF; font-weight:700;">J.A.R.V.I.S.</span> '
            f'<span style="color:#5B708F; font-size:11px;">[{ts}]</span><br>'
            f'</div>'
        )
        self._scroll_to_bottom()

    def append_assistant_chunk(self, chunk: str) -> None:
        if not self._streaming_active:
            self.start_assistant_stream()
        cursor = self._transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(chunk)
        self._transcript.setTextCursor(cursor)
        self._scroll_to_bottom()

    def finish_assistant_stream(self) -> None:
        if self._streaming_active:
            self._streaming_active = False
            self._transcript.append("")
            self._scroll_to_bottom()

    def append_assistant_message(self, text: str) -> None:
        self._streaming_active = False
        ts = datetime.now().strftime("%H:%M")
        safe = self._escape(text).replace("\n", "<br>")
        self._transcript.append(
            f'<div style="margin: 8px 0;">'
            f'<span style="color:#00E5FF; font-weight:700;">J.A.R.V.I.S.</span> '
            f'<span style="color:#5B708F; font-size:11px;">[{ts}]</span><br>'
            f'<span style="color:#D8ECFF;">{safe}</span>'
            f'</div>'
        )
        self._scroll_to_bottom()

    def append_action_status(self, target: str, success: bool, detail: str) -> None:
        color = "#00E676" if success else "#FF5252"
        label = "ACTION EXECUTED" if success else "ACTION BLOCKED / FAILED"
        safe = self._escape(detail)
        self._transcript.append(
            f'<div style="margin: 4px 0; padding: 6px 10px; '
            f'background-color: rgba(16, 28, 46, 200); border-left: 3px solid {color};">'
            f'<span style="color:{color}; font-weight:700; font-size:11px;">{label}: {self._escape(target)}</span><br>'
            f'<span style="color:#B9CCE6; font-size:12px;">{safe}</span>'
            f'</div>'
        )
        self._scroll_to_bottom()

    def append_error(self, message: str) -> None:
        safe = self._escape(message)
        self._transcript.append(
            f'<div style="margin: 6px 0; color:#FF8A80;">'
            f'<b>[SYSTEM NOTICE]</b> {safe}'
            f'</div>'
        )
        self._scroll_to_bottom()

    def _scroll_to_bottom(self) -> None:
        sb = self._transcript.verticalScrollBar()
        sb.setValue(sb.maximum())

    @staticmethod
    def _escape(text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
