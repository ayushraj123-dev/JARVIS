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
from jarvis.core.constants import (
    AI_PROVIDERS,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OPENAI_MODEL,
    PROVIDER_GEMINI,
    PROVIDER_LABELS,
    RECOGNITION_LANGUAGES,
    THINKING_LEVELS,
    WHISPER_MODELS,
)


class SettingsPanel(QWidget):
    """Functional settings editor with keyring API key controls and hardware tests."""

    save_requested = Signal(object, str)  # (AppConfig, new_api_key_or_empty)
    save_api_key_requested = Signal(str, str)  # (provider_name, api_key)
    delete_api_key_requested = Signal(str)  # provider_name
    provider_changed = Signal(str)  # provider_name
    test_api_requested = Signal(str, str, str, str, str)  # provider, base_url, model, thinking_level, temp_key
    test_mic_requested = Signal(object)  # device_index or None
    calibrate_mic_requested = Signal(object, str, str, str, bool)  # device_idx, model, lang, vocab, save_wav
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
        self._ai_form = QFormLayout(ai_card)
        ai_form = self._ai_form
        ai_form.setContentsMargins(16, 14, 16, 14)
        ai_form.setSpacing(10)

        ai_title = QLabel("AI ENGINE CONFIGURATION")
        ai_title.setObjectName("SectionTitle")
        ai_form.addRow(ai_title)

        self._provider_combo = QComboBox()
        for pid in AI_PROVIDERS:
            self._provider_combo.addItem(PROVIDER_LABELS.get(pid, pid), pid)
        self._provider_combo.currentIndexChanged.connect(self._on_provider_index_changed)
        self._base_url = QLineEdit()
        self._base_url.setPlaceholderText("https://api.openai.com/v1")
        self._model_name = QLineEdit()
        self._model_name.setPlaceholderText(DEFAULT_GEMINI_MODEL)
        self._thinking_combo = QComboBox()
        self._thinking_combo.addItems(THINKING_LEVELS)

        self._api_key_label = QLabel("Gemini API Key:")
        self._api_key_input = QLineEdit()
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_input.setPlaceholderText("Enter new API key to store in Windows Credential Manager")

        self._key_status_lbl = QLabel("Not Configured")
        self._key_status_lbl.setObjectName("MutedLabel")

        key_btns = QHBoxLayout()
        self._save_key_btn = QPushButton("Save Gemini Key")
        self._save_key_btn.clicked.connect(self._on_save_key)
        self._delete_key_btn = QPushButton("Delete Gemini Key")
        self._delete_key_btn.setObjectName("DangerButton")
        self._delete_key_btn.clicked.connect(
            lambda: self.delete_api_key_requested.emit(self.current_provider_id())
        )
        self._test_api_btn = QPushButton("Test Gemini Connection")
        self._test_api_btn.setObjectName("PrimaryButton")
        self._test_api_btn.clicked.connect(self._on_test_api)
        key_btns.addWidget(self._key_status_lbl, 1)
        key_btns.addWidget(self._save_key_btn)
        key_btns.addWidget(self._delete_key_btn)
        key_btns.addWidget(self._test_api_btn)

        self._api_test_result = QLabel("")
        self._api_test_result.setWordWrap(True)

        self._stream_chk = QCheckBox("Stream AI responses in real time")

        ai_form.addRow("AI Provider:", self._provider_combo)
        ai_form.addRow("API Base URL:", self._base_url)
        ai_form.addRow("Model Identifier:", self._model_name)
        ai_form.addRow("Thinking Level:", self._thinking_combo)
        ai_form.addRow(self._api_key_label, self._api_key_input)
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
        self._calibrate_mic_btn = QPushButton("Record & Transcribe (2.5s)")
        self._calibrate_mic_btn.setObjectName("PrimaryButton")
        self._calibrate_mic_btn.clicked.connect(self._on_calibrate_mic)
        mic_row.addWidget(self._mic_combo, 1)
        mic_row.addWidget(self._test_mic_btn)
        mic_row.addWidget(self._calibrate_mic_btn)
        self._mic_test_result = QLabel("")
        self._mic_test_result.setWordWrap(True)
        self._mic_test_result.setObjectName("MutedLabel")

        self._whisper_model_combo = QComboBox()
        self._whisper_model_combo.addItems(WHISPER_MODELS)
        self._whisper_lang_combo = QComboBox()
        for code, label in RECOGNITION_LANGUAGES:
            self._whisper_lang_combo.addItem(label, code)
        self._whisper_lang_combo.currentIndexChanged.connect(self._on_language_changed)
        self._stt_vocab_input = QLineEdit()
        self._stt_vocab_input.setPlaceholderText("Comma-separated command vocabulary hints")
        self._save_test_wav_chk = QCheckBox("Save calibration test recording to app data (opt-in)")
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
        voice_form.addRow("Command Vocabulary:", self._stt_vocab_input)
        voice_form.addRow("", self._save_test_wav_chk)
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
        self._provider_combo.blockSignals(True)
        idx = self._provider_combo.findData(config.ai.provider_name)
        if idx >= 0:
            self._provider_combo.setCurrentIndex(idx)
        self._provider_combo.blockSignals(False)
        self._base_url.setText(config.ai.base_url)
        self._model_name.setText(config.ai.model)
        self._thinking_combo.setCurrentText(config.ai.thinking_level)
        self._update_provider_field_states(self.current_provider_id())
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
        lang_idx = self._whisper_lang_combo.findData(config.voice.whisper_language)
        if lang_idx >= 0:
            self._whisper_lang_combo.blockSignals(True)
            self._whisper_lang_combo.setCurrentIndex(lang_idx)
            self._whisper_lang_combo.blockSignals(False)
        self._stt_vocab_input.setText(config.voice.stt_vocabulary)
        self._save_test_wav_chk.setChecked(config.voice.save_test_recordings)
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

    def current_provider_id(self) -> str:
        return str(self._provider_combo.currentData() or PROVIDER_GEMINI)

    def select_provider(self, provider_id: str) -> None:
        idx = self._provider_combo.findData(provider_id)
        if idx >= 0:
            self._provider_combo.setCurrentIndex(idx)

    def is_base_url_visible(self) -> bool:
        return not self._base_url.isHidden()

    def _on_provider_index_changed(self, _index: int) -> None:
        provider_name = self.current_provider_id()
        self._update_provider_field_states(provider_name)
        if provider_name == PROVIDER_GEMINI:
            if self._model_name.text().strip() in ("", DEFAULT_OPENAI_MODEL):
                self._model_name.setText(DEFAULT_GEMINI_MODEL)
        else:
            if self._model_name.text().strip() in ("", DEFAULT_GEMINI_MODEL):
                self._model_name.setText(DEFAULT_OPENAI_MODEL)
        self._api_key_input.clear()
        self._api_test_result.clear()
        self.provider_changed.emit(provider_name)

    def _update_provider_field_states(self, provider_name: str) -> None:
        is_gemini = provider_name == PROVIDER_GEMINI
        self._ai_form.setRowVisible(self._base_url, not is_gemini)
        self._ai_form.setRowVisible(self._thinking_combo, is_gemini)
        if is_gemini:
            self._api_key_label.setText("Gemini API Key:")
            self._save_key_btn.setText("Save Gemini Key")
            self._delete_key_btn.setText("Delete Gemini Key")
            self._test_api_btn.setText("Test Gemini Connection")
            self._model_name.setPlaceholderText(DEFAULT_GEMINI_MODEL)
        else:
            self._api_key_label.setText("OpenAI API Key:")
            self._save_key_btn.setText("Save OpenAI Key")
            self._delete_key_btn.setText("Delete OpenAI Key")
            self._test_api_btn.setText("Test OpenAI Connection")
            self._model_name.setPlaceholderText(DEFAULT_OPENAI_MODEL)

    def _on_save_key(self) -> None:
        key = self._api_key_input.text().strip()
        if not key:
            self.set_api_test_result(False, "Enter an API key before saving.")
            return
        self._api_key_input.clear()
        self.save_api_key_requested.emit(self.current_provider_id(), key)

    def _on_test_api(self) -> None:
        self._api_test_result.setStyleSheet("color: #00E5FF;")
        self._api_test_result.setText("Connecting...")
        self.test_api_requested.emit(
            self.current_provider_id(),
            self._base_url.text().strip(),
            self._model_name.text().strip(),
            self._thinking_combo.currentText(),
            self._api_key_input.text().strip(),
        )

    def _on_language_changed(self, _index: int) -> None:
        lang = str(self._whisper_lang_combo.currentData() or "en")
        cur_model = self._whisper_model_combo.currentText()
        if lang == "en" and cur_model == "small":
            self._whisper_model_combo.setCurrentText("small.en")
        elif lang in ("hi", "auto", "hinglish") and cur_model == "small.en":
            self._whisper_model_combo.setCurrentText("small")

    def _on_test_mic(self) -> None:
        self._mic_test_result.setStyleSheet("color: #00E5FF;")
        self._mic_test_result.setText("Testing microphone...")
        self.test_mic_requested.emit(self._mic_combo.currentData())

    def _on_calibrate_mic(self) -> None:
        self._mic_test_result.setStyleSheet("color: #00E5FF;")
        self._mic_test_result.setText("Speak a test phrase now (recording 2.5s)...")
        self.calibrate_mic_requested.emit(
            self._mic_combo.currentData(),
            self._whisper_model_combo.currentText(),
            str(self._whisper_lang_combo.currentData() or "en"),
            self._stt_vocab_input.text().strip(),
            self._save_test_wav_chk.isChecked(),
        )

    def _on_save(self) -> None:
        cfg = self._current_config.model_copy(deep=True)
        cfg.ai.provider_name = self.current_provider_id()
        cfg.ai.base_url = self._base_url.text().strip() or cfg.ai.base_url
        cfg.ai.model = self._model_name.text().strip() or (
            DEFAULT_GEMINI_MODEL if cfg.ai.provider_name == PROVIDER_GEMINI else DEFAULT_OPENAI_MODEL
        )
        cfg.ai.thinking_level = self._thinking_combo.currentText()
        cfg.ai.stream_responses = self._stream_chk.isChecked()

        cfg.voice.input_device_index = self._mic_combo.currentData()
        cfg.voice.input_device_name = self._mic_combo.currentText() or "System Default"
        cfg.voice.whisper_model = self._whisper_model_combo.currentText()
        cfg.voice.whisper_language = str(self._whisper_lang_combo.currentData() or "en")
        cfg.voice.stt_vocabulary = self._stt_vocab_input.text().strip() or cfg.voice.stt_vocabulary
        cfg.voice.save_test_recordings = self._save_test_wav_chk.isChecked()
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
