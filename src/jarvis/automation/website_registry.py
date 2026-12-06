"""Allowlisted HTTPS website registry with built-in shortcuts and user-configured aliases."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

from jarvis.utils.validators import normalize_alias


def is_valid_https_url(url: str) -> bool:
    """Return True only if url is a well-formed HTTPS URL."""
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme == "https" and bool(parsed.netloc)


@dataclass
class WebsiteEntry:
    """An allowlisted HTTPS website entry."""

    key: str
    display_name: str
    url: str
    aliases: list[str]
    source: str = "built-in"


def _default_website_entries() -> list[WebsiteEntry]:
    return [
        WebsiteEntry(
            key="youtube",
            display_name="YouTube",
            url="https://www.youtube.com",
            aliases=["youtube", "you tube", "yt"],
        ),
        WebsiteEntry(
            key="google",
            display_name="Google",
            url="https://www.google.com",
            aliases=["google", "google search"],
        ),
        WebsiteEntry(
            key="gmail",
            display_name="Gmail",
            url="https://mail.google.com",
            aliases=["gmail", "google mail"],
        ),
        WebsiteEntry(
            key="github",
            display_name="GitHub",
            url="https://github.com",
            aliases=["github", "git hub"],
        ),
        WebsiteEntry(
            key="chatgpt",
            display_name="ChatGPT",
            url="https://chatgpt.com",
            aliases=["chatgpt", "chat gpt"],
        ),
        WebsiteEntry(
            key="google_drive",
            display_name="Google Drive",
            url="https://drive.google.com",
            aliases=["google drive", "google_drive", "drive"],
        ),
        WebsiteEntry(
            key="google_ai_studio",
            display_name="Google AI Studio",
            url="https://aistudio.google.com",
            aliases=["google ai studio", "google_ai_studio", "ai studio", "aistudio"],
        ),
        WebsiteEntry(
            key="spotify_web",
            display_name="Spotify Web",
            url="https://open.spotify.com",
            aliases=["spotify web", "spotify_web"],
        ),
    ]


class WebsiteRegistry:
    """Manages approved HTTPS website shortcuts and rejects arbitrary URLs."""

    def __init__(self, custom_websites: Optional[dict[str, str]] = None) -> None:
        self._entries: dict[str, WebsiteEntry] = {}
        self._alias_index: dict[str, str] = {}

        for entry in _default_website_entries():
            self.register_entry(entry)

        if custom_websites:
            for alias, url in custom_websites.items():
                if is_valid_https_url(url):
                    self.add_custom_website(alias, url)

    def register_entry(self, entry: WebsiteEntry) -> None:
        if not is_valid_https_url(entry.url):
            raise ValueError(f"Website URL must use https://: {entry.url}")
        self._entries[entry.key] = entry
        self._alias_index[normalize_alias(entry.key)] = entry.key
        for alias in entry.aliases:
            self._alias_index[normalize_alias(alias)] = entry.key

    def add_custom_website(self, alias: str, url: str) -> str:
        if not is_valid_https_url(url):
            raise ValueError("Custom website URLs must use https://")
        norm = normalize_alias(alias)
        key = norm.replace(" ", "_")
        entry = WebsiteEntry(
            key=key,
            display_name=alias.strip(),
            url=url.strip(),
            aliases=[norm, key],
            source="user",
        )
        self.register_entry(entry)
        return key

    def remove_custom_website(self, key_or_alias: str) -> bool:
        norm = normalize_alias(key_or_alias)
        key = self._alias_index.get(norm, norm.replace(" ", "_"))
        entry = self._entries.get(key)
        if entry and entry.source == "user":
            del self._entries[key]
            self._alias_index = {k: v for k, v in self._alias_index.items() if v != key}
            return True
        return False

    def resolve(self, name: str) -> Optional[WebsiteEntry]:
        """Return WebsiteEntry if registered in the allowlist, else None."""
        norm = normalize_alias(name)
        for suffix in (" website", " site", " web"):
            if norm.endswith(suffix) and norm != "spotify web":
                norm = norm[: -len(suffix)].strip()
        key = self._alias_index.get(norm)
        if key is None:
            key = self._alias_index.get(norm.replace("_", " "))
        return self._entries.get(key) if key else None

    def list_keys(self) -> list[str]:
        return sorted(self._entries.keys())

    def list_table_rows(self) -> list[tuple[str, str, str]]:
        return [
            (entry.key, entry.url, entry.source)
            for _k, entry in sorted(self._entries.items())
        ]
