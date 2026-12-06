"""Tests for natural language CommandRouter (local fast-path and AI routing)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from jarvis.ai.provider_base import LLMProvider
from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.core.command_router import CommandRouter
from jarvis.core.schemas import IntentType


def _make_router(tmp_path: Path) -> CommandRouter:
    proj = tmp_path / "projects"
    proj.mkdir()
    app_reg = AppRegistry(scan_start_menu=False)
    fld_reg = FolderRegistry(custom_folders={"projects": str(proj)})
    return CommandRouter(app_reg, fld_reg)


def test_local_routing_single_app_and_folder(tmp_path: Path) -> None:
    router = _make_router(tmp_path)

    d1 = router.interpret("Jarvis, could you open Notepad for me?")
    assert d1.intent == IntentType.OPEN_APP
    assert d1.target == "Notepad"

    d2 = router.interpret("Can you bring up my projects folder?")
    assert d2.intent == IntentType.OPEN_FOLDER
    assert d2.target == "projects folder"

    d3 = router.interpret("What time is it?")
    assert d3.intent == IntentType.GET_TIME


def test_local_routing_multi_action(tmp_path: Path) -> None:
    router = _make_router(tmp_path)
    decision = router.interpret("Open Notepad and my projects folder")
    assert decision.intent == IntentType.MULTI_ACTION
    assert len(decision.actions) == 2
    assert decision.actions[0].intent == IntentType.OPEN_APP
    assert decision.actions[1].intent == IntentType.OPEN_FOLDER


def test_ai_routing_with_invalid_json_retry(tmp_path: Path) -> None:
    router = _make_router(tmp_path)
    mock_provider = MagicMock(spec=LLMProvider)
    mock_provider.chat.side_effect = [
        "bad non-json output",
        '{"intent": "CLARIFY", "clarification_question": "Which project folder should I open?"}',
    ]

    decision = router.interpret("Launch my coding environment", provider=mock_provider)
    assert decision.intent == IntentType.CLARIFY
    assert "Which project folder" in (decision.clarification_question or "")
    assert mock_provider.chat.call_count == 2
