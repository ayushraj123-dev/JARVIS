"""Regression tests for request lifecycle, dual-worker isolation, timeouts, and cancellation."""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

from jarvis.ai.provider_base import AIProviderError, LLMProvider
from jarvis.app import JarvisController
from jarvis.core.config import ConfigManager
from jarvis.core.constants import AssistantState
from jarvis.core.schemas import IntentType
from jarvis.ui.main_window import MainWindow


def _make_controller(qtbot, tmp_path: Path, provider_mock=None):
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    cfg_mgr.config.ai.stream_responses = False
    window = MainWindow()
    qtbot.addWidget(window)
    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=provider_mock is not None),
    ):
        controller = JarvisController(window, cfg_mgr)
    if provider_mock is not None:
        controller._build_provider = lambda: provider_mock  # type: ignore[method-assign]
    return window, controller


def test_gemini_success_releases_processing_lock(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    provider.chat.return_value = "Quantum computing uses qubits."
    window, controller = _make_controller(qtbot, tmp_path, provider)

    controller.handle_user_input("Explain quantum computing")
    qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)

    assert controller.is_processing is False
    assert controller.active_request_id is None
    assert controller.state_manager.state == AssistantState.IDLE
    assert window.control_bar._send_btn.isEnabled() is True
    controller.shutdown()


def test_gemini_503_and_400_release_processing_lock(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    provider.chat.side_effect = AIProviderError("Service Unavailable (HTTP 503): high demand")
    window, controller = _make_controller(qtbot, tmp_path, provider)

    controller.handle_user_input("Hello")
    qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)
    assert controller.is_processing is False
    assert window.telemetry_panel._api_status_lbl.text() == "Service Unavailable"

    # Now simulate HTTP 400 -> new request works and also releases lock
    provider.chat.side_effect = AIProviderError("Invalid Request (HTTP 400): bad field")
    controller.handle_user_input("Hello again")
    qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)
    assert controller.is_processing is False
    assert window.telemetry_panel._api_status_lbl.text() == "Invalid Request"
    controller.shutdown()


def test_gemini_timeout_releases_lock_and_ignores_stale_worker(qtbot, tmp_path: Path) -> None:
    gate = threading.Event()
    provider = MagicMock(spec=LLMProvider)

    def slow_chat(_msgs):
        gate.wait(timeout=2.0)
        return "Too late"

    provider.chat.side_effect = slow_chat
    window, controller = _make_controller(qtbot, tmp_path, provider)

    controller.handle_user_input("Slow question")
    assert controller.is_processing is True
    old_id = controller.active_request_id

    # Simulate timeout firing
    controller._on_ai_request_timeout()
    assert controller.is_processing is False
    assert controller.active_request_id is None
    assert controller.state_manager.state == AssistantState.IDLE
    assert window.control_bar._send_btn.isEnabled() is True

    # Release slow worker and verify old callbacks cannot overwrite newer state
    gate.set()
    assert controller._is_current_request(old_id) is False
    controller._on_response_ready(old_id, "Stale reply")
    assert "Stale reply" not in window.chat_panel._transcript.toPlainText()
    controller.shutdown()


def test_worker_exception_releases_lock_and_allows_next_request(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    provider.classify_structured = MagicMock(return_value='{"intent": "CHAT"}')
    provider.chat.side_effect = [RuntimeError("boom"), "Recovered response"]
    window, controller = _make_controller(qtbot, tmp_path, provider)

    controller.handle_user_input("First")
    qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)
    assert controller.is_processing is False

    controller.handle_user_input("Second")
    qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)
    assert controller.is_processing is False
    assert "Recovered response" in window.chat_panel._transcript.toPlainText()
    controller.shutdown()


def test_local_commands_bypass_gemini_and_work_while_ai_pending(qtbot, tmp_path: Path) -> None:
    gate = threading.Event()
    provider = MagicMock(spec=LLMProvider)
    provider.classify_structured = MagicMock(return_value='{"intent": "CHAT"}')
    provider.chat.side_effect = lambda _m: (gate.wait(timeout=2.0), "AI done")[1]
    window, controller = _make_controller(qtbot, tmp_path, provider)

    with (
        patch("jarvis.automation.action_executor.launch_folder") as mock_folder,
        patch("jarvis.automation.action_executor.launch_application") as mock_app,
    ):
        # Start slow AI request
        controller.handle_user_input("Explain dark matter")
        assert controller.is_processing is True

        # Run local commands while AI is pending
        controller.handle_user_input("Open Downloads")
        qtbot.waitUntil(lambda: mock_folder.called, timeout=3000)

        controller.handle_user_input("Open Notepad")
        qtbot.waitUntil(lambda: mock_app.called, timeout=3000)

        # Gemini was only called once (for "Explain dark matter"), NEVER for Open Downloads / Open Notepad
        gate.set()
        qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)
        assert provider.chat.call_count == 1
        assert provider.classify_structured.call_count == 1
    controller.shutdown()


def test_retry_last_does_not_duplicate_active_or_local_requests(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    provider.classify_structured = MagicMock(return_value='{"intent": "CHAT"}')
    provider.chat.side_effect = [AIProviderError("Service Unavailable (HTTP 503)"), "Retry OK"]
    window, controller = _make_controller(qtbot, tmp_path, provider)

    # Local command should not set _last_failed_ai_input
    with patch("jarvis.automation.action_executor.launch_application"):
        controller.handle_user_input("Open Notepad")
        qtbot.waitUntil(lambda: not controller._local_workers, timeout=3000)
    assert controller._last_failed_ai_input == ""

    # Failed AI request sets _last_failed_ai_input
    controller.handle_user_input("Hello")
    qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)
    assert controller._last_failed_ai_input == "Hello"

    # Retry Last resends once and clears _last_failed_ai_input
    controller._retry_last_input()
    assert controller._last_failed_ai_input == ""
    qtbot.waitUntil(lambda: not controller.is_processing, timeout=3000)
    assert provider.chat.call_count == 2
    assert controller.state_manager.state == AssistantState.IDLE
    controller.shutdown()


def test_hybrid_command_splits_local_action_and_chat_prompt(tmp_path: Path) -> None:
    from jarvis.automation.app_registry import AppRegistry
    from jarvis.automation.folder_registry import FolderRegistry
    from jarvis.core.command_router import CommandRouter

    router = CommandRouter(AppRegistry(scan_start_menu=False), FolderRegistry())
    decision = router.interpret_local("Open Notepad and explain what quantum computing is.")
    assert decision is not None
    assert decision.intent == IntentType.MULTI_ACTION
    assert len(decision.actions) == 1
    assert decision.actions[0].intent == IntentType.OPEN_APP
    assert decision.chat_prompt == "explain what quantum computing is"
