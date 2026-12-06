"""Qt-integrated AudioManager coordinating capture, Whisper STT worker, and SAPI TTS."""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

from jarvis.core.config import VoiceConfig
from jarvis.voice.audio_capture import AudioCapture, test_microphone
from jarvis.voice.speech_recognition import SpeechRecognizer
from jarvis.voice.speech_synthesis import SpeechSynthesizer

logger = logging.getLogger("jarvis.voice.manager")


class _TranscriptionWorker(QThread):
    finished_text = Signal(str)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        recognizer: SpeechRecognizer,
        audio: np.ndarray,
        model_size: str,
        language: str,
        prefer_gpu: bool,
    ) -> None:
        super().__init__()
        self._recognizer = recognizer
        self._audio = audio
        self._model_size = model_size
        self._language = language
        self._prefer_gpu = prefer_gpu

    def run(self) -> None:
        try:
            text = self._recognizer.transcribe(
                self._audio,
                model_size=self._model_size,
                language=self._language,
                prefer_gpu=self._prefer_gpu,
                progress_cb=self.progress.emit,
            )
            self.finished_text.emit(text)
        except Exception as exc:
            logger.exception("Transcription failed")
            self.failed.emit(f"Speech recognition failed: {exc}")


class AudioManager(QObject):
    """High-level voice controller (push-to-talk now, wake-word extensible later)."""

    recording_started = Signal()
    recording_stopped = Signal()
    audio_level = Signal(float)
    transcription_ready = Signal(str)
    transcription_error = Signal(str)
    model_progress = Signal(str)
    tts_started = Signal()
    tts_finished = Signal()

    def __init__(self, voice_config: VoiceConfig, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._config = voice_config
        self._capture = AudioCapture()
        self._recognizer = SpeechRecognizer()
        self._tts = SpeechSynthesizer()
        self._tts.set_callbacks(
            on_start=self.tts_started.emit,
            on_finish=self.tts_finished.emit,
        )
        self._stt_worker: Optional[_TranscriptionWorker] = None

    def update_config(self, voice_config: VoiceConfig) -> None:
        self._config = voice_config

    @property
    def is_recording(self) -> bool:
        return self._capture.is_recording

    def toggle_listening(self) -> None:
        if self._capture.is_recording:
            self.stop_and_transcribe()
        else:
            self.start_listening()

    def start_listening(self) -> None:
        if self._capture.is_recording:
            return
        self._tts.stop()
        try:
            self._capture.start(
                device_index=self._config.input_device_index,
                level_callback=self.audio_level.emit,
            )
            self.recording_started.emit()
        except Exception as exc:
            logger.error("Could not start microphone: %s", exc)
            self.transcription_error.emit(f"Microphone error: {exc}")

    def stop_and_transcribe(self) -> None:
        if not self._capture.is_recording:
            return
        audio = self._capture.stop()
        self.audio_level.emit(0.0)
        self.recording_stopped.emit()

        if audio.size < 1600:
            self.transcription_error.emit("No speech detected (recording too short).")
            return

        self._stt_worker = _TranscriptionWorker(
            self._recognizer,
            audio,
            model_size=self._config.whisper_model,
            language=self._config.whisper_language,
            prefer_gpu=self._config.prefer_gpu,
        )
        self._stt_worker.progress.connect(self.model_progress.emit)
        self._stt_worker.finished_text.connect(self.transcription_ready.emit)
        self._stt_worker.failed.connect(self.transcription_error.emit)
        self._stt_worker.start()

    def speak(self, text: str, force: bool = False) -> None:
        if not force and not self._config.auto_speak_responses:
            return
        self._tts.speak(
            text,
            voice_id=self._config.tts_voice_id,
            rate=self._config.tts_rate,
            volume=self._config.tts_volume,
            interrupt=True,
        )

    def stop_speaking(self) -> None:
        self._tts.stop()

    def run_mic_test(self, device_index: Optional[int] = None) -> tuple[bool, str]:
        return test_microphone(device_index)

    def shutdown(self) -> None:
        if self._capture.is_recording:
            self._capture.stop()
        if self._stt_worker is not None and self._stt_worker.isRunning():
            self._stt_worker.wait(2000)
        self._tts.shutdown()
