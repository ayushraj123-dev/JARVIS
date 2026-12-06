"""About J.A.R.V.I.S. panel."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from jarvis.core.constants import APP_FULL_TITLE, APP_VERSION


class AboutPanel(QWidget):
    """Displays version, architecture, and security posture details."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        card = QFrame()
        card.setObjectName("GlassPanel")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(12)

        title = QLabel(APP_FULL_TITLE)
        title.setStyleSheet("color: #00E5FF; font-size: 20px; font-weight: 800;")
        ver = QLabel(f"Version {APP_VERSION} • Native Windows 11 Desktop Console")
        ver.setObjectName("MutedLabel")

        desc = QLabel(
            "J.A.R.V.I.S. combines local speech recognition (faster-whisper), "
            "Windows SAPI speech synthesis (pyttsx3), an OpenAI-compatible AI engine, "
            "and a strictly allowlisted Windows desktop automation layer.\n\n"
            "Security Guarantees:\n"
            "• API keys are stored exclusively in Windows Credential Manager (keyring).\n"
            "• No arbitrary shell, PowerShell, or Python execution from AI outputs.\n"
            "• All application and folder launches are validated against local registries.\n"
            "• Push-to-Talk shortcut: Ctrl+Space."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #D2E3F8; font-size: 13px; line-height: 1.5;")

        card_layout.addWidget(title)
        card_layout.addWidget(ver)
        card_layout.addSpacing(8)
        card_layout.addWidget(desc)
        card_layout.addStretch(1)

        layout.addWidget(card)
        layout.addStretch(1)
