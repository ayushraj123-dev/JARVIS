"""Strict local allowlist validator for interpreted commands."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.website_registry import WebsiteRegistry, is_valid_https_url
from jarvis.core.schemas import IntentType


@dataclass
class ValidatedAction:
    """A locally verified, safe-to-execute desktop action."""

    intent: IntentType
    canonical_name: str
    resolved_target: Optional[str] = None
    resolved_folder: Optional[Path] = None


class ActionValidator:
    """Enforces that only allowlisted, existing targets can be executed."""

    def __init__(
        self,
        app_registry: AppRegistry,
        folder_registry: FolderRegistry,
        website_registry: Optional[WebsiteRegistry] = None,
    ) -> None:
        self.app_registry = app_registry
        self.folder_registry = folder_registry
        self.website_registry = website_registry or WebsiteRegistry()

    def validate(self, intent: IntentType, target: Optional[str]) -> tuple[Optional[ValidatedAction], str]:
        if intent == IntentType.GET_TIME:
            return ValidatedAction(intent=IntentType.GET_TIME, canonical_name="time"), ""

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
            # Never permit arbitrary URLs from LLM or untrusted input; must be in allowlist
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
