"""First-launch startup & onboarding wizard."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class OnboardingDialog(QDialog):
    """Guides the user through initial checks, AI key setup, and microphone testing."""

    test_mic_requested = Signal()

    def __init__(
        self,
        config_ok: bool,
        mic_available: bool,
        mic_summary: str,
        whisper_cached: bool,
        base_url: str,
        model_name: str,
        has_api_key: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("J.A.R.V.I.S. — System Initialization")
        self.setMinimumSize(540, 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title = QLabel("J.A.R.V.I.S. INITIALIZATION")
        title.setStyleSheet("color: #00E5FF; font-size: 18px; font-weight: 800; letter-spacing: 2px;")
        subtitle = QLabel("Pre-flight diagnostics and secure AI configuration")
        subtitle.setObjectName("MutedLabel")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        progress = QProgressBar()
        progress.setRange(0, 100)
        progress.setValue(100)
        layout.addWidget(progress)

        # Diagnostics card
        diag_card = QFrame()
        diag_card.setObjectName("GlassPanel")
        diag_layout = QVBoxLayout(diag_card)
        diag_layout.setContentsMargins(14, 12, 14, 12)
        diag_layout.setSpacing(6)

        diag_layout.addWidget(self._status_row("Configuration System", config_ok, "Ready"))
        diag_layout.addWidget(self._status_row("Microphone Hardware", mic_available, mic_summary))
        diag_layout.addWidget(
            self._status_row(
                "Local Speech Model",
                True,
                "Cached locally" if whisper_cached else "Will download on first voice use",
            )
        )
        diag_layout.addWidget(
            self._status_row(
                "AI Provider Key",
                has_api_key,
                "Stored in Windows Credential Manager" if has_api_key else "Optional — offline mode available",
            )
        )
        layout.addWidget(diag_card)

        # Optional AI setup card
        ai_card = QFrame()
        ai_card.setObjectName("GlassPanel")
        form = QFormLayout(ai_card)
        form.setContentsMargins(14, 12, 14, 12)
        form.setSpacing(8)

        self._provider_lbl = QLabel("Google Gemini (Interactions API)")
        self._model = QLineEdit(model_name)
        self._api_key = QLineEdit()
        self._api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key.setPlaceholderText("Enter Gemini API key (or leave blank for offline mode)")

        form.addRow("AI Provider:", self._provider_lbl)
        form.addRow("Model Name:", self._model)
        form.addRow("Gemini API Key:", self._api_key)
        layout.addWidget(ai_card)

        # Mic test row
        mic_row = QHBoxLayout()
        self._mic_test_btn = QPushButton("Test Microphone")
        self._mic_test_btn.clicked.connect(self.test_mic_requested.emit)
        self._mic_test_lbl = QLabel("")
        self._mic_test_lbl.setObjectName("MutedLabel")
        mic_row.addWidget(self._mic_test_btn)
        mic_row.addWidget(self._mic_test_lbl, 1)
        layout.addLayout(mic_row)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        skip_btn = QPushButton("Skip / Offline Mode")
        skip_btn.clicked.connect(self.reject)
        launch_btn = QPushButton("Save & Launch J.A.R.V.I.S.")
        launch_btn.setObjectName("PrimaryButton")
        launch_btn.clicked.connect(self.accept)
        btn_row.addWidget(skip_btn)
        btn_row.addWidget(launch_btn)
        layout.addLayout(btn_row)

    @staticmethod
    def _status_row(label: str, ok: bool, detail: str) -> QLabel:
        dot = "●"
        color = "#00E676" if ok else "#FFB300"
        lbl = QLabel(f'<span style="color:{color};">{dot}</span> <b>{label}:</b> {detail}')
        lbl.setTextFormat(Qt.TextFormat.RichText)
        return lbl

    def set_mic_test_status(self, ok: bool, message: str) -> None:
        color = "#00E676" if ok else "#FF5252"
        self._mic_test_lbl.setStyleSheet(f"color: {color};")
        self._mic_test_lbl.setText(message)

    def values(self) -> tuple[str, str, str]:
        return (
            "",
            self._model.text().strip(),
            self._api_key.text().strip(),
        )
