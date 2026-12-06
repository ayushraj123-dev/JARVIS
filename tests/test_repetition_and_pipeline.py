"""Regression tests for Whisper repetition detection, audio buffer isolation, and telemetry safety."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

from jarvis.ai.provider_base import LLMProvider
from jarvis.app import JarvisController
from jarvis.automation.action_executor import ActionExecutor
from jarvis.automation.action_validator import ActionValidator
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.website_registry import WebsiteRegistry
from jarvis.core.config import ConfigManager
from jarvis.core.constants import AssistantState
from jarvis.core.schemas import ActionStep, IntentType
from jarvis.ui.main_window import MainWindow
from jarvis.voice.audio_capture import AudioCapture, AudioDiagnostics
from jarvis.voice.speech_recognition import SegmentInfo, TranscriptionResult, aggregate_segments
from jarvis.voice.transcript_validator import validate_transcript


def _good_diag(rec_id: str = "rec-test1", duration: float = 2.0, rms: float = 0.04) -> AudioDiagnostics:
    return AudioDiagnostics(
        recording_id=rec_id,
        start_timestamp="2026-12-06T00:00:00Z",
        stop_timestamp="2026-12-06T00:00:02Z",
        callback_count=10,
        frame_count=32000,
        sample_count=32000,
        device_name="Mock Mic",
        capture_sample_rate=16000,
        target_sample_rate=16000,
        channels=1,
        duration_seconds=duration,
        rms_level=rms,
        peak_level=0.35,
        is_clipped=False,
        is_too_quiet=(rms < 0.008),
    )


def test_fresh_buffer_per_recording_and_single_stop() -> None:
    cap = AudioCapture()
    with patch("jarvis.voice.audio_capture.sd.InputStream") as mock_stream_cls:
        mock_stream = MagicMock()
        mock_stream_cls.return_value = mock_stream

        id1 = cap.start()
        assert id1.startswith("rec-")
        # Simulate callback appending 1 block
        cb = mock_stream_cls.call_args.kwargs["callback"]
        cb(np.ones((1600, 1), dtype="float32") * 0.1, 1600, None, None)

        audio1, diag1 = cap.stop_with_diagnostics()
        assert diag1.recording_id == id1
        assert diag1.callback_count == 1

        # Calling stop a second time returns empty without re-processing old buffer
        audio_dup, diag_dup = cap.stop_with_diagnostics()
        assert audio_dup.size == 0
        assert diag_dup.recording_id == "rec-none"

        # Late callback from old session is ignored
        cb(np.ones((1600, 1), dtype="float32") * 0.5, 1600, None, None)

        # New session starts with fresh empty buffer
        id2 = cap.start()
        assert id2 != id1
        audio2, diag2 = cap.stop_with_diagnostics()
        assert audio2.size == 0
        assert diag2.callback_count == 0


def test_segment_aggregation_skips_overlapping_duplicates() -> None:
    raw = [
        SimpleNamespace(start=0.0, end=1.2, text="Open Downloads", avg_logprob=-0.2, compression_ratio=1.1, no_speech_prob=0.05),
        SimpleNamespace(start=0.8, end=1.2, text="Open Downloads", avg_logprob=-0.2, compression_ratio=1.1, no_speech_prob=0.05),
        SimpleNamespace(start=1.3, end=2.4, text="and open Chrome", avg_logprob=-0.2, compression_ratio=1.1, no_speech_prob=0.05),
    ]
    text, infos = aggregate_segments(raw)
    assert text == "Open Downloads and open Chrome"
    assert len(infos) == 3


def test_repetition_detector_rejects_hallucinations_and_allows_valid_speech() -> None:
    diag = _good_diag(duration=5.5, rms=0.04)

    # 1. Repeated phrase hallucination
    hallucinated = ", ".join(["Open Downloads"] * 12)
    res_rep = validate_transcript(hallucinated, [], diag)
    assert res_rep.is_valid is False
    assert "repeated" in res_rep.reason.lower()

    # 2. Repeated n-gram without punctuation
    ngram_loop = " ".join(["open downloads"] * 6)
    res_ng = validate_transcript(ngram_loop, [], diag)
    assert res_ng.is_valid is False

    # 3. Silence / low-RMS recording (RMS=0.006 like screenshot)
    quiet_diag = _good_diag(duration=5.5, rms=0.006)
    res_quiet = validate_transcript("Open Downloads", [], quiet_diag)
    assert res_quiet.is_valid is False
    assert "quiet" in res_quiet.reason.lower()

    # 4. Legitimate two distinct actions
    res_ok = validate_transcript("Open Downloads and open Chrome.", [], diag)
    assert res_ok.is_valid is True

    # 5. Valid natural emphasis ("no, no, please stop")
    res_emph = validate_transcript("No, no, please stop.", [], diag)
    assert res_emph.is_valid is True


def test_rejected_transcript_never_executes_commands_or_calls_gemini(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=True),
        patch("jarvis.automation.action_executor.launch_folder") as mock_folder,
    ):
        controller = JarvisController(window, cfg_mgr)
        controller._build_provider = lambda: provider  # type: ignore[method-assign]

        loop_text = ", ".join(["Open Downloads"] * 10)
        res = TranscriptionResult(
            text=loop_text,
            detected_language="en",
            language_probability=0.59,
            duration_seconds=1.1,
            inference_device="cpu",
            model_name="base",
            segments_count=1,
            recording_id="rec-loop1",
        )
        diag = _good_diag(rec_id="rec-loop1", duration=5.5, rms=0.04)

        controller._on_transcription_detailed(res, diag)
        # Duplicate recording_id is also ignored
        controller._on_transcription_detailed(res, diag)

        mock_folder.assert_not_called()
        provider.chat.assert_not_called()
        assert window.telemetry_panel._last_cmd_lbl.text() == "None"
        assert controller.state_manager.state == AssistantState.IDLE

    controller.shutdown()


def test_executor_deduplicates_and_caps_local_actions() -> None:
    executor = ActionExecutor(
        ActionValidator(AppRegistry(scan_start_menu=False), FolderRegistry(), WebsiteRegistry())
    )
    steps = [
        ActionStep(intent=IntentType.OPEN_FOLDER, target="downloads"),
        ActionStep(intent=IntentType.OPEN_FOLDER, target="downloads"),
        ActionStep(intent=IntentType.OPEN_APP, target="notepad"),
        ActionStep(intent=IntentType.OPEN_WEBSITE, target="youtube"),
        ActionStep(intent=IntentType.GET_TIME),
    ]
    with (
        patch("jarvis.automation.action_executor.launch_folder") as mock_f,
        patch("jarvis.automation.action_executor.launch_application") as mock_a,
        patch("jarvis.automation.windows_integration.webbrowser.open") as mock_w,
    ):
        results = executor.execute_many(steps)

    assert len(results) == 3  # Deduplicated & capped at MAX_LOCAL_ACTIONS_PER_REQUEST=3
    mock_f.assert_called_once()
    mock_a.assert_called_once()
    mock_w.assert_called_once()


def test_last_command_telemetry_replaces_only_on_success(qtbot, tmp_path: Path) -> None:
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)
    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=False),
        patch("jarvis.automation.action_executor.launch_folder"),
        patch("jarvis.automation.action_executor.launch_application"),
    ):
        controller = JarvisController(window, cfg_mgr)

        controller.handle_user_input("Open Downloads")
        qtbot.waitUntil(lambda: window.telemetry_panel._last_cmd_lbl.text() == "downloads", timeout=3000)

        # Invalid/unknown app should NOT overwrite Last Command
        controller.handle_user_input("Open NonExistentAppXYZ")
        qtbot.waitUntil(lambda: not controller._local_workers, timeout=3000)
        assert window.telemetry_panel._last_cmd_lbl.text() == "downloads"

        # New valid command replaces (never appends)
        controller.handle_user_input("Open Notepad")
        qtbot.waitUntil(lambda: window.telemetry_panel._last_cmd_lbl.text() == "Notepad", timeout=3000)

    controller.shutdown()
