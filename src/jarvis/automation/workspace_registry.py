"""User-configurable workspace profile registry."""

from __future__ import annotations

from typing import Optional

from jarvis.core.config import WorkspaceProfileConfig
from jarvis.core.schemas import ActionStep, IntentType
from jarvis.utils.validators import normalize_alias


class WorkspaceRegistry:
    """Manages named workspace profiles combining approved apps, folders, and websites."""

    def __init__(self, profiles: Optional[dict[str, WorkspaceProfileConfig]] = None) -> None:
        self._profiles: dict[str, WorkspaceProfileConfig] = {}
        if profiles:
            for name, cfg in profiles.items():
                self.add_profile(name, cfg)

    def add_profile(self, name: str, profile: WorkspaceProfileConfig) -> str:
        norm = normalize_alias(name)
        for suffix in (" workspace", " profile", " environment"):
            if norm.endswith(suffix):
                norm = norm[: -len(suffix)].strip()
        self._profiles[norm] = profile
        return norm

    def remove_profile(self, name: str) -> bool:
        norm = normalize_alias(name)
        if norm in self._profiles:
            del self._profiles[norm]
            return True
        return False

    def resolve(self, name: str) -> Optional[tuple[str, WorkspaceProfileConfig]]:
        norm = normalize_alias(name)
        for suffix in (" workspace", " profile", " environment"):
            if norm.endswith(suffix):
                norm = norm[: -len(suffix)].strip()
        if norm.startswith("my "):
            norm = norm[3:].strip()
        cfg = self._profiles.get(norm)
        return (norm, cfg) if cfg is not None else None

    def expand_steps(self, name: str) -> list[ActionStep]:
        resolved = self.resolve(name)
        if resolved is None:
            return []
        _canon, cfg = resolved
        steps: list[ActionStep] = []
        for app in cfg.apps:
            steps.append(ActionStep(intent=IntentType.OPEN_APP, target=app))
        for fld in cfg.folders:
            steps.append(ActionStep(intent=IntentType.OPEN_FOLDER, target=fld))
        for web in cfg.websites:
            steps.append(ActionStep(intent=IntentType.OPEN_WEBSITE, target=web))
        return steps

    def list_table_rows(self) -> list[tuple[str, str, str]]:
        rows: list[tuple[str, str, str]] = []
        for name, cfg in sorted(self._profiles.items()):
            summary = f"Apps: {', '.join(cfg.apps) or '-'} | Folders: {', '.join(cfg.folders) or '-'}"
            if cfg.websites:
                summary += f" | Web: {', '.join(cfg.websites)}"
            rows.append((name, summary, "profile"))
        return rows

    def list_names(self) -> list[str]:
        return sorted(self._profiles.keys())
