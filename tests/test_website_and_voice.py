"""Tests for allowlisted website launcher, hybrid routing, and voice preprocessing/STT."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from jarvis.ai.provider_base import LLMProvider
from jarvis.app import JarvisController
from jarvis.automation.action_executor import ActionExecutor
from jarvis.automation.action_validator import ActionValidator
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.website_registry import WebsiteRegistry, is_valid_https_url
from jarvis.core.command_router import CommandRouter
from jarvis.core.config import ConfigManager
from jarvis.core.constants import AssistantState
from jarvis.core.schemas import ActionStep, IntentType
from jarvis.ui.main_window import MainWindow
from jarvis.voice.audio_capture import preprocess_audio
from jarvis.voice.speech_recognition import SpeechRecognizer


def test_https_allowlist_validation() -> None:
    assert is_valid_https_url("https://www.youtube.com") is True
    assert is_valid_https_url("http://www.youtube.com") is False
    assert is_valid_https_url("javascript:alert(1)") is False
    assert is_valid_https_url("file:///C:/Windows/System32") is False

    reg = WebsiteRegistry()
    with pytest.raises(ValueError):
        reg.add_custom_website("insecure", "http://example.com")


def test_unknown_and_arbitrary_model_urls_rejected() -> None:
    validator = ActionValidator(
        AppRegistry(scan_start_menu=False),
        FolderRegistry(),
        WebsiteRegistry(),
    )
    act, err = validator.validate(IntentType.OPEN_WEBSITE, "https://evil-phishing.example.com")
    assert act is None
    assert "not in the approved website registry" in err

    act2, err2 = validator.validate(IntentType.OPEN_WEBSITE, "unknown_site_xyz")
    assert act2 is None
    assert "not in the approved website registry" in err2


@pytest.mark.parametrize(
    ("phrase", "expected_url"),
    [
        ("Open YouTube", "https://www.youtube.com"),
        ("Take me to YouTube", "https://www.youtube.com"),
        ("Open Google", "https://www.google.com"),
        ("Bring up GitHub", "https://github.com"),
    ],
)
def test_website_commands_bypass_gemini(qtbot, tmp_path: Path, phrase: str, expected_url: str) -> None:
    provider = MagicMock(spec=LLMProvider)
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)
    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=True),
        patch("jarvis.automation.windows_integration.webbrowser.open") as mock_open,
    ):
        controller = JarvisController(window, cfg_mgr)
        controller._build_provider = lambda: provider  # type: ignore[method-assign]
        controller.handle_user_input(phrase)
        qtbot.waitUntil(lambda: mock_open.called, timeout=3000)

    mock_open.assert_called_once_with(expected_url, new=2)
    provider.chat.assert_not_called()
    assert controller.state_manager.state == AssistantState.IDLE
    controller.shutdown()


def test_open_youtube_and_app_runs_both_local_actions(tmp_path: Path) -> None:
    app_reg = AppRegistry(scan_start_menu=False)
    fld_reg = FolderRegistry()
    web_reg = WebsiteRegistry()
    router = CommandRouter(app_reg, fld_reg, web_reg)
    executor = ActionExecutor(ActionValidator(app_reg, fld_reg, web_reg))

    decision = router.interpret("Open YouTube and Notepad")
    assert decision.intent == IntentType.MULTI_ACTION
    assert len(decision.actions) == 2
    assert decision.actions[0].intent == IntentType.OPEN_WEBSITE
    assert decision.actions[1].intent == IntentType.OPEN_APP

    with (
        patch("jarvis.automation.windows_integration.webbrowser.open") as mock_web,
        patch("jarvis.automation.action_executor.launch_application") as mock_app,
    ):
        results = executor.execute_many(decision.actions)

    assert all(r.success for r in results)
    mock_web.assert_called_once_with("https://www.youtube.com", new=2)
    mock_app.assert_called_once()


def test_open_youtube_and_explain_quantum_computing_hybrid(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    provider.classify_structured = MagicMock(return_value='{"intent": "CHAT"}')
    provider.chat.return_value = "Quantum computing uses quantum bits."
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    cfg_mgr.config.ai.stream_responses = False
    window = MainWindow()
    qtbot.addWidget(window)

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=True),
        patch("jarvis.automation.windows_integration.webbrowser.open") as mock_open,
    ):
        controller = JarvisController(window, cfg_mgr)
        controller._build_provider = lambda: provider  # type: ignore[method-assign]
        controller.handle_user_input("Open YouTube and explain quantum computing")
        qtbot.waitUntil(lambda: mock_open.called and not controller.is_processing, timeout=3000)

    mock_open.assert_called_once_with("https://www.youtube.com", new=2)
    assert "Quantum computing uses quantum bits." in window.chat_panel._transcript.toPlainText()
    controller.shutdown()


def test_voice_preprocessing_and_english_stt_params() -> None:
    # Stereo audio with leading/trailing silence and quiet speech
    sr = 16000
    silence = np.zeros((sr // 2, 2), dtype="float32")
    t = np.linspace(0, 0.5, sr // 2, endpoint=False, dtype="float32")
    wave = (0.05 * np.sin(2.0 * np.pi * 440.0 * t)).astype("float32")
    speech = np.column_stack([wave, wave])
    stereo = np.vstack([silence, speech, silence])

    cleaned, _diag = preprocess_audio(stereo, orig_sr=sr)
    assert cleaned.ndim == 1
    assert cleaned.size < stereo.shape[0]  # Leading/trailing silence trimmed

    # Verify Whisper is called with explicit English language and initial_prompt
    rec = SpeechRecognizer()
    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([SimpleNamespace(text="Open YouTube")], None)
    with patch.object(rec, "_ensure_model", return_value=mock_model):
        text = rec.transcribe(np.ones(4000, dtype="float32"), language="en")

    assert text == "Open YouTube"
    kwargs = mock_model.transcribe.call_args.kwargs
    assert kwargs["language"] == "en"
    assert "YouTube" in kwargs["hotwords"]
