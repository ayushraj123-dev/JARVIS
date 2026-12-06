"""Qt-integrated AudioManager coordinating capture, Whisper STT worker, and SAPI TTS."""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

from jarvis.core.config import VoiceConfig
from jarvis.voice.audio_capture import AudioCapture, AudioDiagnostics, test_microphone
from jarvis.voice.speech_recognition import SpeechRecognizer, TranscriptionResult
from jarvis.voice.speech_synthesis import SpeechSynthesizer

logger = logging.getLogger("jarvis.voice.manager")


class _TranscriptionWorker(QThread):
    finished_result = Signal(object, object)  # (TranscriptionResult, AudioDiagnostics)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        recognizer: SpeechRecognizer,
        audio: np.ndarray,
        diagnostics: AudioDiagnostics,
        config: VoiceConfig,
    ) -> None:
        super().__init__()
        self._recognizer = recognizer
        self._audio = audio
        self._diagnostics = diagnostics
        self._config = config

    def run(self) -> None:
        try:
            res = self._recognizer.transcribe_detailed(
                self._audio,
                model_size=self._config.whisper_model,
                language=self._config.whisper_language,
                prefer_gpu=self._config.prefer_gpu,
                vocabulary=self._config.stt_vocabulary,
                beam_size=self._config.beam_size,
                temperature=self._config.temperature,
                recording_id=self._diagnostics.recording_id,
                progress_cb=self.progress.emit,
            )
            self.finished_result.emit(res, self._diagnostics)
        except Exception as exc:
            logger.exception("Transcription failed")
            self.failed.emit(f"Speech recognition failed: {exc}")


class AudioManager(QObject):
    """High-level voice controller (push-to-talk now, wake-word extensible later)."""

    recording_started = Signal()
    recording_stopped = Signal()
    audio_level = Signal(float)
    transcription_ready = Signal(str)
    transcription_detailed = Signal(object, object)  # (TranscriptionResult, AudioDiagnostics)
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

    @property
    def is_transcribing(self) -> bool:
        return self._stt_worker is not None and self._stt_worker.isRunning()

    def toggle_listening(self) -> None:
        if self._capture.is_recording:
            self.stop_and_transcribe()
        else:
            self.start_listening()

    def start_listening(self) -> None:
        if self._capture.is_recording or self.is_transcribing:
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
        audio, diag = self._capture.stop_with_diagnostics()
        self.audio_level.emit(0.0)
        self.recording_stopped.emit()

        if diag.is_clipped:
            self.model_progress.emit("Warning: Microphone clipping detected; lower input gain.")

        if diag.is_too_quiet:
            self.transcription_error.emit(
                f"Microphone input is too quiet (RMS={diag.rms_level:.4f}). "
                "Speak closer to the microphone or increase input gain."
            )
            return

        if audio.size < 1600:
            self.transcription_error.emit("Recording too short. Please hold Listen a bit longer.")
            return

        if self.is_transcribing:
            logger.warning("Duplicate transcription suppressed while worker is active.")
            return

        self._stt_worker = _TranscriptionWorker(
            self._recognizer,
            audio,
            diag,
            self._config,
        )
        self._stt_worker.progress.connect(self.model_progress.emit)
        self._stt_worker.finished_result.connect(self._on_stt_result)
        self._stt_worker.failed.connect(self.transcription_error.emit)
        self._stt_worker.start()

    def _on_stt_result(self, result: TranscriptionResult, diag: AudioDiagnostics) -> None:
        self.transcription_detailed.emit(result, diag)
        self.transcription_ready.emit(result.text)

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
