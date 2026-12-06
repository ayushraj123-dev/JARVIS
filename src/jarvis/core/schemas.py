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
    # System controls
    SET_VOLUME = "SET_VOLUME"
    VOLUME_UP = "VOLUME_UP"
    VOLUME_DOWN = "VOLUME_DOWN"
    MUTE = "MUTE"
    UNMUTE = "UNMUTE"
    GET_VOLUME = "GET_VOLUME"
    SET_BRIGHTNESS = "SET_BRIGHTNESS"
    BRIGHTNESS_UP = "BRIGHTNESS_UP"
    BRIGHTNESS_DOWN = "BRIGHTNESS_DOWN"
    LOCK_PC = "LOCK_PC"
    GET_BATTERY = "GET_BATTERY"
    GET_UPTIME = "GET_UPTIME"
    # Media controls
    MEDIA_PLAY = "MEDIA_PLAY"
    MEDIA_PAUSE = "MEDIA_PAUSE"
    MEDIA_NEXT = "MEDIA_NEXT"
    MEDIA_PREVIOUS = "MEDIA_PREVIOUS"
    # Window management
    MINIMIZE_ALL = "MINIMIZE_ALL"
    RESTORE_WINDOWS = "RESTORE_WINDOWS"
    MAXIMIZE_WINDOW = "MAXIMIZE_WINDOW"
    MINIMIZE_WINDOW = "MINIMIZE_WINDOW"
    SWITCH_APP = "SWITCH_APP"
    # File search & workspaces
    FILE_SEARCH = "FILE_SEARCH"
    OPEN_WORKSPACE = "OPEN_WORKSPACE"


class RequestStatus(str, Enum):
    """Explicit lifecycle states for a single assistant request."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    ERROR = "ERROR"
    CANCELLED = "CANCELLED"
    TIMEOUT = "TIMEOUT"


class ActionStep(BaseModel):
    """A single atomic action within a local or MULTI_ACTION request."""

    intent: IntentType
    target: Optional[str] = None
    value: Optional[int] = None


class CommandDecision(BaseModel):
    """Structured output schema for command interpretation."""

    intent: IntentType = IntentType.CHAT
    target: Optional[str] = None
    value: Optional[int] = None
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
