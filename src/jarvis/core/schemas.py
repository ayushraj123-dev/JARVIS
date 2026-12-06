"""Pydantic schemas for natural language command routing and action results."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class IntentType(str, Enum):
    """Supported assistant intent categories."""

    CHAT = "CHAT"
    OPEN_APP = "OPEN_APP"
    OPEN_FOLDER = "OPEN_FOLDER"
    OPEN_WEBSITE = "OPEN_WEBSITE"
    MULTI_ACTION = "MULTI_ACTION"
    GET_TIME = "GET_TIME"
    CLARIFY = "CLARIFY"


class RequestStatus(str, Enum):
    """Explicit lifecycle states for a single assistant request."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    ERROR = "ERROR"
    CANCELLED = "CANCELLED"
    TIMEOUT = "TIMEOUT"


class ActionStep(BaseModel):
    """A single atomic action within a MULTI_ACTION request."""

    intent: IntentType
    target: Optional[str] = None


class CommandDecision(BaseModel):
    """Structured output schema for command interpretation."""

    intent: IntentType = IntentType.CHAT
    target: Optional[str] = None
    actions: list[ActionStep] = Field(default_factory=list)
    chat_prompt: Optional[str] = None
    display_response: str = ""
    requires_confirmation: bool = False
    clarification_question: Optional[str] = None


class ActionResult(BaseModel):
    """Outcome of executing a validated desktop action."""

    success: bool
    intent: IntentType
    target: str = ""
    message: str = ""
    error_code: Optional[str] = None
