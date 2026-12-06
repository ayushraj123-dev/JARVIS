"""Strict local allowlist validator for interpreted commands."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.website_registry import WebsiteRegistry, is_valid_https_url
from jarvis.automation.workspace_registry import WorkspaceRegistry
from jarvis.core.schemas import IntentType

_PARAMETERLESS_INTENTS = {
    IntentType.GET_TIME,
    IntentType.VOLUME_UP,
    IntentType.VOLUME_DOWN,
    IntentType.MUTE,
    IntentType.UNMUTE,
    IntentType.GET_VOLUME,
    IntentType.BRIGHTNESS_UP,
    IntentType.BRIGHTNESS_DOWN,
    IntentType.LOCK_PC,
    IntentType.GET_BATTERY,
    IntentType.GET_UPTIME,
    IntentType.MEDIA_PLAY,
    IntentType.MEDIA_PAUSE,
    IntentType.MEDIA_NEXT,
    IntentType.MEDIA_PREVIOUS,
    IntentType.MINIMIZE_ALL,
    IntentType.RESTORE_WINDOWS,
    IntentType.MAXIMIZE_WINDOW,
    IntentType.MINIMIZE_WINDOW,
}


@dataclass
class ValidatedAction:
    """A locally verified, safe-to-execute desktop action."""

    intent: IntentType
    canonical_name: str
    resolved_target: Optional[str] = None
    resolved_folder: Optional[Path] = None
    value: Optional[int] = None
    requires_confirmation: bool = False


class ActionValidator:
    """Enforces that only allowlisted, existing targets and valid ranges can be executed."""

    def __init__(
        self,
        app_registry: AppRegistry,
        folder_registry: FolderRegistry,
        website_registry: Optional[WebsiteRegistry] = None,
        workspace_registry: Optional[WorkspaceRegistry] = None,
    ) -> None:
        self.app_registry = app_registry
        self.folder_registry = folder_registry
        self.website_registry = website_registry or WebsiteRegistry()
        self.workspace_registry = workspace_registry or WorkspaceRegistry()

    def validate(
        self,
        intent: IntentType,
        target: Optional[str] = None,
        value: Optional[int] = None,
    ) -> tuple[Optional[ValidatedAction], str]:
        if intent in _PARAMETERLESS_INTENTS:
            return (
                ValidatedAction(
                    intent=intent,
                    canonical_name=intent.value.lower(),
                    requires_confirmation=(intent == IntentType.LOCK_PC),
                ),
                "",
            )

        if intent in (IntentType.SET_VOLUME, IntentType.SET_BRIGHTNESS):
            if value is None or not 0 <= int(value) <= 100:
                return None, f"{intent.value} requires a percentage between 0 and 100."
            return (
                ValidatedAction(
                    intent=intent,
                    canonical_name=f"{intent.value.lower()}({value}%)",
                    value=int(value),
                ),
                "",
            )

        if intent == IntentType.SWITCH_APP:
            if not target or not target.strip():
                return None, "Specify an application or window name to switch to."
            return (
                ValidatedAction(
                    intent=IntentType.SWITCH_APP,
                    canonical_name=target.strip(),
                    resolved_target=target.strip(),
                ),
                "",
            )

        if intent == IntentType.FILE_SEARCH:
            if not target or not target.strip():
                return None, "Specify a file name, extension, or search phrase."
            return (
                ValidatedAction(
                    intent=IntentType.FILE_SEARCH,
                    canonical_name=target.strip(),
                    resolved_target=target.strip(),
                ),
                "",
            )

        if intent == IntentType.OPEN_WORKSPACE:
            if not target:
                return None, "No workspace profile name was specified."
            resolved = self.workspace_registry.resolve(target)
            if resolved is None:
                return None, f"Workspace '{target}' is not configured."
            canon, _cfg = resolved
            return (
                ValidatedAction(
                    intent=IntentType.OPEN_WORKSPACE,
                    canonical_name=canon,
                    resolved_target=canon,
                ),
                "",
            )

        if intent == IntentType.OPEN_APP:
            if not target:
                return None, "No application name was specified."
            resolved = self.app_registry.resolve(target)
            if resolved is None:
                return None, f"Application '{target}' is not in the approved application registry."
            entry, exe_path = resolved
            if not exe_path:
                return None, f"Application '{entry.display_name}' is registered, but could not be found on this system."
            return (
                ValidatedAction(
                    intent=IntentType.OPEN_APP,
                    canonical_name=entry.display_name,
                    resolved_target=exe_path,
                ),
                "",
            )

        if intent == IntentType.OPEN_FOLDER:
            if not target:
                return None, "No folder name was specified."
            resolved = self.folder_registry.resolve(target)
            if resolved is None:
                return None, f"Folder '{target}' is not in the approved folder registry."
            canonical, path, exists = resolved
            if not exists:
                return None, f"Configured folder '{canonical}' does not exist at '{path}'."
            return (
                ValidatedAction(
                    intent=IntentType.OPEN_FOLDER,
                    canonical_name=canonical,
                    resolved_folder=path,
                ),
                "",
            )

        if intent == IntentType.OPEN_WEBSITE:
            if not target:
                return None, "No website name was specified."
            entry = self.website_registry.resolve(target)
            if entry is None:
                return None, f"Website '{target}' is not in the approved website registry."
            if not is_valid_https_url(entry.url):
                return None, f"Website '{entry.display_name}' does not have a valid HTTPS URL."
            return (
                ValidatedAction(
                    intent=IntentType.OPEN_WEBSITE,
                    canonical_name=entry.display_name,
                    resolved_target=entry.url,
                ),
                "",
            )

        return None, f"Action intent '{intent.value}' is not permitted for execution."
