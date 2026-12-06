"""GUI smoke tests using pytest-qt."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from jarvis.app import JarvisController
from jarvis.core.config import ConfigManager
from jarvis.core.constants import AssistantState
from jarvis.ui.main_window import MainWindow


def test_main_window_and_controller_smoke(qtbot, tmp_path: Path) -> None:
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
    ):
        controller = JarvisController(window, cfg_mgr)

    # Verify navigation across all pages
    for page in ("dashboard", "chat", "history", "shortcuts", "settings", "about"):
        window.navigate_to(page)

    # Verify reactor core state transitions
    for state in AssistantState:
        window.dashboard.core_widget.set_state(state, f"Testing {state.value}")

    controller.shutdown()
