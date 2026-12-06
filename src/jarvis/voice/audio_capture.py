"""Microphone audio capture, hardware sample-rate discovery, resampling, and diagnostics."""

from __future__ import annotations

import logging
import math
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly

from jarvis.core.constants import AUDIO_CHANNELS, SAMPLE_RATE_HZ

logger = logging.getLogger("jarvis.voice.capture")

MIN_SPEECH_RMS = 0.008


@dataclass
class AudioDiagnostics:
    """Diagnostic metrics for a single isolated microphone recording session."""

    recording_id: str
    start_timestamp: str
    stop_timestamp: str
    callback_count: int
    frame_count: int
    sample_count: int
    device_name: str
    capture_sample_rate: int
    target_sample_rate: int
    channels: int
    duration_seconds: float
    rms_level: float
    peak_level: float
    is_clipped: bool
    is_too_quiet: bool


def list_input_devices() -> list[tuple[Optional[int], str]]:
    """Return available microphone input devices as (index, name) tuples."""
    devices: list[tuple[Optional[int], str]] = [(None, "System Default")]
    try:
        all_devs = sd.query_devices()
        for idx, dev in enumerate(all_devs):
            if int(dev.get("max_input_channels", 0)) > 0:
                devices.append((idx, str(dev.get("name", f"Device {idx}"))))
    except Exception as exc:
        logger.warning("Could not query audio input devices: %s", exc)
    return devices


def get_device_info(device_index: Optional[int] = None) -> tuple[str, int, int]:
    """Discover (device_name, hardware_sample_rate, input_channels) for an input device."""
    try:
        info = sd.query_devices(device_index, kind="input")
        name = str(info.get("name", "System Default"))
        sr = int(round(float(info.get("default_samplerate", SAMPLE_RATE_HZ) or SAMPLE_RATE_HZ)))
        max_ch = int(info.get("max_input_channels", AUDIO_CHANNELS) or AUDIO_CHANNELS)
        channels = 1 if max_ch >= 1 else AUDIO_CHANNELS
        return name, max(8000, sr), channels
    except Exception as exc:
        logger.debug("Falling back to default audio device params (%s)", exc)
        return "System Default", SAMPLE_RATE_HZ, AUDIO_CHANNELS


def resample_audio(
    audio: np.ndarray,
    orig_sr: int,
    target_sr: int = SAMPLE_RATE_HZ,
) -> np.ndarray:
    """Mathematically resample 1D float32 audio using polyphase filtering."""
    if audio.size == 0 or orig_sr == target_sr or orig_sr <= 0 or target_sr <= 0:
        return audio.astype("float32")
    divisor = math.gcd(orig_sr, target_sr)
    up = target_sr // divisor
    down = orig_sr // divisor
    resampled = resample_poly(audio.astype("float64"), up, down)
    return np.clip(resampled, -1.0, 1.0).astype("float32")


