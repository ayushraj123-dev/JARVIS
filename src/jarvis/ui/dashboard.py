"""Main Dashboard combining the animated J.A.R.V.I.S. reactor core and quick feed."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from jarvis.ui.animations.reactor_core import JarvisCoreWidget


class Dashboard(QWidget):
    """Central operating console with animated reactor core and live feed."""

    quick_command_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        # Reactor centerpiece card
        core_card = QFrame()
        core_card.setObjectName("GlassPanel")
        core_layout = QVBoxLayout(core_card)
        core_layout.setContentsMargins(12, 12, 12, 12)

        self.core_widget = JarvisCoreWidget()
        core_layout.addWidget(self.core_widget, 1)

        # Quick action chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)
        chips_row.addStretch(1)
        for label, cmd in [
            ("Open Chrome", "Open Chrome"),
            ("Open Downloads", "Open Downloads"),
            ("Open VS Code", "Open Visual Studio Code"),
            ("What time is it?", "What time is it?"),
        ]:
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, c=cmd: self.quick_command_clicked.emit(c))
            chips_row.addWidget(btn)
        chips_row.addStretch(1)
        core_layout.addLayout(chips_row)

        layout.addWidget(core_card, 3)

        # Compact live interaction feed
        feed_card = QFrame()
        feed_card.setObjectName("GlassPanel")
        feed_layout = QVBoxLayout(feed_card)
        feed_layout.setContentsMargins(12, 10, 12, 10)
        feed_layout.setSpacing(6)

        feed_title = QLabel("LIVE INTERACTION STREAM")
        feed_title.setObjectName("SectionTitle")
        feed_layout.addWidget(feed_title)

        self._feed = QTextEdit()
        self._feed.setReadOnly(True)
        self._feed.setStyleSheet("background: transparent; border: none;")
        feed_layout.addWidget(self._feed, 1)

        layout.addWidget(feed_card, 2)

    def add_feed_entry(self, speaker: str, text: str, color: str = "#00E5FF") -> None:
        safe = (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )
        self._feed.append(
            f'<div style="margin: 4px 0;">'
            f'<span style="color:{color}; font-weight:700;">{speaker}:</span> '
            f'<span style="color:#DCEAFF;">{safe}</span>'
            f'</div>'
        )
        sb = self._feed.verticalScrollBar()
        sb.setValue(sb.maximum())

    def clear_feed(self) -> None:
        self._feed.clear()
