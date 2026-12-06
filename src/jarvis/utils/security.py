"""Secure credential storage (Windows Credential Manager via keyring) and secret redaction."""

from __future__ import annotations

import logging
import re
from typing import Optional

import keyring
from keyring.errors import KeyringError

logger = logging.getLogger("jarvis.security")

KEYRING_SERVICE_NAME = "JARVIS-Desktop-Assistant"
DEFAULT_KEY_ACCOUNT = "default_ai_provider_api_key"

_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_-]{8,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9._-]{8,})", re.IGNORECASE),
    re.compile(r"(api[_-]?key\s*[=:]\s*['\"]?)([^'\"\s,}]+)", re.IGNORECASE),
]


def _account_name(provider_name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9._-]", "_", provider_name.strip().lower())
    return f"ai_key_{clean}" if clean else DEFAULT_KEY_ACCOUNT


def store_api_key(api_key: str, provider_name: str = "openai_compatible") -> bool:
    """Store an API key securely in the OS credential vault."""
    cleaned = api_key.strip()
    if not cleaned:
        return False
    try:
        keyring.set_password(KEYRING_SERVICE_NAME, _account_name(provider_name), cleaned)
        return True
    except KeyringError as exc:
        logger.error("Failed to store API key in keyring: %s", type(exc).__name__)
        return False


def get_api_key(provider_name: str = "openai_compatible") -> Optional[str]:
    """Retrieve an API key from the OS credential vault, or None if not set."""
    try:
        secret = keyring.get_password(KEYRING_SERVICE_NAME, _account_name(provider_name))
        return secret.strip() if secret else None
    except KeyringError as exc:
        logger.error("Failed to read API key from keyring: %s", type(exc).__name__)
        return None


def delete_api_key(provider_name: str = "openai_compatible") -> bool:
    """Delete a stored API key from the OS credential vault."""
    try:
        existing = keyring.get_password(KEYRING_SERVICE_NAME, _account_name(provider_name))
        if existing is not None:
            keyring.delete_password(KEYRING_SERVICE_NAME, _account_name(provider_name))
        return True
    except KeyringError as exc:
        logger.error("Failed to delete API key from keyring: %s", type(exc).__name__)
        return False


def has_api_key(provider_name: str = "openai_compatible") -> bool:
    """Return True if a non-empty API key is stored for the provider."""
    return bool(get_api_key(provider_name))


def mask_secret(secret: Optional[str]) -> str:
    """Return a non-reversible mask for UI status display (never returns actual key)."""
    if not secret:
        return "Not configured"
    return "•••••••••••• (Stored securely)"


def redact_secrets(text: str, extra_secrets: Optional[list[str]] = None) -> str:
    """Redact known secret patterns and explicit secret strings from log text."""
    if not text:
        return text
    result = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 2:
            result = pattern.sub(r"\1[REDACTED]", result)
        else:
            result = pattern.sub("[REDACTED]", result)
    if extra_secrets:
        for secret in extra_secrets:
            if secret and len(secret) >= 6:
                result = result.replace(secret, "[REDACTED]")
    return result
