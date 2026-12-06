"""Rotating application logger with automatic secret redaction."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from jarvis.utils.paths import get_audit_log_file, get_logs_dir
from jarvis.utils.security import redact_secrets


class RedactingFormatter(logging.Formatter):
    """Formatter that scrubs API keys and bearer tokens before writing logs."""

    def format(self, record: logging.LogRecord) -> str:
        rendered = super().format(record)
        return redact_secrets(rendered)


def setup_logging(level: str = "INFO", log_dir: Optional[Path] = None) -> logging.Logger:
    """Configure rotating file and console logging for J.A.R.V.I.S."""
    target_dir = log_dir or get_logs_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / "jarvis.log"

    root_logger = logging.getLogger("jarvis")
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    if root_logger.handlers:
        return root_logger

    formatter = RedactingFormatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    return root_logger


def get_audit_logger(audit_file: Optional[Path] = None) -> logging.Logger:
    """Return dedicated auditable logger for Windows desktop actions."""
    audit_logger = logging.getLogger("jarvis.audit")
    audit_logger.setLevel(logging.INFO)
    audit_logger.propagate = False

    if not audit_logger.handlers:
        target = audit_file or get_audit_log_file()
        target.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            target,
            maxBytes=1 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        handler.setFormatter(
            RedactingFormatter(
                fmt="%(asctime)s | AUDIT | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        audit_logger.addHandler(handler)

    return audit_logger