def preprocess_audio(
    raw: np.ndarray,
    orig_sr: int = SAMPLE_RATE_HZ,
    target_sr: int = SAMPLE_RATE_HZ,
    device_name: str = "System Default",
    rms_threshold: float = MIN_SPEECH_RMS,
    recording_id: str = "rec-manual",
    start_timestamp: str = "",
    stop_timestamp: str = "",
    callback_count: int = 0,
    frame_count: int = 0,
) -> tuple[np.ndarray, AudioDiagnostics]:
    """Convert to mono float32, remove DC offset, resample to 16kHz, trim silence, and diagnose."""
    if raw.size == 0:
        diag = AudioDiagnostics(
            recording_id=recording_id,
            start_timestamp=start_timestamp,
            stop_timestamp=stop_timestamp,
            callback_count=callback_count,
            frame_count=frame_count,
            sample_count=0,
            device_name=device_name,
            capture_sample_rate=orig_sr,
            target_sample_rate=target_sr,
            channels=1,
            duration_seconds=0.0,
            rms_level=0.0,
            peak_level=0.0,
            is_clipped=False,
            is_too_quiet=True,
        )
        return np.zeros((0,), dtype="float32"), diag

    raw_channels = raw.shape[1] if raw.ndim > 1 else 1
    audio = raw.astype("float32")
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)
    audio = audio.flatten()

    raw_peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    raw_rms = float(np.sqrt(np.mean(np.square(audio)))) if audio.size else 0.0
    is_clipped = raw_peak >= 0.98
    is_too_quiet = raw_rms < MIN_SPEECH_RMS

    # Remove DC offset before resampling
    audio = audio - float(np.mean(audio))

    # Mathematically resample hardware rate -> 16 kHz for Whisper
    if orig_sr != target_sr:
        audio = resample_audio(audio, orig_sr, target_sr)

    # Windowed RMS silence trimming with 180ms pre/post safety padding
    win = max(1, int(target_sr * 0.02))
    pad = int(target_sr * 0.18)
    n_wins = audio.size // win
    if n_wins >= 3:
        trimmed_view = audio[: n_wins * win].reshape(n_wins, win)
        rms_vals = np.sqrt(np.mean(np.square(trimmed_view), axis=1))
        active = np.where(rms_vals >= rms_threshold)[0]
        if active.size > 0:
            start_idx = max(0, int(active[0]) * win - pad)
            end_idx = min(audio.size, int(active[-1] + 1) * win + pad)
            audio = audio[start_idx:end_idx]

    # Do NOT amplify nearly-silent noise; only apply gentle gain when real speech is present
    peak_after = float(np.max(np.abs(audio))) if audio.size else 0.0
    if not is_too_quiet and 0.02 < peak_after < 0.35:
        audio = np.clip(audio * (0.5 / peak_after), -1.0, 1.0).astype("float32")

    duration = float(audio.size) / float(target_sr) if target_sr > 0 else 0.0
    diag = AudioDiagnostics(
        recording_id=recording_id,
        start_timestamp=start_timestamp,
        stop_timestamp=stop_timestamp,
        callback_count=callback_count,
        frame_count=frame_count,
        sample_count=int(audio.size),
        device_name=device_name,
        capture_sample_rate=orig_sr,
        target_sample_rate=target_sr,
        channels=raw_channels,
        duration_seconds=round(duration, 2),
        rms_level=round(raw_rms, 4),
        peak_level=round(raw_peak, 4),
        is_clipped=is_clipped,
        is_too_quiet=is_too_quiet,
    )
    return audio, diag


def test_microphone(device_index: Optional[int] = None, duration_sec: float = 0.6) -> tuple[bool, str]:
    """Quickly test opening the microphone and check RMS/peak levels."""
    try:
        dev_name, hw_sr, channels = get_device_info(device_index)
        frames = int(hw_sr * duration_sec)
        rec = sd.rec(
            frames,
            samplerate=hw_sr,
            channels=channels,
            dtype="float32",
            device=device_index,
        )
        sd.wait()
        _audio, diag = preprocess_audio(rec, orig_sr=hw_sr, device_name=dev_name)
        status_note = ""
        if diag.is_clipped:
            status_note = " — WARNING: clipping detected, lower mic gain"
        elif diag.is_too_quiet:
            status_note = f" — WARNING: input too quiet (RMS={diag.rms_level:.4f} < {MIN_SPEECH_RMS})"
        return (
            True,
            f"{dev_name} @ {hw_sr} Hz | peak={diag.peak_level:.3f}, rms={diag.rms_level:.4f}{status_note}",
        )
    except Exception as exc:
        logger.warning("Microphone test failed: %s", exc)
        return False, f"Microphone error: {exc}"


