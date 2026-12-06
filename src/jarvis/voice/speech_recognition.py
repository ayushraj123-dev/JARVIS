"""Local speech-to-text transcription using faster-whisper with segment diagnostics."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from jarvis.core.constants import DEFAULT_STT_VOCABULARY, DEFAULT_WHISPER_MODEL
from jarvis.utils.paths import get_models_dir

logger = logging.getLogger("jarvis.voice.stt")


@dataclass
class SegmentInfo:
    """Individual Whisper segment with timing and confidence metrics."""

    segment_id: int
    start: float
    end: float
    text: str
    avg_logprob: float
    compression_ratio: float
    no_speech_prob: float


@dataclass
class TranscriptionResult:
    """Structured speech-to-text output with diagnostic metadata."""

    text: str
    detected_language: str
    language_probability: float
    duration_seconds: float
    inference_device: str
    model_name: str
    segments_count: int
    segments: list[SegmentInfo] = field(default_factory=list)
    recording_id: str = ""


def is_model_cached(model_size: str = DEFAULT_WHISPER_MODEL) -> bool:
    """Best-effort check whether a Whisper model directory already exists locally."""
    models_dir = get_models_dir()
    if not models_dir.exists():
        return False
    return any(model_size in p.name for p in models_dir.iterdir())


def resolve_model_for_language(configured_model: str, language: str) -> str:
    """Ensure English-only models aren't forced for Hindi/multilingual modes."""
    lang = (language or "en").lower()
    model = (configured_model or DEFAULT_WHISPER_MODEL).strip()
    if lang in ("hi", "auto", "hinglish") and model.endswith(".en"):
        return model[:-3] or "small"
    return model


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


def aggregate_segments(raw_segments: list) -> tuple[str, list[SegmentInfo]]:
    """Consume materialized Whisper segments once, log metrics, and skip overlapping duplicates."""
    collected: list[SegmentInfo] = []
    texts: list[str] = []
    prev_end = -1.0
    prev_norm = ""

    for idx, seg in enumerate(raw_segments):
        seg_text = str(getattr(seg, "text", "") or "").strip()
        start = float(getattr(seg, "start", 0.0) or 0.0)
        end = float(getattr(seg, "end", 0.0) or 0.0)
        avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
        comp_ratio = float(getattr(seg, "compression_ratio", 1.0) or 1.0)
        no_speech = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)

        info = SegmentInfo(
            segment_id=idx,
            start=round(start, 3),
            end=round(end, 3),
            text=seg_text,
            avg_logprob=round(avg_lp, 3),
            compression_ratio=round(comp_ratio, 3),
            no_speech_prob=round(no_speech, 3),
        )
        logger.info(
            "Whisper segment #%d | %.2fs-%.2fs | logprob=%.3f | comp=%.2f | no_speech=%.3f | text=%r",
            info.segment_id,
            info.start,
            info.end,
            info.avg_logprob,
            info.compression_ratio,
            info.no_speech_prob,
            info.text,
        )
        collected.append(info)
        if not seg_text:
            continue

        norm = seg_text.lower()
        # Skip exact overlapping duplicate segments
        if start < prev_end - 0.1 and norm == prev_norm:
            logger.warning("Skipping overlapping duplicate segment #%d (%r)", idx, seg_text)
            continue

        texts.append(seg_text)
        prev_end = end
        prev_norm = norm

    return " ".join(texts).strip(), collected


