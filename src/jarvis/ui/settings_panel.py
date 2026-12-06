"""Comprehensive Settings panel covering AI, Voice, Shortcuts, and UI preferences."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from jarvis.core.config import AppConfig
from jarvis.core.constants import WHISPER_MODELS


class SettingsPanel(QWidget):
    """Functional settings editor with keyring API key controls and hardware tests."""

    save_requested = Signal(object, str)  # (AppConfig, new_api_key_or_empty)
    delete_api_key_requested = Signal(str)  # provider_name
    test_api_requested = Signal(str, str, str, str)  # provider, base_url, model, temp_key
    test_mic_requested = Signal(object)  # device_index or None
    open_shortcuts_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(14)

        # 1. AI Provider Section
        ai_card = QFrame()
        ai_card.setObjectName("GlassPanel")
        ai_form = QFormLayout(ai_card)
        ai_form.setContentsMargins(16, 14, 16, 14)
        ai_form.setSpacing(10)

        ai_title = QLabel("AI ENGINE CONFIGURATION")
        ai_title.setObjectName("SectionTitle")
        ai_form.addRow(ai_title)

        self._provider_combo = QComboBox()
        self._provider_combo.addItems(["openai_compatible"])
        self._base_url = QLineEdit()
        self._base_url.setPlaceholderText("https://api.openai.com/v1")
        self._model_name = QLineEdit()
        self._model_name.setPlaceholderText("gpt-4o-mini")

        self._api_key_input = QLineEdit()
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_input.setPlaceholderText("Enter new API key to store in Windows Credential Manager")

        self._key_status_lbl = QLabel("Not configured")
        self._key_status_lbl.setObjectName("MutedLabel")

        key_btns = QHBoxLayout()
        self._delete_key_btn = QPushButton("Delete Stored Key")
        self._delete_key_btn.setObjectName("DangerButton")
        self._delete_key_btn.clicked.connect(
            lambda: self.delete_api_key_requested.emit(self._provider_combo.currentText())
        )
        self._test_api_btn = QPushButton("Test API Connection")
        self._test_api_btn.setObjectName("PrimaryButton")
        self._test_api_btn.clicked.connect(self._on_test_api)
        key_btns.addWidget(self._key_status_lbl, 1)
        key_btns.addWidget(self._delete_key_btn)
        key_btns.addWidget(self._test_api_btn)

        self._api_test_result = QLabel("")
        self._api_test_result.setWordWrap(True)

        self._stream_chk = QCheckBox("Stream AI responses in real time")

        ai_form.addRow("AI Provider:", self._provider_combo)
        ai_form.addRow("API Base URL:", self._base_url)
        ai_form.addRow("Model Identifier:", self._model_name)
        ai_form.addRow("API Key:", self._api_key_input)
        ai_form.addRow("Credential Status:", key_btns)
        ai_form.addRow("", self._api_test_result)
        ai_form.addRow("", self._stream_chk)
        layout.addWidget(ai_card)

        # 2. Voice & Audio Section
        voice_card = QFrame()
        voice_card.setObjectName("GlassPanel")
        voice_form = QFormLayout(voice_card)
        voice_form.setContentsMargins(16, 14, 16, 14)
        voice_form.setSpacing(10)

        v_title = QLabel("VOICE & AUDIO ENGINE")
        v_title.setObjectName("SectionTitle")
        voice_form.addRow(v_title)

        mic_row = QHBoxLayout()
        self._mic_combo = QComboBox()
        self._test_mic_btn = QPushButton("Test Microphone")
        self._test_mic_btn.clicked.connect(self._on_test_mic)
        mic_row.addWidget(self._mic_combo, 1)
        mic_row.addWidget(self._test_mic_btn)
        self._mic_test_result = QLabel("")
        self._mic_test_result.setObjectName("MutedLabel")

        self._whisper_model_combo = QComboBox()
        self._whisper_model_combo.addItems(WHISPER_MODELS)
        self._whisper_lang_combo = QComboBox()
        self._whisper_lang_combo.addItems(["auto", "en", "hi"])
        self._prefer_gpu_chk = QCheckBox("Prefer NVIDIA CUDA GPU if available (CPU fallback always active)")

        self._tts_voice_combo = QComboBox()
        self._tts_rate_slider = QSlider(Qt.Orientation.Horizontal)
        self._tts_rate_slider.setRange(100, 300)
        self._tts_vol_slider = QSlider(Qt.Orientation.Horizontal)
        self._tts_vol_slider.setRange(0, 100)
        self._auto_speak_chk = QCheckBox("Speak assistant responses automatically")

        voice_form.addRow("Microphone Device:", mic_row)
        voice_form.addRow("", self._mic_test_result)
        voice_form.addRow("Speech Model (Whisper):", self._whisper_model_combo)
        voice_form.addRow("Recognition Language:", self._whisper_lang_combo)
        voice_form.addRow("", self._prefer_gpu_chk)
        voice_form.addRow("Output Voice (SAPI):", self._tts_voice_combo)
        voice_form.addRow("Voice Speed:", self._tts_rate_slider)
        voice_form.addRow("Response Volume:", self._tts_vol_slider)
        voice_form.addRow("", self._auto_speak_chk)
        layout.addWidget(voice_card)

        # 3. Shortcuts & Preferences Section
        pref_card = QFrame()
        pref_card.setObjectName("GlassPanel")
        pref_form = QFormLayout(pref_card)
        pref_form.setContentsMargins(16, 14, 16, 14)
        pref_form.setSpacing(10)

        p_title = QLabel("STARTUP, ANIMATION & SHORTCUTS")
        p_title.setObjectName("SectionTitle")
        pref_form.addRow(p_title)

        self._show_onboarding_chk = QCheckBox("Show startup onboarding wizard on launch")
        self._persist_history_chk = QCheckBox("Remember conversation history across restarts")
        self._animations_chk = QCheckBox("Enable animated AI reactor core")
        self._fps_spin = QSpinBox()
        self._fps_spin.setRange(15, 60)

        manage_shortcuts_btn = QPushButton("Manage Application & Folder Aliases...")
        manage_shortcuts_btn.clicked.connect(self.open_shortcuts_requested.emit)

        pref_form.addRow("", self._show_onboarding_chk)
        pref_form.addRow("", self._persist_history_chk)
        pref_form.addRow("", self._animations_chk)
        pref_form.addRow("Animation FPS:", self._fps_spin)
        pref_form.addRow("Aliases:", manage_shortcuts_btn)
        layout.addWidget(pref_card)

        # Save button row
        save_row = QHBoxLayout()
        save_row.addStretch(1)
        self._save_btn = QPushButton("Save Settings")
        self._save_btn.setObjectName("PrimaryButton")
        self._save_btn.setMinimumWidth(160)
        self._save_btn.clicked.connect(self._on_save)
        save_row.addWidget(self._save_btn)
        layout.addLayout(save_row)
        layout.addStretch(1)

        scroll.setWidget(container)
        outer.addWidget(scroll)

        self._current_config = AppConfig()

    def load_config(
        self,
        config: AppConfig,
        key_masked_status: str,
        mic_devices: list[tuple[Optional[int], str]],
        tts_voices: list[tuple[Optional[str], str]],
    ) -> None:
        self._current_config = config.model_copy(deep=True)
        self._provider_combo.setCurrentText(config.ai.provider_name)
        self._base_url.setText(config.ai.base_url)
        self._model_name.setText(config.ai.model)
        self._api_key_input.clear()
        self._key_status_lbl.setText(key_masked_status)
        self._stream_chk.setChecked(config.ai.stream_responses)

        self._mic_combo.clear()
        for idx, name in mic_devices:
            self._mic_combo.addItem(name, idx)
        mic_pos = self._mic_combo.findData(config.voice.input_device_index)
        if mic_pos >= 0:
            self._mic_combo.setCurrentIndex(mic_pos)

        self._whisper_model_combo.setCurrentText(config.voice.whisper_model)
        self._whisper_lang_combo.setCurrentText(config.voice.whisper_language)
        self._prefer_gpu_chk.setChecked(config.voice.prefer_gpu)

        self._tts_voice_combo.clear()
        for vid, vname in tts_voices:
            self._tts_voice_combo.addItem(vname, vid)
        v_pos = self._tts_voice_combo.findData(config.voice.tts_voice_id)
        if v_pos >= 0:
            self._tts_voice_combo.setCurrentIndex(v_pos)

        self._tts_rate_slider.setValue(config.voice.tts_rate)
        self._tts_vol_slider.setValue(int(config.voice.tts_volume * 100))
        self._auto_speak_chk.setChecked(config.voice.auto_speak_responses)

        self._show_onboarding_chk.setChecked(config.ui.show_onboarding_on_startup)
        self._persist_history_chk.setChecked(config.ui.persist_chat_history)
        self._animations_chk.setChecked(config.ui.animations_enabled)
        self._fps_spin.setValue(config.ui.animation_fps)

    def set_api_test_result(self, ok: bool, message: str) -> None:
        color = "#00E676" if ok else "#FF5252"
        self._api_test_result.setStyleSheet(f"color: {color}; font-weight: 600;")
        self._api_test_result.setText(message)

    def set_mic_test_result(self, ok: bool, message: str) -> None:
        color = "#00E676" if ok else "#FF5252"
        self._mic_test_result.setStyleSheet(f"color: {color}; font-weight: 600;")
        self._mic_test_result.setText(message)

    def set_key_status(self, masked: str) -> None:
        self._key_status_lbl.setText(masked)

    def _on_test_api(self) -> None:
        self._api_test_result.setStyleSheet("color: #00E5FF;")
        self._api_test_result.setText("Testing connection...")
        self.test_api_requested.emit(
            self._provider_combo.currentText(),
            self._base_url.text().strip(),
            self._model_name.text().strip(),
            self._api_key_input.text().strip(),
        )

    def _on_test_mic(self) -> None:
        self._mic_test_result.setStyleSheet("color: #00E5FF;")
        self._mic_test_result.setText("Testing microphone...")
        self.test_mic_requested.emit(self._mic_combo.currentData())

    def _on_save(self) -> None:
        cfg = self._current_config.model_copy(deep=True)
        cfg.ai.provider_name = self._provider_combo.currentText()
        cfg.ai.base_url = self._base_url.text().strip() or cfg.ai.base_url
        cfg.ai.model = self._model_name.text().strip() or cfg.ai.model
        cfg.ai.stream_responses = self._stream_chk.isChecked()

        cfg.voice.input_device_index = self._mic_combo.currentData()
        cfg.voice.input_device_name = self._mic_combo.currentText() or "System Default"
        cfg.voice.whisper_model = self._whisper_model_combo.currentText()
        cfg.voice.whisper_language = self._whisper_lang_combo.currentText()
        cfg.voice.prefer_gpu = self._prefer_gpu_chk.isChecked()
        cfg.voice.tts_voice_id = self._tts_voice_combo.currentData()
        cfg.voice.tts_voice_name = self._tts_voice_combo.currentText() or "System Default"
        cfg.voice.tts_rate = self._tts_rate_slider.value()
        cfg.voice.tts_volume = round(self._tts_vol_slider.value() / 100.0, 2)
        cfg.voice.auto_speak_responses = self._auto_speak_chk.isChecked()

        cfg.ui.show_onboarding_on_startup = self._show_onboarding_chk.isChecked()
        cfg.ui.persist_chat_history = self._persist_history_chk.isChecked()
        cfg.ui.animations_enabled = self._animations_chk.isChecked()
        cfg.ui.animation_fps = self._fps_spin.value()

        new_key = self._api_key_input.text().strip()
        self._api_key_input.clear()
        self.save_requested.emit(cfg, new_key)