class AudioCapture:
    """Non-blocking push-to-talk microphone recorder with strict per-session buffer isolation."""

    def __init__(self, target_sample_rate: int = SAMPLE_RATE_HZ, channels: int = AUDIO_CHANNELS) -> None:
        self.target_sample_rate = target_sample_rate
        self.channels = channels
        self._capture_sr = target_sample_rate
        self._device_name = "System Default"
        self._state_lock = threading.Lock()
        self._buffer_lock = threading.Lock()
        self._session_buffer: list[np.ndarray] = []
        self._active_recording_id: Optional[str] = None
        self._start_ts: str = ""
        self._callback_count: int = 0
        self._frame_count: int = 0
        self._stream: Optional[sd.InputStream] = None
        self._recording = False
        self._level_callback: Optional[Callable[[float], None]] = None

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def active_recording_id(self) -> Optional[str]:
        return self._active_recording_id

    def start(
        self,
        device_index: Optional[int] = None,
        level_callback: Optional[Callable[[float], None]] = None,
    ) -> str:
        """Start a fresh isolated recording session and return its unique recording_id."""
        with self._state_lock:
            if self._recording and self._active_recording_id:
                return self._active_recording_id

            rec_id = f"rec-{uuid.uuid4().hex[:8]}"
            start_ts = datetime.now(timezone.utc).isoformat()
            session_buf: list[np.ndarray] = []

            with self._buffer_lock:
                self._session_buffer = session_buf
                self._active_recording_id = rec_id
                self._start_ts = start_ts
                self._callback_count = 0
                self._frame_count = 0

            self._level_callback = level_callback
            dev_name, hw_sr, hw_channels = get_device_info(device_index)
            self._device_name = dev_name
            self._capture_sr = hw_sr

            def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:  # noqa: ARG001
                if status:
                    logger.debug("[%s] Audio input status: %s", rec_id, status)
                chunk = indata.copy()
                with self._buffer_lock:
                    # Reject late callbacks if session already stopped or replaced
                    if self._active_recording_id != rec_id or not self._recording:
                        return
                    session_buf.append(chunk)
                    self._callback_count += 1
                    self._frame_count += int(frames)
                if self._level_callback is not None and chunk.size:
                    rms = float(np.sqrt(np.mean(np.square(chunk))))
                    self._level_callback(min(1.0, rms * 8.0))

            self._stream = sd.InputStream(
                samplerate=self._capture_sr,
                channels=hw_channels,
                dtype="float32",
                device=device_index,
                callback=_callback,
            )
            self._recording = True
            self._stream.start()
            logger.info(
                "Recording started | id=%s | start=%s | device=%s | hw_sr=%d Hz | ch=%d",
                rec_id,
                start_ts,
                self._device_name,
                self._capture_sr,
                hw_channels,
            )
            return rec_id

    def stop_with_diagnostics(self) -> tuple[np.ndarray, AudioDiagnostics]:
        """Stop the active recording once and return (16kHz_mono_float32_audio, AudioDiagnostics)."""
        with self._state_lock:
            if not self._recording:
                empty = np.zeros((0,), dtype="float32")
                return empty, AudioDiagnostics(
                    recording_id="rec-none",
                    start_timestamp="",
                    stop_timestamp="",
                    callback_count=0,
                    frame_count=0,
                    sample_count=0,
                    device_name=self._device_name,
                    capture_sample_rate=self._capture_sr,
                    target_sample_rate=self.target_sample_rate,
                    channels=1,
                    duration_seconds=0.0,
                    rms_level=0.0,
                    peak_level=0.0,
                    is_clipped=False,
                    is_too_quiet=True,
                )

            self._recording = False
            stop_ts = datetime.now(timezone.utc).isoformat()
            rec_id = self._active_recording_id or "rec-unknown"
            start_ts = self._start_ts

            try:
                if self._stream is not None:
                    self._stream.stop()
                    self._stream.close()
            except Exception as exc:
                logger.warning("[%s] Error closing audio stream: %s", rec_id, exc)
            finally:
                self._stream = None
                self._level_callback = None

            with self._buffer_lock:
                cb_count = self._callback_count
                fr_count = self._frame_count
                if not self._session_buffer:
                    raw = np.zeros((0,), dtype="float32")
                else:
                    raw = np.concatenate(self._session_buffer, axis=0)
                self._session_buffer = []
                self._active_recording_id = None

        audio, diag = preprocess_audio(
            raw,
            orig_sr=self._capture_sr,
            target_sr=self.target_sample_rate,
            device_name=self._device_name,
            recording_id=rec_id,
            start_timestamp=start_ts,
            stop_timestamp=stop_ts,
            callback_count=cb_count,
            frame_count=fr_count,
        )
        logger.info(
            "Recording stopped | id=%s | stop=%s | callbacks=%d | frames=%d | samples=%d | "
            "dur=%.2fs | hw_sr=%d -> %d | ch=%d | rms=%.4f | peak=%.3f | quiet=%s | clipped=%s",
            diag.recording_id,
            diag.stop_timestamp,
            diag.callback_count,
            diag.frame_count,
            diag.sample_count,
            diag.duration_seconds,
            diag.capture_sample_rate,
            diag.target_sample_rate,
            diag.channels,
            diag.rms_level,
            diag.peak_level,
            diag.is_too_quiet,
            diag.is_clipped,
        )
        return audio, diag

    def stop(self) -> np.ndarray:
        """Stop recording and return preprocessed 16kHz mono float32 audio."""
        audio, _diag = self.stop_with_diagnostics()
        return audio
