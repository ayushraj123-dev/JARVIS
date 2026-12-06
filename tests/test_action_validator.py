"""Tests for ActionValidator security boundaries and mocked ActionExecutor."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from jarvis.automation.action_executor import ActionExecutor
from jarvis.automation.action_validator import ActionValidator
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.core.schemas import ActionStep, IntentType


def test_validator_rejects_unknown_and_disallowed_intents(tmp_path: Path) -> None:
    app_reg = AppRegistry(scan_start_menu=False)
    fld_reg = FolderRegistry(custom_folders={"missing": str(tmp_path / "nope")})
    validator = ActionValidator(app_reg, fld_reg)

    act, err = validator.validate(IntentType.OPEN_APP, "evil_shell_script")
    assert act is None
    assert "not in the approved" in err

    act, err = validator.validate(IntentType.OPEN_FOLDER, "missing")
    assert act is None
    assert "does not exist" in err

    act, err = validator.validate(IntentType.CHAT, "anything")
    assert act is None
    assert "not permitted" in err


def test_executor_mocks_windows_launches(tmp_path: Path) -> None:
    proj_dir = tmp_path / "projects"
    proj_dir.mkdir()
    app_reg = AppRegistry(scan_start_menu=False)
    fld_reg = FolderRegistry(custom_folders={"projects": str(proj_dir)})
    executor = ActionExecutor(ActionValidator(app_reg, fld_reg))

    with (
        patch("jarvis.automation.action_executor.launch_application") as mock_app,
        patch("jarvis.automation.action_executor.launch_folder") as mock_fld,
    ):
        results = executor.execute_many(
            [
                ActionStep(intent=IntentType.OPEN_APP, target="notepad"),
                ActionStep(intent=IntentType.OPEN_FOLDER, target="projects"),
                ActionStep(intent=IntentType.GET_TIME),
            ]
        )

    assert len(results) == 3
    assert all(r.success for r in results)
    mock_app.assert_called_once()
    mock_fld.assert_called_once_with(proj_dir)
