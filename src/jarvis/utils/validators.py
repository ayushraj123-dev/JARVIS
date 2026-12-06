"""Input validation helpers for URLs, paths, and aliases."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse


def is_valid_http_url(url: str) -> bool:
    """Return True if url is a valid http or https URL with a host."""
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def normalize_alias(alias: str) -> str:
    """Normalize an application or folder alias to lowercase snake-friendly key."""
    return " ".join(alias.strip().lower().split())


def is_existing_directory(path_str: str) -> bool:
    """Return True if path_str points to an existing directory."""
    if not path_str:
        return False
    try:
        return Path(path_str).expanduser().is_dir()
    except OSError:
        return False


def is_existing_file(path_str: str) -> bool:
    """Return True if path_str points to an existing file."""
    if not path_str:
        return False
    try:
        return Path(path_str).expanduser().is_file()
    except OSError:
        return False
