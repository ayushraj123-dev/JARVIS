"""Safe, read-only local file search restricted to configured user directories."""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "AppData"}


def search_files(
    query: str,
    search_roots: list[Path],
    modified_today: bool = False,
    extension: Optional[str] = None,
    max_results: int = 20,
    timeout_seconds: float = 4.0,
    cancel_event: Optional[threading.Event] = None,
) -> list[Path]:
    """Search configured user folders safely without modifying files or scanning whole disks."""
    q = query.strip().lower()
    ext = extension.lower() if extension else None
    if ext and not ext.startswith("."):
        ext = f".{ext}"

    today_date = datetime.now().date()
    deadline = time.monotonic() + max(0.5, timeout_seconds)
    matches: list[Path] = []
    seen: set[Path] = set()

    for root in search_roots:
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            if cancel_event is not None and cancel_event.is_set():
                return matches
            if time.monotonic() > deadline:
                return matches

            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]

            # Also match folder names for project searches (e.g., "JARVIS project")
            if q and not ext and not modified_today:
                for d in dirnames:
                    if q in d.lower():
                        p = Path(dirpath) / d
                        if p not in seen:
                            seen.add(p)
                            matches.append(p)
                            if len(matches) >= max_results:
                                return matches

            for fname in filenames:
                if time.monotonic() > deadline:
                    return matches
                fpath = Path(dirpath) / fname
                if ext and fpath.suffix.lower() != ext:
                    continue
                if q and q not in fname.lower() and not ext:
                    continue
                if modified_today:
                    try:
                        mtime = datetime.fromtimestamp(fpath.stat().st_mtime).date()
                        if mtime != today_date:
                            continue
                    except OSError:
                        continue
                if fpath not in seen:
                    seen.add(fpath)
                    matches.append(fpath)
                    if len(matches) >= max_results:
                        return matches

    return matches
