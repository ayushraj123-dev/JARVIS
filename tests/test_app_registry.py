"""Tests for AppRegistry resolution and custom app management."""

from __future__ import annotations

from pathlib import Path

from jarvis.automation.app_registry import AppRegistry


def test_builtin_alias_resolution() -> None:
    reg = AppRegistry(scan_start_menu=False)
    resolved = reg.resolve("notepad")
    assert resolved is not None
    entry, exe_path = resolved
    assert entry.key == "notepad"
    assert exe_path is not None


def test_unknown_app_returns_none() -> None:
    reg = AppRegistry(scan_start_menu=False)
    assert reg.resolve("nonexistent_imaginary_app_xyz") is None


def test_custom_app_add_and_remove(tmp_path: Path) -> None:
    fake_exe = tmp_path / "mytool.exe"
    fake_exe.write_text("dummy", encoding="utf-8")

    reg = AppRegistry(scan_start_menu=False)
    key = reg.add_custom_app("My Tool", str(fake_exe))
    assert key == "my_tool"

    resolved = reg.resolve("my tool")
    assert resolved is not None
    entry, exe_path = resolved
    assert exe_path == str(fake_exe)

    assert reg.remove_custom_app("my_tool") is True
    assert reg.resolve("my tool") is None
