"""Post-Whisper command transcription normalizer with strict safety thresholds."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from rapidfuzz import fuzz, process

from jarvis.automation.app_registry import AppRegistry
from jarvis.automation.folder_registry import FolderRegistry
from jarvis.automation.website_registry import WebsiteRegistry
from jarvis.core.schemas import IntentType

_LEADING_LAUNCH_RE = re.compile(
    r"^(?:hey\s+jarvis|jarvis)?[,\s]*"
    r"(?:please\s+|can you\s+|could you\s+|would you\s+)*"
    r"(?:open|launch|start|run|bring up|show me|show|take me to|go to)\s+(.+)$",
    re.IGNORECASE,
)
_HINGLISH_LAUNCH_RE = re.compile(
    r"^(?:hey\s+jarvis|jarvis)?[,\s]*(.+?)\s+(?:open\s+karo|launch\s+karo|chalu\s+karo|kholo)$",
    re.IGNORECASE,
)

# Common Whisper phonetic mishearings -> canonical registry key
_STT_PHONETIC_ALIASES: dict[str, tuple[IntentType, str, str]] = {
    "v as code": (IntentType.OPEN_APP, "visual_studio_code", "Visual Studio Code"),
    "v s code": (IntentType.OPEN_APP, "visual_studio_code", "Visual Studio Code"),
    "vs code": (IntentType.OPEN_APP, "visual_studio_code", "Visual Studio Code"),
    "v s corner": (IntentType.OPEN_APP, "visual_studio_code", "Visual Studio Code"),
    "visual studio": (IntentType.OPEN_APP, "visual_studio_code", "Visual Studio Code"),
    "visual studio code": (IntentType.OPEN_APP, "visual_studio_code", "Visual Studio Code"),
    "you tube": (IntentType.OPEN_WEBSITE, "youtube", "YouTube"),
    "u tube": (IntentType.OPEN_WEBSITE, "youtube", "YouTube"),
    "your tube": (IntentType.OPEN_WEBSITE, "youtube", "YouTube"),
    "goggle chrome": (IntentType.OPEN_APP, "google_chrome", "Google Chrome"),
    "google chrome": (IntentType.OPEN_APP, "google_chrome", "Google Chrome"),
    "chrome": (IntentType.OPEN_APP, "google_chrome", "Google Chrome"),
    "git hub": (IntentType.OPEN_WEBSITE, "github", "GitHub"),
    "chat gpt": (IntentType.OPEN_WEBSITE, "chatgpt", "ChatGPT"),
    "note pad": (IntentType.OPEN_APP, "notepad", "Notepad"),
}

_STOPWORDS_ONLY = {"the", "a", "an", "my", "this", "that", "it", ""}


@dataclass
class NormalizedVoiceCommand:
    """Result of post-Whisper command normalization."""

    status: str  # "RESOLVED" | "CLARIFY" | "UNCERTAIN"
    raw_text: str
    interpreted_command: str
    intent: Optional[IntentType] = None
    target_key: Optional[str] = None
    display_name: Optional[str] = None
    confidence: float = 0.0
    clarification_question: Optional[str] = None


class VoiceCommandNormalizer:
    """Maps likely Whisper transcription variants to approved local commands without altering chat."""

    def __init__(
        self,
        app_registry: AppRegistry,
        folder_registry: FolderRegistry,
        website_registry: WebsiteRegistry,
        high_confidence: float = 85.0,
        low_confidence: float = 68.0,
    ) -> None:
        self.app_registry = app_registry
        self.folder_registry = folder_registry
        self.website_registry = website_registry
        self.high_confidence = high_confidence
        self.low_confidence = low_confidence

    @staticmethod
    def _clean_phrase(text: str) -> str:
        cleaned = re.sub(r"[^\w\s]", " ", text.lower())
        return " ".join(cleaned.split())

    def _extract_command_target(self, raw_text: str) -> Optional[str]:
        stripped = raw_text.strip()
        m_en = _LEADING_LAUNCH_RE.match(stripped)
        if m_en:
            target = m_en.group(1).strip()
        else:
            m_hi = _HINGLISH_LAUNCH_RE.match(stripped)
            if not m_hi:
                return None
            target = m_hi.group(1).strip()

        target = self._clean_phrase(target)
        for prefix in ("the ", "my ", "a "):
            if target.startswith(prefix):
                target = target[len(prefix) :].strip()
        for suffix in (" for me", " please", " folder", " directory"):
            if target.endswith(suffix) and target != "downloads folder":
                target = target[: -len(suffix)].strip()
        return target

    def _candidate_map(self) -> dict[str, tuple[IntentType, str, str]]:
        candidates: dict[str, tuple[IntentType, str, str]] = {}
        for key, entry in self.app_registry._entries.items():
            candidates[self._clean_phrase(entry.display_name)] = (
                IntentType.OPEN_APP,
                key,
                entry.display_name,
            )
            for alias in entry.aliases:
                candidates[self._clean_phrase(alias)] = (
                    IntentType.OPEN_APP,
                    key,
                    entry.display_name,
                )
        for alias in self.folder_registry.list_aliases():
            candidates[self._clean_phrase(alias)] = (
                IntentType.OPEN_FOLDER,
                alias,
                alias.title(),
            )
        for key, entry in self.website_registry._entries.items():
            candidates[self._clean_phrase(entry.display_name)] = (
                IntentType.OPEN_WEBSITE,
                key,
                entry.display_name,
            )
            for alias in entry.aliases:
                candidates[self._clean_phrase(alias)] = (
                    IntentType.OPEN_WEBSITE,
                    key,
                    entry.display_name,
                )
        return candidates

    def normalize(self, raw_text: str) -> Optional[NormalizedVoiceCommand]:
        """Return NormalizedVoiceCommand only if raw_text is a launch command; else None."""
        if not raw_text or not raw_text.strip():
            return None

        target = self._extract_command_target(raw_text)
        if target is None:
            # Ordinary conversation — NEVER rewrite or fuzzy-correct
            return None

        if target in _STOPWORDS_ONLY:
            return NormalizedVoiceCommand(
                status="UNCERTAIN",
                raw_text=raw_text,
                interpreted_command="",
                clarification_question="Sorry, could you repeat the command?",
            )

        # If target contains 'and' / '&', defer to CommandRouter multi-action parser
        if " and " in target:
            return None

        # 1. Exact phonetic STT alias match
        if target in _STT_PHONETIC_ALIASES:
            intent, key, display = _STT_PHONETIC_ALIASES[target]
            return NormalizedVoiceCommand(
                status="RESOLVED",
                raw_text=raw_text,
                interpreted_command=f"Open {display}",
                intent=intent,
                target_key=key,
                display_name=display,
                confidence=100.0,
            )

        # 2. Cautious fuzzy match against registered targets
        candidates = self._candidate_map()
        if not candidates:
            return None

        best = process.extractOne(target, list(candidates.keys()), scorer=fuzz.WRatio)
        if best is None:
            return None

        matched_alias, score, _idx = best
        intent, key, display = candidates[matched_alias]

        if score >= self.high_confidence:
            return NormalizedVoiceCommand(
                status="RESOLVED",
                raw_text=raw_text,
                interpreted_command=f"Open {display}",
                intent=intent,
                target_key=key,
                display_name=display,
                confidence=float(score),
            )

        if score >= self.low_confidence:
            return NormalizedVoiceCommand(
                status="CLARIFY",
                raw_text=raw_text,
                interpreted_command=f"Open {display}?",
                intent=intent,
                target_key=key,
                display_name=display,
                confidence=float(score),
                clarification_question=f"Did you mean {display}?",
            )

        return None
