"""Non-blocking Windows SAPI text-to-speech engine using pyttsx3 on a worker thread."""

from __future__ import annotations

import logging
import queue
import threading
from typing import Callable, Optional

import pyttsx3

logger = logging.getLogger("jarvis.voice.tts")


def list_sapi_voices() -> list[tuple[Optional[str], str]]:
    """Enumerate installed Windows SAPI voices as (voice_id, display_name)."""
    voices: list[tuple[Optional[str], str]] = [(None, "System Default")]
    try:
        engine = pyttsx3.init("sapi5")
        for v in engine.getProperty("voices") or []:
            voices.append((str(v.id), str(v.name)))
        engine.stop()
    except Exception as exc:
        logger.warning("Could not enumerate SAPI voices: %s", exc)
    return voices


class SpeechSynthesizer:
    """Thread-safe TTS worker that prevents overlapping speech and supports instant stop."""

    def __init__(self) -> None:
        self._queue: queue.Queue[Optional[tuple[str, Optional[str], int, float]]] = queue.Queue()
        self._stop_event = threading.Event()
        self._engine = None
        self._engine_lock = threading.Lock()
        self._on_start: Optional[Callable[[], None]] = None
        self._on_finish: Optional[Callable[[], None]] = None
        self._worker = threading.Thread(target=self._run, name="jarvis-tts-worker", daemon=True)
        self._worker.start()

    def set_callbacks(
        self,
        on_start: Optional[Callable[[], None]] = None,
        on_finish: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_start = on_start
        self._on_finish = on_finish

    def speak(
        self,
        text: str,
        voice_id: Optional[str] = None,
        rate: int = 175,
        volume: float = 0.9,
        interrupt: bool = True,
    ) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        if interrupt:
            self.stop()
        self._queue.put((cleaned, voice_id, rate, volume))

    def stop(self) -> None:
        """Clear queued utterances and immediately interrupt current speech."""
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        with self._engine_lock:
            if self._engine is not None:
                try:
                    self._engine.stop()
                except Exception:
                    pass

    def shutdown(self) -> None:
        self.stop()
        self._stop_event.set()
        self._queue.put(None)
        if self._worker.is_alive():
            self._worker.join(timeout=2.0)

    def _run(self) -> None:
        com_initialized = False
        try:
            import pythoncom

            pythoncom.CoInitialize()
            com_initialized = True
        except Exception:
            pass

        try:
            engine = pyttsx3.init("sapi5")
            with self._engine_lock:
                self._engine = engine

            while not self._stop_event.is_set():
                item = self._queue.get()
                if item is None:
                    break
                text, voice_id, rate, volume = item
                try:
                    if self._on_start:
                        self._on_start()
                    if voice_id:
                        engine.setProperty("voice", voice_id)
                    engine.setProperty("rate", rate)
                    engine.setProperty("volume", max(0.0, min(1.0, volume)))
                    engine.say(text)
                    engine.runAndWait()
                except Exception as exc:
                    logger.warning("TTS playback error: %s", exc)
                finally:
                    if self._on_finish:
                        self._on_finish()
        except Exception as exc:
            logger.error("Failed to initialize Windows SAPI TTS engine: %s", exc)
        finally:
            with self._engine_lock:
                self._engine = None
            if com_initialized:
                try:
                    import pythoncom

                    pythoncom.CoUninitialize()
                except Exception:
                    pass
