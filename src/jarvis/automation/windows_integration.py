"""Safe Windows desktop integration helpers (no shell=True, no arbitrary commands)."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import webbrowser
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

logger = logging.getLogger("jarvis.automation.windows")

ALLOWED_URI_TARGETS = {"ms-settings:"}


def get_known_folders() -> dict[str, Path]:
    """Return standard Windows user folders."""
    home = Path.home()
    candidates = {
        "desktop": home / "Desktop",
        "downloads": home / "Downloads",
        "documents": home / "Documents",
        "pictures": home / "Pictures",
        "videos": home / "Videos",
        "music": home / "Music",
    }
    return {name: p for name, p in candidates.items() if p.exists()}


def discover_start_menu_shortcuts() -> dict[str, Path]:
    """Discover .lnk shortcuts from Windows Start Menu program directories."""
    roots: list[Path] = []
    appdata = os.environ.get("APPDATA")
    programdata = os.environ.get("PROGRAMDATA")
    if appdata:
        roots.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    if programdata:
        roots.append(Path(programdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")

    discovered: dict[str, Path] = {}
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for lnk in root.rglob("*.lnk"):
                stem = lnk.stem.strip().lower()
                if stem and "uninstall" not in stem and stem not in discovered:
                    discovered[stem] = lnk
        except OSError as exc:
            logger.debug("Error scanning Start Menu %s: %s", root, exc)
    return discovered


def resolve_executable(target: str) -> Optional[str]:
    """Verify an executable path or system binary exists on disk."""
    if not target:
        return None
    p = Path(target).expanduser()
    if p.is_file():
        return str(p)
    found = shutil.which(target)
    if found:
        return found
    return None


def launch_folder(folder_path: Path) -> None:
    """Open an existing folder in Windows File Explorer."""
    if not folder_path.is_dir():
        raise FileNotFoundError(f"Folder does not exist: {folder_path}")
    os.startfile(str(folder_path))  # noqa: S606


def launch_application(target: str, args: Optional[list[str]] = None) -> None:
    """Launch an approved application executable, .lnk shortcut, or allowlisted URI."""
    cleaned = target.strip()
    if cleaned in ALLOWED_URI_TARGETS:
        os.startfile(cleaned)  # noqa: S606
        return

    path = Path(cleaned).expanduser()
    if path.suffix.lower() == ".lnk":
        if not path.is_file():
            raise FileNotFoundError(f"Shortcut does not exist: {path}")
        os.startfile(str(path))  # noqa: S606
        return

    resolved = resolve_executable(cleaned)
    if not resolved:
        raise FileNotFoundError(f"Executable not found: {cleaned}")

    cmd = [resolved, *(args or [])]
    subprocess.Popen(cmd, shell=False)  # noqa: S603


def launch_website(url: str) -> None:
    """Open an allowlisted HTTPS website in the user's default browser."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"Only valid HTTPS URLs are permitted: {url}")
    webbrowser.open(url.strip(), new=2)
