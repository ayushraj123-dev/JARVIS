"""Tests for JARVIS 1.1 Offline Windows Control Pack (system, media, windows, search, workspaces)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from jarvis.ai.provider_base import LLMProvider
from jarvis.app import JarvisController
from jarvis.automation.action_executor import ActionExecutor
from jarvis.automation.action_validator import ActionValidator
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.file_search import search_files
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.system_controls import UnsupportedHardwareError
from jarvis.automation.website_registry import WebsiteRegistry
from jarvis.automation.workspace_registry import WorkspaceRegistry
from jarvis.core.command_router import CommandRouter
from jarvis.core.config import ConfigManager, WorkspaceProfileConfig
from jarvis.core.schemas import ActionStep, IntentType
from jarvis.ui.main_window import MainWindow


def test_volume_and_brightness_range_validation() -> None:
    validator = ActionValidator(AppRegistry(scan_start_menu=False), FolderRegistry())

    assert validator.validate(IntentType.SET_VOLUME, value=40)[0] is not None
    assert validator.validate(IntentType.SET_VOLUME, value=-5)[0] is None
    assert validator.validate(IntentType.SET_VOLUME, value=150)[0] is None

    assert validator.validate(IntentType.SET_BRIGHTNESS, value=80)[0] is not None
    assert validator.validate(IntentType.SET_BRIGHTNESS, value=-1)[0] is None
    assert validator.validate(IntentType.SET_BRIGHTNESS, value=101)[0] is None


def test_unsupported_hardware_and_failed_api_handling() -> None:
    executor = ActionExecutor(ActionValidator(AppRegistry(scan_start_menu=False), FolderRegistry()))

    with patch("jarvis.automation.system_controls.set_brightness", side_effect=UnsupportedHardwareError("No DDC/CI")):
        res = executor.execute_step(ActionStep(intent=IntentType.SET_BRIGHTNESS, value=50))
    assert res.success is False
    assert res.error_code == "UNSUPPORTED_HARDWARE"

    with patch("jarvis.automation.window_manager.minimize_all_windows", side_effect=RuntimeError("Shell error")):
        res2 = executor.execute_step(ActionStep(intent=IntentType.MINIMIZE_ALL))
    assert res2.success is False
    assert res2.error_code == "EXECUTION_ERROR"


def test_offline_natural_language_routing_and_no_gemini_dependency() -> None:
    ws_reg = WorkspaceRegistry({"coding": WorkspaceProfileConfig(apps=["notepad"], folders=["documents"])})
    router = CommandRouter(AppRegistry(scan_start_menu=False), FolderRegistry(), WebsiteRegistry(), ws_reg)

    cases = [
        ("Set my volume to 40 percent.", IntentType.SET_VOLUME, 40),
        ("Make the screen brighter.", IntentType.BRIGHTNESS_UP, None),
        ("Pause my music.", IntentType.MEDIA_PAUSE, None),
        ("Skip this song.", IntentType.MEDIA_NEXT, None),
        ("Lock my computer.", IntentType.LOCK_PC, None),
        ("Battery status", IntentType.GET_BATTERY, None),
        ("System uptime", IntentType.GET_UPTIME, None),
        ("Minimize everything.", IntentType.MINIMIZE_ALL, None),
        ("Find my Python files.", IntentType.FILE_SEARCH, None),
        ("Open my coding workspace.", IntentType.OPEN_WORKSPACE, None),
    ]
    for phrase, expected_intent, expected_val in cases:
        d = router.interpret(phrase, provider=None)
        assert d.intent == expected_intent, f"Failed for {phrase}: got {d.intent}"
        if expected_val is not None:
            assert d.value == expected_val


def test_file_search_restricted_to_configured_dirs(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    (allowed / "hello.py").write_text("print(1)", encoding="utf-8")
    (allowed / "notes.txt").write_text("hi", encoding="utf-8")

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("print(2)", encoding="utf-8")

    matches = search_files(query="", search_roots=[allowed], extension=".py", max_results=10)
    assert [m.name for m in matches] == ["hello.py"]


def test_workspace_profile_expansion_and_execution(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    proj.mkdir()
    app_reg = AppRegistry(scan_start_menu=False)
    fld_reg = FolderRegistry({"proj": str(proj)})
    ws_reg = WorkspaceRegistry({"coding": WorkspaceProfileConfig(apps=["notepad"], folders=["proj"], websites=["github"])})

    executor = ActionExecutor(ActionValidator(app_reg, fld_reg, WebsiteRegistry(), ws_reg))
    with (
        patch("jarvis.automation.action_executor.launch_application") as mock_app,
        patch("jarvis.automation.action_executor.launch_folder") as mock_fld,
        patch("jarvis.automation.windows_integration.webbrowser.open") as mock_web,
    ):
        res = executor.execute_step(ActionStep(intent=IntentType.OPEN_WORKSPACE, target="coding"))

    assert res.success is True
    mock_app.assert_called_once()
    mock_fld.assert_called_once_with(proj)
    mock_web.assert_called_once_with("https://github.com", new=2)


def test_lock_pc_requires_confirmation_and_bypasses_gemini(qtbot, tmp_path: Path) -> None:
    provider = MagicMock(spec=LLMProvider)
    cfg_mgr = ConfigManager(config_path=tmp_path / "config.json")
    window = MainWindow()
    qtbot.addWidget(window)

    with (
        patch("jarvis.app.list_input_devices", return_value=[(None, "System Default")]),
        patch("jarvis.app.list_sapi_voices", return_value=[(None, "System Default")]),
        patch("jarvis.app.has_api_key", return_value=True),
        patch("jarvis.app.QMessageBox.question", return_value=16384 * 4) as mock_q,  # QMessageBox.No
        patch("jarvis.automation.system_controls.lock_workstation") as mock_lock,
    ):
        controller = JarvisController(window, cfg_mgr)
        controller._build_provider = lambda: provider  # type: ignore[method-assign]
        controller.handle_user_input("Lock my computer")

    mock_q.assert_called_once()
    mock_lock.assert_not_called()
    provider.chat.assert_not_called()
    controller.shutdown()
