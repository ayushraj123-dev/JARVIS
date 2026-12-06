"""Application path resolution using platformdirs and PyInstaller bundle support."""

from __future__ import annotations

import sys
from pathlib import Path
from platformdirs import user_config_dir, user_data_dir, user_log_dir

APP_NAME = "JARVIS"
APP_AUTHOR = "JARVIS"


def get_bundle_root() -> Path:
    """Return the root directory for bundled static assets (dev or PyInstaller)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    # In dev: src/jarvis/utils/paths.py -> project root is 3 levels up from src/jarvis
    return Path(__file__).resolve().parents[3]


def get_assets_dir() -> Path:
    """Return path to the static assets directory."""
    return get_bundle_root() / "assets"


def get_config_dir() -> Path:
    """Return persistent directory for user configuration."""
    path = Path(user_config_dir(APP_NAME, APP_AUTHOR, roaming=False))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_data_dir() -> Path:
    """Return persistent directory for app data (models, caches)."""
    path = Path(user_data_dir(APP_NAME, APP_AUTHOR, roaming=False))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_models_dir() -> Path:
    """Return persistent directory for downloaded speech recognition models."""
    path = get_data_dir() / "models" / "whisper"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_logs_dir() -> Path:
    """Return persistent directory for rotating application logs."""
    path = Path(user_log_dir(APP_NAME, APP_AUTHOR))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_config_file() -> Path:
    """Return path to the main JSON configuration file."""
    return get_config_dir() / "config.json"


def get_audit_log_file() -> Path:
    """Return path to the automation audit log file."""
    return get_logs_dir() / "actions_audit.log"
