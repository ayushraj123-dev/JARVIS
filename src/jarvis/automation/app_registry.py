"""Allowlisted application registry with built-in Windows apps, Start Menu discovery, and user aliases."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from jarvis.automation.windows_integration import (
    ALLOWED_URI_TARGETS,
    discover_start_menu_shortcuts,
    resolve_executable,
)
from jarvis.utils.validators import normalize_alias


@dataclass
class AppEntry:
    """An allowlisted application entry."""

    key: str
    display_name: str
    aliases: list[str]
    candidate_paths: list[str] = field(default_factory=list)
    source: str = "built-in"

    def resolve_target(self) -> Optional[str]:
        for candidate in self.candidate_paths:
            expanded = os.path.expandvars(candidate)
            if expanded in ALLOWED_URI_TARGETS:
                return expanded
            p = Path(expanded).expanduser()
            if p.suffix.lower() == ".lnk" and p.is_file():
                return str(p)
            resolved = resolve_executable(expanded)
            if resolved:
                return resolved
        return None


def _default_app_entries() -> list[AppEntry]:
    return [
        AppEntry(
            key="google_chrome",
            display_name="Google Chrome",
            aliases=["chrome", "google chrome", "google_chrome", "browser"],
            candidate_paths=[
                r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
            ],
        ),
        AppEntry(
            key="microsoft_edge",
            display_name="Microsoft Edge",
            aliases=["edge", "microsoft edge", "microsoft_edge", "msedge"],
            candidate_paths=[
                r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
            ],
        ),
        AppEntry(
            key="visual_studio_code",
            display_name="Visual Studio Code",
            aliases=["vs code", "vscode", "visual studio code", "visual_studio_code", "code"],
            candidate_paths=[
                r"%LocalAppData%\Programs\Microsoft VS Code\Code.exe",
                r"%ProgramFiles%\Microsoft VS Code\Code.exe",
                "code.cmd",
                "code",
            ],
        ),
        AppEntry(
            key="file_explorer",
            display_name="Windows File Explorer",
            aliases=["explorer", "file explorer", "file_explorer", "files"],
            candidate_paths=["explorer.exe"],
        ),
        AppEntry(
            key="notepad",
            display_name="Notepad",
            aliases=["notepad", "note pad"],
            candidate_paths=["notepad.exe"],
        ),
        AppEntry(
            key="calculator",
            display_name="Calculator",
            aliases=["calculator", "calc"],
            candidate_paths=["calc.exe"],
        ),
        AppEntry(
            key="windows_settings",
            display_name="Windows Settings",
            aliases=["settings", "windows settings", "windows_settings"],
            candidate_paths=["ms-settings:"],
        ),
        AppEntry(
            key="spotify",
            display_name="Spotify",
            aliases=["spotify"],
            candidate_paths=[
                r"%AppData%\Spotify\Spotify.exe",
                r"%LocalAppData%\Microsoft\WindowsApps\Spotify.exe",
            ],
        ),
        AppEntry(
            key="discord",
            display_name="Discord",
            aliases=["discord"],
            candidate_paths=[
                r"%LocalAppData%\Discord\Update.exe",
            ],
        ),
    ]


class AppRegistry:
    """Manages approved applications and resolves natural aliases safely."""

    def __init__(
        self,
        custom_apps: Optional[dict[str, str]] = None,
        scan_start_menu: bool = True,
    ) -> None:
        self._entries: dict[str, AppEntry] = {}
        self._alias_index: dict[str, str] = {}

        for entry in _default_app_entries():
            self.register_entry(entry)

        if scan_start_menu:
            for stem, lnk_path in discover_start_menu_shortcuts().items():
                key = stem.replace(" ", "_")
                if key not in self._entries and stem not in self._alias_index:
                    self.register_entry(
                        AppEntry(
                            key=key,
                            display_name=lnk_path.stem,
                            aliases=[stem, key],
                            candidate_paths=[str(lnk_path)],
                            source="start-menu",
                        )
                    )

        if custom_apps:
            for alias, path in custom_apps.items():
                self.add_custom_app(alias, path)

    def register_entry(self, entry: AppEntry) -> None:
        self._entries[entry.key] = entry
        self._alias_index[normalize_alias(entry.key)] = entry.key
        for alias in entry.aliases:
            self._alias_index[normalize_alias(alias)] = entry.key

    def add_custom_app(self, alias: str, path: str) -> str:
        norm = normalize_alias(alias)
        key = norm.replace(" ", "_")
        entry = AppEntry(
            key=key,
            display_name=alias.strip(),
            aliases=[norm, key],
            candidate_paths=[path.strip()],
            source="user",
        )
        self.register_entry(entry)
        return key

    def remove_custom_app(self, key_or_alias: str) -> bool:
        norm = normalize_alias(key_or_alias)
        key = self._alias_index.get(norm, norm.replace(" ", "_"))
        entry = self._entries.get(key)
        if entry and entry.source == "user":
            del self._entries[key]
            self._alias_index = {k: v for k, v in self._alias_index.items() if v != key}
            return True
        return False

    def resolve(self, name: str) -> Optional[tuple[AppEntry, Optional[str]]]:
        """Return (AppEntry, resolved_target_or_None) if registered, else None."""
        norm = normalize_alias(name)
        key = self._alias_index.get(norm)
        if key is None:
            # Try underscore/space normalization
            key = self._alias_index.get(norm.replace("_", " "))
        if key is None:
            return None
        entry = self._entries[key]
        return entry, entry.resolve_target()

    def list_keys(self) -> list[str]:
        return sorted(self._entries.keys())

    def list_table_rows(self) -> list[tuple[str, str, str]]:
        rows: list[tuple[str, str, str]] = []
        for key in sorted(self._entries.keys()):
            entry = self._entries[key]
            resolved = entry.resolve_target() or (entry.candidate_paths[0] if entry.candidate_paths else "")
            rows.append((entry.key, resolved, entry.source))
        return rows
