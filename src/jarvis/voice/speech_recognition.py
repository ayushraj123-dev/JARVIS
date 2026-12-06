"""Local speech-to-text transcription using faster-whisper with CPU/CUDA fallback."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from jarvis.core.constants import DEFAULT_WHISPER_MODEL
from jarvis.utils.paths import get_models_dir

logger = logging.getLogger("jarvis.voice.stt")


def is_model_cached(model_size: str = DEFAULT_WHISPER_MODEL) -> bool:
    """Best-effort check whether a Whisper model directory already exists locally."""
    models_dir = get_models_dir()
    if not models_dir.exists():
        return False
    return any(model_size in p.name for p in models_dir.iterdir())


def _detect_device(prefer_gpu: bool) -> tuple[str, str]:
    """Select CUDA if requested and available, otherwise safe CPU int8."""
    if prefer_gpu:
        try:
            import ctranslate2

            if ctranslate2.get_cuda_device_count() > 0:
                return "cuda", "float16"
        except Exception as exc:
            logger.info("CUDA unavailable (%s); falling back to CPU.", exc)
    return "cpu", "int8"


class SpeechRecognizer:
    """Lazy-loading faster-whisper transcriber supporting EN, HI, and Hinglish."""

    def __init__(self, models_dir: Optional[Path] = None) -> None:
        self._models_dir = models_dir or get_models_dir()
        self._lock = threading.Lock()
        self._model = None
        self._loaded_name: Optional[str] = None
        self._loaded_device: Optional[str] = None

    def _ensure_model(
        self,
        model_size: str,
        prefer_gpu: bool,
        progress_cb: Optional[Callable[[str], None]] = None,
    ):
        device, compute_type = _detect_device(prefer_gpu)
        with self._lock:
            if (
                self._model is not None
                and self._loaded_name == model_size
                and self._loaded_device == device
            ):
                return self._model

            if progress_cb:
                progress_cb(f"Initializing Whisper '{model_size}' model on {device.upper()}...")

            from faster_whisper import WhisperModel

            try:
                self._model = WhisperModel(
                    model_size,
                    device=device,
                    compute_type=compute_type,
                    download_root=str(self._models_dir),
                )
                self._loaded_name = model_size
                self._loaded_device = device
            except Exception as exc:
                if device != "cpu":
                    logger.warning("GPU model load failed (%s); retrying on CPU.", exc)
                    if progress_cb:
                        progress_cb("GPU initialization failed; falling back to CPU...")
                    self._model = WhisperModel(
                        model_size,
                        device="cpu",
                        compute_type="int8",
                        download_root=str(self._models_dir),
                    )
                    self._loaded_name = model_size
                    self._loaded_device = "cpu"
                else:
                    raise

            if progress_cb:
                progress_cb(f"Speech model '{model_size}' ready ({self._loaded_device}).")
            return self._model

    def transcribe(
        self,
        audio: np.ndarray,
        model_size: str = DEFAULT_WHISPER_MODEL,
        language: str = "auto",
        prefer_gpu: bool = False,
        progress_cb: Optional[Callable[[str], None]] = None,
    ) -> str:
        """Transcribe float32 16kHz mono audio into text."""
        if audio.size < 1600:  # < 0.1s
            return ""

        model = self._ensure_model(model_size, prefer_gpu, progress_cb=progress_cb)
        lang_arg = None if language in ("auto", "", None) else language

        segments, _info = model.transcribe(
            audio,
            language=lang_arg,
            beam_size=5,
            vad_filter=True,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        return text
