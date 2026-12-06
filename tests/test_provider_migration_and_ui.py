"""Tests for Gemini 4 Hydrogen UI migration, provider switching, and telemetry."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from jarvis.ai.gemini_provider import GeminiProvider
from jarvis.ai.openai_compatible import OpenAICompatibleProvider
from jarvis.app import JarvisController
from jarvis.core.config import ConfigManager
from jarvis.core.constants import (
    DEFAULT_GEMINI_MODEL,
    PROVIDER_GEMINI,
    PROVIDER_OPENAI,
)
from jarvis.core.schemas import IntentType
from jarvis.ui.main_window import MainWindow


def test_fresh_config_defaults_to_gemini_4_hydrogen(tmp_path: Path) -> None:
    mgr = ConfigManager(config_path=tmp_path / "config.json")
    assert mgr.config.ai.provider_name == PROVIDER_GEMINI
    assert mgr.config.ai.model == DEFAULT_GEMINI_MODEL
    assert mgr.config.ai.model == "gemini-4-hydrogen"


def test_settings_dropdown_and_conditional_visibility(qtbot, tmp_path: Path) -> None:
    mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=False),
    ):
        controller = JarvisController(window, mgr)

    sp = window.settings_panel
    # 1. Gemini in dropdown & selected by default
    items = [sp._provider_combo.itemText(i) for i in range(sp._provider_combo.count())]
    assert "Google Gemini (Native API)" in items
    assert "OpenAI Compatible API (Optional)" in items
    assert sp.current_provider_id() == PROVIDER_GEMINI
    assert sp._model_name.text() == "gemini-4-hydrogen"

    # 4. OpenAI Base URL hidden when Gemini is selected
    assert sp.is_base_url_visible() is False

    # 8. Switching to OpenAI shows Base URL and switches model default
    sp.select_provider(PROVIDER_OPENAI)
    assert sp.current_provider_id() == PROVIDER_OPENAI
    assert sp.is_base_url_visible() is True
    assert sp._model_name.text() == "gpt-4o-mini"

    # Switching back to Gemini hides Base URL and restores gemini-4-hydrogen
    sp.select_provider(PROVIDER_GEMINI)
    assert sp.is_base_url_visible() is False
    assert sp._model_name.text() == "gemini-4-hydrogen"

    controller.shutdown()


def test_provider_switching_initializes_correct_backend_and_credentials(qtbot, tmp_path: Path) -> None:
    mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)

    keys = {
        PROVIDER_GEMINI: "AIzaSyGeminiOnlyKey",
        PROVIDER_OPENAI: "sk-OpenAIOnlyKey",
    }

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", side_effect=lambda p: bool(keys.get(p))),
        patch("jarvis.app.get_api_key", side_effect=lambda p: keys.get(p)),
    ):
        controller = JarvisController(window, mgr)

        # Gemini active -> GeminiProvider built, never OpenAI
        p_gem = controller._build_provider()
        assert isinstance(p_gem, GeminiProvider)
        assert p_gem.model == "gemini-4-hydrogen"
        assert p_gem._api_key == "AIzaSyGeminiOnlyKey"

        # Verify Gemini request does NOT call httpx.Client.post (OpenAI endpoint)
        mock_client = MagicMock()
        mock_client.interactions.create.return_value = SimpleNamespace(output_text="Gemini OK")
        with (
            patch.object(p_gem, "_client", return_value=mock_client),
            patch("httpx.Client.post") as mock_openai_post,
        ):
            assert p_gem.chat([{"role": "user", "content": "Hello"}]) == "Gemini OK"
            mock_openai_post.assert_not_called()

        # Switch to OpenAI -> OpenAICompatibleProvider built with OpenAI key only
        controller.config.ai.provider_name = PROVIDER_OPENAI
        controller.config.ai.model = "gpt-4o-mini"
        p_oai = controller._build_provider()
        assert isinstance(p_oai, OpenAICompatibleProvider)
        assert p_oai._api_key == "sk-OpenAIOnlyKey"

    controller.shutdown()


def test_offline_commands_remain_functional_without_api_key(qtbot, tmp_path: Path) -> None:
    mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=False),
        patch("jarvis.app.get_api_key", return_value=None),
    ):
        controller = JarvisController(window, mgr)
        decision = controller.router.interpret("Open Notepad", provider=None)
        assert decision.intent == IntentType.OPEN_APP
        assert decision.target == "Notepad"

    controller.shutdown()