class SpeechRecognizer:
    """Lazy-loading faster-whisper transcriber supporting EN, HI, Auto, and Hinglish."""

    def __init__(self, models_dir: Optional[Path] = None) -> None:
        self._models_dir = models_dir or get_models_dir()
        self._lock = threading.Lock()
        self._model = None
        self._loaded_name: Optional[str] = None
        self._loaded_device: Optional[str] = None

    @property
    def active_device(self) -> str:
        return self._loaded_device or "cpu"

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

    @staticmethod
    def _build_prompts(vocabulary: str, language: str) -> tuple[str, str]:
        vocab = (vocabulary or DEFAULT_STT_VOCABULARY).strip()
        # Concise hotwords list (no long repeated phrases in initial_prompt to avoid looping)
        terms = [t.strip() for t in vocab.split(",") if t.strip()][:14]
        hotwords = ", ".join(terms)
        if language == "hinglish":
            initial_prompt = "JARVIS Hindi and English command."
        else:
            initial_prompt = "JARVIS desktop voice command."
        return initial_prompt, hotwords

    def transcribe_detailed(
        self,
        audio: np.ndarray,
        model_size: str = DEFAULT_WHISPER_MODEL,
        language: str = "en",
        prefer_gpu: bool = False,
        vocabulary: str = DEFAULT_STT_VOCABULARY,
        beam_size: int = 5,
        temperature: float = 0.0,
        use_vocabulary_hints: bool = True,
        recording_id: str = "",
        progress_cb: Optional[Callable[[str], None]] = None,
    ) -> TranscriptionResult:
        """Transcribe 16kHz mono float32 audio once and return text + segment diagnostics."""
        effective_model = resolve_model_for_language(model_size, language)
        if audio.size < 1600:  # < 0.1s
            return TranscriptionResult(
                text="",
                detected_language=language,
                language_probability=0.0,
                duration_seconds=0.0,
                inference_device=self.active_device,
                model_name=effective_model,
                segments_count=0,
                segments=[],
                recording_id=recording_id,
            )

        if audio.ndim != 1:
            audio = np.mean(audio, axis=1).astype("float32")
        elif audio.dtype != np.float32:
            audio = audio.astype("float32")

        model = self._ensure_model(effective_model, prefer_gpu, progress_cb=progress_cb)
        lang_mode = (language or "en").lower()
        lang_arg = None if lang_mode in ("auto", "hinglish", "", None) else lang_mode

        transcribe_kwargs: dict = {
            "language": lang_arg,
            "task": "transcribe",
            "beam_size": beam_size,
            "temperature": temperature,
            "condition_on_previous_text": False,
            "compression_ratio_threshold": 2.4,
            "log_prob_threshold": -1.0,
            "no_speech_threshold": 0.6,
            "vad_filter": True,
            "vad_parameters": {"min_silence_duration_ms": 500},
            "multilingual": (lang_mode == "hinglish"),
        }
        if use_vocabulary_hints:
            initial_prompt, hotwords = self._build_prompts(vocabulary, lang_mode)
            transcribe_kwargs["initial_prompt"] = initial_prompt
            transcribe_kwargs["hotwords"] = hotwords

        started = time.perf_counter()
        segments_iter, info = model.transcribe(audio, **transcribe_kwargs)
        # Consume generator exactly once
        raw_segments = list(segments_iter)
        elapsed = round(time.perf_counter() - started, 3)

        text, seg_infos = aggregate_segments(raw_segments)
        det_lang = str(getattr(info, "language", lang_arg or "unknown") or "unknown")
        lang_prob = float(getattr(info, "language_probability", 1.0 if lang_arg else 0.0) or 0.0)

        logger.info(
            "Transcription complete | id=%s | model=%s/%s | segments=%d | chars=%d | time=%.3fs",
            recording_id or "manual",
            effective_model,
            self.active_device,
            len(seg_infos),
            len(text),
            elapsed,
        )

        return TranscriptionResult(
            text=text,
            detected_language=det_lang,
            language_probability=round(lang_prob, 3),
            duration_seconds=elapsed,
            inference_device=self.active_device,
            model_name=effective_model,
            segments_count=len(seg_infos),
            segments=seg_infos,
            recording_id=recording_id,
        )

    def transcribe(
        self,
        audio: np.ndarray,
        model_size: str = DEFAULT_WHISPER_MODEL,
        language: str = "en",
        prefer_gpu: bool = False,
        vocabulary: str = DEFAULT_STT_VOCABULARY,
        progress_cb: Optional[Callable[[str], None]] = None,
    ) -> str:
        """Transcribe float32 16kHz mono audio into text."""
        res = self.transcribe_detailed(
            audio,
            model_size=model_size,
            language=language,
            prefer_gpu=prefer_gpu,
            vocabulary=vocabulary,
            progress_cb=progress_cb,
        )
        return res.text
