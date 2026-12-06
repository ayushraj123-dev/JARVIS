"""Allowlisted Windows folder registry with Known Folders and user-configured aliases."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from jarvis.automation.windows_integration import get_known_folders
from jarvis.utils.validators import normalize_alias


class FolderRegistry:
    """Manages approved folder aliases and validates directory existence."""

    def __init__(self, custom_folders: Optional[dict[str, str]] = None) -> None:
        self._folders: dict[str, tuple[Path, str]] = {}
        for name, path in get_known_folders().items():
            self._folders[normalize_alias(name)] = (path, "built-in")

        if custom_folders:
            for alias, path_str in custom_folders.items():
                self.add_custom_folder(alias, path_str)

    def add_custom_folder(self, alias: str, path_str: str) -> str:
        norm = normalize_alias(alias)
        self._folders[norm] = (Path(path_str).expanduser(), "user")
        return norm

    def remove_custom_folder(self, alias: str) -> bool:
        norm = normalize_alias(alias)
        item = self._folders.get(norm)
        if item and item[1] == "user":
            del self._folders[norm]
            return True
        return False

    def resolve(self, alias: str) -> Optional[tuple[str, Path, bool]]:
        """Return (canonical_alias, Path, exists_on_disk) or None if alias is unknown."""
        norm = normalize_alias(alias)
        # Strip common trailing word "folder" / "directory"
        for suffix in (" folder", " directory", " dir"):
            if norm.endswith(suffix):
                norm = norm[: -len(suffix)].strip()
        if norm.startswith("my "):
            norm = norm[3:].strip()

        item = self._folders.get(norm)
        if item is None:
            return None
        path, _source = item
        return norm, path, path.is_dir()

    def list_aliases(self) -> list[str]:
        return sorted(self._folders.keys())

    def list_table_rows(self) -> list[tuple[str, str, str]]:
        return [
            (alias, str(path), source)
            for alias, (path, source) in sorted(self._folders.items())
        ]
