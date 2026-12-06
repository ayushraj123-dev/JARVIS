"""Microphone audio capture using sounddevice and numpy."""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

import numpy as np
import sounddevice as sd

from jarvis.core.constants import AUDIO_CHANNELS, SAMPLE_RATE_HZ

logger = logging.getLogger("jarvis.voice.capture")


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


def test_microphone(device_index: Optional[int] = None, duration_sec: float = 0.4) -> tuple[bool, str]:
    """Quickly test opening the microphone and reading a short buffer."""
    try:
        frames = int(SAMPLE_RATE_HZ * duration_sec)
        rec = sd.rec(
            frames,
            samplerate=SAMPLE_RATE_HZ,
            channels=AUDIO_CHANNELS,
            dtype="float32",
            device=device_index,
        )
        sd.wait()
        peak = float(np.max(np.abs(rec))) if rec.size else 0.0
        return True, f"Microphone operational (peak level: {peak:.3f})"
    except Exception as exc:
        logger.warning("Microphone test failed: %s", exc)
        return False, f"Microphone error: {exc}"


class AudioCapture:
    """Non-blocking push-to-talk microphone recorder."""

    def __init__(self, sample_rate: int = SAMPLE_RATE_HZ, channels: int = AUDIO_CHANNELS) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self._lock = threading.Lock()
        self._chunks: list[np.ndarray] = []
        self._stream: Optional[sd.InputStream] = None
        self._recording = False
        self._level_callback: Optional[Callable[[float], None]] = None

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(
        self,
        device_index: Optional[int] = None,
        level_callback: Optional[Callable[[float], None]] = None,
    ) -> None:
        if self._recording:
            return
        with self._lock:
            self._chunks.clear()
        self._level_callback = level_callback

        def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:  # noqa: ARG001
            if status:
                logger.debug("Audio input status: %s", status)
            chunk = indata.copy()
            with self._lock:
                self._chunks.append(chunk)
            if self._level_callback is not None and chunk.size:
                rms = float(np.sqrt(np.mean(np.square(chunk))))
                normalized = min(1.0, rms * 8.0)
                self._level_callback(normalized)

        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype="float32",
            device=device_index,
            callback=_callback,
        )
        self._stream.start()
        self._recording = True
        logger.info("Microphone recording started (device=%s).", device_index)

    def stop(self) -> np.ndarray:
        """Stop recording and return mono float32 numpy array."""
        if not self._recording:
            return np.zeros((0,), dtype="float32")
        self._recording = False
        try:
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
        except Exception as exc:
            logger.warning("Error closing audio stream: %s", exc)
        finally:
            self._stream = None
            self._level_callback = None

        with self._lock:
            if not self._chunks:
                return np.zeros((0,), dtype="float32")
            audio = np.concatenate(self._chunks, axis=0).flatten().astype("float32")
            self._chunks.clear()
        logger.info("Microphone recording stopped (%d samples).", audio.size)
        return audio
