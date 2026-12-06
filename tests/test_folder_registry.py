"""Tests for FolderRegistry resolution and directory validation."""

from __future__ import annotations

from pathlib import Path

from jarvis.automation.folder_registry import FolderRegistry


def test_custom_folder_existing_and_missing(tmp_path: Path) -> None:
    existing = tmp_path / "projects"
    existing.mkdir()
    missing = tmp_path / "does_not_exist"

    reg = FolderRegistry(
        custom_folders={
            "projects": str(existing),
            "ghost": str(missing),
        }
    )

    res_ok = reg.resolve("my projects folder")
    assert res_ok is not None
    alias, path, exists = res_ok
    assert alias == "projects"
    assert path == existing
    assert exists is True

    res_missing = reg.resolve("ghost")
    assert res_missing is not None
    assert res_missing[2] is False


def test_unknown_folder_returns_none() -> None:
    reg = FolderRegistry()
    assert reg.resolve("secret_vault_xyz") is None
