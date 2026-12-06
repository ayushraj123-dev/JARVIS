"""Left navigation sidebar with J.A.R.V.I.S. branding."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget


class Sidebar(QFrame):
    """Left navigation rail for switching between J.A.R.V.I.S. views."""

    page_selected = Signal(str)

    PAGES = [
        ("dashboard", "  Dashboard"),
        ("chat", "  AI Conversation"),
        ("history", "  Command History"),
        ("shortcuts", "  App & Folder Shortcuts"),
        ("settings", "  Settings"),
        ("about", "  About"),
    ]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(220)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 18, 14, 16)
        layout.setSpacing(6)

        # Branding header
        logo = QLabel("J.A.R.V.I.S.")
        logo.setStyleSheet(
            "color: #00E5FF; font-size: 20px; font-weight: 800; letter-spacing: 2.5px;"
        )
        subtitle = QLabel("OPERATING CONSOLE")
        subtitle.setStyleSheet(
            "color: #6E87A8; font-size: 10px; font-weight: 600; letter-spacing: 1.6px;"
        )
        layout.addWidget(logo)
        layout.addWidget(subtitle)
        layout.addSpacing(18)

        self._buttons: dict[str, QPushButton] = {}
        for key, label in self.PAGES:
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=key: self._on_clicked(k))
            layout.addWidget(btn)
            self._buttons[key] = btn

        layout.addStretch(1)

        footer = QLabel("v1.0.0 • Windows 11")
        footer.setObjectName("MutedLabel")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(footer)

        self.set_active("dashboard")

    def _on_clicked(self, key: str) -> None:
        self.set_active(key)
        self.page_selected.emit(key)

    def set_active(self, key: str) -> None:
        for k, btn in self._buttons.items():
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
