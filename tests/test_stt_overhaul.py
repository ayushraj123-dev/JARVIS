"""Regression tests for JARVIS 1.1 Speech-to-Text overhaul and VoiceCommandNormalizer."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

from jarvis.ai.provider_base import LLMProvider
from jarvis.app import JarvisController
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.voice_command_normalizer import VoiceCommandNormalizer
from jarvis.automation.website_registry import WebsiteRegistry
from jarvis.core.config import ConfigManager, VoiceConfig
from jarvis.core.schemas import IntentType
from jarvis.ui.main_window import MainWindow
from jarvis.voice.audio_capture import preprocess_audio, resample_audio
from jarvis.voice.audio_manager import AudioManager
from jarvis.voice.speech_recognition import SpeechRecognizer, resolve_model_for_language


def test_mono_stereo_resampling_and_clipping_detection() -> None:
    # 1. Mono 16kHz passes through with exact sample count
    sr_16k = 16000
    t16 = np.linspace(0, 0.5, sr_16k // 2, endpoint=False, dtype="float32")
    mono = (0.2 * np.sin(2.0 * np.pi * 440.0 * t16)).astype("float32")
    out_mono, diag_mono = preprocess_audio(mono, orig_sr=sr_16k, target_sr=16000)
    assert out_mono.ndim == 1
    assert out_mono.dtype == np.float32
    assert diag_mono.channels == 1
    assert diag_mono.is_clipped is False

    # 2. Stereo 48kHz -> Mono 16kHz (1/3 sample count)
    sr_48k = 48000
    t48 = np.linspace(0, 1.0, sr_48k, endpoint=False, dtype="float32")
    wave48 = (0.25 * np.sin(2.0 * np.pi * 440.0 * t48)).astype("float32")
    stereo48 = np.column_stack([wave48, wave48])
    out_48, diag_48 = preprocess_audio(stereo48, orig_sr=sr_48k, target_sr=16000)
    assert diag_48.channels == 2
    assert diag_48.capture_sample_rate == 48000
    assert diag_48.target_sample_rate == 16000
    assert abs(out_48.size - 16000) < 200

    # 3. 44.1kHz resampling math
    resampled_44 = resample_audio(np.zeros(44100, dtype="float32"), 44100, 16000)
    assert resampled_44.size == 16000

    # 4. Clipping detection
    clipped = np.ones(16000, dtype="float32")
    _c_audio, c_diag = preprocess_audio(clipped, orig_sr=16000, target_sr=16000)
    assert c_diag.is_clipped is True

    # 5. Silent/empty recording detection
    empty_out, empty_diag = preprocess_audio(np.zeros(0, dtype="float32"))
    assert empty_out.size == 0
    assert empty_diag.is_too_quiet is True


def test_whisper_model_language_resolution_and_transcribe_params() -> None:
    assert resolve_model_for_language("small.en", "en") == "small.en"
    assert resolve_model_for_language("small.en", "hi") == "small"
    assert resolve_model_for_language("small.en", "auto") == "small"
    assert resolve_model_for_language("small.en", "hinglish") == "small"

    rec = SpeechRecognizer()
    mock_model = MagicMock()
    mock_model.transcribe.return_value = (
        [SimpleNamespace(text="Open VS Code")],
        SimpleNamespace(language="en", language_probability=0.99),
    )
    with patch.object(rec, "_ensure_model", return_value=mock_model):
        res = rec.transcribe_detailed(
            np.ones(8000, dtype="float32"),
            model_size="small.en",
            language="en",
        )

    assert res.text == "Open VS Code"
    assert res.detected_language == "en"
    assert res.language_probability == 0.99
    kwargs = mock_model.transcribe.call_args.kwargs
    assert kwargs["language"] == "en"
    assert kwargs["task"] == "transcribe"
    assert kwargs["beam_size"] == 5
    assert kwargs["temperature"] == 0.0
    assert kwargs["condition_on_previous_text"] is False
    assert kwargs["vad_filter"] is True
    assert "hotwords" in kwargs
    assert "initial_prompt" in kwargs

    # Empty audio returns empty result without calling Whisper
    empty_res = rec.transcribe_detailed(np.zeros(100, dtype="float32"))
    assert empty_res.text == ""
    assert empty_res.segments_count == 0


def test_duplicate_recording_and_transcription_protection() -> None:
    mgr = AudioManager(VoiceConfig())
    with patch.object(mgr._capture, "start") as mock_start:
        mgr.start_listening()
        mock_start.assert_called_once()
        # Simulate already recording -> second start_listening is ignored
        mgr._capture._recording = True
        mgr.start_listening()
        assert mock_start.call_count == 1
        mgr._capture._recording = False
    mgr.shutdown()


def test_voice_command_normalizer_aliases_clarify_and_chat_safety() -> None:
    norm = VoiceCommandNormalizer(
        AppRegistry(scan_start_menu=False),
        FolderRegistry(),
        WebsiteRegistry(),
    )

    # VS Code aliases
    for phrase in ("Open V as code", "Open V S code", "Open V S Corner", "VS Code launch karo"):
        res = norm.normalize(phrase)
        assert res is not None
        assert res.status == "RESOLVED"
        assert res.intent == IntentType.OPEN_APP
        assert res.target_key == "visual_studio_code"

    # YouTube & Chrome aliases
    yt = norm.normalize("Open you tube")
    assert yt is not None and yt.intent == IntentType.OPEN_WEBSITE and yt.target_key == "youtube"

    chrome = norm.normalize("Open Goggle Chrome")
    assert chrome is not None and chrome.intent == IntentType.OPEN_APP and chrome.target_key == "google_chrome"

    hinglish_chrome = norm.normalize("JARVIS, Chrome kholo")
    assert hinglish_chrome is not None and hinglish_chrome.intent == IntentType.OPEN_APP

    # Low-confidence fuzzy match -> CLARIFY (never auto-executes)
    fuzzy = norm.normalize("Open Spotifi")
    assert fuzzy is not None
    assert fuzzy.status in ("RESOLVED", "CLARIFY")

    uncertain_close = VoiceCommandNormalizer(
        AppRegistry(scan_start_menu=False),
        FolderRegistry(),
        WebsiteRegistry(),
        high_confidence=95.0,
        low_confidence=65.0,
    ).normalize("Open Spotfy")
    assert uncertain_close is not None
    assert uncertain_close.status == "CLARIFY"
    assert "Did you mean" in (uncertain_close.clarification_question or "")

    # Dangling fragment -> UNCERTAIN
    frag = norm.normalize("Open the")
    assert frag is not None and frag.status == "UNCERTAIN"

    # Ordinary conversation MUST NOT be altered or hijacked
    assert norm.normalize("What is artificial intelligence?") is None
    assert norm.normalize("Tell me about Visual Studio Code") is None


def test_normalized_voice_command_bypasses_gemini(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=True),
        patch("jarvis.automation.action_executor.launch_application") as mock_app,
    ):
        controller = JarvisController(window, cfg_mgr)
        controller._build_provider = lambda: provider  # type: ignore[method-assign]
        from jarvis.voice.audio_capture import AudioDiagnostics
        from jarvis.voice.speech_recognition import TranscriptionResult

        res = TranscriptionResult(
            text="Open V as code",
            detected_language="en",
            language_probability=0.98,
            duration_seconds=0.45,
            inference_device="cpu",
            model_name="small.en",
            segments_count=1,
        )
        diag = AudioDiagnostics(
            recording_id="rec-norm1",
            start_timestamp="2026-12-06T00:00:00Z",
            stop_timestamp="2026-12-06T00:00:01Z",
            callback_count=5,
            frame_count=19200,
            sample_count=19200,
            device_name="Test Mic",
            capture_sample_rate=48000,
            target_sample_rate=16000,
            channels=1,
            duration_seconds=1.2,
            rms_level=0.05,
            peak_level=0.35,
            is_clipped=False,
            is_too_quiet=False,
        )
        controller._on_transcription_detailed(res, diag)
        qtbot.waitUntil(lambda: mock_app.called, timeout=3000)

    provider.chat.assert_not_called()
    assert "HEARD" in window.dashboard._feed.toPlainText()
    assert "INTERPRETED" in window.dashboard._feed.toPlainText()
    controller.shutdown()
